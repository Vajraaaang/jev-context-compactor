import json
import statistics
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree

import pytest

from research.ablation import LEVELS, METHODS, PLAN, bm25, contrasts, points
from research.measure import percentile, summarize
from research.provenance import legacy

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence"


def load(name):
    return json.loads((DATA / name).read_bytes())


def test_prespecified_sweep_membership_and_quality_frontier():
    data = load("local-quality-v2.json")
    rows = data["observations"]
    assert len(rows) == 12 * len(LEVELS)
    cases = {name for family in PLAN["families"].values() for name in family}
    assert {(r["case"], r["level"]) for r in rows} == {
        (name, level) for name in cases for level in LEVELS
    }
    assert data["analysis_sha256"] == legacy("research/ablation.py")
    for row in rows:
        expected = set(METHODS)
        if row["level"] == "original":
            expected.add("jev-recorded")
        else:
            assert (
                row["cap"]
                == row["floor"] + (row["full"] - row["floor"]) * LEVELS[row["level"]] // 8
            )
        assert set(row["methods"]) == expected
        for n, tokens, digest in row["methods"].values():
            assert 0 <= n <= row["required"] and row["floor"] <= tokens <= row["cap"]
            assert len(digest) == 64
    assert points(rows) == data["points"] and contrasts(rows) == data["paired"]
    unique = {(p["tokens"], p["all"]) for p in data["points"] if p["frontier"] is not None}
    previous = -1
    frontier = []
    for tokens, n in sorted(unique, key=lambda p: (p[0], -p[1])):
        if n > previous:
            previous = n
            frontier.append((tokens, n))
    assert sorted({(p["tokens"], p["all"]) for p in data["points"] if p["frontier"]}) == frontier
    assert frontier == [(2799, 3), (2847, 4), (2999, 9), (3021, 10), (3059, 11), (9115, 12)]


def test_lexical_ranker_has_no_access_to_ids_as_features():
    from research.controls.views import Candidate

    assert bm25("target", []) == {}
    candidates = [
        Candidate(i, json.dumps({"id": i, "text": value}) + "\n")
        for i, value in (("target", "apple"), ("other", "target"))
    ]
    assert bm25("target", candidates) == {"target": 0, "other": 3}


def test_performance_provenance_without_wall_time_assertions():
    fixed = load("local-systems-v2.json")
    growing = load("local-growth-v2.json")
    for data, source in ((fixed, "measure"), (growing, "growth")):
        # CI also reconstructs this digest from the measured Git tree.
        assert data["library_sha256"] == load("offline-v3-plan.json")["base_library_sha256"]
        assert (
            data["script_sha256"]
            == sha256((ROOT / f"research/{source}.py").read_bytes()).hexdigest()
        )
    assert fixed["reference"] == PLAN["reference"] and len(fixed["runs"]) == 36
    assert fixed["summary"] == summarize(fixed)
    assert sum(row["samples"] for row in fixed["summary"]) == 3600
    assert len({r["stdin_trace_sha256"] for r in growing["runs"]}) == 1
    assert len(growing["runs"]) == 3
    for r in growing["runs"]:
        assert len(r["counts"]) == 256
        assert [sum(v) for v in zip(*r["counts"], strict=True)] == [65576320, 557440]
        assert all(len(series) == 256 and min(series) > 0 for series in r["times_ns"].values())
    elapsed = load("jev-timing.json")
    times = elapsed["elapsed_ms"]
    assert elapsed["source_sha256"] == sha256((DATA / "jev-scores.json").read_bytes()).hexdigest()
    assert (len(times), sum(times), statistics.median(times), percentile(times, 95)) == (
        66,
        11036,
        162,
        210,
    )


def test_public_review_records_absence_of_execution():
    inventory = load("public-screen.json")["candidates"]
    assert len(inventory) == len({r["name"] for r in inventory}) == 19
    assert {
        "COMPINT / ConPact",
        "RULER",
        "InfiniteBench",
        "BFCL",
        "Compact-Bench",
        "CompactBench Practice",
        "LOCA-bench",
        "LongBench",
        "SWE-bench-Live",
    }.issubset({r["name"] for r in inventory})
    for r in inventory:
        assert r["assigned"] == 0 and r["result"] is None and r["execution"] == "not run"
        if r["repository"]:
            assert len(r["revision"]) == 40
        if r["data"]:
            assert len(r["data_revision"]) == 40


@pytest.mark.parametrize(
    "key",
    [
        "history",
        "retention",
        "log-gap",
        "quality-v2",
        "boundary",
        "joint",
        "release",
        "queries",
        "alignment",
        "linked",
        "scale",
        "catalog",
        "lineage",
        "attempts",
        "cache-return",
        "v05-mechanics",
    ],
)
@pytest.mark.parametrize("variant", ["", "-mobile"])
def test_figures_are_self_contained_and_have_text_alternatives(key, variant):
    raw = (DATA / f"{key}{variant}.svg").read_text()
    svg = ElementTree.fromstring(raw)
    ns = "{http://www.w3.org/2000/svg}"
    assert svg.findtext(ns + "title") and svg.findtext(ns + "desc")
    assert "url(http" not in raw and "href=" not in raw
    assert "data:font/woff2;base64," in raw
    assert all(
        e.tag
        in {
            ns + t
            for t in ("svg", "style", "text", "title", "desc", "metadata", "rect", "path", "circle")
        }
        for e in svg.iter()
    )
    for t in svg.iter(ns + "text"):
        assert t.attrib["fill"] in {"#F2F2F3", "#989CA5", "#86EFCA", "#E8A87C", "#0D0E10"}
        assert int(t.attrib["font-size"]) >= (15 if variant else 14)
    if key == "linked":
        assert "47/48" in raw and "19/48" in raw and "45/48" in raw
    if key == "scale":
        assert "1,341,724" in raw and "0 / 192" in raw
    if key == "alignment":
        assert "Same row kept" in raw and "Same row lost" in raw and "Both layouts" in raw
    if key == "release":
        assert all(x in raw for x in ("74", "128", "$0.007999", "$0.002365", "Signed lookup"))
    if key == "queries":
        assert all(x in raw for x in ("37/48", "47/48", "43/48", "0/48"))
    if key == "history":
        assert "SEA-79" in raw and all(str(t) in raw for t in (443, 212, 211))
    if key == "log-gap":
        assert "1978" in raw and "1999" in raw
