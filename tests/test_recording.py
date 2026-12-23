"""Check the published numeric recording independently of the replay aggregation."""

import asyncio
import json
from hashlib import sha256

import pytest

from pilot import replay
from pilot.fixture_plan import EVIDENCE, FREEZE, frozen
from research.controls.fixtures import LABELS, cases


def test_recording_is_numeric_bound_to_the_original_plan_and_balanced():
    data = replay.recording()
    plan = json.loads(FREEZE.read_bytes())
    rows = data["responses"]
    assert len(rows) == len({r["sha256"] for r in rows}) == 66
    assert all(set(r) == {"sha256", "input_tokens", "output_tokens", "score"} for r in rows)
    assert all(type(r["score"]) in (int, float) and 0 <= r["score"] <= 3 for r in rows)
    assert [r["sha256"] for r in rows] == list(asyncio.run(frozen()))
    assert sum(r["input_tokens"] for r in rows) == 25222
    assert sum(r["output_tokens"] for r in rows) == 1254
    assert data["interruption"] is None
    assert sum(r["input_tokens"] * 21 for r in rows) == 529662
    assert sum(len(c["candidates"]) for c in plan["cases"]) == 90


def test_retention_from_real_utf8_ranges_and_golden_baselines():
    result = asyncio.run(replay.report(replay.recording()))
    golden = {
        (row["case"], row["policy"]): row
        for row in json.loads((EVIDENCE / "offline.json").read_bytes())
    }
    policies = ("jev", "recency", "overlap", "tied", "reversed")
    hits = {name: [] for name in policies}
    changes = []
    for case, row in zip(cases(), result["cases"], strict=True):
        assert case.name == row["case"] and case.budget == row["cap"]
        raw = {b.id: b.text.encode() for b in case.history}
        for name in policies:
            outcome = row["policies"][name]
            kept = outcome["selection"]
            actual = sum(
                any(text.encode() in raw[source][i:j] for i, j in kept.get(source, ()))
                for source, text in LABELS[case.name]
            )
            assert actual == outcome["hits"] and outcome["after"] <= case.budget
            assert list(kept) == [b.id for b in case.history if b.id in kept]
            for b in case.history:
                if b.pinned or b.unresolved:
                    assert kept[b.id] == ((0, len(raw[b.id])),)
                if b.call_id:
                    assert (b.id in kept) == (b.call_id in kept)
            if name != "jev":
                control = golden[case.name, name]
                assert control["stdin_sha256"] == outcome["stdin_sha256"]
                assert control["hits"] == actual
            hits[name].append(actual == len(LABELS[case.name]))
        if row["policies"]["jev"]["selection"] != row["policies"]["recency"]["selection"]:
            changes.append(case.name)
    assert [sum(hits[p]) for p in policies] == [11, 4, 10, 4, 3]
    assert changes == [
        "correction",
        "early",
        "middle",
        "switch-hatch",
        "switch-radio",
        "parallel",
        "log-center",
        "log-gap",
    ]
    assert result["rank_cases"] == 9 and result["scored_cases"] == 10
    assert result["fallbacks"] == result["outstanding_nanodollars"] == 0
    assert [r["case"] for r, hit in zip(result["cases"], hits["jev"], strict=True) if not hit] == [
        "log-gap"
    ]
    assert [result["summary"][p]["tokens"] for p in policies] == [3056, 2902, 3066, 2902, 2903]


def test_pairwise_metric_excludes_invisible_evidence_and_merges_siblings():
    data = replay.recording()
    scores = {r["sha256"]: r["score"] for r in data["responses"]}
    values = []
    # These IDs are the labeled groups on the original cases with a visible clue.
    positives = {
        "correction": {"erratum"},
        "early": {"sample"},
        "middle": {"sample"},
        "late": {"sample"},
        "switch-hatch": {"hatch"},
        "switch-radio": {"radio"},
        "parallel": {"port", "starboard"},
        "injection": {"phrase"},
        "log-center": {"log"},
    }
    for c in json.loads(FREEZE.read_bytes())["cases"]:
        if c["case"] not in positives:
            continue
        yes = positives[c["case"]]
        pos = max(scores[k] for name, k in c["candidates"].items() if name in yes)
        neg = [scores[k] for name, k in c["candidates"].items() if name not in yes]
        assert pos > max(neg)
        values.append(pos)
    assert len(values) == 9
    assert asyncio.run(replay.report(data))["summary"]["jev"]["rank_macro"] == 1


def test_checksum_rejects_even_plausible_changed_scores(tmp_path, monkeypatch):
    path = tmp_path / "recording"
    data = replay.recording()
    data["responses"][0]["score"] = 1.1
    path.write_text(json.dumps(data))
    assert sha256(path.read_bytes()).hexdigest() != replay.RECORDING_SHA256
    monkeypatch.setattr(replay, "RECORDING", path)
    with pytest.raises(ValueError, match="checksum"):
        replay.recording()
