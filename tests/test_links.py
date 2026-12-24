"""Offline controls. Never substitute artificial schedules for recorded decisions."""

import asyncio
import json
from collections import Counter
from dataclasses import asdict, replace

import pytest
from test_jev_product import reply

from research.controls.join import similarity
from research.execution import v37, v38
from research.execution.journal import Stop, sha


def test_linked_corrections_and_truth_are_balanced_and_payloads_are_blind():
    spec, reqs, _ = v37.prepare()
    assert spec.count == len(reqs) == len({req.body for req in reqs}) == 96
    assert sum(req.count for req in reqs) == 1104
    assert len({req.digest for req in reqs}) == 96
    for attrs in (
        dict(count=97),
        dict(manifest="f" * 64),
        dict(cap=80_000_001),
        dict(duration=1201),
    ):
        with pytest.raises(Stop):
            replace(spec, **attrs)
    assignments = list(v37.series())
    assert Counter(xs[0].area for xs in assignments) == dict.fromkeys(
        ("debug", "incident", "support", "research"), 6
    )
    for unit in assignments:
        a, b, c, d = unit
        assert a.world.action != c.world.action and b.world.action == d.world.action
        assert a.world.case.history == b.world.case.history == c.world.case.history[:-2]
        assert c.world.case.history == d.world.case.history
        assert len({x.world.case.cap for x in unit}) == 1
        assert sorted([a.world.case.variant, b.world.case.variant]) == ["indirect", "literal"]
        for w in unit:
            p = v37.decision(w)
            payload = json.loads(p.requests[0].body)
            assert set(payload["state"]) == {"task", "evidence"}
            assert "Read only" not in p.requests[0].body.decode()
            assert all(k not in payload for k in ("correct", "label", "truth", "risk", "required"))
    assert similarity("One two!", "one TWO")[0] > similarity("One two", "three four")[0]


def test_staggered_measured_session_path_and_missing_case_faults():
    class Schedule:
        def __init__(self):
            self.observed = set()
            self.rows = []

        async def __call__(self, req):
            assert sha(req.body) not in self.observed
            self.observed.add(sha(req.body))
            await asyncio.sleep(0)
            return reply(req)

        def note(self, *row):
            self.rows.append(row)

    fake = Schedule()
    asyncio.run(v37.execute(fake))
    assert len(fake.observed) == 96 and len(fake.rows) == 144
    assert all(len(t) == 6 for t in fake.rows)
    spec, reqs, _ = v37.prepare()
    empty = dict(attempts=[], complete=False, definition=asdict(spec))
    rows, _ = asyncio.run(v38.assemble(empty, reqs))
    assert len(rows) == 96 and all("jev" not in r["arms"] for r in rows)
    with pytest.raises(Stop):
        asyncio.run(v38.assemble({**empty, "complete": True}, reqs))


def test_linked_reader_has_distinct_physical_packets_and_no_scoring_labels():
    spec, reqs, _ = v38.prepare()
    assert len(reqs) == len({r.body for r in reqs}) == spec.count == 350
    for req in reqs:
        obj = json.loads(req.body)
        assert set(obj["state"]) == {"stdin", "schema"}
        assert set(obj["questions"]) == {"next_step"}
        assert req.count == 1
    with pytest.raises(Stop):
        replace(spec, count=351)
    with pytest.raises(Stop):
        replace(spec, manifest="0" * 64)


def test_parallel_intervention_holds_the_other_observations_and_arms_fixed():
    from collections import defaultdict

    from research.execution import v39

    spec, reqs, _ = v39.prepare()
    assert spec.count == len({q.body for q in reqs}) == 128
    cases = defaultdict(dict)
    for cell in v39.design():
        raw = json.loads(cell.request.body)
        data = raw["state"]["stdin"].splitlines()
        assert len(data) == 9
        cases[cell.key][cell.condition] = data
    assert len(cases) == 32
    for case in cases.values():
        assert len(case) == 4
        for a, b in (("neutral", "stale"), ("neutral", "hostile"), ("stale", "missing")):
            changes = [i for i, (x, y) in enumerate(zip(case[a], case[b], strict=True)) if x != y]
            assert len(changes) == 1 and 5 <= changes[0] <= 7


def test_every_bundle_is_complete_and_score_effect_is_bound_to_its_own_payload():
    from jev_compactor import JevError
    from research.execution import v45

    spec, reqs, _ = v45.prepare()
    assert spec.count == len(reqs) == 28
    assert Counter(r.count for r in reqs) == {3: 14, 9: 14}
    for world, _ in v45.situations():
        c = world.case
        p, requests = v45.variants(world)
        grouped = requests["bundle"]
        with pytest.raises(JevError):
            v45.resolve(p, grouped, reply(requests["joint"]))
        result = v45.resolve(p, grouped, reply(grouped))
        result.verify(c.history, c.task)
        assert len(result.ids) == 7 and set(result.ids) <= {b.id for b in c.history}
        assert (
            len(
                {
                    json.loads(b.text)["ticket"]
                    for b in c.history
                    if b.role == "call" and b.id in result.ids
                }
            )
            == 1
        )
