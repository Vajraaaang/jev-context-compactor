"""No public input, paid client, model or private transport belongs in these tests."""

import json

import pytest

from jev_compactor import Block, JevError, Transcript, plan
from jev_compactor.protocol import SCHEMA
from research.v05 import grading as g
from research.v05 import public as p
from research.v05 import statistics as s
from research.v05.packets import Bundle


def test_chronological_exact_segments_and_labels_outside_model():
    text = ("alpha β🙂\n\nDocument 5\n" * 2000) + "🐈"
    blocks = list(p.split(text, 313))
    assert "".join(blocks) == text
    assert max(len(b.encode()) for b in blocks) <= 313
    history = p.transcript(p.jc, blocks)
    assert "".join(b.text for b in history if b.call_id) == text
    values = dict(question="task", answer="PRIVATE_LABEL", context="PRIVATE_TEXT")
    values.update({"choice_" + k: k * 3 for k in p.LETTERS})
    q = p.question(values)
    assert "PRIVATE" not in q and all(k * 3 in q for k in p.LETTERS)
    assert q == p.question({**values, "answer": "OTHER"})
    assert p.ordered(7) == p.ordered(7) and set(p.ordered(7)) == set(p.ARMS)


def test_blind_calibration_is_balanced_and_reproducible():
    items = [p.Item(i, i // 6, (i // 2) % 3, i % 2, "", "") for i in range(36)]
    indices = p.calibration(items)
    assert len(indices) == len(set(indices)) == 30
    assert indices == p.calibration(items)
    assert [sum(items[i].domain == d for i in indices) for d in range(6)] == [5] * 6


@pytest.mark.parametrize("arm", ["bm25", "edges", "suffix", "mask", "linked"])
def test_each_control_preserves_obligations_and_exact_cost(arm):
    src = Transcript(
        (
            Block("pin", "policy", unresolved=True),
            *p.transcript(p.jc, ["a b " * 400, "b c " * 550, "d e " * 300]),
        )
    )
    ctx = p.context(src, "b", 1000)
    out = p.control(ctx, "b", arm)
    p.verify(out, src, "b", 1000)
    assert "pin" in out.ids
    assert all(not d.retained or not d.gaps for d in out.audit)
    assert not out.receipts
    assert len(p.choice(out.stdin).body) <= p.CHOICE_LIMIT
    assert p.control(p.context(src, "b", ctx.before), "b", arm).after == ctx.before


def test_simultaneous_wire_and_token_caps_use_same_request_set():
    h = p.transcript(p.jc, [" id " + str(i) + " " + " " * 5000 + " log " * 225 for i in range(25)])
    cap = 4096
    task = "read"
    base = plan(h, task, cap, **p.SCORE_LIMITS)
    bounded = p.bounded_measure(cap)
    alternate = plan(h, task, cap, measure=bounded, **p.SCORE_LIMITS)
    assert base.requests == alternate.requests
    answers = [
        p.numeric_score(
            p.jc,
            q,
            dict(
                kind="score",
                status="ok",
                input=102,
                output=3,
                values=[[1, 1, 0, 1, 0, 0]] * q.count,
            ),
        )
        for q in base.requests
    ]
    first = base.resolve(answers)
    with pytest.raises(OverflowError):
        p.choice(first.stdin)
    second = alternate.resolve(answers)
    alternate.verify(second)
    p.verify(second, h, task, cap, measure=bounded)
    assert second.after < first.after
    assert len(p.choice(second.stdin).body) <= 22500
    with pytest.raises(JevError):
        alternate.resolve(answers[:-1])
    for arm in ("edges", "suffix", "bm25"):
        out = p.control(p.context(h, task, cap), task, arm, wire_limit=22500)
        p.verify(out, h, task, cap)
        assert len(p.choice(out.stdin).body) <= 22500


def test_shared_physical_credits_and_incompatible_parents(tmp_path):
    q = p.choice(b'{"task":"sample"}')
    b = Bundle(tmp_path, "mock", {}, {})
    key = p.digest(q.body)
    assert b.append([q], [key]) == b.append([q], [key]) == [key]
    assert b.append([q], ["0" * 64]) is None
    assert b.finish()["unique"] == 1
    raw = json.loads((tmp_path / "mock.jsonl").read_bytes())
    assert raw["body"].encode() == q.body
    assert json.loads(q.body)["state"]["schema"].encode() == SCHEMA
    receipt = dict(
        kind="choice",
        status="ok",
        input=3,
        output=1,
        cost=63,
        held=0,
        local=2,
        wire=450,
        ns=50,
        end_ns=1000,
    )
    rows = [dict(i=1, arm=arm, reader=key, scores=[]) for arm in ("v05", "v04")]
    shared = g.physical(rows, {key: receipt})
    assert shared["cost"] == 63 and shared["calls"] == 1 and shared["logical"] == 2
    assert sum(g.costs(r, {key: receipt})["reader_nano"] for r in rows) == 126
    assert g.union_ns([receipt, {**receipt, "end_ns": 1020}]) == 70


def test_graded_source_retention_cannot_cross_gaps():
    raw = "a" * 6141 + "MAGIC" + "b" * 75
    assert g.covered_parts(raw, {"r0": [(6141, 6144)], "r1": [(0, 2)]}) == ["MAGIC"]
    hits, n = g.evidence("niah_multiquery", raw, {"r0": [(6141, 6143)], "r1": [(0, 2)]}, ["MAGIC"])
    assert (hits, n) == (0, 1)
    source = "VAR ABC = 91919\nVAR XYZ = VAR ABC"
    assert g.evidence("vt", source, {"r0": [(0, 15)]}, ["ABC", "XYZ"]) == (1, 2)
    with pytest.raises(ValueError):
        g.covered_parts("bad", {"r0": [(0, 4)]})


def result(value, price=21, reader=1, den=1):
    return {
        "earned": value,
        "possible": den,
        "status": "graded" if value is not None else "missing",
        "score_nano": price,
        "reader_nano": reader * 21,
        "reader_input": reader,
    }


def test_exact_adverse_bounds_fractional_credit_and_zero_acceptance():
    rows = [
        dict(i=i, d=i % 2, arms={"v05": result(a, den=2), "v04": result(b, den=2)})
        for i, (a, b) in enumerate([(1, 2), (2, 0), (None, 2), (2, None), (None, None)])
    ]
    p1 = s.pairs(rows, "v05", "v04")
    assert [p1[k] for k in ("win", "loss", "both", "neither")] == [2, 2, 0, 1]
    assert p1["quality"]["delta"] == 0.1 and p1["quality"]["adverse"] == [-0.3, 0.5]
    assert p1["success"]["adverse"] == [-0.4, 0.4]
    assert s.summarize([result(None), result(0)])["per_accepted_usd"] is None
    ci = s.clustered(rows, "v05", "v04", "d", 3, n=200)
    assert ci == s.clustered(rows, "v05", "v04", "d", 3, n=200)
    assert ci["clusters"] == 2 and len(ci["leave_one_out"]) == 2
    assert s.clustered(rows[:1], "v05", "v04", "d")["ci"] is None


def test_economics_crossing_and_no_positive_price():
    a = s.summarize([result(1, 1000, 20)])
    b = s.summarize([result(1, 0, 30)])
    assert s.break_even(a, b)["price"] == 0.1
    assert s.break_even(a, b)["direction"] == "minimum"
    assert s.break_even(b, a)["direction"] == "maximum"
    assert s.break_even(a, s.summarize([result(1, 0, 10)]))["direction"] == "none"
    assert s.break_even(a, s.summarize([result(0)]))["direction"] == "undefined"


def test_no_win_when_the_best_control_ties_or_integrity_fails():
    arms = p.ARMS
    rows = [
        dict(i=i, d=i % 4, arms={a: result(int(a in ("v05", "bm25"))) for a in arms})
        for i in range(12)
    ]
    d = s.compare(rows, arms, integrity=True, n=128)
    assert d["strongest"] == "bm25" and not d["passed"]
    for item in rows:
        item["arms"]["bm25"] = result(int(item["i"] < 4))
    assert s.compare(rows, arms, integrity=True, n=128)["passed"]
    assert not s.compare(rows, arms, integrity=False, n=128)["passed"]


def test_one_fetch_never_uses_unlisted_offsets_or_hidden_text():
    from examples.agent_window import EvidenceStore
    from research.v05.recovery import menu, recover

    h = p.transcript(
        p.jc, ["HIDDEN_CANARY_" + "λ🙂" * 1100, "other " * 900, "third " * 900, "last " * 970]
    )
    ctx = p.context(h, "check", 2048)
    out = p.control(ctx, "check", "suffix")
    p.verify(out, h, "check", 2048)
    req, options = menu(out, h)
    assert 0 < len(options) <= 8 and b"HIDDEN_CANARY_" not in req.body
    assert len(req.body) <= 22500 and p.jc.count_tokens(req.body.decode()) <= 4096
    store = EvidenceStore()
    store.append(h, generation=1)
    wire, total, bsize = recover(out, h, options[0], store)
    assert b"HIDDEN_CANARY_" in wire.body
    assert 0 < bsize <= 1536 and out.after < total <= 4096
    assert len(wire.body) <= 22500
    key = next(i.id for i in out.audit if i.retained and i.id.startswith("r"))
    with pytest.raises(ValueError):
        recover(out, h, (key, 0, 1), store)
    with pytest.raises(ValueError, match="unoffered"):
        recover(out, h, (options[0][0], 0, 1), store)
    store.revoke()
    with pytest.raises(ValueError):
        recover(out, h, options[0], store)
    p.verify(out, h, "check", 2048)


def test_blind_forecast_cannot_discard_a_failed_answer_or_margin():
    from research.v05.calibration import FILE, verify

    d = json.loads(FILE.read_bytes())
    totals = verify(d)
    assert totals["settled_nano"] == totals["billed_input"] * 21
    for field in ("invalid_answers", "v8_hold_nano", "buffer_nano", "billed_input"):
        with pytest.raises(ValueError):
            verify({**d, "totals": {**totals, field: 0}})
