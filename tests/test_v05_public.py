"""No public input, paid client, model or private transport belongs in these tests."""

import json

import pytest

from jev_compactor import Block, JevError, Transcript, plan
from jev_compactor.protocol import SCHEMA
from research.v05 import grading as g
from research.v05 import public as p
from research.v05 import statistics as s
from research.v05.packets import Bundle


def test_chronological_exact_segments_and_labels_outside_model():
    text = ("alpha β🙂\n\nDocument 5\n" * 2000) + "🐈"
    blocks = list(p.split(text, 313))
    assert "".join(blocks) == text
    assert max(len(b.encode()) for b in blocks) <= 313
    history = p.transcript(p.jc, blocks)
    assert "".join(b.text for b in history if b.call_id) == text
    values = dict(question="task", answer="PRIVATE_LABEL", context="PRIVATE_TEXT")
    values.update({"choice_" + k: k * 3 for k in p.LETTERS})
    q = p.question(values)
    assert "PRIVATE" not in q and all(k * 3 in q for k in p.LETTERS)
    assert q == p.question({**values, "answer": "OTHER"})
    assert p.ordered(7) == p.ordered(7) and set(p.ordered(7)) == set(p.ARMS)


def test_blind_calibration_is_balanced_and_reproducible():
    items = [p.Item(i, i // 6, (i // 2) % 3, i % 2, "", "") for i in range(36)]
    indices = p.calibration(items)
    assert len(indices) == len(set(indices)) == 30
    assert indices == p.calibration(items)
    assert [sum(items[i].domain == d for i in indices) for d in range(6)] == [5] * 6


@pytest.mark.parametrize("arm", ["bm25", "edges", "suffix", "mask", "linked"])
def test_each_control_preserves_obligations_and_exact_cost(arm):
    src = Transcript(
        (
            Block("pin", "policy", unresolved=True),
            *p.transcript(p.jc, ["a b " * 400, "b c " * 550, "d e " * 300]),
        )
    )
    ctx = p.context(src, "b", 1000)
    out = p.control(ctx, "b", arm)
    p.verify(out, src, "b", 1000)
    assert "pin" in out.ids
    assert all(not d.retained or not d.gaps for d in out.audit)
    assert not out.receipts
    assert len(p.choice(out.stdin).body) <= p.CHOICE_LIMIT
    assert p.control(p.context(src, "b", ctx.before), "b", arm).after == ctx.before


def test_simultaneous_wire_and_token_caps_use_same_request_set():
    h = p.transcript(p.jc, [" id " + str(i) + " " + " " * 5000 + " log " * 225 for i in range(25)])
    cap = 4096
    task = "read"
    base = plan(h, task, cap, **p.SCORE_LIMITS)
    bounded = p.bounded_measure(cap)
    alternate = plan(h, task, cap, measure=bounded, **p.SCORE_LIMITS)
    assert base.requests == alternate.requests
    answers = [
        p.numeric_score(
            p.jc,
            q,
            dict(
                kind="score",
                status="ok",
                input=102,
                output=3,
                values=[[1, 1, 0, 1, 0, 0]] * q.count,
            ),
        )
        for q in base.requests
    ]
    first = base.resolve(answers)
    with pytest.raises(OverflowError):
        p.choice(first.stdin)
    second = alternate.resolve(answers)
    alternate.verify(second)
    p.verify(second, h, task, cap, measure=bounded)
    assert second.after < first.after
    assert len(p.choice(second.stdin).body) <= 22500
    with pytest.raises(JevError):
        alternate.resolve(answers[:-1])
    for arm in ("edges", "suffix", "bm25"):
        out = p.control(p.context(h, task, cap), task, arm, wire_limit=22500)
        p.verify(out, h, task, cap)
        assert len(p.choice(out.stdin).body) <= 22500


def test_shared_physical_credits_and_incompatible_parents(tmp_path):
    q = p.choice(b'{"task":"sample"}')
    b = Bundle(tmp_path, "mock", {}, {})
    key = p.digest(q.body)
    assert b.append([q], [key]) == b.append([q], [key]) == [key]
    assert b.append([q], ["0" * 64]) is None
    assert b.finish()["unique"] == 1
    raw = json.loads((tmp_path / "mock.jsonl").read_bytes())
    assert raw["body"].encode() == q.body
    assert json.loads(q.body)["state"]["schema"].encode() == SCHEMA
    receipt = dict(
        kind="choice",
        status="ok",
        input=3,
        output=1,
        cost=63,
        held=0,
        local=2,
        wire=450,
        ns=50,
        end_ns=1000,
    )
    rows = [dict(i=1, arm=arm, reader=key, scores=[]) for arm in ("v05", "v04")]
    shared = g.physical(rows, {key: receipt})
    assert shared["cost"] == 63 and shared["calls"] == 1 and shared["logical"] == 2
    assert sum(g.costs(r, {key: receipt})["reader_nano"] for r in rows) == 126
    assert g.union_ns([receipt, {**receipt, "end_ns": 1020}]) == 70


def test_graded_source_retention_cannot_cross_gaps():
    raw = "a" * 6141 + "MAGIC" + "b" * 75
    assert g.covered_parts(raw, {"r0": [(6141, 6144)], "r1": [(0, 2)]}) == ["MAGIC"]
    hits, n = g.evidence("niah_multiquery", raw, {"r0": [(6141, 6143)], "r1": [(0, 2)]}, ["MAGIC"])
    assert (hits, n) == (0, 1)
    source = "VAR ABC = 91919\nVAR XYZ = VAR ABC"
    assert g.evidence("vt", source, {"r0": [(0, 15)]}, ["ABC", "XYZ"]) == (1, 2)
    with pytest.raises(ValueError):
        g.covered_parts("bad", {"r0": [(0, 4)]})


def result(value, price=21, reader=1, den=1):
    return {
        "earned": value,
        "possible": den,
        "status": "graded" if value is not None else "missing",
        "score_nano": price,
        "reader_nano": reader * 21,
        "reader_input": reader,
    }


def test_exact_adverse_bounds_fractional_credit_and_zero_acceptance():
    rows = [
        dict(i=i, d=i % 2, arms={"v05": result(a, den=2), "v04": result(b, den=2)})
        for i, (a, b) in enumerate([(1, 2), (2, 0), (None, 2), (2, None), (None, None)])
    ]
    p1 = s.pairs(rows, "v05", "v04")
    assert [p1[k] for k in ("win", "loss", "both", "neither")] == [2, 2, 0, 1]
    assert p1["quality"]["delta"] == 0.1 and p1["quality"]["adverse"] == [-0.3, 0.5]
    assert p1["success"]["adverse"] == [-0.4, 0.4]
    assert s.summarize([result(None), result(0)])["per_accepted_usd"] is None
    ci = s.clustered(rows, "v05", "v04", "d", 3, n=200)
    assert ci == s.clustered(rows, "v05", "v04", "d", 3, n=200)
    assert ci["clusters"] == 2 and len(ci["leave_one_out"]) == 2
    assert s.clustered(rows[:1], "v05", "v04", "d")["ci"] is None


def test_economics_crossing_and_no_positive_price():
    a = s.summarize([result(1, 1000, 20)])
    b = s.summarize([result(1, 0, 30)])
    assert s.break_even(a, b)["price"] == 0.1
    assert s.break_even(a, b)["direction"] == "minimum"
    assert s.break_even(b, a)["direction"] == "maximum"
    assert s.break_even(a, s.summarize([result(1, 0, 10)]))["direction"] == "none"
    assert s.break_even(a, s.summarize([result(0)]))["direction"] == "undefined"


def test_no_win_when_the_best_control_ties_or_integrity_fails():
    arms = p.ARMS
    rows = [
        dict(i=i, d=i % 4, arms={a: result(int(a in ("v05", "bm25"))) for a in arms})
        for i in range(12)
    ]
    d = s.compare(rows, arms, integrity=True, n=128)
    assert d["strongest"] == "bm25" and not d["passed"]
    for item in rows:
        item["arms"]["bm25"] = result(int(item["i"] < 4))
    assert s.compare(rows, arms, integrity=True, n=128)["passed"]
    assert not s.compare(rows, arms, integrity=False, n=128)["passed"]


def test_one_fetch_never_uses_unlisted_offsets_or_hidden_text():
    from examples.agent_window import EvidenceStore
    from research.v05.recovery import menu, recover

    h = p.transcript(
        p.jc, ["HIDDEN_CANARY_" + "λ🙂" * 1100, "other " * 900, "third " * 900, "last " * 970]
    )
    ctx = p.context(h, "check", 2048)
    out = p.control(ctx, "check", "suffix")
    p.verify(out, h, "check", 2048)
    req, options = menu(out, h)
    assert 0 < len(options) <= 8 and b"HIDDEN_CANARY_" not in req.body
    assert len(req.body) <= 22500 and p.jc.count_tokens(req.body.decode()) <= 4096
    store = EvidenceStore()
    store.append(h, generation=1)
    wire, total, bsize = recover(out, h, options[0], store)
    assert b"HIDDEN_CANARY_" in wire.body
    assert 0 < bsize <= 1536 and out.after < total <= 4096
    assert len(wire.body) <= 22500
    key = next(i.id for i in out.audit if i.retained and i.id.startswith("r"))
    with pytest.raises(ValueError):
        recover(out, h, (key, 0, 1), store)
    with pytest.raises(ValueError, match="unoffered"):
        recover(out, h, (options[0][0], 0, 1), store)
    store.revoke()
    with pytest.raises(ValueError):
        recover(out, h, options[0], store)
    p.verify(out, h, "check", 2048)


def test_blind_forecast_cannot_discard_a_failed_answer_or_margin():
    from research.v05.calibration import FILE, verify

    d = json.loads(FILE.read_bytes())
    totals = verify(d)
    assert totals["settled_nano"] == totals["billed_input"] * 21
    for field in ("invalid_answers", "v8_hold_nano", "buffer_nano", "billed_input"):
        with pytest.raises(ValueError):
            verify({**d, "totals": {**totals, field: 0}})


def test_numeric_reducer_keeps_infeasible_and_missing_arms_and_rejects_misalignment():
    from research.v05.reduce import summary

    def make(arm, i):
        graded = arm != "full" and (i % 7 or arm != "v05")
        return dict(
            status="graded" if graded else "plan_limit",
            earned=(i % 2) if graded else None,
            possible=1,
            before=7800,
            after=2900 if graded else None,
            trigger=int(arm != "full"),
            wire=14500 if graded else None,
            score_requests=int(arm in ("v04", "v05")),
            score_nano=0,
            score_input=0,
            reader_nano=0,
            remote_reader_input=0,
            absent=0,
            invalid=0,
        )

    items = [
        dict(
            i=i,
            d=d,
            l=i % 3,
            h=i % 2,
            cal=int(i < 30),
            arms={a: make(a, i) for a in (*p.ARMS, "full")},
        )
        for i, d in enumerate([0] * 175 + [1] * 125 + [2] * 81 + [3] * 39 + [4] * 50 + [5] * 33)
    ]
    x = dict(
        items=items, cap=4096, study="lb4096", integrity=True, physical={"cost": 0, "input": 0}
    )
    r = summary(x, n=30)
    assert r["arms"]["v05"]["assigned"] == 503 and r["arms"]["v05"]["missing"] == 72
    assert r["arms"]["full"]["observed"] == 0
    assert not r["passed"] and r["outside_calibration"]["arms"]["v05"]["assigned"] == 473
    items[43]["arms"]["v04"]["before"] = 8200
    with pytest.raises(ValueError):
        summary(x, n=30)


def test_localization_never_credits_a_path_listing_or_imputes_new_files():
    from research.v05.localization import construct, ranges, recall, targets

    source = {
        "lib/a.py": ("def change():\n    return '🙂'\n" * 1000).encode(),
        "lib/b.py": b"def other():\n    return 4\n" * 1000,
        "tests/test_a.py": b"assert True\n" * 900,
    }
    issue = "Trace change in lib/a.py"
    h = construct(issue, source, max_bytes=45000)
    assert 25000 <= h.bytes_read <= 45000 and set(h.paths) == set(source)
    history = h.source(p.jc)
    out = p.control(p.context(history, issue, 10**8), issue, "suffix")
    before = ranges(h, out, source)
    patch = """diff --git a/lib/a.py b/lib/a.py
--- a/lib/a.py
+++ b/lib/a.py
@@ -1,2 +1,2 @@
diff --git a/new.py b/new.py
--- /dev/null
+++ b/new.py
@@ -0,0 +1,3 @@"""
    expected = targets(patch)
    empty = recall(expected, {}, source)
    assert empty["file_hits"] == empty["hunk_hits"] == 0 and empty["no_preimage"] == 1
    full = recall(expected, before, source)
    assert full["files"] == full["hunks"] == 2
    assert full["file_hits"] == full["hunk_hits"] == 1
    partial = recall(expected, {"lib/a.py": [(4, 7)]}, source)
    assert partial["file_hits"] == partial["hunk_overlap"] == 1 and not partial["hunk_hits"]
    with pytest.raises(ValueError, match="source changed"):
        ranges(h, out, {**source, "lib/a.py": b"altered"})
    with pytest.raises(ValueError):
        construct(issue, {**source, "../bad.py": b"ignored"})


def test_disjoint_physical_accounting_rejects_duplicate_manifest_and_dropped_hold():
    from copy import deepcopy

    from research.v05 import usage as u

    sample = dict(
        stage=1, input=100, output=4, cost=2100, local=80, ns=20, wire=200, status="ok", held=0
    )
    fault = {**sample, "input": 0, "output": 0, "cost": 0, "status": "hold", "held": u.RESERVE}
    period = dict(
        stage=1,
        job="a" * 64,
        calls=2,
        input=100,
        output=4,
        wall_ns=60,
        rejected=0,
        settled_nano=2100,
    )
    job = u.completed_job("synthetic", period, [sample, fault])
    totals = dict(
        closed=True,
        stage=1,
        calls=2,
        settled=1,
        billed_input=100,
        billed_output=4,
        invalid_answers=0,
        rate_refusals=0,
        settled_nano=2100,
        unsettled_nano=u.RESERVE,
        v8_hold_nano=u.RESERVE,
        buffer_nano=u.MARGIN,
        free_nano=u.BUDGET - u.RESERVE - 2100,
    )
    data = dict(
        totals=totals,
        physical=[job],
        rate_nano=21,
        other_external_nano=0,
        start_nano=u.BALANCE,
        cap_nano=u.BUDGET,
        reserve_nano=u.RESERVE,
        historical_hold_nano=u.RESERVE,
        buffer_nano=u.MARGIN,
        usage_balance_nano=u.BALANCE - 2100,
        balance_lower_nano=u.BALANCE - 2 * u.RESERVE - 2100,
    )
    assert u.check(data) == totals
    with pytest.raises(ValueError):
        u.check({**data, "physical": [job, job]})
    bad = deepcopy(data)
    bad["totals"]["unsettled_nano"] = 0
    with pytest.raises(ValueError):
        u.check(bad)
    with pytest.raises(ValueError):
        u.check({**data, "historical_hold_nano": 0})


def test_localization_history_and_file_menu_are_fixed_without_the_gold_patch():
    from research.v05.localization import ARMS, construct, grade, item_for, reader

    files = {
        f"pkg/feature{x}.py": (f"def feature{x}():\n    return '東'\n" * 260).encode()
        for x in range(12)
    }
    issue = "Correct feature5 in the rendering pipeline"
    h = construct(issue, files)
    item = item_for(12, 3, issue, h)
    src = h.source(p.jc)
    ctx = p.context(src, item.task, 4096)
    out = p.control(ctx, item.task, "bm25")
    q = reader(out, h.paths)
    assert len(q.body) <= 22500 and len(h.paths) == 12
    assert all(path in item.task for path in files)
    assert all(b"grade" not in f.text.encode() for f in src)
    rows = [
        dict(
            i=12,
            d=3,
            l=1,
            arm=arm,
            menu=h.paths,
            reader="same",
            before=5000,
            trigger=True,
            source_bytes=h.bytes_read,
            spans={},
            rss=1,
            status="packed",
        )
        for arm in ARMS
    ]
    prior = {
        "same": dict(
            kind="choice",
            status="ok",
            values=[[0]],
            cost=21,
            input=1,
            output=2,
            held=0,
            local=1,
            ns=10,
            end_ns=20,
        )
    }
    yes = grade(rows, prior, lambda i: ({h.paths[0]: [(1, 2)]}, files))
    no = grade(rows, prior, lambda i: ({"outside.py": [(1, 2)]}, files))
    assert all(x["earned"] and not x["hunk_hits"] for x in yes[0]["arms"].values())
    assert all(not x["earned"] and not x["available"] for x in no[0]["arms"].values())


def test_public_primary_reduces_from_all_503_numeric_assignments_offline():
    from research.provenance import DATA
    from research.v05.reduce import verify

    s = verify(DATA, "lb4096")
    assert s["strongest"] == "bm25" and not s["passed"]
    assert [s["arms"][k]["accepted"] for k in p.ARMS] == [281, 278, 246, 206, 216]
    assert [s["arms"][k]["missing"] for k in p.ARMS] == [12, 13, 0, 0, 0]
    assert s["arms"]["full"]["missing"] == 503
    assert s["pairs"]["bm25"]["decision"]["cost_ratio"] == pytest.approx(50.27573950318059)
    assert s["pairs"]["bm25"]["decision"]["break_even"]["price"] == pytest.approx(14.9766741164)
    assert s["pairs"]["bm25"]["cluster"]["ci"][0] > 0
    assert s["pairs"]["v04"]["cluster"]["ci"][0] < 0
    assert s["strata"]["d"]["4"]["arms"]["v05"]["accepted"] == 28


def test_pressure_and_lookup_replay_all_paired_outcomes():
    from research.provenance import DATA
    from research.v05.reduce import verify
    from research.v05.tiers import analyze

    small = verify(DATA, "lb2048")
    lookup = verify(DATA, "lookup")
    assert [small["arms"][k]["accepted"] for k in p.ARMS] == [248, 260, 214, 184, 195]
    assert [small["arms"][k]["missing"] for k in p.ARMS] == [31, 16, 1, 1, 1]
    assert small["arms"]["full"]["observed"] == 0
    assert [lookup["arms"][k]["accepted"] for k in p.ARMS] == [39, 49, 41, 37, 42]
    assert lookup["strongest"] == "edges" and not lookup["passed"] and not small["passed"]
    data = json.loads((DATA / "v05-tiers.json").read_bytes())
    assert data == analyze()
    q = data["contrasts"]["lookup_lb2048"]["v05"]
    assert (q["fetches"], q["win"], q["loss"], q["missing_both"]) == (14, 3, 1, 20)
    assert q["item"]["ci"][0] < 0 < q["item"]["ci"][1]
    assert q["direct_then_lookup_nano"] == 412414716
    assert sum(r["settled_nano"] for r in data["physical"].values()) == 9199012536
    assert sum(r["calls"] for r in data["physical"].values()) == 99899
    assert data["physical"]["lb2048"]["prior_calls"] == 7066


def test_lookup_cannot_change_scoring_or_a_declined_answer():
    from research.provenance import DATA
    from research.v05.tiers import TAGS, panel

    data = {k: json.loads((DATA / f"v05-{k}.json").read_bytes()) for k in TAGS}
    row = next(
        x["arms"]["bm25"] for x in data["lookup"]["items"] if not x["arms"]["bm25"]["recovered"]
    )
    row["earned"] = 1 - row["earned"]
    with pytest.raises(ValueError):
        panel(data)
    row["earned"] = 1 - row["earned"]
    row["score_input"] += 1
    with pytest.raises(ValueError):
        panel(data)


def test_posted_credit_once_requires_the_exact_precredit_prefix_and_restricted_headroom():
    from copy import deepcopy

    from research.provenance import DATA
    from research.v05.usage import TOPUP, check

    frozen = json.loads((DATA / "v05-wave2-usage.json").read_bytes())
    z = check(frozen)
    assert z["calls"] == z["settled"] == 100373
    assert z["free_nano"] - z["ordinary_free_nano"] == TOPUP
    assert z["settled_nano"] == 9251960634 and z["unsettled_nano"] == 0
    for key in ("posted_increment_nano", "ordinary_free_nano", "campaign_cap_nano", "free_nano"):
        bad = deepcopy(frozen)
        bad["totals"][key] += TOPUP
        with pytest.raises(ValueError):
            check(bad)
    for change in ({"name": "other"}, {"comparison": True}):
        bad = deepcopy(frozen)
        next(j for j in bad["physical"] if j["name"] == "lb2main").update(change)
        with pytest.raises(ValueError):
            check(bad)


def test_offline_reader_calculator_contains_only_aggregate_costs_and_counts():
    from research.v05.economics import PAGE, payload, rendered

    text = PAGE.read_text(encoding="utf8")
    assert text == rendered()
    assert "default-src 'none'" in text and 'src="http' not in text
    assert all(
        s not in text
        for s in ('"input_sha"', '"body":', '"answers":', '"pred":', "fetch(", "XMLHttpRequest")
    )
    studies = payload()
    assert studies[0]["price"] == 0.021
    for study in studies:
        for group in study["groups"]:
            assert len({row["n"] for row in group["rows"]}) == 1
            for x in group["rows"]:
                assert x["fixed"] + round(1000 * study["price"]) * x["inputs"] == x["measured"]
                assert x["accepted"] <= x["n"] - x["missing"]


def test_ruler_family_clusters_and_governed_capacity_use_no_grades():
    from research.v05.inputs import metadata
    from research.v05.resources import projected_samples
    from research.v05.ruler import CATEGORY, FAMILIES, assignments

    assert len(CATEGORY) == len(FAMILIES) == 13 and set(CATEGORY) == set(range(4))
    a, b = list(assignments("cal", 1)), list(assignments("main", 4))
    assert len(a) == 24 and len(b) == 260
    assert not set(i for i, *_ in a).intersection(i for i, *_ in b)

    def qa(items, series):
        return {
            (name, metadata(series, band, name)[1] + j)
            for _, band, name, j in items
            if name.startswith("qa")
        }

    assert not qa(a, "cal").intersection(qa(b, "main"))
    c = dict(calls=106, total=120, ns=dict(total=3150 * 10**9))
    sizing = projected_samples(c, 80000, reserve_seconds=25000)
    assert 0 < sizing["n"] <= 9
    assert sizing["projected_seconds"] <= 55000
    assert sizing["projected_nano"] <= 2850000000 and sizing["projected_attempts"] <= 30000
    assert projected_samples({**c, "score": 1}, 80000, reserve_seconds=25000) == sizing
    assert projected_samples(c, 25001, reserve_seconds=25000)["n"] == 0


def test_resource_reduction_preserves_an_interrupted_load_and_new_baseline():
    from research.v05.resources import RAM, sessions

    def reading(at, p, swap):
        return dict(
            physical=RAM,
            pressure=p,
            at=at * 10**9,
            disk=28 * 2**30,
            swap=swap,
            swapout=swap,
            swap_growth=swap,
            free=1000,
            wired=1000,
            compressor=1000,
            docker=100,
            vm=200,
        )

    runs = sessions(
        [reading(1, 1, 0), reading(4, 4, 1024), reading(22, 1, 1024), reading(23, 1, 1024)]
    )
    assert len(runs) == 2 and runs[0]["critical"] == 1
    assert runs[0]["new_swapout"] == 1024 and runs[1]["new_swapout"] == 0
    with pytest.raises(ValueError):
        sessions([dict(reading(1, 1, 0), disk=5 * 2**30)])


def test_local_calibration_records_independent_of_the_predeclared_main_sweep():
    from research.provenance import DATA
    from research.v05 import inputs, resources
    from research.v05.reduce import verify

    manifest = json.loads((DATA / "v05-ruler-inputs.json").read_bytes())
    inputs.verify(manifest)
    assert manifest["cohorts"][0]["assigned"] == 24
    cal = json.loads((DATA / "v05-mlx-calibration.json").read_bytes())
    assert cal["model"] == resources.REV and tuple(cal["weights"]) == resources.SHARDS
    runs = cal["jobs"]["rcal"]["runs"]
    assert runs[0]["critical"] > 0 and runs[-1]["peak_pressure"] == 1
    assert runs[-1]["new_swapout"] == runs[-1]["max_swap_growth"] == 0
    measured = cal["jobs"]["rcal"]["inference"]
    assert (measured["calls"], measured["exact_reuse"], measured["total"]) == (106, 13, 120)
    assert cal["sizing"] == resources.projected_samples(measured, 72000, reserve_seconds=27000)
    assert cal["sizing"]["n"] == 4 and cal["prefill"]["selected"] == 256
    assert all(x["pressure"] == 1 and x["growth"] <= 0 for x in cal["prefill"]["runs"])
    results = verify(DATA, "ruler-cal")
    assert results["pairs"]["bm25"]["cluster"]["clusters"] == 4
    assert results["variant_sensitivity"]["pairs"]["bm25"]["cluster"]["clusters"] == 13
    assert not results["passed"] and results["arms"]["v05"]["missing"] == 1
    assert [results["arms"][k]["accepted"] for k in p.ARMS] == [12, 13, 13, 3, 2]
