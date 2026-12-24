"""No live source for a test or example. Only offline generation and fault injection."""

import asyncio
import json

import pytest
from test_jev_product import reply

from research.execution import v40
from research.execution.journal import Stop
from research.provenance import DATA
from research.workflow_probe import collect


def test_stage_uses_the_frozen_earlier_sources_and_cannot_change_a_byte():
    prior = json.loads((DATA / "jev-workflows-v11.json").read_bytes())
    raw = collect()
    plan, reqs = v40.metadata(raw)
    for cell in plan["rows"][::2]:
        check = prior[cell["work"]]["pressure"]
        assert cell["source"] == check["source"]
        assert (cell["cap"], cell["before"], cell["requests"]) == (
            check["budget"],
            check["before"],
            check["requests"],
        )
    assert len(reqs) == 52 and sum(q.count for q in reqs) == 380
    assert sum(all(r["mandatory"]) for r in plan["rows"]) == 2
    with pytest.raises(Stop):
        v40.prepare(raw + b" ")


def test_offline_injected_operations_never_score_a_return():
    spec, _, work = v40.prepare(collect())

    class Fake:
        def __init__(self):
            self.observed = set()
            self.notes = []

        async def __call__(self, q):
            assert q.digest not in self.observed
            self.observed.add(q.digest)
            return reply(q)

        def note(self, *row):
            self.notes.append(row)

    blocked = Fake()
    asyncio.run(work(blocked))
    assert len(blocked.observed) == spec.count and len(blocked.notes) == 12
    assert {r[0] for r in blocked.notes if r[1]} == {0, 2, 4, 6}
