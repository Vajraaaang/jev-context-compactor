def test_stage_profile_groups_only_known_functions_and_never_emits_source_paths():
    import cProfile

    from jev_compactor.views import _focus
    from research.attribution import extract

    profile = cProfile.Profile()
    profile.runcall(_focus, "private", {"private"})
    result = extract(profile)
    assert result["focus"]["calls"] == 1
    assert "private" not in str(result) and "/" not in str(result)


def test_instrumentation_record_and_frozen_plan():
    import json
    from hashlib import sha256
    from pathlib import Path

    from research import attribution
    from research.provenance import DATA, V3

    record = json.loads((DATA / "local-attribution-v5.json").read_bytes())
    assert record["library"] == V3
    assert record["plan"] == sha256((DATA / "offline-v5-plan.json").read_bytes()).hexdigest()
    assert record["script"] == sha256(Path(attribution.__file__).read_bytes()).hexdigest()
    for data in record["results"].values():
        assert data["prep"]["append"]["calls"] == 64
        assert data["select"]["audit"]["calls"] == 12 * 128
        assert data["verify"]["verify"]["calls"] == 12
        assert len(data["controls"]) == 3
