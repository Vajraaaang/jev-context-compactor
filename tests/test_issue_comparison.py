"""Synthetic offline localization controls with an answer-free scorer and delayed join."""

import json

import pytest

from research.v05.localization import construct, grade, item_for
from research.v05.packets import Bundle
from research.v05.public import jc
from research.v06.localization import available_spans, candidate, enrich
from research.v06.localization import prepare as prepare_intact


def problem():
    issue = "Handle an empty name in the renderer"
    files = {
        f"lib/render{k}.py": (f"def render{k}(name):\n    return '東' + name\n" * 200).encode()
        for k in range(7)
    }
    history = construct(issue, files)
    return issue, files, history, item_for(51, 4, issue, history)


def fake_scores(tmp_path, issue, files):
    from research.v05.localization import ARMS
    from research.v05.packets import score_rows
    from research.v05.public import PRIMARY

    history = construct(issue, files)
    item = item_for(51, 4, issue, history)
    b = Bundle(tmp_path, "fixture", {}, {})
    score_rows(item, {"v05": jc}, {"v05": history.source(jc)}, b, PRIMARY, ARMS)
    b.finish()
    assert len(b.rows) == 1 and b.new
    decisions = {}
    for data in b.path.read_bytes().splitlines():
        r = json.loads(data)
        import hashlib

        key = hashlib.sha256(r["body"].encode()).hexdigest()
        decisions[key] = dict(
            status="ok",
            kind="score",
            values=[[2, 1, 0, 0, 1, 0]] * r["count"],
            input=91,
            output=27,
            cost=91 * 21,
            local=77,
            held=0,
            ns=100,
            end_ns=800,
        )
    return b, decisions


def test_candidate_exact_parent_receipts_and_read_only_issue(tmp_path):
    issue, files, h, item = problem()
    b, receipts = fake_scores(tmp_path, issue, files)
    row, q = candidate(item, h, files, b.rows[0], receipts, b.new)
    assert row["status"] == "packed" and row["arm"] == "intact"
    assert row["scores"] == b.rows[0]["scores"] and row["spans"] and row["after"] <= 4096
    assert len(q.body) == row["wire"] <= 22500
    key = row["scores"][0]
    with pytest.raises(ValueError, match="binding"):
        candidate(item, h, files, b.rows[0], receipts, {**b.new, key: "0" * 64})
    refused, request = candidate(
        item, h, files, b.rows[0], {**receipts, key: dict(status="reject")}, b.new
    )
    assert refused["status"] == "score_unavailable" and not request and not refused["spans"]
    out = Bundle(tmp_path, "reader", b.new, receipts)
    source = dict(rows=[*b.rows, dict(b.rows[0], arm="v04")])
    task = prepare_intact([(51, 4, issue, files)], source, out)
    assert (
        task["unique"] == 1
        and not set(out.new) & set(b.new)
        and out.rows[0]["reader"] == row["reader"]
    )
    # The held-out patch is opened only here. A new file is unreachable even with all observations.
    references = {h.paths[0]: [(1, 2)], "new.py": [(0, 0)]}
    scores = {
        **receipts,
        row["reader"]: dict(
            values=[[0, 1, 1, *([0] * (len(h.paths) - 1))]],
            status="ok",
            kind="choice",
            input=57,
            output=6,
            local=42,
            cost=57 * 21,
            held=0,
            ns=200,
            end_ns=1200,
        ),
    }
    data = grade(out.rows, scores, lambda i: (references, files), arms=("intact",))[0]
    enriched = enrich(data, out.rows, references, files, scores)
    assert enriched["ceiling"]["file_hits"] == 1 and enriched["ceiling"]["files"] == 2
    assert enriched["ceiling"]["hunk_hits"] == 1 and enriched["ceiling"]["hunks"] == 2
    assert enriched["arms"]["intact"]["confident"] == 1
    assert enriched["arms"]["intact"]["earned"] == 1
    with pytest.raises(ValueError):
        available_spans(h, {**files, h.paths[0]: b"changed"})
    with pytest.raises(ValueError):
        enrich(
            data, [dict(out.rows[0], spans={h.paths[0]: [(0, 999999)]})], references, files, scores
        )


def test_clustered_localization_bounds_and_missing_paths():
    from copy import deepcopy

    from research.v05.localization import ARMS
    from research.v05.localization_stats import evaluate

    items = []
    for i in range(4):
        target = dict(
            files=2,
            file_hits=int(i != 3),
            hunks=3,
            hunk_hits=int(i != 3),
            hunk_overlap=int(i != 3),
            no_preimage=1,
        )
        row = dict(i=i, d=i // 2, l=0, bytes=31000, ceiling=target, arms={})
        for k in (*ARMS, "intact"):
            omitted = k == "intact" and i == 1
            lost = k == "bm25" and i == 0
            seen = int(i != 3 and not omitted and not lost)
            scoring = int(k in ("v05", "v04", "intact"))
            read = int(not omitted)
            row["arms"][k] = dict(
                **{**target, "file_hits": seen, "hunk_hits": seen, "hunk_overlap": seen},
                before=9000,
                trigger=1,
                after=None if omitted else 3540,
                status="score_unavailable" if omitted else "graded",
                earned=None if omitted else seen,
                possible=1,
                wire=None if omitted else 21000,
                available=int(i != 3),
                confident=read,
                chosen_seen=seen,
                score_requests=scoring,
                reader_requests=read,
                score_input=scoring,
                score_output=7 * scoring,
                score_nano=21 * scoring,
                reader_input=read,
                remote_reader_input=read,
                reader_nano=21 * read,
                absent=0,
                held_nano=0,
            )
        items.append(row)
    data = dict(
        items=items,
        assigned=4,
        clusters=2,
        cap=4096,
        study="localization",
        source_bytes=124000,
        integrity=True,
        physical=dict(logical=35, cost=21 * 31, input=31, absent=0, held=0),
        increment={},
    )
    r = evaluate(data, n=75)
    assert not r["numerical_gate"]
    assert r["arms"]["intact"]["missing"] == 1 and r["arms"]["intact"]["available"] == 3
    assert r["arms"]["intact"]["quality_bounds"] == [0.5, 0.75]
    assert r["arms"]["intact"]["confidence"]["errors"] == 1
    assert r["pairs"]["v05"]["file"]["denominator"] == 8
    assert r["pairs"]["v05"]["hunk"]["denominator"] == 12
    assert r["pairs"]["v05"]["hunk"]["leave_one_out"] == {"0": 0.0, "1": -1 / 6}
    assert r["pairs"]["bm25"]["cluster"]["comparisons"] == 5
    for name, value in (("earned", 1), ("hunk_hits", 1), ("available", 1), ("score_nano", 0)):
        wrong = deepcopy(data)
        wrong["items"][3]["arms"]["intact"][name] = value
        with pytest.raises(ValueError):
            evaluate(wrong, n=5)
    for row in data["items"]:
        row["arms"].pop("intact")
    data.pop("increment")
    data["physical"]["logical"] = 28
    base = evaluate(data, n=75)
    assert base["arms"]["bm25"]["accepted"] == 2
    assert base["pairs"]["bm25"]["cluster"]["comparisons"] == 3
    assert not base["passed"]


def test_gold_join_preserves_renames_unicode_and_header_lookalikes():
    from research.v05.localization import recall, targets

    change = r"""diff --git a/a.py b/a.py
--- a/a.py
+++ b/a.py
@@ -2,1 +2,1 @@
--- a/trap.py
+++ b/trap.py
@@ -4 +4 @@
diff --git a/old name b/new name
rename from old name
rename to new name
diff --git "a/\346\235\261.py" "b/\346\235\261.py"
--- "a/\346\235\261.py"
+++ "b/\346\235\261.py"
@@ -1 +1 @@
"""
    gold = targets(change)
    assert gold == {"a.py": [(2, 1), (4, 1)], "old name": [], "東.py": [(1, 1)]}
    source = {"a.py": b"xxx\rxx\n-- a/trap.py\n\nend", "東.py": b"one\n"}
    kept = {"a.py": [(7, 20), (21, 24)]}
    result = recall(gold, kept, source)
    assert result["file_hits"] == 1 and result["hunk_hits"] == 2
    with pytest.raises(ValueError):
        targets("diff --git a/lib.py b/lib.py\n--- a/../outside\n+++ b/lib.py\n")
