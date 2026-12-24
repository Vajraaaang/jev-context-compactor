"""Verify adverse findings, coverage, charge identity and bounded execution offline."""

import json
from dataclasses import replace

import pytest

from research.execution import audit, packing, residency, scale, scale_compare, v44
from research.execution.journal import Stop
from research.provenance import DATA


def read(v, kind="analysis"):
    return json.loads((DATA / f"jev-v{v}-{kind}.json").read_bytes())


def test_charge_totals_reconcile_without_sensitive_state():
    s = audit.summary(cumulative=True)
    assert s == json.loads((DATA / "independent-usage.json").read_bytes())
    assert s["totals"]["sent"] == 4675 and s["totals"]["held_nano"] == 2752512
    assert s["authorization"]["remaining_nano"] == 12817900348
    assert s["new_totals"]["sent"] == s["new_totals"]["settled"] == 889
    for v in audit.FOLLOW_UP:
        sample = audit.measurement(v)
        sample["attempts"][0]["digest"] = "9" * 64
        with pytest.raises(Stop):
            audit.check_one(v, sample, set())


def test_every_decision_answer_and_counterfactual_counts_once():
    for v in (38, 46):
        reader = read(v)
        selection = read(v - 1)
        raw = {r["digest"]: r["result"] for r in audit.measurement(v)["attempts"]}
        seen = set()
        for s, t in zip(selection["rows"], reader["rows"], strict=True):
            assert s["domain"] == t["domain"]
            for name, c in t["arms"].items():
                key = c["reader"]
                assert s["arms"][name]["reader"] == key
                assert c["reader_input"] == raw[key]["input_tokens"]
                assert c["correct"] == (c["choice"] == t["truth"])
                assert c["supported"] == all(s["arms"][name]["hits"])
                assert c["total_nano"] == 21 * (c["reader_input"] + c["score_input"])
                seen.add(key)
        assert seen == raw.keys()
        assert not reader["advance"]
    assert not read(37)["advance"] and read(45)["advance"]
    assert read(38)["contrasts"]["join"]["losses"] == 1
    assert read(39)["summary"]["neutral"]["false_proceed"] == 1
    assert read(39)["definite_when_missing"] == 0
    assert read(40)["optional"]["contrasts"]["overlap"]["losses"] == 2


def test_post_hoc_utility_is_never_a_relevance_oracle():
    for pairs in [[(5, 0), (1, 0)], [(2, 2), (3, 2), (1, 1)], [(3, 4), (1, 2), (1, 2), (1, 2)]]:
        for cap in range(9):
            assert packing.optimum(pairs, cap) == packing.brute(pairs, cap)
    with pytest.raises(Stop):
        packing.optimum([(1, 2)] * 33, 100)
    d = read(41)
    assert not any(d["advance"].values())
    assert d["summary"]["logs"]["sum"]["losses"] == 76
    for k, v in d["rows"].items():
        assert packing.summarize(v) == d["summary"][k]


def test_preserved_pressure_comparisons_and_limited_residency():
    a, b, c = [read(i, "profile") for i in (42, 43, 47)]
    assert scale.summary(a["runs"]) == a["summary"]
    assert scale_compare.compare(b["runs"]) == b["summary"]
    assert residency.summarize(c["workers"]) == c["summary"]
    assert c["summary"]["retained"] == 0
    c["workers"][0]["cohorts"][3]["remaining"] = 1
    assert not residency.summarize(c["workers"])["passed"]
    with pytest.raises(Stop):
        scale_compare.compare(b["runs"][1:])


def test_wide_terminal_packet_is_actual_source_under_default_ledger_limit():
    from research.execution.analysis import responses

    r = read(44)
    h = v44.primary()
    p = v44.wide(h, 0)
    spec, reqs, _ = v44.prepare()
    replies = responses(reqs, audit.measurement(44))
    assert len(replies) == spec.count == 200
    result = p.resolve(replies[t.digest] for t in reversed(p.requests))
    p.verify(result)
    result.verify(h, v44.scale.TASKS[0], required_ranges=v44.targets(h, 0))
    assert result.stdin_sha256 == r["stages"][7]["coverage"]["stdin"]
    assert (result.before, result.after) == (1341724, 21181)
    assert r["stages"][9]["refusal"] > 0 and r["stages"][10]["sends"] == 0
    assert r["stages"][2]["coverage"]["complete"] is False
    assert sum(t["complete"] for t in r["compared"].values()) == 6
    assert r["slots"] - r["cache_hits"] == spec.count
    with pytest.raises(Stop):
        replace(spec, count=201)


def test_final_runtime_times_and_minima_are_reproducible():
    from research.execution import cold, interpret

    samples = read(49, "profile")
    assert cold.summary(samples["rows"]) == samples["summary"]
    assert not samples["summary"]["investigate"]
    data = read(50)
    assert interpret.main() == data
    assert data["wide"]["minimum"] + data["wide"]["excess"] == 21181
    assert data["wide"]["excess"] == 6987 and len(data["wide"]["same"]) == 6
    assert data["linked"]["summary"]["none"]["clusters"] == 10
    assert data["linked"]["summary"]["none"]["jev"]["correct"] == 20
    assert data["linked"]["summary"]["none"]["join"]["correct"] == 0
    assert all(row["equal"]["joint"] and row["equal"]["bundle"] for row in data["bundle"])


def test_proposed_costs_do_not_consume_the_measurement_grant():
    proposals = json.loads((DATA / "public-proposals-q2.json").read_bytes())
    assert proposals["bfcl"]["estimated_nano"] == proposals["bfcl"]["cap_nano"] == 0
    p, r = proposals["practice"], proposals["repair"]
    n = p["method_count"] + p["controls"]
    expected = p["probes"] * (
        (
            p["method_count"] * p["assumed_method_input"]
            + p["assumed_full_input"]
            + p["assumed_null_input"]
        )
        * p["reader_nano_per_input"]
        + n * p["assumed_output_per_probe"] * p["reader_nano_per_output"]
    )
    assert (
        expected + p["assumed_scorer_input"] * p["scorer_nano_per_input"]
        == p["estimate_nano"]
        == 32_759_360_000
    )
    expected = (
        r["arms"]
        * r["cases"]
        * (
            r["assumed_reader_input"] * r["assumed_upper_nano_per_input"]
            + r["assumed_reader_output"] * r["assumed_upper_nano_per_output"]
        )
    )
    assert (
        expected + r["assumed_scorer_input"] * r["scorer_nano_per_input"]
        == r["estimate_nano"]
        == 276_129_000_000
    )
    for scenario in (p, r):
        assert scenario["preflight_cap_nano"] == 0
        assert (
            scenario["estimate_nano"]
            < scenario["cap_nano"]
            == scenario["reader_cap_nano"] + scenario["scorer_cap_nano"]
        )
