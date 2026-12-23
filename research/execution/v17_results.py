"""Validate the locked causal contrasts and classify real numeric discrepancies."""

import json
import random
from collections import defaultdict
from dataclasses import asdict
from statistics import median

from ..provenance import DATA
from .analysis import accounting, latency, percentile
from .journal import binding, check
from .precision import analyze as precision
from .v17 import ARMS, SETTINGS, acceptable, design, prepare

PAIRS = (("reuse4", "reuse1"), ("fresh4", "fresh1"), ("reuse1", "fresh1"), ("reuse4", "fresh4"))


def contrast(items):
    # Each input item is the two wall times for one group of four calls.
    check(set(items) == set(range(32)))
    clusters = defaultdict(list)
    for i, pair in items.items():
        clusters[SETTINGS[i // 4]].append(pair)
    costs = {k: (sum(a for a, _ in v), sum(b for _, b in v)) for k, v in clusters.items()}

    def delta(cells):
        a, b = map(sum, zip(*cells, strict=True))
        return 100 * (1 - a / b)

    things = list(costs.values())
    rng = random.Random(42)
    draws = sorted(delta(rng.choices(things, k=8)) for _ in range(10000))
    leave = {k: delta([x for name, x in costs.items() if name != k]) for k in costs}
    return dict(
        faster=sum(a < b for a, b in items.values()),
        slower=sum(a > b for a, b in items.values()),
        ties=sum(a == b for a, b in items.values()),
        median_ratio=median(a / b for a, b in items.values()),
        aggregate_ratio=1 - delta(things) / 100,
        aggregate_saving_pct=delta(things),
        marginal95_pct=[percentile(draws, p) for p in (2.5, 97.5)],
        adjusted_pct=[percentile(draws, p) for p in (0.625, 99.375)],
        leave_out_pct=leave,
    )


def analyze(record):
    spec, requests, _ = prepare()
    check(asdict(spec) == record["definition"])
    entries = record["attempts"]
    indexed = {x["index"]: x for x in entries}
    check(len(indexed) == len(entries) and len(entries) <= 512)
    for i, e in indexed.items():
        check(0 <= i < 512 and binding(requests[i]) == (e["body"], e["digest"], e["count"]))
    valid = [i for i in sorted(indexed) if "result" in indexed[i]]
    check(
        all(acceptable(indexed[i]["result"]["diagnostic"]) for i in valid) or not record["complete"]
    )
    series = precision({**record, "attempts": [indexed[i] for i in sorted(indexed)]}, requests)
    design_order = list(design())
    by_arm = defaultdict(list)
    elapsed = defaultdict(dict)
    drift = defaultdict(list)
    out_of_order = defaultdict(int)
    for j, row in enumerate(design_order):
        by_arm[row.arm].extend(indexed[i] for i in range(j * 4, j * 4 + 4) if i in indexed)
    measurements = record.get("timings", [])
    check(len(measurements) <= 128)
    for j, (block, arm, wall, delay, peak, *order) in enumerate(measurements):
        row = design_order[j]
        check((block, ARMS[arm]) == (row.block, row.arm) and sorted(order) == list(range(4)))
        check(0 < wall <= spec.duration * 10**9 and delay >= 0 and peak == int(row.arm[-1]))
        check(all(i in valid for i in range(4 * j, 4 * j + 4)))
        elapsed[row.arm][block] = wall
        drift[row.arm].append(delay)
        out_of_order[row.arm] += order != list(range(4))
    arms = {}
    for arm in ARMS:
        attempts = by_arm[arm]
        results = [e["result"] for e in attempts if "result" in e]
        times = list(elapsed[arm].values())
        usage = accounting(attempts)
        usage["questions"] = sum(r["count"] for r in attempts if "result" in r)
        arms[arm] = dict(
            usage=usage,
            block_count=len(times),
            wall_ns=sum(times),
            completed_per_second=4e9 * len(times) / sum(times) if times else None,
            out_of_order=out_of_order[arm],
            max_delay_ns=latency(drift[arm], small=True),
            setup_ns=latency([r["tls_ns"] for r in results if r["connected"]], small=True),
            **{
                k: latency([r[k] for r in results])
                for k in ("wire_ns", "exchange_ns", "attempt_ns")
            },
        )
    estimates = {}
    if record["complete"]:
        check(len(measurements) == 128 and len(valid) == 512)
        for a, b in PAIRS:
            impact = contrast({i: (elapsed[a][i], elapsed[b][i]) for i in range(32)})
            ratio = arms[a]["attempt_ns"]["median"] / arms[b]["attempt_ns"]["median"]
            impact["attempt_ratio"] = ratio
            impact["qualifies"] = (
                impact["aggregate_saving_pct"] >= 15
                and impact["adjusted_pct"][0] > 0
                and min(impact["leave_out_pct"].values()) >= 0
                and ratio <= 2
            )
            estimates[f"{a}_vs_{b}"] = impact
    return dict(
        precision=series,
        arms=arms,
        paired=estimates,
        complete=record["complete"],
        peak_bytes=record.get("peak_bytes"),
        elapsed_ns=record.get("elapsed_ns"),
        overall_per_second=512e9 / record["elapsed_ns"] if record["complete"] else None,
        pooled_attempt_ns=latency([indexed[i]["result"]["attempt_ns"] for i in valid]),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v17-measured.json").read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
