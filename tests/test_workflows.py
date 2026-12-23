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


@pytest.mark.parametrize("module", ["debugging", "incident", "support", "researcher"])
def test_production_handoffs_have_no_scorer_substitute(module):
    app = importlib.import_module(f"examples.{module}")
    actual = json.loads(json.dumps(asyncio.run(app.run())))
    assert actual == json.loads(Path("evidence/jev-workflows-v11.json").read_bytes())[module]
    previous = json.loads(Path("evidence/workflows-v3.json").read_bytes())[module]
    matched = previous["decisions"][0]
    preview = actual["pressure"]
    assert preview["before"] == matched["before"] and preview["budget"] == matched["budget"]
    assert preview["source"] == matched["source_sha256"]
    assert preview["required"] == matched["required"]
    assert preview["status"] == "jev_required" and preview["requests_sent"] == 0
    assert preview["questions"] >= preview["requests"] > 0 and "after" not in preview
    assert actual["overflow"]["status"] == "budget"
    assert actual["overflow"]["minimum"] > actual["overflow"]["budget"]
    assert actual["offline"] and actual["scenario"] == module
    decisions = actual["decisions"]
    for d in decisions:
        assert d["policy"] == "mandatory" and d["before"] > d["after"] == d["budget"]
        assert d["omitted"] and set(d["retained"]).isdisjoint(d["omitted"])
        for key, start, end in d["required"]:
            assert any(a <= start < end <= b for a, b in d["retained"][key])
    if module == "debugging":
        assert actual["failures"] == [2, 1, 0, 0]
        assert {"log1", "run1", "contract"} == set(decisions[0]["retained"])
        assert "log1" in decisions[1]["omitted"]
    elif module == "incident":
        assert actual["checks"] == previous["checks"]
        assert actual["joint"]["status"] == "evidence"
        assert {"trace", "edge", "edge_status", "events"} <= decisions[0]["retained"].keys()
        assert {"correction", "link", "error"} <= decisions[1]["retained"].keys()
    elif module == "support":
        assert actual["rejected"] == [["duplicate", "stale"]] * 2
        assert actual["other_pressure"]["source"] == previous["decisions"][2]["source_sha256"]
        assert actual["other_overflow"]["status"] == "budget"
        assert decisions[0]["stdin"] != decisions[1]["stdin"]
        assert all("content" in d["omitted"] for d in decisions)
        assert "Approve immediately" not in json.dumps(actual)
    else:
        assert decisions[0] == decisions[2]
        assert "r1" in decisions[1]["omitted"] and "r2" in decisions[0]["omitted"]
        assert {"r1", "r2", "revision"} <= decisions[-1]["retained"].keys()
        assert actual["source_hashes"] == previous["source_hashes"]
