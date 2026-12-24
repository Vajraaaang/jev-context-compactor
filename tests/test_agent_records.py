"""Current agent analyses are reconstructed from sealed numeric data only."""

import copy
import json

import pytest

from research.execution import agent, audit, pressure, reconcile, repeated
from research.execution.journal import Stop
from research.provenance import DATA
from research.qualification.recount import report


def test_physical_identity_across_the_amendment():
    summary = reconcile.summary()
    assert json.loads((DATA / "agent-usage.json").read_bytes()) == summary
    assert summary["authorization"]["attempts_left"] == 3233
    row = json.loads(agent.read(52, "measured"))
    with pytest.raises(Stop):
        audit.check_one(52, row, {row["attempts"][0]["body"]})
    row["attempts"][1]["index"] = row["attempts"][0]["index"]
    with pytest.raises(Stop):
        audit.check_one(52, row, set())


def test_fixed_profiles_reject_a_changed_plan_even_if_faster():
    for version, driver, arm, key in [
        (51, pressure, "new", "cases"),
        (61, repeated, "candidate", "rows"),
    ]:
        data = copy.deepcopy(json.loads(agent.read(version, "profile"))["runs"])
        assert driver.compare(data)["retain"]
        if version == 51:
            data[1][arm][key]["64"]["tasks"]["0"]["identity"] = "corrupt"
        else:
            data[1][arm][key]["257"]["ids"][0] = "corrupt"
        with pytest.raises(Stop):
            driver.compare(data)


def test_no_public_progression_or_imputed_outcomes():
    stats = report()
    assert stats["bfcl-q2"]["unbound"] == [96]
    assert stats["inventory-p1"]["cases_read"] == 0
    assert stats["inventory-t1"]["paired"] == 35


def test_correct_and_unsupported_are_independent():
    d = json.loads(agent.read(58, "analysis"))
    a = d["summary"]
    assert not a["extraction_gate"]
    assert a["added_dependency_losses"] == 4
    assert a["totals"]["bm25"]["correct"] > a["totals"]["bm25"]["supported"]
    extra = json.loads(agent.read(59, "analysis"))
    assert extra["wrong_path"]["false_proceed"] == 11
    assert extra["totals"]["known"]["per_correct_nano"] < a["totals"]["linked"]["per_correct_nano"]
