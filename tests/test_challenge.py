"""Diagnostic arithmetic and leakage tests on invented controls outside the study."""


def test_tfidf_uses_content_and_deterministic_ties():
    from research.challenge import tfidf
    from research.controls.views import Candidate

    docs = [
        Candidate("search", '{"text":"other"}\n'),
        Candidate("x", '{"text":"search"}\n'),
        Candidate("y", '{"excerpts":[{"text":"search"}]}\n'),
    ]
    assert tfidf("search", docs) == {"search": 0, "x": 3, "y": 3}
    assert tfidf("no-hit", docs) == dict.fromkeys(["search", "x", "y"], 0)
    assert tfidf("q", []) == {}


def test_missing_contrasts_are_bounded_in_both_directions():
    from research.challenge import contrast

    rows = [("one", True, False), ("two", None, True), ("three", True, None), ("four", None, None)]
    result = contrast(rows)
    assert result["bounds_pp"] == [-25, 75]
    assert result["wlt"] == [2, 1, 1]
    assert result["delta_pp"] == 25
    assert result["relative_pct"] == 100


def test_challenge_grid_and_source_ranges_reconstruct_the_labels():
    import json
    from itertools import product
    from pathlib import Path

    from research.challenge import DATA, DESIGN, cells, comparisons, workload
    from research.provenance import V3, legacy

    doc = json.loads((DATA / "local-quality-v3.json").read_bytes())
    assert doc["library_sha256"] == V3
    for filename, expected in doc["sources"].items():
        source = (DATA if filename.endswith(".json") else Path("research")) / filename
        assert (
            legacy(
                source.relative_to(DATA.parent).as_posix()
                if source.is_absolute()
                else source.as_posix()
            )
            == expected
        )
    assert len(doc["cases"]) == 48
    combos = product(DESIGN["families"], DESIGN["positions"], DESIGN["variants"])
    for row, keys in zip(doc["cases"], combos, strict=True):
        assert tuple(row[k] for k in ("family", "position", "variant")) == keys
        problem, positive, negative = workload(*keys)
        assert list(map(tuple, row["labels"])) == positive
        assert list(map(tuple, row["adverse"])) == negative
        assert set(row["results"]) == set(map(str, DESIGN["caps"]))
        raw = {b.id: b.text.encode() for b in problem.history}
        for cap, results in row["results"].items():
            assert set(results) == set(DESIGN["methods"])
            for name, result in results.items():
                if "failure" in result:
                    assert name == "mask" and result["minimum"] > int(cap)
                    continue
                kept = result["kept"]
                assert row["floor"] <= result["after"] <= int(cap)
                for key, ranges in kept.items():
                    for i, j in ranges:
                        assert 0 <= i < j <= len(raw[key])
                        raw[key][i:j].decode()
                for spans, category in ((positive, "hits"), (negative, "adverse")):
                    assert result[category] == [
                        any(i <= a and b <= j for i, j in kept.get(k, [])) for k, a, b in spans
                    ]
                for b in problem.history:
                    if b.pinned or b.unresolved:
                        assert kept[b.id] == [[0, len(raw[b.id])]]
                    if b.call_id:
                        assert (b.call_id in kept) == (b.id in kept or b.id in result["masked"])
    assert cells(doc["cases"]) == doc["cells"]
    assert comparisons(doc["cases"]) == doc["paired"]
    assert len(doc["recovery"]) == 3 * 8
    for r in doc["recovery"]:
        if "failure" not in r:
            assert r["digests"][0] == r["digests"][-1]
