"""Only sanitized numbers. No study worker or inference in CI."""

import json

import pytest

from research.v05 import report


def load():
    return json.loads(report.FILE.read_bytes())


def test_numeric_integrity_and_no_implicit_authority():
    data = load()
    report.verify_artifact(data)
    figures = data["equal_summary"]
    assert figures["fill_minus_native"]["score_local"] == 178433
    assert figures["fill_minus_native"]["questions"] == 1315
    assert figures["fill_minus_native"]["misses"] == -694
    assert figures["native"]["original_return_misses"] == 420
    assert figures["native"]["original_return_tokens"] == 2486342
    assert data["external_attempts"] == data["external_spend_nano"] == 0
    initial = json.loads(report.FIRST.read_bytes())
    report.verify_artifact(initial, initial=True)
    assert initial["decision"] == "withhold"
    assert not initial["paired_summary"]["pass_thresholds"]
    assert initial["paired_summary"]["multi_turn_reduction"] < 0.5
    assert data["decision"] == "eligibility_only"
    assert data["paired_summary"]["pass_thresholds"] and data["services_summary"]["pass_services"]
    assert sum(len(x["rows"]) for x in data["paired"].values()) == 3150
    with pytest.raises(ValueError):
        report.verify_artifact({**data, "decision": "withhold"})
    with pytest.raises(ValueError):
        report.verify_artifact({**data, "paired": None, "decision": "withhold"})
    with pytest.raises(ValueError):
        report.paired({})
    with pytest.raises(ValueError):
        report.services({}, {})


@pytest.mark.parametrize("field", ["scope", "packet", "requests", "wall_ns", "turn", "hits"])
def test_record_corruption_is_rejected(field):
    data = load()
    row = data["equal_records"]["native"]["rows"][3]
    row[field] = 0 if row[field] else 1
    with pytest.raises(ValueError):
        report.verify_artifact(data)


def test_zero_denominators_and_missing_frames_are_not_successes():
    assert report.reduction(0, 0) is None
    assert report.prefix([])["fraction"] is None
    assert (
        report.prefix([dict(previous=4, prefix_bytes=4), dict(previous=7, prefix_bytes=5)])[
            "fraction"
        ]
        == 0.5
    )
    assert report.reduction(12, 3) == 0.75
    rows = load()
    rows["equal_records"]["fill"]["rows"].pop()
    with pytest.raises(ValueError):
        report.verify_artifact(rows)


@pytest.mark.parametrize("mode", ["duplicate", "missing", "paired", "recovery", "drift", "hash"])
def test_mechanical_decision_cannot_survive_incomplete_or_rebound_evidence(mode):
    data = load()
    pairs, jobs = data["paired"], data["services"]
    if mode == "duplicate":
        pairs["rotation-v05"]["rows"][0]["duplicates"] += 1
    elif mode == "missing":
        pairs["logs-v04"]["rows"].pop()
    elif mode == "paired":
        pairs["rotation-bm25"]["rows"][0]["source"] = "0" * 64
    elif mode == "recovery":
        jobs["epoch-v05"]["rows"][0]["recovered"] += 1
    elif mode == "drift":
        data["collection"]["candidate"] = report.INITIAL
    else:
        data["collection"]["runner"] = "0" * 64
    with pytest.raises(ValueError):
        report.verify_artifact(data)
