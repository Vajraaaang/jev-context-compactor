"""V64 development fixtures. No primary assignment, public data or model response."""

import pytest

from examples.validation import bind
from jev_compactor import EvidenceError

DEV = 97


def modules():
    from research.correction import exercises, workloads

    return exercises, workloads


def test_one_project_all_validation_dispositions():
    e, w = modules()
    for state in (
        "pass",
        "fail",
        "edit",
        "regression",
        "corrected",
        "pending",
        "conflict",
        "parallel",
        "missing",
        "short",
    ):
        scene = w.project(DEV, state)
        if state in ("edit", "pending", "conflict", "missing"):
            with pytest.raises(EvidenceError):
                bind(scene.case.history, scene.change, scene.suite, scene.runs)
        result = e.validation_case(scene)
        for arm in ("A", "T", "W", "T+", "W+"):
            assert result[arm]["correct"]
            assert result[arm]["status"] == scene.expected


def test_structural_comparison_uses_every_root():
    e, w = modules()
    for state in ("disjoint", "overlap", "transfer", "missing", "ambiguous", "cycle"):
        scene = w.graph(DEV, state, ("loss", "absent", "gone", "late"))
        row = e.graph_case(scene)
        assert len(row["probes"]) == 7
        assert row["probes"][-1]["mode"] == "tied"
        for probe in row["probes"]:
            for arm in ("T", "W", "T+", "W+"):
                assert probe["arms"][arm]["complete"] is probe["valid"]
                assert probe["arms"][arm]["blocked"] is not probe["valid"]
        assert set(row["controls"]) >= {
            "tfidf",
            "bm25",
            "char3",
            "metadata",
            "suffix",
            "recency",
            "mask",
            "full",
        }


def test_stream_and_switch_repeat_with_zero_network():
    e, w = modules()
    for arm in ("A", "T", "T+", "W", "W+"):
        rows = e.profile(arm, w.stream(DEV))
        assert len(rows) == 4 and rows[-1]["hits"] == rows[-1]["requests"] > 0
        assert rows[-2]["hits"] == 0 and rows[1]["hits"] > 0
        assert rows[1]["packet"] == rows[3]["packet"]
        assert rows[-1]["score_local"] == 0
        assert rows[0]["before"] > rows[0]["after"]
        assert all(r["wall_ns"] > 0 and r["cpu_ns"] > 0 for r in rows)


def test_development_wide_trial_is_coverage_checked():
    e, w = modules()
    for arm in ("A", "T+", "W+"):
        a, b = e.profile(arm, w.wide(DEV, 8))
        assert a["before"] > 30000 and a["requests"] >= 1 and not b["hits"]
        assert a["source"] != b["source"] and a["after"] <= 16384


def test_worker_never_opens_assignment_before_admission_or_outside_guard(monkeypatch):
    from research.correction import worker
    from research.qualification import preflight

    def untouched(*args, **kwargs):
        pytest.fail("assignment provider called")

    monkeypatch.setattr(worker, "quality", untouched)
    with pytest.raises(preflight.Rejected):
        worker.analyze()
    monkeypatch.setattr(preflight, "claim", lambda entry: {})
    with pytest.raises(preflight.Rejected, match="guard"):
        worker.analyze()


def test_intervals_use_whole_units():
    from research.correction.report import effect

    rows = [[(True, False)] * 6, [(False, True)] * 6]
    result = effect(rows)
    assert result["pairs"] == 12 and result["families"] == 2
    assert result["wins"] == result["losses"] == 6
    assert result["ci95_pp"] == result["leave_out_pp"] == [-100, 100]
    with pytest.raises(ValueError):
        effect([[(None, True)], [(True, False)]])


def test_external_pin_and_unmodified_code_required_before_marker(tmp_path, monkeypatch):
    import json

    from research.correction import driver
    from research.qualification import preflight as gate

    def forbidden(*args, **kwargs):
        pytest.fail("opened assignment, created marker or started worker")

    destination = tmp_path / "start"
    revision = "b" * 40
    monkeypatch.setattr(driver, "confirm_sources", forbidden)
    env = gate.environment(driver.WORKER, driver.DEPS)
    raw = json.dumps(
        dict(
            id=driver.STUDY,
            scope="offline-project",
            environment=env,
            implementation=revision,
            worker=driver.WORKER,
        )
    ).encode()
    with pytest.raises(gate.Rejected):
        driver.run(raw, revision, "a" * 64, destination)
    env["library"] = "wrong"
    stale = json.dumps(
        dict(
            id=driver.STUDY,
            scope="offline-project",
            environment=env,
            implementation=revision,
            worker=driver.WORKER,
        )
    ).encode()
    with pytest.raises(gate.Rejected):
        driver.run(stale, revision, gate.digest(stale), destination)
    assert not destination.exists()
