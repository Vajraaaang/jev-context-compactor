"""Check the experimental closed-set reader boundary without running any inference."""

import asyncio
import json
from collections import Counter

import httpcore2
import pytest
from test_execution import DUMMY, fixed_clock, grant, response

from jev_compactor import Block, JevError, JevReply, plan
from research.execution import choice, journal, v20
from research.execution.transport import Sender, transport


def packet():
    return choice.question(plan([Block("u", "offline test")], "Decision", 999).resolve())


def valid():
    return dict(
        model="jev-1.16.0",
        usage=dict(input_tokens=120, output_tokens=5),
        answers=dict(
            next_step=dict(
                type="choice",
                choice="repair",
                confidence=0.8,
                probabilities=dict(proceed=0.1, clearance=0, repair=0.9, both=0, insufficient=0),
            )
        ),
    )


@pytest.mark.parametrize(
    "fault",
    ["model", "choice", "confidence", "mass", "missing", "mismatch", "nan", "usage", "unexpected"],
)
def test_choice_contract(fault):
    data = valid()
    req = packet()
    a = data["answers"]["next_step"]
    if fault == "model":
        data["model"] = "unknown"
    if fault == "choice":
        a["choice"] = "new"
    if fault == "confidence":
        a["confidence"] = True
    if fault == "mass":
        a["probabilities"]["both"] = 0.4
    if fault == "missing":
        del a["probabilities"]["both"]
    if fault == "mismatch":
        a["choice"] = "proceed"
    if fault == "nan":
        a["probabilities"]["repair"] = float("nan")
    if fault == "usage":
        data["usage"]["input_tokens"] = 65537
    if fault == "unexpected":
        a["extra"] = 0
    with pytest.raises(JevError):
        choice.metrics(req, JevReply(req.digest, json.dumps(data).encode()))


def test_independent_reader_never_puts_evaluation_metadata_into_state():
    req = packet()
    body = json.loads(req.body)
    assert set(body) == {"state", "model", "questions"} and set(body["state"]) == {
        "stdin",
        "schema",
    }
    assert "outcome" not in str(body["state"])
    assert (
        choice.verify_choice(
            choice.metrics(req, JevReply(req.digest, json.dumps(valid()).encode()))["answers"][0]
        )
        == "repair"
    )


def test_reader_wire_only_collects_one_set_of_numeric_values(tmp_path, monkeypatch):
    fixed_clock(monkeypatch)
    req = packet()
    s = journal.Study(journal.V21, "a" * 64, 80_000_000, 1, 4, 1200)

    async def run(book):
        async with transport(1, True) as pool:
            pool._pool._network_backend = httpcore2.AsyncMockBackend(
                [response(json.dumps(valid()).encode())]
            )
            book.start(s, [req])
            sender = Sender(book, pool, DUMMY)
            with pytest.raises(journal.Stop):
                await sender(req)
            await sender.read_choice(req)
            book.finish(100_000_000, 12345)

    root = tmp_path.resolve() / "private"
    g = grant()
    with journal.locked(root, g, create=True) as book:
        asyncio.run(run(book))
    with journal.locked(root, g) as book:
        assert not book.halted and book.spent == 120 * 21
        assert (
            choice.verify_choice(book.studies[journal.V21]["attempts"][0]["result"]["answers"][0])
            == "repair"
        )


def test_matched_interventions_change_only_one_fact():
    worlds = list(v20.worlds())
    assert Counter(w.action for w in worlds) == dict(proceed=32, repair=32, clearance=32, both=32)
    assert Counter(w.case.variant for w in worlds) == dict(structured=64, text=64)
    for start in range(0, 128, 4):
        block = worlds[start : start + 4]
        for x, y in [(0, 2), (1, 3), (0, 1), (2, 3)]:
            a, b = block[x].case, block[y].case
            assert a.task == b.task and a.cap == b.cap
            changed = [lhs for lhs, rhs in zip(a.history, b.history, strict=True) if lhs != rhs]
            assert len(changed) == 1 and changed[0].id in (s[0] for s in a.required)
    spec, reqs, _ = v20.prepare()
    assert len(reqs) == spec.count == 128


def test_incident_sources_and_reader_have_no_grading_leakage():
    from jev_compactor.protocol import load_object
    from research.execution import v23

    spec, reqs, _ = v23.prepare()
    assert len(reqs) == spec.count == 192
    assignments = list(v23.corpus())
    assert Counter(Counter((a.task.variant, a.same, a.truth) for a in assignments).values()) == {
        4: 16
    }
    for a in assignments:
        c = a.task
        p = v23.prepared(a)
        target = v23.page_index(p, c.required[0])
        decoy = v23.page_index(p, c.risk[0])
        assert target != decoy and a.same == (target // 8 == decoy // 8)
        q = choice.question(plan(c.history, c.task, p.before).resolve(), routing=True)
        body = load_object(q.body.decode())
        assert set(body["state"]) == {"stdin", "schema"}
        assert body["questions"]["next_step"]["criteria"] == choice.ROUTES
        assert set(body["questions"]["next_step"]) == {"instructions", "criteria", "type"}
        assert not any(b"independent authorization" in r.body for r in p.requests)


def test_only_jev_can_nominate_and_resolve_two_finalists():
    from test_jev_product import reply

    from research.execution import v23, v24

    a = next(v23.corpus())
    c = a.task
    base = v23.prepared(a)
    with pytest.raises(JevError):
        base.resolve()
    out = base.resolve(reply(r) for r in base.requests)
    # Tie control verifies slot order, not actual provider performance.
    for flip, expected in [(False, [0, 1]), (True, [1, 0])]:
        top, p = v24.finalists(base, c.task, out, flip)
        assert top == expected
        (q,) = p.requests
        assert q.count == 2 and all(q.digest != r.digest for r in base.requests)
        with pytest.raises(JevError):
            p.resolve([reply(base.requests[0])])
        chosen = p.resolve([reply(q)])
        p.verify(chosen)
        chosen.verify(c.history, c.task)
        assert chosen.audit[-1].retained == p._options[0].views[-1].ranges


def test_routing_choice_cannot_be_interchanged_with_permission_answers():
    q = packet()
    r = JevReply(q.digest, json.dumps(valid()).encode())
    with pytest.raises(JevError):
        choice.metrics(q, r, choice.ROUTES)
    assert choice.verify_choice([0, 0.9, 0.9, 0.1, 0, 0, 0], choice.ROUTES) == "hardware"


def test_transfer_uses_measured_local_checks_and_two_inputs():
    from research.execution import v29

    for suite in v29.SUITES:
        assert v29.artifact(suite, "review", True)
        assert not v29.artifact(suite, "review", False)
    for unit in v29.releases():
        for i, arm, c, p in v29.layouts(unit):
            selected = v29.lookup(p, unit.key)
            selected.verify(c.history, c.task, required_ranges=c.required)
            assert len(selected.ids) == 5
            if i >= 0:
                assert len(p.requests) == (1 if arm == "joint" else 2)
                assert sum(r.count for r in p.requests) == 9
    spec, reqs, _ = v29.prepare()
    assert len(reqs) == spec.count == 288 and sum(r.count for r in reqs) == 1536


def test_transfer_cannot_send_duplicates_or_alter_original_handoff():
    from test_jev_product import reply

    from research.execution import v29

    used = set()

    async def send(r):
        assert r.digest not in used
        used.add(r.digest)
        await asyncio.sleep(0)
        return reply(r)

    notes = asyncio.run(v29.trace(0, next(v29.releases()), send))
    assert len(notes) == len(used) == 9
