"""Replay independent numeric wire checks without reusing any answer on another input."""

import json
from dataclasses import replace
from itertools import product

import pytest

from jev_compactor import JevError
from jev_compactor.jev import validate
from research.execution import v14, v15
from research.execution.records import measured_reply
from research.provenance import DATA


def observed():
    for name, mod in (("v14", v14), ("v15", v15)):
        requests = mod.prepare()[1]
        data = json.loads((DATA / f"jev-{name}-measured.json").read_bytes())
        for req, row in zip(requests, data["attempts"], strict=True):
            assert req.digest == row["digest"]
            stats = row["result"].copy()
            cells = stats.pop("diagnostic")["cells"]
            stats["answers"] = [[c["score"], c["confidence"], *c["probabilities"]] for c in cells]
            yield req, stats


def test_independent_wire_reports_preserve_each_score_exactly():
    count = 0
    for req, stats in observed():
        reply = measured_reply(req.digest, req.count, stats)
        receipt = validate(req, reply)
        assert receipt.scores == tuple(r[0] for r in stats["answers"])
        count += req.count
    assert count == 264


def test_impossible_distributions_are_still_rejected():
    req, stats = next(observed())
    reply = measured_reply(req.digest, req.count, stats)
    for vector, score in [
        ([0.99, 0.01, 0, 0], 0.05),
        ([1, 0, 0, 0], 0.03),
        ([0, 0, 0, 1], 2.97),
        ([0.25, 0.25, 0.25, 0.26], 1.51),
        ([0.25, 0.25, 0.25, 0.24], 1.49),
        ([0.25, 0.25, 0.25, 0.25], 1.515),
        ([0.5, 0.199, 0.201, 0.1], 0.91),
        ([0.25, 0.25, 0.25, 0.25], 1.53),
    ]:
        data = json.loads(reply.body)
        data["answers"]["q0"].update(probabilities=dict(enumerate(vector)), score=score)
        with pytest.raises(JevError):
            validate(req, replace(reply, body=json.dumps(data).encode()))


def test_closed_bin_extrema_match_exhaustive_vertex_grid():
    from jev_compactor.jev import _score_matches

    # Every vertex is integral at the 1/200 scale. Fractional points between
    # the extrema are possible because a simplex cut by a box is convex.
    for tenths in product(range(11), repeat=4):
        if sum(tenths) != 10:
            continue
        choices = [range(max(0, 20 * k - 1), min(200, 20 * k + 1) + 1) for k in tenths]
        values = [sum(i * n for i, n in enumerate(q)) for q in product(*choices) if sum(q) == 200]
        probabilities = [k / 10 for k in tenths]
        mean = sum(i * n for i, n in enumerate(tenths)) * 10
        for x in range(max(0, mean - 4), min(300, mean + 4) + 1):
            possible = min(values) <= 2 * x + 1 and max(values) >= 2 * x - 1
            assert _score_matches(probabilities, x / 100) == possible


def test_largest_cell_residual_never_rescores_the_rated_item():
    from jev_compactor.jev import _score_matches
    from research.execution.precision import feasible

    # Check compatibility of a numeric tuple. Never resolve a failed live decision.
    v16 = json.loads((DATA / "jev-v16-measured.json").read_bytes())
    case = v16["attempts"][-1]["observation"]["diagnostic"]["cells"][0]
    p, s = case["probabilities"], case["score"]
    assert not _score_matches(p, s)
    assert _score_matches(p, s, confidence=case["confidence"])
    assert feasible(p, s, residual=True)
    assert not _score_matches(p, s - 0.01, confidence=case["confidence"])
    assert not _score_matches([0.59, 0.195, 0.115, 0.10], s, confidence=case["confidence"])
    for name in ("v14", "v15", "v17"):
        record = json.loads((DATA / f"jev-{name}-measured.json").read_bytes())
        for r in record["attempts"]:
            for c in r["result"]["diagnostic"]["cells"]:
                assert _score_matches(c["probabilities"], c["score"], confidence=c["confidence"])


def test_normalized_feasibility_is_bounded_by_exhaustive_extrema():
    from jev_compactor.jev import _score_matches

    for v in product(range(11), repeat=4):
        if sum(v) != 10 or max(v) == 10:
            continue
        p = [n / 10 for n in v]
        mode = v.index(max(v))
        confidence = max(0, 1 - sum(x * abs(j - mode) for j, x in enumerate(p)))
        candidates = []
        for i, peak in enumerate(v):
            if peak != max(v):
                continue
            choices = [
                range(max(0, 20 * n - 1), min(200, 20 * n + 1) + 1) if j != i else (0,)
                for j, n in enumerate(v)
            ]
            cells = []
            for row in product(*choices):
                mass = 200 - sum(row)
                if 0 <= mass <= 200:
                    cells.append(sum(j * n for j, n in enumerate(row)) + i * mass)
            candidates.append((min(cells), max(cells)))
        for value in range(301):
            possible = (
                sum(lo <= 2 * value + 1 and hi >= 2 * value - 1 for lo, hi in candidates) == 1
            )
            assert _score_matches(p, value / 100, confidence=confidence) == (
                _score_matches(p, value / 100) or possible
            )


def test_all_retained_numeric_inputs_without_reopening_failed_studies():
    from jev_compactor.jev import _score_matches
    from research.execution.quantization import VERSIONS, numeric

    count = 0
    for v in VERSIONS:
        record = json.loads((DATA / f"jev-v{v}-measured.json").read_bytes())
        for row in record["attempts"]:
            for value, confidence, *p in numeric(row):
                count += 1
                assert _score_matches(p, value, confidence=confidence)
                if not _score_matches(p, value):
                    # An inconsistent confidence cannot justify a wider range.
                    assert not _score_matches(p, value, confidence=0.999)
    assert count == 13250
    assert not _score_matches([0.25] * 4, 1.53, confidence=0.0)
    assert not _score_matches([1, 0, 0, 0], 0.03, confidence=1.0)
