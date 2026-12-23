import json
from collections import Counter
from dataclasses import replace
from hashlib import sha256

import pytest

from pilot.adapter import Stop
from pilot.reserve import DOLLAR
from pilot.study import (
    MASK,
    ORDERS,
    Decision,
    Pair,
    attribution,
    gate,
    paired,
    schedule,
    sensitivity,
)


def test_all_seed_mask_and_public_control_outcomes():
    manifest = json.loads(MASK.read_text())
    assert manifest["all_seeds"] == [42, 123, 456, 789, 2024]
    templates = manifest["templates"]
    assert Counter(item["status"] for item in templates.values()) == {
        "excluded": 6,
        "quarantined": 7,
        "excluded-after-probe": 1,
        "unqualified": 1,
    }
    expected = {
        "CourseAssistant": ["also-dropped", "also-submitted"],
        "ExcelMarketResearch": ["missing-year"],
        "MachineOperating": ["missing-range"],
        "PayableInvoiceChecker": ["wrong-subject", "wrong-filename"],
        "ApplyPhDEmail": ["wrong-subject"],
        "NhlB2bAnalysis": ["alternative"],
        "UpdateMaterialInventory": ["conflict-first"],
        "SetConfCrDdl": ["conflict-first", "conflict-last"],
        "CanvasListTest": [],
    }
    excluded = {
        "FilterLowSellingProducts",
        "ABTesting",
        "WoocommerceStockAlert",
        "WoocommerceNewWelcome",
        "AcademicWarning",
        "CanvasArrangeExam",
    }
    assert {
        k.removesuffix("S2LEnv") for k, v in templates.items() if v["status"] == "excluded"
    } == excluded
    for name, failures in expected.items():
        record = templates[name + "S2LEnv"]["component_probe"]
        assert len(record["sha256"]) == 64
        checks = record["accepted"]
        assert checks["correct"] and not all(checks.values())
        assert {k for k, v in checks.items() if v} == {"correct", *failures}
    for template in templates:
        with pytest.raises(Stop):
            schedule({template, "fixture"}, (1, 1), 60, DOLLAR)


def test_no_self_clearance_and_no_api_route(monkeypatch):
    for false_authority in ("GO FOR LIVE CALIBRATION", "API key", "", "ChatGPT via gateway"):
        assert "non-ChatGPT" in gate(false_authority)[0]
    monkeypatch.setenv("TYPESAFE_API_KEY", "dummy")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setenv("GO_FOR_LIVE_CALIBRATION", "true")
    blockers = gate("ChatGPT")
    assert any("two required" in s for s in blockers)
    assert any("independent" in s for s in blockers)
    assert any("retries" in s for s in blockers)


def test_fictional_freeze_arithmetic_and_pair_exception():
    cases = {f"fiction{i}" for i in range(12)}

    def plan(t=300, f=9 * DOLLAR, capacity=None):
        return schedule(cases, (0, 0), t, f, capacity)

    table = plan()
    assert len(table) == 9
    assert [q[1] for q in table] == [*ORDERS, *ORDERS[:3]]
    assert {q[2] for q in table} == {DOLLAR}
    assert table[0][0] == min(
        cases, key=lambda x: sha256(f"jev-pilot-v1|{x}|123".encode()).digest()
    )
    assert len(plan(48)) == 2 and len(plan(capacity=120)) == 1
    assert plan(23)[0][1] == "AB" and plan(capacity=80)[0][1] == "AB"
    assert plan(15) == plan(capacity=79) == plan(f=11_999_999) == []
    assert plan(f=12_000_000)[0][1] == "ABC"
    assert sum(x[2] for x in plan(f=48_000_003)) == 48_000_000
    with pytest.raises(Stop):
        schedule({"only-one"}, (0, 0), 999, DOLLAR)


def test_a_win_before_selection_and_a_later_changed_tie_do_not_combine():
    step = Decision(100, 100, "read", "ok")
    other = replace(step, action="other")
    early = attribution([step], [other])
    assert early["stratum"] == "no trigger" and early["prior_divergence"]
    changed = replace(
        step, tokens=65, triggered=True, fully_scored=True, changed_vs_recency=True, intervened=True
    )
    later = attribution([step, changed], [step, step])
    assert later["changed_vs_recency"] == 2 and later["divergence"] is None
    assert later["b_tokens"] == 165 and later["other_tokens"] == later["full_on_b"] == 200
    fallback = replace(step, triggered=True, fallback=True, intervened=True)
    assert attribution([fallback], [step])["stratum"] == "fallback only"
    combined = attribution([step, fallback, changed], [other, step, step])
    assert combined["mixed"] and combined["prior_divergence"]
    assert combined["intervened"] == 2 and combined["fully_scored"] == 3
    with pytest.raises(Stop):
        attribution([replace(step, changed_vs_recency=True)], [step])


def test_censoring_bounds_and_joint_pass_sensitivity():
    pairs = [Pair(True, True, 100, 100), Pair(False, True, 1, 100), Pair(None, False, 0, 90)]
    report = paired(pairs)
    assert report["reduction"] == pytest.approx(0.495)
    assert report["joint_pass_reduction"] == 0
    assert report["delta_pp"] == -50 and report["missing"] == 1
    assert report["bounds_pp"] == pytest.approx([-100 / 3, 0])
    assert paired([])["delta_pp"] is None and paired([])["reduction"] is None
    assert paired([Pair(None, None, 0, 0)])["bounds_pp"] == [-100, 100]
    assert paired([Pair(True, False, 20, 0)])["reduction"] is None
    intervals = sensitivity(pairs)
    assert intervals == sensitivity(pairs)
    assert len(intervals["leave_one_out"]) == 3
    assert intervals["intervals"]["delta_pp"] == (-100, 0)
    assert all(x is None for x in sensitivity([pairs[0]] * 2)["intervals"].values())
