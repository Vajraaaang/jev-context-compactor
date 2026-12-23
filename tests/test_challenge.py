"""Diagnostic arithmetic and leakage tests on invented controls outside the study."""


def test_tfidf_uses_content_and_deterministic_ties():
    from jev_compactor import Candidate
    from research.challenge import tfidf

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
