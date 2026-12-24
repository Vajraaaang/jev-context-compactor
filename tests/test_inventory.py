"""Invented metadata only."""

import pytest

from research.qualification.inventory import inventory, practice


def test_missing_mismatched_and_incomplete_pairs():
    case = "local__sample-46"
    a = dict(type="file", size=7, oid="1" * 40)
    checks = (
        "a" * 64 + "  e1/H3/" + case + ".H3.json\n" + "c" * 64 + "  e1/d3snap/" + case + ".tar.gz"
    )
    files = {case + ".H3.json": a}
    assert inventory(checks, files, {})["orphan_hashes"] == 1
    r = inventory(checks, files, {case + ".tar.gz": dict(a, lfs=dict(oid="a" * 64))})
    assert r["rows"][0]["snapshot"]["agrees"] is False
    assert r["rows"][0]["history"]["agrees"] is None and case not in str(r)
    with pytest.raises(ValueError):
        inventory(checks + "\n" + checks, files, {})


def test_no_silent_changes_to_practice_boundary():
    with pytest.raises(ValueError):
        practice({"practice-0": {}}, "", "", "", "")
