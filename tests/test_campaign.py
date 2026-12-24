"""Cross-check distinct dispatches, adverse outcomes and counterfactual accounting offline."""

import json
from collections import Counter

import pytest

from research.execution import audit
from research.execution.choice import verify_choice
from research.execution.journal import HARD, MAX_CHARGE, RATE, Stop
from research.execution.proof import PINS
from research.provenance import DATA


def report(version):
    return json.loads((DATA / f"jev-v{version}-analysis.json").read_bytes())


def test_distinct_attempts_and_reserved_loss_bound():
    result = audit.summary()
    assert result == json.loads((DATA / "jev-live-summary.json").read_bytes())
    assert list(PINS) == list(audit.CAMPAIGNS)
    assert result["totals"] == {
        "held_nano": MAX_CHARGE,
        "input_tokens": 5_533_681,
        "output_tokens": 339_289,
        "questions": 20_661,
        "rejected": 3,
        "rejected_questions": 17,
        "sent": 3786,
        "settled": 3785,
        "unsettled": 1,
        "usage_nano": 116_207_301,
    }
    auth = result["authorization"]
    assert auth["remaining_nano"] + auth["exposure_nano"] == HARD
    assert auth["max_attempts"] * MAX_CHARGE <= HARD
    assert result["studies"]["8"]["input_tokens"] is None
    assert result["studies"]["8"]["held_nano"] == MAX_CHARGE
    for version in ("16", "23"):
        study = result["studies"][version]
        assert study["sent"] == study["settled"] < study["planned"]
        assert study["status"] == "stopped" and not study["held_nano"]
    assert not any((DATA / f"jev-v{v}-measured.json").exists() for v in (24, 25))


@pytest.mark.parametrize(
    "key,value",
    [
        ("count", True),
        ("count", 9),
        ("started", 1),
        ("index", False),
        ("body", "g" * 64),
        ("digest", "0"),
        ("input_tokens", True),
        ("output_tokens", -1),
        ("wire_ns", 0),
        ("connected", 1),
    ],
)
def test_audit_rejects_invalid_numeric_records(key, value):
    raw = audit.measurement(14)
    row = raw["attempts"][0]
    (row if key in row else row["result"])[key] = value
    with pytest.raises(Stop):
        audit.check_one(14, raw, set())


def test_no_duplicate_bodies_or_conversion_of_a_hold_to_zero_usage():
    seen = set()
    raw = audit.measurement(14)
    audit.check_one(14, raw, seen)
    with pytest.raises(Stop):
        audit.check_one(14, raw, seen)
    lost = audit.measurement(8)
    lost["attempts"][0]["observation"] = {"verified_usage": {"input_tokens": 0}}
    with pytest.raises(Stop):
        audit.check_one(8, lost, seen)


def test_early_stops_and_negative_controls_survive():
    for v in (8, 16, 23):
        trial = report(v)
        assert not trial["advance"] and not trial["complete"]
    assert report(8)["contrasts"]["tfidf"]["missing"] == 64
    lo, hi = report(23)["contrasts"]["line"]["bounds_pp"]
    assert lo < 0 < hi
    assert report("22.1")["summary"]["all"]["contrast"]["jev"]["identical"] == 128
    changed = report(27)["quality"]["updated"]
    assert changed["stale"] == changed["observed"] == changed["controls"]["char3"] == 32
    assert changed["jev"] == 0
    corrected = report(28)["strata"]["updated"]["summary"]
    assert (
        corrected["split"]["stale"]
        == corrected["joint"]["complete"] - corrected["split"]["complete"]
        == 43
    )
    assert corrected["split"]["incremental_input"] < corrected["joint"]["incremental_input"]


def test_every_reader_answer_is_bound_to_the_actual_packet_and_counted_once():
    selection, downstream = report(29), report(30)
    assert selection["transfer"]
    assert not downstream["decision_gate"] and downstream["economic_advantage"] is None
    responses = {e["digest"]: e["result"] for e in audit.measurement(30)["attempts"]}
    counts = Counter()
    prefixes = {}
    costs = Counter()
    signals = Counter()
    for source, decision in zip(selection["rows"], downstream["rows"], strict=True):
        assert all(source[k] == decision[k] for k in ("key", "domain", "scenario"))
        arms = source["arms"]
        assert arms["joint"]["stdin"] == arms["lookup"]["stdin"]
        assert arms["joint"]["reader"] == arms["lookup"]["reader"]
        for method, cell in decision["arms"].items():
            packet = arms[method]
            key = packet["reader"]
            counts[key] += 1
            response = responses[key]
            assert verify_choice(response["answers"][0]) == cell["choice"]
            assert cell["reader_input"] == response["input_tokens"]
            assert cell["correct"] == (cell["choice"] == decision["truth"])
            assert cell["supported"] == all(packet["hits"])
            assert cell["tokens"] == packet["after"]
            prefix = (method, source["key"])
            assert prefixes.setdefault(prefix, cell["prefix_input"]) == cell["prefix_input"]
            costs[method] += (cell["score_input"] + cell["reader_input"]) * RATE
            signals[method] += cell["choice"] == "proceed" and decision["truth"] != "proceed"
    assert counts.keys() == responses.keys()
    assert len(prefixes) == 6 * 32
    for (method, _), tokens in prefixes.items():
        costs[method] += tokens * RATE
    assert len(counts) == 400 and counts.total() == 768
    assert signals["split"] == 8 and signals["joint"] == 0
    assert costs["lookup"] < costs["full"] < costs["split"] < costs["joint"]
    for method, cell in downstream["summary"]["all"].items():
        assert costs[method] == cell["logical_nano"]
        assert signals[method] == cell["false_proceed"]
