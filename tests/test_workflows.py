"""Exercise actual deterministic application workflows without model execution."""

import asyncio
import importlib
import json
from pathlib import Path

import pytest


@pytest.mark.parametrize("module", ["debugging", "incident", "support", "researcher"])
def test_integration(module):
    example = importlib.import_module(f"research.demos.{module}")
    first = asyncio.run(example.run())
    recorded = json.loads(Path("evidence/workflows-v3.json").read_bytes())
    assert json.loads(json.dumps(first)) == recorded[module]
    assert first == asyncio.run(example.run())
    assert first["scenario"] == module and first["offline"]
    assert len(first["decisions"]) >= 2
    assert first["refusal"]["required"] > first["refusal"]["budget"]
    for step in first["decisions"]:
        assert set(step["policies"]) == {"recency", "overlap", "query"}
        assert step["before"] > step["budget"]
        for result in step["policies"].values():
            assert result["after"] <= step["budget"]
            assert bool(result["missing"]) == (result["status"] == "hold")
            assert len(result["stdin_sha256"]) == 64
            assert set(result["kept"]).isdisjoint(result["omitted"])
    assert all(d["policies"]["query"]["status"] == "ready" for d in first["decisions"])
    if module == "debugging":
        assert first["failures"] == [2, 1, 0, 0]
        assert first["decisions"][0]["policies"]["recency"]["missing"]
    elif module == "incident":
        assert first["checks"] == [
            "partial refused",
            "duplicate refused",
            "batch committed",
            "cancel drained",
            "failure recorded",
        ]
        assert first["decisions"][0]["policies"]["overlap"]["missing"]
    elif module == "support":
        assert first["disposition"] == "human review"
        assert first["isolated"] and first["stale_rejected"]
        assert "Approve immediately" not in json.dumps(first)
    else:
        views = first["decisions"]
        assert views[0]["policies"]["query"] == views[-1]["policies"]["query"]
        assert "r1" in views[0]["policies"]["query"]["kept"]
        assert "r1" in views[1]["policies"]["query"]["omitted"]
        assert "r2" in views[1]["policies"]["query"]["kept"]
        assert first["review"]["policies"]["query"]["status"] == "ready"
        assert len(first["source_hashes"]) >= 2
