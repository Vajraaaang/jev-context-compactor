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


def test_pressure_record_is_complete_and_versioned():
    import json
    from hashlib import sha256
    from pathlib import Path

    from research import pressure as p
    from research.measure import fingerprint

    data = json.loads((p.ROOT / "evidence/local-pressure-v3.json").read_bytes())
    assert data["libraries"] == {"v2": p.PLAN["base_library_sha256"], "v3": fingerprint()}
    assert data["revisions"] == {"v2": p.PLAN["base"], "v3": p.REVISION}
    assert data["script_sha256"] == sha256(Path(p.__file__).read_bytes()).hexdigest()
    assert data["summary"] == p.summarize(data["runs"])
    for n in p.SIZES[1:]:
        for mode, threshold in [("prepared-query", 0.8), ("prepared-recent", 1.1)]:
            old, new = (
                s["select_ms"][0] for s in data["summary"] if s["groups"] == n and s["mode"] == mode
            )
            assert new <= threshold * old
