"""Check the experimental closed-set reader boundary without running any inference."""

import asyncio
import json
from collections import Counter

import httpcore2
import pytest
from test_execution import DUMMY, grant, response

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


def test_reader_wire_only_collects_one_set_of_numeric_values(tmp_path):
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
