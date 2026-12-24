import json

import pytest

from examples.coding import capture, judge
from research.execution import agent, v52
from research.execution.coding_results import replay
from research.execution.journal import Stop


def test_coding_host_rebuilds_all_branches_and_vetoes_the_old_smoke_omission():
    raw = capture()
    out = replay(raw)
    assert json.loads(json.dumps(out)) == json.loads(agent.read(53, "analysis"))
    assert all(len(r) == 5 and r[-2:] == [0, 0] for r in out["scripted_failures"])
    assert out["totals"]["jev"]["passed"] == out["totals"]["bm25"]["passed"] == 4
    assert out["totals"]["permuted"]["abstain"] == 4
    assert out["identity_recovered"] == 3
    for row in out["steps"]:
        if row["phase"] == "verify":
            v = row["verification"]
            assert v["previous_blocked"] and v["host_calls"] == 0 and v["host_floor"] <= row["cap"]
    with pytest.raises(Stop):
        v52.prepare(raw + b" ")
    with pytest.raises(ValueError):
        judge("ash", "external")
