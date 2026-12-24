"""Retrospective numerical audit. Never constructs a selection or changes a grade."""

import json
from collections import Counter
from itertools import product
from pathlib import Path

from ..provenance import DATA
from .journal import check, sha
from .precision import assess

VERSIONS = (14, 15, 16, 17, 18, 19, 20, 23)


def numeric(row):
    if "result" in row and "answers" in row["result"]:
        return row["result"]["answers"]
    raw = row.get("result", row.get("observation"))
    cells = raw["diagnostic"]["cells"]
    return [[c["score"], c["confidence"], *c["probabilities"]] for c in cells]


def audit(values):
    score, confidence, *probs = values
    check(
        len(probs) == 4
        and all(0 <= x <= 1 for x in probs)
        and 0 <= score <= 3
        and 0 <= confidence <= 1
    )
    check(all(round(x * 100) / 100 == x for x in [score, *probs]))
    n = [round(p * 200) for p in probs]
    check(sum(n) == 200)
    levels = [i for i, x in enumerate(n) if x == max(n)]
    conf = min(
        abs(max(0, 1 - sum(p * abs(j - i) for j, p in enumerate(probs))) - confidence)
        for i in levels
    )
    fits = assess(dict(probabilities=probs, score=score))
    nominal = sum(i * p for i, p in enumerate(probs))
    allowance = 0
    if not fits["nearest"] and max(n) < 200:
        # An independent grid oracle for the extrema. The other three
        # components have box constraints with integral vertices.
        for peak in levels:
            bins = [
                range(max(0, x - 1), min(200, x + 1) + 1) if i != peak else (0,)
                for i, x in enumerate(n)
            ]
            means = [
                sum(j * x for j, x in enumerate(c)) + peak * (200 - sum(c))
                for c in product(*bins)
                if sum(c) <= 200
            ]
            target = round(score * 200)
            allowance += min(means) <= target + 1 and max(means) >= target - 1
    precise = conf <= 0.005000000001
    return dict(
        **fits,
        tied=len(levels) > 1,
        confidence=precise,
        v23=fits["nearest"] or (len(levels) == 1 and allowance == 1),
        certified=fits["nearest"] or (allowance == 1 and len(levels) < 4 and precise),
        error=round(abs(nominal - score), 8),
        conf_error=round(conf, 8),
    )


def analyze(data):
    records = data["attempts"]
    totals = Counter()
    rejected = Counter()
    exceptions = []
    for r in records:
        cells = [audit(row) for row in numeric(r)]
        check(len(cells) == r["count"])
        totals.update(questions=len(cells), tied=sum(c["tied"] for c in cells))
        for k in ("legacy", "nearest", "residual", "v23", "certified", "confidence"):
            totals[k] += sum(not c[k] for c in cells)
            rejected[k] += any(not c[k] for c in cells)
        for i, c in enumerate(cells):
            if not c["nearest"] or not c["certified"]:
                exceptions.append(dict(index=r["index"], slot=i, **c))
        for k in ("error", "conf_error"):
            totals["max_" + k] = max(totals["max_" + k], max(c[k] for c in cells))
    return dict(
        requests=len(records),
        disagreements=dict(totals),
        affected_requests=dict(rejected),
        exceptions=exceptions,
    )


def main():
    studies = {}
    for v in VERSIONS:
        raw = (DATA / f"jev-v{v}-measured.json").read_bytes()
        studies[str(v)] = dict(sha=sha(raw), **analyze(json.loads(raw)))
    return dict(
        study="jev-quantization-audit-v26",
        protocol=sha((DATA / "jev-v26-plan.json").read_bytes()),
        script=sha(Path(__file__).read_bytes()),
        requests_sent=0,
        studies=studies,
    )


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, separators=(",", ":"), allow_nan=False))
