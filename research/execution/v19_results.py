"""Paired scheduling evaluation. All signs describe worker relative to inline."""

import json
import random
from collections import defaultdict
from dataclasses import asdict
from statistics import median

from ..provenance import DATA
from .analysis import accounting, latency, percentile, responses
from .journal import check
from .v19 import ARMS, TOPICS, design, prepare


def compare(pairs, aggregate):
    check(set(pairs) == set(range(48)))
    clusters = defaultdict(list)
    for i, row in pairs.items():
        clusters[TOPICS[i // 4]].append(row)

    def change(groups):
        base, new = zip(*(p for group in groups for p in group), strict=True)
        return 100 * (1 - aggregate(new) / aggregate(base))

    rng = random.Random(42)
    values = list(clusters.values())
    draws = sorted(change(rng.choices(values, k=len(values))) for _ in range(10000))
    return dict(
        reduction_pct=change(values),
        wins=sum(y < x for x, y in pairs.values()),
        losses=sum(y > x for x, y in pairs.values()),
        ties=sum(y == x for x, y in pairs.values()),
        interval_pct=[percentile(draws, x) for x in (2.5, 97.5)],
        leave_out_pct={k: change([v for t, v in clusters.items() if k != t]) for k in clusters},
    )


def analyze(record):
    spec, reqs, _ = prepare()
    check(record["definition"] == asdict(spec))
    responses(reqs, record)
    idx = {r["index"]: r for r in record["attempts"]}
    groups = list(design())
    blocks = defaultdict(dict)
    for n, (i, a, elapsed, delay, *order) in enumerate(record.get("timings", [])):
        g = groups[n]
        check(
            i == g.block
            and a == ARMS.index(g.arm)
            and sorted(order) == list(range(4))
            and elapsed > 0
            and delay >= 0
        )
        check(all("result" in idx[4 * n + j] for j in range(4)))
        blocks[g.arm][i] = (elapsed, delay, order)
    arms = {}
    for name in ARMS:
        rows = [v for i, v in idx.items() if groups[i // 4].arm == name]
        observed = [r["result"] for r in rows if "result" in r]
        elapsed = [e[0] for e in blocks[name].values()]
        stats = {
            k: latency([r[k] for r in observed]) for k in ("attempt_ns", "exchange_ns", "wire_ns")
        }
        arms[name] = dict(
            **stats,
            totals=accounting(rows),
            blocks=len(elapsed),
            delay_ns=latency([e[1] for e in blocks[name].values()]),
            changed_order=sum(e[2] != list(range(4)) for e in blocks[name].values()),
            wall_ns=sum(elapsed),
            throughput=4e9 * len(elapsed) / sum(elapsed) if elapsed else None,
        )
    result = dict(
        complete=record["complete"],
        totals=accounting(record["attempts"]),
        arms=arms,
        pooled=latency([e["result"]["attempt_ns"] for e in idx.values() if "result" in e]),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        retain=False,
    )
    if record["complete"]:
        for label, index, method in [("delay", 1, median), ("wall", 0, sum)]:
            result[label] = compare(
                {i: tuple(blocks[a][i][index] for a in ARMS) for i in range(48)}, method
            )
        delay = result["delay"]
        tail = arms["worker"]["attempt_ns"]["p95"] / arms["inline"]["attempt_ns"]["p95"]
        result["retain"] = (
            delay["reduction_pct"] >= 50
            and delay["interval_pct"][0] > 0
            and min(delay["leave_out_pct"].values()) >= 0
            and result["wall"]["reduction_pct"] >= -10
            and tail <= 1.15
        )
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v19-measured.json").read_bytes())),
            separators=(",", ":"),
            sort_keys=True,
            allow_nan=False,
        )
    )
