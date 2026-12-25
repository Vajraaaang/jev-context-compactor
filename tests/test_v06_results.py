"""Offline negative controls and data-independent accounting checks."""

import json
from copy import deepcopy

import pytest

from research.provenance import DATA
from research.v06.geometry import difference, verify
from research.v06.perturb import EDITS, FAMILIES, record
from research.v06.statistics import summary


def test_verified_all_cases_and_preserve_regression_failures():
    d = json.loads((DATA / "v06-geometry.json").read_bytes())
    s = verify(d)
    assert s == d["summary"]
    assert s["layouts"]["intact"]["statuses"] == dict(packed=490, plan_limit=12, no_fit=1)
    assert s["layouts"]["fine"]["statuses"] == dict(packed=472, plan_limit=30, fixed_over_cap=1)
    assert s["layouts"]["stable"]["top"] == 125
    assert (s["stable_transition"]["no_yes"], s["stable_transition"]["yes_no"]) == (18, 8)
    assert d["clue"]["fine"]["coverage"] == [0, 1, 1]
    assert d["clue"]["intact"]["coverage"] == [0, 1, 0]
    assert d["clue"]["intact"]["removed"] == {"2": [[0, 1436], [4257, 5691]]}
    assert d["clue"]["fine"]["added"]["51"] == [[4094, 5984]]
    assert d["panels"]["intact"][297]["status"] == "no_fit"
    for name in d["panels"]:
        bad = deepcopy(d)
        bad["panels"][name].pop()
        with pytest.raises(ValueError):
            verify(bad)
    d["clue"]["intact"]["kept"]["2"] = [[0, 5691]]
    with pytest.raises(ValueError):
        verify(d)


def test_range_loss_keeps_ends_separate_and_does_not_forge_an_overlap():
    a = {"5": [[0, 12], [20, 37]], "4": [[0, 1]]}
    b = {"5": [[3, 5], [7, 22], [30, 40]]}
    assert difference(a, b) == {"5": [[0, 3], [5, 7], [22, 30]], "4": [[0, 1]]}
    assert difference(b, a) == {"5": [[12, 20], [37, 40]]}


@pytest.mark.parametrize("family", FAMILIES)
def test_control_edits_are_held_apart_from_the_task_and_the_key(family):
    source = [(f"record{j}", 100000 + j * 27) for j in range(40)]
    chain = [
        ("FXA", "98123"),
        ("FXB", "VAR FXA"),
        ("FXC", "VAR FXB"),
        ("FXD", "VAR FXC"),
        ("FXE", "VAR FXD"),
    ]
    sample = record(3, family, source[:8], chain, source[8:])
    base = sample.pieces("middle")
    assert "".join(base) == "".join(sample.pieces("split"))
    assert not any(sample.decisive in s for s in sample.pieces("split"))
    assert "".join(sample.pieces("start")).startswith(sample.decisive)
    assert "".join(sample.pieces("end")).endswith(sample.decisive)
    assert sample.decisive not in "".join(sample.pieces("missing"))
    assert sample.decisive in "".join(sample.pieces("irrelevant"))
    c = "".join(sample.pieces("contradiction"))
    assert sample.decisive in c and sample.contradiction in c
    assert sample.contradiction not in "".join(base)
    seen = set()
    for edit in EDITS:
        view = sample.view(edit)
        assert view.after <= 4096
        assert json.loads(view.stdin.splitlines()[-1]) == dict(task=sample.task)
        assert len(view.references) == 2
        seen.add(view.key)
    assert len(seen) == len(EDITS)


def test_control_cost_gate_is_not_satisfied_by_savings_against_full_alone():
    def cell(right, cost):
        return dict(
            status="graded",
            earned=right,
            possible=1,
            score_input=cost,
            reader_input=1,
            reader_nano=0,
            held_nano=0,
            score_nano=cost * 21,
        )

    items = [
        dict(
            i=i,
            d=i % 5,
            l=1,
            arms=dict(
                full=cell(int(i % 3 > 0), 3),
                intact=cell(1, 1),
                bm25=cell(int(i % 3 == 0), 0),
                v05=cell(int(i % 3 == 0), 1),
            ),
        )
        for i in range(60)
    ]
    r = summary(items, "v05", ("full", "bm25"), n=150)
    assert r["pairs"]["full"]["decision"]["passed"]
    assert not r["pairs"]["bm25"]["decision"]["passed"]
    assert not r["numerical_gate"]
    assert r["pairs"]["v05"]["cluster"]["comparisons"] == 3


def test_withholding_an_answer_accounts_for_every_judgment_and_the_hidden_forced_cost():
    from research.v06.evaluation import cell

    def paid(kind, n, answer):
        return dict(
            kind=kind,
            input=n,
            output=1,
            status="ok",
            cost=21 * n,
            held=0,
            local=n,
            values=answer,
            ns=15,
            end_ns=340,
        )

    receipts = {
        "s": paid("score", 100, []),
        "c": paid("choice", 80, []),
        "r": paid("choice", 65, [[0, 1.0, 1.0, 0.0, 0.0, 0.0]]),
    }
    row = dict(
        arm="check",
        status="packed",
        before=1500,
        after=800,
        cap=900,
        trigger=1,
        cpu_ns=2,
        rss=32,
        elapsed_ns=20,
        adapter_ns=10,
        scores=["s"],
        extra=[["check", "c"]],
        gate="incomplete",
        reader="r",
    )
    c = cell(row, receipts, "A", lambda x: "A")
    assert c["earned"] is None and c["forced"] == 1 and c["status"] == "withheld"
    assert c["forced_nano"] == (100 + 80 + 65) * 21 and c["reader_nano"] == 0
    assert c["warm_nano"] == 80 * 21 and c["score_nano"] == 180 * 21
    c = cell(dict(row, gate="estimated_supported"), receipts, "B", lambda x: "A")
    assert c["earned"] == 0 and c["confident"] == 1 and c["reader_nano"] == 65 * 21
    assert c["forced_nano"] == c["score_nano"] + c["reader_nano"]


def test_closed_protocol_cannot_record_an_unissued_key_as_paid():
    from jev_compactor import JevError
    from research.v06.checks import requirements

    q = requirements("Identify the most recent open request.")
    with pytest.raises(JevError):
        q.from_observation(q.key, q.binding, dict(status="reject", kind="choice"))
    with pytest.raises(JevError):
        q.from_observation(q.key, "unseen", dict(status="ok", kind="choice"))


def test_paired_probes_retain_false_support_and_all_physical_charges():
    from research.v06.probe_results import verify

    report = verify(DATA)
    assert report["all"]["n"] == 336
    assert report["positives"]["correct"] == 240
    assert report["positives"]["delivered_correct"] == 239
    assert report["negatives"]["false_supported"] == 8
    assert report["negatives"]["high_unsupported"] == 39
    assert report["edits"]["missing"]["released"] == 0
    assert report["edits"]["contradiction"]["released"] == 8
    assert report["by_type"]["link"]["false_supported"] == 8
    assert report["all"]["gated_per_correct"] / report["all"][
        "direct_per_correct"
    ] == pytest.approx(3.459495665)
    jobs = json.loads((DATA / "v06-perturb.json").read_bytes())["physical"]
    assert sum(j["settled_nano"] for j in jobs) == 36074850
    assert sum(j["calls"] for j in jobs) == 1112


def test_structured_veto_uses_only_declared_single_assignment_semantics():
    import random
    import string
    from itertools import pairwise

    from research.v06.structured import consistency, summary

    data = json.loads((DATA / "v061-structured.json").read_bytes())
    assert summary(data) == data["summary"]
    assert data["summary"]["states"] == dict(consistent=40, conflict=8, missing=8)
    rng = random.Random(610001)
    for length in range(2, 18):
        ids = ["".join(rng.choices(string.ascii_uppercase, k=5)) for _ in range(length)]
        assert len(set(ids)) == length
        clauses = [f"VAR {ids[0]} = 900"] + [f"VAR {j} = VAR {i}" for i, j in pairwise(ids)]
        shuffled = clauses.copy()
        rng.shuffle(shuffled)
        for values, label in (
            (shuffled, "consistent"),
            ([*clauses, *clauses], "consistent"),
            ([*clauses, f"VAR {ids[1]} = 440"], "conflict"),
            (shuffled[1:], "missing"),
            ([*clauses[1:], f"VAR {ids[0]} = VAR {ids[-1]}"], "cycle"),
            ([*clauses, "a later statement may supersede prior ones"], "unknown"),
        ):
            assert consistency("\n".join(values), ids[-1]) == label


def test_stable_layout_preserves_all_former_failures_and_actual_reader_charges():
    from research.v06.evaluation import verify as replay

    report = replay(DATA, "stable")
    assert report["arms"]["intact"]["accepted"] == 231
    assert report["arms"]["intact"]["missing"] == 21
    assert report["availability"]["no_yes"]["new"] == 12
    assert report["availability"]["yes_no"]["old"] == 6
    assert not report["numerical_gate"]
    usage = json.loads((DATA / "v06-stable.json").read_bytes())["physical"]
    assert len(usage) == 1 and usage[0]["settled_nano"] == 8071308


def test_prospective_ruler_control_reproduces_all_130_and_higher_104_only():
    from research.v06.ruler import analyze
    from research.v06.tables import read

    data, report = read("ruler")
    assert report == analyze(data)
    assert data["profile"]["checks"]["unique"] == 31
    assert sum(data["reuse"].values()) == 130
    x = report["arms"]["intact"]
    assert (x["assigned"], x["accepted"], x["missing"]) == (130, 79, 5)
    assert x["retained"]["total"] == 250
    assert report["arms"]["v05"]["accepted"] == 78
    assert report["arms"]["v05"]["quality"] > x["quality"]
    assert report["unstarted"]["arms"]["intact"]["accepted"] == 61
    assert report["unstarted"]["arms"]["v05"]["accepted"] == 62
    assert report["pairs"]["bm25"]["cluster"]["ci"][0] > 0
    assert report["unstarted"]["pairs"]["bm25"]["cluster"]["ci"][0] < 0
    assert not report["numerical_gate"]
    data["assignments"][0]["intact"]["score_nano"] += 1
    with pytest.raises(ValueError):
        analyze(data, n=10)


def test_six_way_development_reducer_preserves_negative_findings():
    from research.v05.usage import check
    from research.v06.evaluation import verify as replay
    from research.v06.longbench import ARMS
    from research.v06.tables import read

    raw, _ = read("longbench")
    report = replay(DATA, "longbench")
    assert [report["arms"][k]["accepted"] for k in ARMS] == [272, 268, 269, 140, 146, 149]
    assert report["ablation"]["economic_choice"] == "intact"
    assert report["ablation"]["regressions"]["win"]["successes"]["intact"] == 62
    assert report["ablation"]["regressions"]["loss"]["successes"]["intact"] == 11
    assert report["checks"]["recover"]["fetched"] == 61
    assert report["checks"]["recover"]["changed"] == {"0": 20, "1": 5, "2": 8, "3": 28}
    assert report["checks"]["check"]["still_wrong"] == 100
    assert report["arms"]["check"]["unnecessarily_withheld"] == 132
    assert report["arms"]["intact"]["confidence"]["errors"] == 41
    assert not report["numerical_gate"]
    assert all(raw["items"][466]["arms"][k]["earned"] == 0 for k in ARMS)
    assert raw["items"][466]["arms"]["recover"]["gate"] == "estimated_supported"
    assert not raw["items"][466]["arms"]["recover"]["recovered"]
    assert sum(x["settled_nano"] for x in raw["physical"]) == 313232136
    prior = json.loads((DATA / "v05-wave3-usage.json").read_bytes())
    current = json.loads((DATA / "v06-development-usage.json").read_bytes())
    z = check(current)
    assert z["calls"] == 115858 and z["settled_nano"] == 10816264746
    assert prior["physical"] == current["physical"][: len(prior["physical"])]
    jobs = current["physical"][len(prior["physical"]) :]
    assert len(jobs) == 7 and all(r["comparison"] for r in jobs)


def test_matched_reader_preserves_same_paid_scores_and_unique_execution_count():
    from research.v06.local import verify as replay
    from research.v06.tables import read

    s = replay(DATA, 16)
    raw, _ = read("qwen-16k")
    assert raw["reuse"] == {"bm25": 1, "new": 14}
    assert not s["numerical_gate"]
    assert [s["arms"][k]["accepted"] for k in ("full", "bm25", "v05", "intact")] == [7, 6, 9, 9]
    assert s["arms"]["intact"]["reader_input"]["total"] == 61690
    assert s["pairs"]["v05"]["win"] == s["pairs"]["v05"]["loss"] == 2
    assert s["pairs"]["v05"]["time"]["metered"]["saved_per_correct"] == pytest.approx(0.0501320117)
    assert s["pairs"]["full"]["item"]["ci"][0] < 0
