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
