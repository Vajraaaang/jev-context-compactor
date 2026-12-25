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
    if data["paired"] is None:
        assert data["decision"] == "withhold"
        assert data["services"] is None
        with pytest.raises(ValueError):
            report.verify_artifact({**data, "decision": "eligibility_only"})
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
