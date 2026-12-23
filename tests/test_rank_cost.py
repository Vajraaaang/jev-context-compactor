def test_rank_measurement_refuses_incomplete_results():
    import pytest

    from research.rank_cost import summarize

    with pytest.raises(ValueError):
        summarize([])


def test_rank_latency_record_is_paired_and_preserves_decisions():
    import json
    from hashlib import sha256
    from pathlib import Path

    from research import rank_cost
    from research.measure import fingerprint
    from research.provenance import DATA, V3

    data = json.loads((DATA / "local-rank-v6.1.json").read_bytes())
    assert data["revisions"] == rank_cost.REVISIONS
    assert data["libraries"] == {"native": fingerprint(), "prior": V3}
    assert data["script"] == sha256(Path(rank_cost.__file__).read_bytes()).hexdigest()
    assert data["summary"] == rank_cost.summarize(data["runs"])
    assert sum(len(r["samples_ns"]) for r in data["runs"]) == 576
    for n in (16, 64):
        before, after = [
            r["select_ms"]
            for r in data["summary"]
            if r["groups"] == n and r["mode"] == "overlap+query"
        ]
        assert after <= before * 0.85
