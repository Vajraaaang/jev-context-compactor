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


def test_v31_replay_blocks_confident_false_approvals_without_reranking():
    from research.execution.veto import analyze

    result = report(31)
    assert result == json.loads(json.dumps(analyze()))
    contrast = result["summary"]["split"]
    assert not contrast["numeric_passing"]
    assert contrast["exclusion"] == {"none": 74, "strict": 51, "tie": 3}
    gates = contrast["gates"]
    assert gates["choice99"]["total"]["unsafe"] == 7
    assert gates["margin25"]["total"]["unsafe"] == 0
    assert gates["margin25"]["total"]["correct"] == 39
    assert gates["ranges"]["total"]["admitted"] == gates["ranges"]["total"]["correct"] == 74
    assert result["pinned_identical"] == 128 and not result["pinned_score_requests"]


def test_registry_refuses_ambiguous_issuance_and_ignores_unsigned_report():
    from research.execution import v29, veto

    release = next(v29.releases())
    case = release.changes[2].case
    assert veto.registry(case.history, release.key) == case.required == release.initial.required
    pair = next(
        case.history[i : i + 2]
        for i in range(1, len(case.history), 2)
        if case.history[i + 1].id == case.required[0][0]
    )
    with pytest.raises(Stop):
        veto.registry(case.history + pair, release.key)
    with pytest.raises(Stop):
        veto.registry(case.history, "absent")


def test_inspector_replays_real_record_and_sends_nothing():
    from test_offline import ROOT, run

    result = json.loads(run(ROOT, "-m", "research.execution.inspect_case", "--json"))
    assert result["requests_sent"] == 0 and result["item"] == "grammar-1903"
    methods = result["methods"]
    assert methods["split"]["reader"] == "proceed" and not methods["split"]["required_ranges_pass"]
    assert methods["split"]["planned_questions"] == [8, 1]
    assert methods["joint"]["planned_questions"] == [9]
    assert methods["pinned"]["planned_questions"] == []
    assert methods["pinned"]["packet"] == methods["joint"]["packet"] != methods["split"]["packet"]
    assert methods["joint"]["reader"] == result["expected"] == "clearance"


def test_pressure_measurements_and_retention_rules_are_reproducible():
    from research.execution import compare_host, host_cost

    profile = json.loads((DATA / "jev-v32.1-profile.json").read_bytes())
    assert profile["summary"] == host_cost.summarize(profile["runs"])
    for version, kept in (("33.1", True), ("34", False)):
        p = json.loads((DATA / f"jev-v{version}-profile.json").read_bytes())
        assert p["comparison"] == compare_host.comparison(p["runs"], version)
        assert p["comparison"]["retain"] is kept
        # The V33.1 winner is also the V34 control. It predates wider manifests.
        assert (
            p["runs"][int(kept)]["library"]
            == p["versions"]["b5c6294fd4c78e3e8e57cd5ccaca8b8a7878db40"]["library"]
            == "b2ac8108974fb1bbe434266e58b0a046ac7adced1fe642af784a5bed36253e44"
        )
        with pytest.raises(Stop):
            compare_host.comparison(p["runs"][:-1], version)
    for v in ("32", "33"):
        rec = json.loads((DATA / f"jev-v{v}-failure.json").read_bytes())
        assert rec["timing_records"] == rec["requests_sent"] == 0


def test_actual_maximum_saturation_cancels_all_pending_tasks():
    import asyncio

    from research.execution.host_cost import pressure

    r = asyncio.run(pressure())
    assert r["peak_pending"] == 256 and r["callbacks"] == 4
    assert r["traced_peak_bytes"] > 0


def test_recorded_correction_has_one_rendering_across_apis(tmp_path):
    from dataclasses import asdict

    from test_jev_product import reply
    from test_offline import cli

    from jev_compactor import plan
    from research.execution import v29
    from research.execution.analysis import responses

    release = next(r for r in v29.releases() if r.key == "grammar-1903")
    recorded = responses(v29.prepare()[1], audit.measurement(29))
    frames = []
    expected = []
    historical = []
    for i, arm, c, p in v29.layouts(release):
        if i != 0:
            continue
        receipts = [recorded[r.digest] for r in p.requests]
        out = p.resolve(receipts)
        p.verify(out)
        out.verify(c.history, c.task)
        historical.append(out.stdin)
        mode = "joint" if arm == "joint" else 8
        current = plan(c.history, c.task, c.cap, batch_size=mode)
        changed = current.requests != p.requests
        frame = json.dumps(
            dict(
                history=[asdict(b) for b in c.history],
                task=c.task,
                input_budget=c.cap,
                batch_size=mode,
                replies={r.digest: json.loads(r.body) for r in receipts},
            )
        ).encode()
        if changed:
            refusal = json.loads(cli(tmp_path, "compact", data=frame, expected=2))
            assert refusal["error"]["code"] == "invalid_jev_reply"
            receipts = [reply(q) for q in current.requests]
            request = json.loads(frame)
            request["replies"] = {r.digest: json.loads(r.body) for r in receipts}
            frame = json.dumps(request).encode()
        out = current.resolve(receipts)
        current.verify(out)
        out.verify(c.history, c.task)
        actual = json.loads(cli(tmp_path, "compact", data=frame))
        assert actual == json.loads(json.dumps(dict(ok=True, result=out.to_dict())))
        expected.append(actual)
        frames.append(frame)
    assert len(frames) == 2 and historical[0] != historical[1]
    output = cli(tmp_path, "worker", data=b"\n".join([*frames, frames[0]]) + b"\n")
    assert list(map(json.loads, output.splitlines())) == [*expected, expected[0]]
