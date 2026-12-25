"""Descriptive audits must not influence Jev inputs, packing, or recorded outcomes."""

import json

from research.execution import alignment, minimum
from research.legacy import adapter_digest
from research.provenance import DATA


def load(v):
    return json.loads((DATA / f"jev-v{v}-analysis.json").read_bytes())


def test_minimum_is_conditional_on_declared_requirements():
    data = load(35)
    assert minimum.main() == {**data, "script": adapter_digest(minimum.__file__, data["script"])}
    assert data["requests_sent"] == 0
    assert sum(row["possible"] for cases in data["rows"].values() for row in cases) == 288768
    assert sum(cell["legal"] for cell in data["summary"].values()) == 31744
    for mode, rows in data["rows"].items():
        assert all(0 < r["minimum"] <= r["cap"] and r["hashes"] for r in rows)
        assert minimum.summarize(rows) == data["summary"][mode]
        for r in rows:
            assert (
                r["without_overlap"]["packets"]
                <= r["without_complete_risk"]["packets"]
                <= r["feasible"]
            )
            for cell in r["methods"].values():
                assert cell["minimal"] == (cell["excess"] == 0)
                assert (cell["excess"] is not None) == cell["hit"]
                assert cell["excess"] is None or cell["excess"] >= 0
    summary = data["summary"]
    logs = summary["logs"]
    assert logs["avoid_complete"] == logs["avoid_overlap"] == 0
    assert logs["methods"]["jev"]["excess"] == 10
    assert logs["methods"]["jev"]["supported"] == logs["methods"]["jev"]["risk"] == 80
    assert logs["methods"]["jev"]["minimal"] == 76
    assert summary["workflows"]["methods"]["jev"]["correct_minimal"] == 126
    assert summary["workflows"]["methods"]["jev"]["minimal"] == 128
    releases = summary["releases"]
    assert releases["feasible"] == releases["unique"] == 128
    assert releases["methods"]["lookup"] == releases["methods"]["joint"]


def test_no_partial_or_adjacent_span_counts_as_complete():
    ranges = {"r": ((2, 4), (8, 15))}
    assert minimum.include(ranges, ("r", 2, 4))
    assert minimum.overlap(ranges, ("r", 3, 5))
    for a, b in ((0, 2), (4, 8), (15, 19)):
        assert not minimum.overlap(ranges, ("r", a, b))
    assert not minimum.include(ranges, ("r", 2, 9))
    assert not minimum.include(ranges, ("x", 2, 4))


def test_alternative_views_trade_off_different_dependencies():
    data = load(36)
    assert alignment.main() == {
        **data,
        "script": adapter_digest(alignment.__file__, data["script"]),
    }
    assert data["requests_sent"] == 0
    for example in data["layouts"]:
        arms = example["arms"]
        for arm in arms.values():
            assert len(arm["rows"]) == 64
            assert all(len(s) == 64 and set(s) <= set("0123") for s in arm["rows"])
            assert arm["paired"] == alignment.transitions(
                list(map(int, "".join(arm["rows"]))),
                list(map(int, "".join(arms["aligned"]["rows"]))),
            )
        for i in range(64):
            assert arms["aligned"]["rows"][i][i] == "1"
            assert arms["shift"]["rows"][i][i] == "2"
            assert arms["both"]["rows"][i][i] == "3"
            for x, y, z in zip(*(arms[k]["rows"][i] for k in alignment.POLICIES), strict=True):
                assert int(x) | int(y) == int(z)
    totals = data["summary"]
    assert not any(row["advance"] for row in totals.values())
    assert totals["aligned"]["requests"] == totals["shift"]["requests"] == 13
    assert totals["both"]["requests"] == 25
    assert (
        totals["shift"]["changes"]["all_require"]["lost"]
        == totals["aligned"]["changes"]["all_require"]["available"]
    )
