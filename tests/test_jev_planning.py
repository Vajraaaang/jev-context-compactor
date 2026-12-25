"""Rebuild all CPU summaries and ensure damaged or mismatched cells fail closed."""

import copy
import json
from pathlib import Path

import pytest

from research import planning as p


def load():
    return json.loads((p.DATA / "jev-planning-v10.2.json").read_bytes())


def test_v10_fixed_and_growth_samples_are_paired_and_complete():
    d = load()
    assert d["protocol"] == p.sha(p.PROTOCOL.read_bytes())
    assert d["script"] == p.sha(Path(p.__file__).read_bytes())
    assert d["versions"] == p.VERSIONS and d["requests_sent"] == 0
    assert d["summary"] == p.summarize(d["runs"], d["steps"])
    assert len(d["runs"]) == 108 + 18
    assert [g["groups"] for g in d["summary"]["gates"]] == [32, 96]
    assert all(g["passed"] for g in d["summary"]["gates"])
    assert all(len(s["stdin"]) == len(s["audit"]) == len(s["trace"]) == 64 for s in d["steps"])
    for version in ("10", "10.1"):
        failure = json.loads((p.DATA / f"jev-planning-v{version}-failure.json").read_bytes())
        assert failure["protocol"] == p.sha(
            (p.DATA / f"jev-planning-v{version}-plan.json").read_bytes()
        )
        assert failure["requests_sent"] == 0 and failure["driver"] != d["driver"]


def test_missing_samples_and_nonpositive_times_invalidate_comparisons():
    d = load()
    for mutate in (
        lambda rows: rows.pop(),
        lambda rows: rows[2]["samples"].pop(),
        lambda rows: rows[80]["samples"].__setitem__(0, 0),
        lambda rows: rows[0]["decisions"][p.TASKS[0]].update(trace="different"),
        lambda rows: rows[-1]["timings"][1].__setitem__(3, 0),
        lambda rows: rows[-1]["timings"][1].__setitem__(0, -1),
        lambda rows: rows[-1].update(timings=[[0, 1, 1, 1] for _ in range(96)]),
        lambda rows: rows[-1].update(trace="different"),
    ):
        runs = copy.deepcopy(d["runs"])
        mutate(runs)
        with pytest.raises(ValueError):
            p.summarize(runs, d["steps"])


def test_archived_planner_reconstructs_measured_manifests_on_both_objectives():
    import jev_compactor as jc
    from research.legacy import plan

    records = {tuple(r["key"]): r for r in load()["runs"]}
    for n in p.SIZES:
        prepared = jc.Transcript()
        for i in range(n):
            prepared.extend(p.batch(jc, i))
        for cap in p.CAPS:
            expected = records[(n, cap, "prepared", "candidate", 0)]["decisions"]
            for task in p.TASKS:
                assert p.manifest(plan(prepared, task, cap)) == expected[task]
