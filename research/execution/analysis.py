"""Offline paired estimates and receipt reconstruction. No transport or account access."""

import math
import random
from collections import Counter, defaultdict
from statistics import mean, median

from .journal import MAX_CHARGE, RATE, binding, check
from .records import measured_reply


def percentile(values, pct):
    return sorted(values)[math.ceil(len(values) * pct / 100) - 1]


def latency(times, *, small=False):
    if not times:
        return None
    data = dict(
        n=len(times), mean=mean(times), median=median(times), low=min(times), high=max(times)
    )
    if not small and len(times) >= 40:
        data["p95"] = percentile(times, 95)
    if not small and len(times) >= 300:
        data["p99"] = percentile(times, 99)
    return data


def paired(rows, control, *, comparisons=4):
    """Paired success indicators. Unknown treatment outcomes contribute [0,1]."""
    clusters = defaultdict(list)
    counts = Counter()
    for row in rows:
        a, b = row["success"], row["baseline"][control]["outcome"] == "hit"
        check(a is None or type(a) is bool)
        clusters[row["domain"]].append((a, b))
        counts[
            "missing"
            if a is None
            else "both"
            if a and b
            else "win"
            if a
            else "loss"
            if b
            else "neither"
        ] += 1
    check(len(clusters) > 1)

    # Integer totals avoid conditioning a resample on observed outcomes.
    def aggregate(pairs):
        n = len(pairs)
        low = sum(int(bool(x)) - y for x, y in pairs)
        return (n, low, low + sum(x is None for x, _ in pairs))

    def effect(groups):
        n, a, b = map(sum, zip(*groups, strict=True))
        return (100 * a / n, 100 * b / n)

    groups = {k: aggregate(v) for k, v in clusters.items()}
    leave = {k: effect([v for t, v in groups.items() if t != k]) for k in groups}
    values = list(groups.values())
    rng = random.Random(42)
    lows, highs = zip(
        *(effect(rng.choices(values, k=len(values))) for _ in range(10000)), strict=True
    )

    def interval(alpha):
        return [percentile(lows, alpha / 2), percentile(highs, 100 - alpha / 2)]

    wins, losses = counts["win"], counts["loss"]
    base = sum(b for pairs in clusters.values() for _, b in pairs)
    lower, upper = effect(values)
    complete = len(rows) - counts["missing"]
    return dict(
        assigned=len(rows),
        completed=complete,
        baseline=base,
        wins=wins,
        losses=losses,
        both=counts["both"],
        neither=counts["neither"],
        missing=counts["missing"],
        observed_delta_pp=100 * (wins - losses) / complete if complete else None,
        bounds_pp=[lower, upper],
        relative_bounds_pct=[x * len(rows) / base for x in (lower, upper)] if base else None,
        marginal95_pp=interval(5),
        adjusted_pp=interval(5 / comparisons),
        leave_out_pp=leave,
    )


def accounting(records):
    valid = [r["result"] for r in records if "result" in r]
    billed = [
        *valid,
        *(
            r["observation"]["verified_usage"]
            for r in records
            if "verified_usage" in r.get("observation", {})
        ),
    ]
    inputs = sum(x["input_tokens"] for x in billed)
    return dict(
        reserved=len(records),
        started=sum(r["started"] for r in records),
        settled=len(billed),
        unresolved=len(records) - len(billed),
        failures=dict(
            Counter(r.get("failure", "interrupted") for r in records if "result" not in r)
        ),
        input_tokens=inputs,
        output_tokens=sum(x["output_tokens"] for x in billed),
        cost_nano=inputs * RATE,
        liability_nano=(len(records) - len(billed)) * MAX_CHARGE,
        connections=sum(x["connected"] for x in valid),
        questions=sum(len(x.get("answers", ())) for x in valid),
    )


def responses(requests, study):
    """Index complete outcomes only. Partial or failed physical attempts stay visible."""
    records = study["attempts"]
    check(len(records) <= len(requests))
    result = {}
    seen = set()
    for entry in records:
        index = entry["index"]
        check(type(index) is int and 0 <= index < len(requests) and index not in seen)
        seen.add(index)
        req = requests[index]
        check(
            binding(req) == (entry["body"], entry["digest"], entry["count"])
            and type(entry["started"]) is bool
        )
        if "result" in entry:
            check("failure" not in entry and entry["started"] and req.digest not in result)
            result[req.digest] = measured_reply(req.digest, req.count, entry["result"])
    check(not study["complete"] or len(result) == len(requests))
    return result
