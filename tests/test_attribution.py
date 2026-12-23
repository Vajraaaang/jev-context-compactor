def test_stage_profile_groups_only_known_functions_and_never_emits_source_paths():
    import cProfile

    from jev_compactor.views import _focus
    from research.attribution import extract

    profile = cProfile.Profile()
    profile.runcall(_focus, "private", {"private"})
    result = extract(profile)
    assert result["focus"]["calls"] == 1
    assert "private" not in str(result) and "/" not in str(result)
