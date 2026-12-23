"""Replay always uses local scores, including incomplete and adverse recordings."""

import asyncio
import json

import pytest

from pilot.fixture_plan import FREEZE, FREEZE_SHA256, MODEL, frozen
from pilot.replay import report, table
from research.controls.synthetic import overlap


def recording():
    return {
        "model": MODEL,
        "freeze_sha256": FREEZE_SHA256,
        "input_nanodollars": 21,
        "responses": [
            {"sha256": digest, "score": 1.5, "input_tokens": 120, "output_tokens": 5}
            for digest in asyncio.run(frozen())
        ],
        "interruption": None,
    }


def test_freeze_shares_only_identical_requests():
    entries = json.loads(FREEZE.read_bytes())["cases"]
    assert len(entries) == 12 and sum(len(e["candidates"]) for e in entries) == 90
    assert len(asyncio.run(frozen())) == 66
    data = {e["case"]: e["candidates"] for e in entries}
    assert data["early"] == data["middle"] == data["late"]
    assert data["log-center"]["log"] != data["log-gap"]["log"]
    assert data["switch-hatch"]["radio"] != data["switch-radio"]["radio"]
    assert not data["protected"] and not data["fits"]


def test_control_scores_match_exact_packing_and_ranking():
    data = recording()
    result = asyncio.run(report(data))
    assert result["rank_cases"] == 9 and result["matched"] == 12 and result["clues"] == 14
    summary = result["summary"]
    assert summary["jev"]["all"] == summary["recency"]["all"] == 4
    assert summary["jev"]["rank_macro"] == 0.5
    assert summary["jev"]["changed"] == 0
    assert result["usage_nanodollars"] == 66 * 120 * 21
    for row in result["cases"]:
        assert row["policies"]["recency"]["stdin_sha256"] == row["policies"]["jev"]["stdin_sha256"]

    async def world():
        for row, (task, content) in zip(data["responses"], (await frozen()).values(), strict=True):
            row["score"] = await overlap(task, content)
        return await report(data)

    result = asyncio.run(world())
    assert result["summary"]["overlap"] == result["summary"]["jev"]
    assert (result["summary"]["recency"]["wins"], result["summary"]["recency"]["losses"]) == (7, 1)
    assert result["cases"][10]["policies"]["jev"]["ranking"] is None
    assert result["cases"][10]["policies"]["jev"]["hits"] == 0


def test_accounted_failure_vs_unaccounted_gap():
    data = recording()
    data["responses"][1]["score"] = None
    result = asyncio.run(report(data))
    assert result["fallbacks"] == 1 and result["valid_scores"] == 65
    assert result["matched"] == 12 and result["rank_cases"] == 8
    assert result["cases"][0]["policies"]["jev"]["policy"] == "fallback"
    data["responses"] = data["responses"][:15]
    data["interruption"] = {"reserved": True, "started": True, "status": 429}
    result = asyncio.run(report(data))
    assert result["matched"] == 3 and result["outstanding_nanodollars"] == 2752512
    assert result["cases"][1]["policies"].get("jev") is None
    assert "missing" in table(result) and "Interrupted" in table(result)


@pytest.mark.parametrize(
    "change", ["order", "key", "nan", "unknown", "missing", "duplicate", "label", "extra", "credit"]
)
def test_reject_inconsistent_or_unsafe_recordings(change):
    data = recording()
    rows = data["responses"]
    if change == "order":
        rows.reverse()
    elif change == "key":
        data["private_canary"] = "x"
    elif change == "nan":
        rows[0]["score"] = float("nan")
    elif change == "unknown":
        rows[0]["sha256"] = "unrecognized"
    elif change == "missing":
        rows.pop()
    elif change == "duplicate":
        rows[1] = dict(rows[0])
    elif change == "label":
        data["model"] = "jev-latest"
    elif change == "extra":
        rows[0]["raw"] = "data"
    elif change == "credit":
        data["input_nanodollars"] = 0
    with pytest.raises(ValueError):
        asyncio.run(report(data))
