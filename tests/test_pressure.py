"""Detect a missing worker, mismatched audit or measurement with no time advance."""

import copy

import pytest


def test_missing_or_incomparable_cells_cannot_be_summarized():
    from research import pressure as p

    runs = [
        dict(
            version=v,
            mode=m,
            groups=n,
            repetition=i,
            prep_ns=1,
            cold_ns=1,
            initial_ns=[1, 1],
            select_ns=[1] * 50,
            verify_ns=[1] * 50,
            peak_bytes=1024,
            decisions=[dict(source="x", stdin="y", audit="z", before=600, after=300)] * 2,
        )
        for v, m, n, i in p.order()
    ]
    assert len(p.summarize(runs)) == 18
    for invalid in (runs[:-1], [*runs, runs[0]]):
        with pytest.raises(ValueError):
            p.summarize(invalid)
    for mutate in (
        lambda r: r["select_ns"].pop(),
        lambda r: r["verify_ns"].__setitem__(1, 0),
        lambda r: r["decisions"][0].update(audit="changed"),
        lambda r: r["decisions"][1].update(after=513),
    ):
        bad = copy.deepcopy(runs)
        mutate(bad[0])
        with pytest.raises(ValueError):
            p.summarize(bad)
