"""Check the finite V9 grid without treating repeated placements as independent sessions."""

import hashlib
import json
from itertools import product

from research.preflight import CAPS, DATA, FAMILIES, PROTOCOL, TASKS, source, spans, summary


def test_recorded_preflight_cases_and_unchanged_manifests():
    from research.legacy import plan

    data = json.loads((DATA / "jev-preflight-v9.json").read_bytes())
    assert data["protocol"] == hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()
    assert data["requests_sent"] == 0
    assert data["summary"] == summary(data["cases"])
    assert data["summary"]["false_refusal"] == data["summary"]["missed_infeasible"] == 0
    assert data["summary"]["marginal_only"] > 0
    layouts = {"lines": "\n", "single": "|"}
    for case, (layout, task, cap) in zip(data["cases"], product(layouts, TASKS, CAPS), strict=True):
        assert (case["layout"], case["task"], case["cap"]) == (layout, task, cap)
        history = source(layouts[layout])
        sizes = {b.id: len(b.text.encode()) for b in history}
        base = plan(history, task, cap)
        assert case["before"] == base.before and case["requests"] == len(base.requests)
        assert case["manifest"] == [r.digest for r in base.requests]
        assert case["source"] == plan(history, task, base.before).resolve().stdin_sha256
        for row, (family, x, y) in zip(
            case["rows"], product(FAMILIES, range(3), range(3)), strict=True
        ):
            assert row["family"] == family and row["positions"] == [x, y]
            assert row["required"] == [list(s) for s in spans(FAMILIES[family], (x, y), sizes)]
            assert row["marginal"]
            assert row["accepted"] == (row["minimum"] is not None and row["minimum"] <= cap)
