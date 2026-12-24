"""Joint is opt-in. The product must exactly match the prespecified live treatment."""

import asyncio
import json

import pytest
from test_jev_product import notes, reply

from jev_compactor import Block, JevLimitError, JevRequired, JevSession, Transcript, compact, plan
from jev_compactor.cli import request
from research.execution import v28
from research.execution.analysis import responses
from research.provenance import DATA


def test_one_state_or_nothing_across_apis():
    src = notes(16)
    p = plan(src, "review", 250, batch_size="joint")
    assert [r.count for r in p.requests] == [16]
    assert [r.count for r in plan(src, "review", 250).requests] == [8, 8]
    payload = json.loads(p.requests[0].body)
    assert len(payload["questions"]) == 16
    assert list(payload["state"]["evidence"]) == [f"q{i}" for i in range(16)]
    with pytest.raises(JevRequired):
        asyncio.run(compact(src, "review", 250, batch_size="joint"))
    with pytest.raises(JevLimitError):
        plan(notes(17), "review", 250, batch_size="joint")
    big = [Block(f"msg{i}", "🌎" * 1100) for i in range(12)]
    full = plan(big, "review", 100000).before
    with pytest.raises(JevLimitError):
        plan(big, "review", full - 1, batch_size="joint")
    assert plan(big, "review", full, batch_size="joint").resolve().policy == "full"
    assert plan(notes(40), "review", 10000, batch_size="joint").resolve().policy == "full"

    def call(n, mode, replies=None):
        frame = dict(
            history=[dict(id=b.id, text=b.text) for b in notes(n)],
            task="review",
            input_budget=250,
            batch_size=mode,
            replies=replies or {},
        )
        return asyncio.run(request(json.dumps(frame).encode()))

    assert call(17, "joint")["error"]["code"] == "jev_limit"
    assert call(16, "joint")["error"]["requests"][0]["body"].encode() == p.requests[0].body
    assert call(16, "joint", {r.digest: json.loads(reply(r).body) for r in p.requests})["ok"]
    for mode in (True, 0, 9, 16, None, "16", "hybrid", "all", [], {}):
        assert call(12, mode)["error"]["code"] == "invalid_request"


def test_joint_cache_invalidates_with_each_change_and_no_partial_dispatch():
    async def run():
        sent = []

        async def send(req):
            sent.append(req)
            return reply(req)

        session = JevSession(send)
        t = Transcript(notes(8))
        original = t.snapshot()
        first = await compact(original, "A", 230, batch_size="joint", jev=session)
        t.append(Block("note", "an update"))
        for q in ("A", "B", "A"):
            await compact(t, q, 230, batch_size="joint", jev=session)
        assert [r.count for r in sent] == [8, 9, 9] and session.usage.cache_hits == 1
        assert sent[0].digest != plan(original, "A", 230).requests[0].digest
        assert (
            first.stdin
            == (await compact(original, "A", 230, batch_size="joint", jev=session)).stdin
        )
        with pytest.raises(JevLimitError):
            await compact(notes(17), "A", 230, batch_size="joint", jev=session)
        assert len(sent) == 3 and not session.closed

    asyncio.run(run())


def test_real_v28_evidence_is_reproducible_without_a_send():
    record = json.loads((DATA / "jev-v28-measured.json").read_bytes())
    analysis = json.loads((DATA / "jev-v28-analysis.json").read_bytes())
    assert record["complete"] and analysis["recommend_joint"]
    inputs = [
        r for unit in v28.series() for _, _, _, p in v28.comparisons(unit) for r in [p.requests[-1]]
    ]
    observed = responses(inputs, record)
    count = 0
    for unit in v28.series():
        for n, arm, case, original in v28.comparisons(unit):
            if arm != "joint":
                continue
            p = plan(case.history, case.task, case.cap, batch_size="joint")
            assert p.requests == original.requests and p.requests[0].count == 8 + n
            result = p.resolve([observed[p.requests[0].digest]])
            result.verify(case.history, case.task, required_ranges=case.required)
            p.verify(result)
            assert result.stdin_sha256 == analysis["rows"][count]["arms"]["joint"]["stdin"]
            count += 1
    assert count == 256
