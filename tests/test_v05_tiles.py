"""No target labels influence a question, packing choice or fallback."""

import json
from dataclasses import replace

import pytest
from test_jev_product import reply
from test_v05_regressions import log, pair

from jev_compactor import Block, EvidenceError, JevLimitError, Transcript, plan
from jev_compactor.protocol import dumps
from research.correction.exercises import artificial


def test_lower_scored_middle_cannot_crowd_out_a_higher_scored_sibling():
    h = (*pair("a", log(51000)), *pair("b", log(11000)))
    p = plan(h, "task", 16800, batch_size=1)
    assert [g.index for g in p._options] == [0, 0, 0, 0, 1]
    replies = [artificial(q, [s]) for q, s in zip(p.requests, [3, 0, 0, 3, 2], strict=True)]
    out = p.resolve(replies)
    first, last = out.audit[1].retained[0], out.audit[1].retained[-1]
    assert first[0] == 0 and last[1] == 51000 and out.audit[1].gaps
    assert out.audit[3].retained == ((0, 11000),)
    assert out.audit[1].group_score == 3.0 and out.audit[3].group_score == 2.0
    out.verify(h, "task")
    p.verify(out)
    with pytest.raises(EvidenceError):
        plan(h, "task", 16800, batch_size=1, required_ranges=[("ra", 0, 51000)])


def test_unpaid_space_cannot_overrule_a_single_higher_priority_record():
    h = [Block("essential", log(14200)), *(Block(f"x{i}", log(1200)) for i in range(12))]
    p = plan(h, "review", 5500)
    out = p.resolve(reply(q, "essential") for q in p.requests)
    assert out.audit[0].retained and not out.audit[0].gaps
    assert len(out.ids) < 6
    p.verify(out)


def test_every_source_byte_is_scored_once_even_with_adversarial_escapes():
    h = (
        Block.call("a", "edit", dumps({"v": '東🙂\t\n"\\' * 4500})),
        Block.call("b", "read", "{}"),
        Block.result("rb", "b", "short" * 70),
        Block.result("ra", "a", '\x00\t\n🙂"\r\\' * 5300),
        Block("issue", "å\n" * 9600),
    )
    p = plan(h, "inspect", 8200, max_requests=256)
    ranges = {b.id: [] for b in h}
    for q in p.requests:
        assert len(q.body) <= 24000
        for candidate in json.loads(q.body)["state"]["evidence"].values():
            for row in map(json.loads, candidate.strip().split("\n")):
                if "text" in row:
                    ranges[row["id"]].append((0, len(row["text"].encode()), row["text"]))
                else:
                    ranges[row["id"]].extend(
                        (v["start"], v["end"], v["text"]) for v in row["excerpts"]
                    )
    for b in h:
        cursor = 0
        raw = b.text.encode()
        for start, end, text in ranges[b.id]:
            assert start == cursor and text.encode() == raw[start:end]
            cursor = end
        assert cursor == len(raw)
    out = p.resolve(reply(q) for q in p.requests)
    p.verify(out)
    out.verify(h, "inspect")
    assert all(row.unexamined == () for row in out.audit)


def test_hidden_sibling_mutation_vetoes_transport_reuse():
    h = pair("a", log(62000))
    p = plan(h, "audit", 8000, batch_size=1)
    q = plan((h[0], replace(h[1], text=h[1].text[:-1] + "Z")), "audit", 8000, batch_size=1)
    assert p.requests[0].body == q.requests[0].body
    assert p.requests[0].transport_key != q.requests[0].transport_key


def test_manual_index_is_explicit_and_requirements_can_only_veto():
    h = Transcript((*pair("a", "selected"), *pair("b", log(35000))))
    src = h.snapshot(required_ids=["ra"])
    p = plan(src, "audit", 7500, mandatory_only=True)
    assert not p.requests and p.resolve().ids == ("ca", "ra")
    with pytest.raises(EvidenceError):
        plan(src, "audit", 7500, mandatory_only=True, required_ranges=[("rb", 0, 1)])
    with pytest.raises(ValueError):
        plan(src, "audit", 7500, mandatory_only=1)
    wide = plan(src, "audit", 100000, mandatory_only=True)
    assert wide.resolve().policy == "full" and not wide.requests
    with pytest.raises(JevLimitError):
        plan(src, "audit", 7500, max_plan_bytes=5)


def test_late_winner_carries_long_finished_sibling_without_repeating_it_to_scorer():
    h = (
        Block.call("a", "read", "{}"),
        Block.call("b", "read", "{}"),
        Block.result("x", "a", "ONE_COMPANION" + log(2300)),
        Block.result("y", "b", log(60000) + "FINAL_WINNER"),
    )
    p = plan(h, "review", 4500, batch_size=1)
    assert sum(q.body.count(b"ONE_COMPANION") for q in p.requests) == 1
    out = p.resolve(reply(q, "FINAL_WINNER") for q in p.requests)
    assert set(out.ids) == {"a", "b", "x", "y"} and b"FINAL_WINNER" in out.stdin
    assert all(row.retained for row in out.audit)
    p.verify(out)
    out.verify(h, "review")


def test_hole_in_an_overflow_tile_preserves_other_physical_request_boundaries():
    h = tuple(Block(f"n{i}", log(7300)) for i in range(8))
    a = plan(h, "review", 8000)
    b = plan((replace(h[0], pinned=True), *h[1:]), "review", 8000)
    assert len(a.requests) > 1
    assert [q.body for q in a.requests[1:]] == [q.body for q in b.requests[1:]]


def long_reads(n):
    body = "row 283 against 917 β🙂\n" * 480
    return tuple(b for i in range(n) for b in pair(str(i), f"source-{i}\n" + body))


def test_three_adjacent_singleton_requests_share_two_bodies_without_repeated_bytes():
    h = long_reads(3)
    p = plan(h, "audit", 5200)
    assert [q.count for q in p.requests] == [2, 2]
    assert [g.index for g in p._options] == [0, 1, 1, 2]
    assert all(len(q.body) <= 24000 for q in p.requests)
    mid = p._options[1:3]
    assert mid[0].views[0].ranges == ((0, 2),) and mid[1].views[0].ranges == ()
    (a, b), (c, d) = (x.views[1].ranges[0] for x in mid)
    raw = h[3].text.encode()
    assert a == 0 < b == c < d == len(raw)
    assert raw[:b].decode() + raw[c:].decode() == h[3].text
    assert len(plan(h, "audit", 5200, batch_size=1).requests) == 3
    assert not plan(h, "audit", p.before).requests
    assert plan(h, "audit", 5200, required_ranges=[("r1", c, d)]).requests == p.requests
    out = p.resolve([artificial(p.requests[0], [1, 0]), artificial(p.requests[1], [3, 1])])
    assert out.audit[3].retained and out.audit[3].retained[-1][1] == d
    p.verify(out)
    out.verify(h, "audit")
    with pytest.raises(JevLimitError):
        plan(h, "audit", 5200, max_requests=1)


def test_pin_or_append_cannot_change_later_batches_and_parent_change_prevents_reuse():
    h = long_reads(8)
    p = plan(h, "audit", 9000)
    assert len(p.requests) < 8
    extended = plan(long_reads(11), "audit", 9000)
    assert extended.requests[: len(p.requests)] == p.requests
    pin = plan(Transcript(h).snapshot(required_ids=["r0"]), "audit", 9000)
    assert [q.body for q in p.requests[1:]] == [q.body for q in pin.requests[1:]]
    assert all(b"source-0" not in q.body for q in pin.requests)
    changed = plan(
        (*h[:3], replace(h[3], text=h[3].text.replace("source-1", "source-Y")), *h[4:]),
        "audit",
        9000,
    )
    assert p.requests[1].body == changed.requests[1].body
    assert p.requests[1].transport_key != changed.requests[1].transport_key


def test_adjacent_singletons_do_not_reorder_or_send_protected_result_bytes():
    h = long_reads(6)
    p = plan(h, "audit", 9400)
    assert len(p.requests) == 4
    a = plan(Transcript(h).snapshot(required_ids=["r1"]), "audit", 9400)
    assert [q.body for q in p.requests[2:]] == [q.body for q in a.requests[2:]]
    assert all(b"source-1" not in q.body and b'\\"r1\\"' not in q.body for q in a.requests)
    assert [x.index for x in a._options] == [0, 2, 3, 4, 4, 5]
    assert p.requests == plan(h, "audit", 9400, max_plan_bytes=1 << 20).requests
    with pytest.raises(JevLimitError, match="aggregate"):
        plan(h, "audit", 9400, max_plan_bytes=sum(len(q.body) for q in p.requests) - 1)


def test_bridged_answer_cannot_reuse_a_different_seam_or_skip_a_response():
    from jev_compactor import JevError

    h = long_reads(3)
    p = plan(h, "audit", 5200)
    other = plan((*h[:1], replace(h[1], text=h[1].text + "more" * 325), *h[2:]), "audit", 5200)
    assert p.requests != other.requests
    with pytest.raises(JevError):
        p.resolve([reply(q) for q in other.requests])
    with pytest.raises(JevError):
        p.resolve([reply(p.requests[0])])
