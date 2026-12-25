"""Numeric replay checks. No provider, public text, local model, or scratch data required."""

import json
from copy import deepcopy

import pytest

from research.provenance import DATA
from research.v05 import discordance as audit
from research.v05 import fit


def test_three_contrast_design_quantiles_match_the_prespecified_tail_probabilities():
    from statistics import NormalDist

    from research.v05.reduce import Z_CRITICAL, Z_POWER

    normal = NormalDist()
    assert normal.cdf(Z_CRITICAL) == pytest.approx(1 - 0.05 / 6, abs=1e-15)
    assert normal.cdf(Z_POWER) == pytest.approx(0.8, abs=1e-15)


def test_full_discordance_record_keeps_all_pairs_and_refusals():
    d = json.loads((DATA / "v05-discordance.json").read_bytes())
    audit.verify_audit(d)
    assert len(d["rows"]) == 503
    assert {r["i"] for r in d["rows"] if r["pair"] == "loss" and r["refused"]} == {
        143,
        357,
        371,
        427,
        449,
    }
    assert d["groups"]["loss"]["answered"] == 42
    assert d["fragment_groups"]["loss"]["present"] == 8
    assert d["fragment_groups"]["loss"]["separate"] == 2
    cut, related, miss = d["examples"]["466"]["spans"]
    assert cut["ranks"] == [3] and cut["edge_gap"] and not cut["retained"]
    assert related["retained"] == related["end"] - related["begin"]
    assert miss["ranks"] == [4] and not miss["retained"]
    for i in ("306", "414"):
        c = d["examples"][i]["comparisons"]["total"]
        assert c["global_ties"] == c["at_global_max"] == 1
    for field in ("rows", "literal"):
        bad = deepcopy(d)
        bad[field].pop()
        with pytest.raises(ValueError):
            audit.verify_audit(bad)
    cut["retained"] = 10
    with pytest.raises(ValueError):
        audit.verify_audit(d)


def test_exact_phrase_diagnostic_rejects_question_and_distractor_overlap():
    words = "amber candy velvet silver melon"
    extra = "zinc oxide burnt sugar syrup"
    row = dict(
        lengths=[len(words), len(extra)],
        lexical=[0],
        kept={0: [[0, 1], [7, len(words)]], 1: [[0, len(extra)]]},
        tiles=[(0, 0, len(words), 1), (1, 0, len(extra), 2)],
    )
    source = [words, extra]
    r = audit.audit_fragments(row, source, words + " " + extra, [])
    assert (r["present"], r["separate"], r["bm25"], r["kept"]) == (2, 1, 1, 1)
    r = audit.audit_fragments(row, source, words + " " + extra, [extra])
    assert (r["present"], r["separate"], r["bm25"], r["kept"]) == (1, 0, 1, 0)
    assert not audit.audit_fragments(row, source, words, [words])["eligible"]
    row["tiles"] = [(0, 0, 3, 0), (0, 3, len(words), 1), (1, 0, len(extra), 2)]
    r = audit.audit_fragments(row, source, words + " " + extra, [])
    assert r["missing_from_batches"] == 1 and r["separate"] == 0


def test_bounds_in_bytes_are_attached_to_the_correct_prompt_and_batch():
    geo = dict(
        lengths=[120],
        lexical=[0],
        kept={0: [[0, 30], [75, 120]]},
        tiles=[[0, 0, 46, 0], [0, 46, 120, 1]],
        ranks=[[0, 0, 46, 7], [0, 46, 120, 2]],
    )
    a = audit.span(geo, 0, 31, 50)
    assert a["edge_gap"] and a["retained"] == 0 and a["tiles"] == [0, 1]
    b = audit.span(geo, 0, 74, 90)
    assert not b["edge_gap"] and b["retained"] == 15
    with pytest.raises(ValueError):
        audit.span(geo, 0, 96, 130)


def test_fitting_panel_includes_every_row_in_each_disjoint_window():
    rows = [dict(i=i, full=16383 if i < 15 else 16384) for i in range(103)]
    rows.extend([dict(i=104, full=32768), dict(i=105, full=8191)])
    a = list(fit.assign(rows, 16384))
    b = list(fit.assign(rows, 32768))
    assert len(a) == 45 and len(b) == 264 and not set(a).intersection(b)
    assert set(a + b) == {(i, k) for i in range(103) for k in fit.ARMS}
    with pytest.raises(ValueError):
        list(fit.assign(rows[1:], 16384))


def test_fitting_panel_rejects_duplicate_or_mismatched_local_decisions(tmp_path):
    mark = dict(i=5, arm="full", time=5)
    response = dict(
        i=5,
        arm="full",
        start=5,
        end=11,
        status="ok",
        output=1,
        text="C",
        identity="a",
        template="f",
        prompt=30,
        ns=4,
    )
    schedule = [[5, "full", "a"]]
    prompts = {(5, "full"): dict(tokens=30, sha="f")}
    path = tmp_path / "outputs.jsonl"
    begin = tmp_path / "begin.jsonl"
    begin.write_text(json.dumps(mark) + "\n")
    path.write_text(json.dumps(response) + "\n")
    assert fit.read_outputs(tmp_path, schedule, prompts) == {(5, "full"): response}
    for change in (
        dict(i=2),
        dict(output=2),
        dict(text=""),
        dict(template="e"),
        dict(start=4),
        dict(prompt=29),
    ):
        path.write_text(json.dumps({**response, **change}) + "\n")
        with pytest.raises(ValueError):
            fit.read_outputs(tmp_path, schedule, prompts)
    path.write_text((json.dumps(response) + "\n") * 2)
    with pytest.raises(ValueError):
        fit.read_outputs(tmp_path, schedule, prompts)


def test_hourly_crossing_requires_correct_task_normalization():
    expensive = dict(accepted=3, total_nano=10**9)
    free = dict(accepted=4, total_nano=0)
    hour = 3600 * 10**9
    assert fit.crossover(expensive, free, hour, 2 * hour) == dict(direction="minimum", price=2.0)
    assert fit.crossover(expensive, free, hour, hour)["direction"] == "none"
    assert fit.crossover(free, expensive, hour, hour)["direction"] == "all"
    assert fit.crossover(expensive, dict(accepted=0), hour, hour)["direction"] == "undefined"


def test_no_success_resamples_remain_visible_in_the_timing_sensitivity():
    items = [
        dict(i=i, d=i, arms=dict(full=dict(wall_ns=30, earned=1), v05=dict(wall_ns=10, earned=i)))
        for i in range(2)
    ]
    out = fit.time_sensitivity(items, "v05", "full", "d", 10, 1000)
    assert out["time_ci"] == [0.5, 0.5]
    assert 0 < out["no_ratio"] < 1000 and out["conditional_per_success_ci"] == [0.0, 0.5]


def test_local_wall_time_keeps_failed_load_and_idle_time():
    from research.v05.local_usage import periods

    events = [
        dict(event="start", ns=2),
        dict(event="end", ns=9, cpu_ns=4, peak_rss=65, closed=False),
        dict(event="start", ns=19),
        dict(event="ready", ns=24),
        dict(event="end", ns=32, cpu_ns=9, peak_rss=61, closed=True),
    ]
    t = periods(events)
    assert t["setup_ns"] == 12 and t["wall_ns"] == 20 and t["gaps_ns"] == 10
    assert t["cpu_ns"] == 13 and t["peak_rss"] == 65
    with pytest.raises(ValueError):
        periods(events[:-1])


def test_local_queue_binding_requires_exact_cached_output_and_identity():
    from research.v05.local_usage import bindings
    from research.v05.public import SCHEMA, digest

    text = "fixture"
    row = dict(
        i=1,
        d=2,
        l=16,
        status="packed",
        after=150,
        stdin=text,
        schema=SCHEMA.decode(),
        packet=digest(text.encode()),
    )
    packets = [dict(row, arm=a) for a in ("v05", "v04")]
    q = text + "\nInput schema:\n" + row["schema"]
    h = digest(json.dumps(["test", q, 8], separators=(",", ":")).encode())
    mark = dict(i=1, arm="v05", input_sha=h, started_ns=100)
    cell = dict(
        mark,
        ended_ns=200,
        ns=95,
        prompt=72,
        output=1,
        identity="id",
        reuse=False,
        status="ok",
        text="x",
    )
    duplicate = dict(cell, arm="v04", reuse=True)
    costs = {h: dict(identity="id", prompt=72, limit=8)}
    expected = [(1, a, 2, 16) for a in ("v05", "v04")]

    def run(rows, starts):
        return bindings(packets, rows, starts, costs, ("test", [8] * 3), expected)

    checked = run([cell, duplicate], [mark])
    assert (checked["unique"], checked["assignments"], checked["executed"]["total"]) == (1, 2, 100)
    with pytest.raises(ValueError):
        run([cell, dict(duplicate, text="y")], [mark])
    with pytest.raises(ValueError):
        run([cell, duplicate], [mark, mark])
    with pytest.raises(ValueError):
        run([dict(cell, identity="tampered"), duplicate], [mark])


def test_exploratory_cutoffs_charge_only_new_work_and_keep_the_actual_answer():
    from research.v05.progressive import expand, threshold

    assert [threshold(p) for p in (0.49, 0.5, 0.7499, 0.75, 0.89, 0.9, 1)] == [
        50,
        75,
        75,
        90,
        90,
        101,
        101,
    ]
    first = dict(
        score_input=300,
        score_requests=3,
        reader_input=45,
        reader_requests=1,
        earned=1,
        status="graded",
        held_nano=0,
    )
    other = dict(first, score_input=500, earned=0)
    link = dict(common_inputs=100, common_calls=1, first_expansion=75, same_read=0)
    no = expand(first, other, link, 50)
    yes = expand(first, other, link, 75)
    assert (no["earned"], no["score_input"], no["reader_input"]) == (1, 300, 45)
    assert (yes["earned"], yes["score_input"], yes["reader_input"]) == (0, 700, 90)
    assert yes["score_requests"] == 5
    with pytest.raises(ValueError):
        expand(first, other, {**link, "same_read": 1}, 75)
    with pytest.raises(ValueError):
        expand(first, other, {**link, "common_inputs": 301}, 75)
    assert expand(first, first, {**link, "same_read": 1}, 101)["reader_requests"] == 1


def test_progressive_cost_and_quality_cannot_silently_drop_expensive_failures():
    from research.v05.progressive import LEVELS, analyze

    record = json.loads((DATA / "v05-progressive.json").read_bytes())
    result = record["summary"]
    assert analyze(record) == result
    assert [result["levels"][str(t)]["arms"]["v05"]["accepted"] for t in LEVELS] == [
        262,
        272,
        276,
        279,
        281,
    ]
    assert all(result["levels"][str(t)]["comparisons"]["direct"]["ratio"] > 1 for t in LEVELS)
    assert result["optimistic"]["v05"]["possible"] == 311
    assert sum(x["arms"]["v05"]["common_calls"] for x in record["records"]) == 18
    assert sum(x["arms"]["v04"]["common_calls"] for x in record["records"]) == 6462


@pytest.mark.parametrize(
    "swe,tb,rollover", [(2, 1, False), (2, 0, True), (1, 5, True), (0, 0, True)]
)
def test_agent_gate_keeps_all_trials_and_requires_both_floors(swe, tb, rollover):
    from research.v05.agent_calibration import EXPECTED, decision

    rows = []
    for i, (suite, ordinal) in enumerate(EXPECTED):
        hit = int(i < swe if suite == "swe" else i - 10 < tb)
        rows.append(
            dict(
                i=i,
                suite=suite,
                ordinal=ordinal,
                accepted=hit,
                missing=0,
                status="submitted",
                official=hit,
                changed=1,
                generations=4,
            )
        )
    result = decision(rows)
    assert result["rollover"] is rollover
    assert result["suites"]["swe"]["assigned"] == 10
    assert result["suites"]["tb"]["assigned"] == 5
    rows[8].update(missing=1, status="environment", accepted=0)
    assert decision(rows)["suites"]["swe"]["bounds"] == [swe / 10, (swe + 1) / 10]
    with pytest.raises(ValueError):
        decision(rows[:-1])
    rows[8]["accepted"] = 1
    with pytest.raises(ValueError):
        decision(rows)


@pytest.mark.parametrize("field", ["official", "changed", "generations"])
def test_no_autonomous_credit_without_a_model_change_and_an_official_pass(field):
    from research.v05.agent_calibration import EXPECTED, decision

    rows = [
        dict(
            i=i,
            suite=suite,
            ordinal=ordinal,
            accepted=1,
            missing=0,
            status="submitted",
            official=1,
            changed=1,
            generations=1,
        )
        for i, (suite, ordinal) in enumerate(EXPECTED)
    ]
    rows[-1][field] = 0
    with pytest.raises(ValueError):
        decision(rows)


def test_16k_qwen_has_45_matched_decisions_and_bears_all_selection_and_idle_cost():
    from research.v05.economics import payload

    result = fit.verify(DATA, 16384)
    arms = result["arms"]
    assert [arms[k]["accepted"] for k in fit.ARMS] == [7, 6, 9]
    assert [arms[k]["reader_input"]["total"] for k in fit.ARMS] == [198268, 59514, 64537]
    assert [arms[k]["reader_local_out"]["total"] for k in fit.ARMS] == [15] * 3
    assert [arms[k]["total_nano"] for k in fit.ARMS] == [0, 0, 4999533]
    pair = result["comparisons"]["v05_full"]
    assert pair["domain"]["ci"][0] == 0 and pair["item"]["ci"][0] < 0
    assert pair["metered_sensitivity"]["domain"]["no_ratio"] == 348
    assert pair["hourly"]["metered"]["price"] == pytest.approx(0.01292004767)
    assert pair["per_million"]["price"] == pytest.approx(0.02626094790)
    view = next(x for x in payload() if x["key"] == "qwen-16k")
    for group in view["groups"]:
        for row in group["rows"]:
            assert row["n"] == 15 and row["measured"] == row["fixed"]
            if group["scenario"]:
                a = arms[row["key"]]
                assert row["seconds"] == pytest.approx(a["scenarios"][group["scenario"]] / 1e9)
            else:
                assert "seconds" not in row
    data = json.loads((DATA / "v05-qwen-16k.json").read_bytes())
    r = data["resources"]
    assert len(r["runs"]) == 6 and r["starts"] == [0, 1]
    assert r["runs"][-1]["peak_pressure"] == 1 and not r["runs"][-1]["new_swapout"]
    assert r["gap_ns"] > 0 and r["remaining_ns"] > 0
    data["items"][0]["arms"]["v05"]["score_nano"] = 0
    with pytest.raises(ValueError):
        fit.summary(data, n=5)


def test_ruler_main_is_disjoint_and_credits_only_evaluated_inputs():
    from research.v05 import inputs, local_usage, usage
    from research.v05.public import ARMS
    from research.v05.reduce import verify

    inventory = json.loads((DATA / "v05-ruler-main-inputs.json").read_bytes())
    inputs.verify(inventory)
    assert [c["assigned"] for c in inventory["cohorts"]] == [24, 260]
    old = json.loads((DATA / "v05-ruler-inputs.json").read_bytes())
    assert old["source"] == inventory["source"] and old["cohorts"] == inventory["cohorts"][:1]
    report = verify(DATA, "ruler-main")
    assert [report["arms"][a]["accepted"] for a in ARMS] == [166, 162, 153, 31, 27]
    assert [report["arms"][a]["missing"] for a in ARMS] == [10, 13, 0, 0, 0]
    assert not report["passed"] and report["strongest"] == "bm25"
    assert report["pairs"]["bm25"]["cluster"]["ci"][0] > 0
    assert report["variant_sensitivity"]["pairs"]["bm25"]["cluster"]["ci"][0] < 0
    assert all(not report["strata"]["d"]["8"]["arms"][k]["accepted"] for k in ARMS)
    data = json.loads((DATA / "v05-ruler-main.json").read_bytes())
    profiles = json.loads((DATA / "v05-mlx-main.json").read_bytes())
    local = local_usage.verify(profiles, data, "rmain")
    assert local["checks"]["unique"] == 1126 and local["inference"]["exact_reuse"] == 151
    assert (local["runs"][0]["warned"], local["runs"][0]["critical"]) == (187, 0)
    prior = json.loads((DATA / "v05-wave2-usage.json").read_bytes())
    end = json.loads((DATA / "v05-wave3-usage.json").read_bytes())
    assert usage.check(end)["calls"] == 111087 and end["physical"][:-1] == prior["physical"]
    assert end["physical"][-1]["settled_nano"] == data["physical"]["cost"] == 1206925818
