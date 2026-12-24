"""Offline checks for response identity, numerical gates, session traces and evidence integrity."""

import asyncio
import json
from collections import Counter

import pytest
from test_jev_product import reply

from research.execution import v16_results, v17_results, v18
from research.execution.analysis import accounting
from research.execution.journal import Stop
from research.execution.precision import both
from research.provenance import DATA


def load(name):
    return json.loads((DATA / f"jev-{name}.json").read_bytes())


def test_contract_diagnostics_have_real_usage_and_paired_outcomes():
    assert json.loads(json.dumps(both())) == load("precision-analysis")
    for name in ("v14", "v15"):
        d = load(f"{name}-measured")
        assert d["complete"] and all(t["started"] and "result" in t for t in d["attempts"])
        assert all(t["result"]["input_tokens"] > 0 for t in d["attempts"])


def test_v16_replay_fails_closed_on_changed_request_identity():
    record = load("v16-measured")
    report = load("v16-analysis")
    assert not report["complete"] and not report["advance"]
    assert report["totals"] == accounting(record["attempts"])
    assert report["totals"]["failures"] == {"invalid_reply": 1}
    assert report["totals"]["settled"] == len(record["attempts"])
    assert len(report["rows"]) == 192 and len(report["subset"]) == 32
    assert sum(r["success"] is None for r in report["rows"]) == 13
    record["attempts"][1]["digest"] = "0" * 64
    with pytest.raises(Stop):
        v16_results.analyze(record)


def test_systems_design_has_no_duplicated_physical_requests():
    r = load("v17-measured")
    assert len({e["body"] for e in r["attempts"]}) == 512
    report = load("v17-analysis")
    assert r["complete"] and len(r["timings"]) == 128
    assert all(c["usage"]["started"] == 128 for c in report["arms"].values())
    assert (
        sum(c["usage"]["cost_nano"] for c in report["arms"].values())
        == report["precision"]["totals"]["cost_nano"]
    )
    r["timings"][0][1] = 10
    with pytest.raises((Stop, IndexError)):
        v17_results.analyze(r)


def test_two_page_layouts_block_joint_handoff_and_reuse_every_repeat(monkeypatch):
    # Exercise the real async session with artificial legal replies only as
    # a scheduling invariant. Nothing from this test is a measurement.
    traces = list(v18.traces())[:2]
    assert [t.width for t in traces] == [512, 1024]
    monkeypatch.setattr(v18, "traces", lambda: iter(traces))

    class Guard:
        def __init__(self):
            self.notes = []
            self.sent = Counter()

        async def __call__(self, req):
            self.sent[req.digest] += 1
            await asyncio.sleep(0)
            return reply(req)

        def note(self, *row):
            self.notes.append(row)

    sender = Guard()
    asyncio.run(v18.execute(sender))
    assert set(sender.sent.values()) == {1}
    assert len(sender.sent) == sum(len(v18.unique(t)) for t in traces)
    for i in (0, 1):
        assert [x[6] for x in sender.notes if x[0] == i and x[1] in (1, 4)] == [0, 0]


def test_overlap_trace_preserves_both_owners_after_waiter_cancellation():
    from research.execution import v27

    class Guard:
        def __init__(self):
            self.notes = []
            self.pending = 0
            self.peak = 0

        async def __call__(self, req):
            self.pending += 1
            self.peak = max(self.peak, self.pending)
            try:
                await asyncio.sleep(0)
                return reply(req)
            finally:
                self.pending -= 1

        def note(self, *row):
            self.notes.append(row)

    sender = Guard()
    _, _, execute = v27.prepare()
    asyncio.run(execute(sender))
    assert sender.peak == 4 and sender.pending == 0
    assert len(sender.notes) == 48
    assert all(n[1:4] == (4, 3, 1) for n in sender.notes if len(n) == 16)
