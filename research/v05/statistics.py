"""Seeded paired statistics on sanitized assignments, including missing outcomes."""

import math
import random
from collections import Counter, defaultdict
from statistics import mean, median

from research.v05.public import BOOTSTRAP, ensure

RESAMPLES = 10000
RATE = 21
NANO = 10**9


def divide(a, b):
    return a / b if b else None


def nearest(sorted_values, probability):
    return sorted_values[max(0, math.ceil(probability * len(sorted_values)) - 1)]


def distribution(values):
    if not values:
        return None
    raw = sorted(values)
    return dict(total=sum(raw), p50=median(raw), p95=nearest(raw, 0.95), peak=raw[-1])


def interval(values, k):
    if len(values) < 2:
        return None
    alpha = 0.05 / (2 * k)
    ordered = sorted(values)
    return [nearest(ordered, alpha), nearest(ordered, 1 - alpha)]


def quality(cell):
    """Full credit for binary tasks, upstream fractional credit for RULER."""
    if cell["earned"] is None:
        return None
    ensure(
        type(cell["earned"]) is int
        and type(cell["possible"]) is int
        and 0 <= cell["earned"] <= cell["possible"]
        and cell["possible"] > 0
    )
    return cell["earned"] / cell["possible"]


def summarize(cells):
    points = [quality(x) for x in cells]
    observed = [x for x in points if x is not None]
    accepted = observed.count(1)
    missing = len(cells) - len(observed)
    result = dict(
        assigned=len(cells),
        observed=len(observed),
        accepted=accepted,
        missing=missing,
        accuracy=accepted / len(cells),
        quality=math.fsum(observed) / len(cells),
        observed_quality=divide(math.fsum(observed), len(observed)),
        quality_bounds=[
            math.fsum(observed) / len(cells),
            (math.fsum(observed) + missing) / len(cells),
        ],
        statuses=dict(sorted(Counter(x["status"] for x in cells).items())),
    )
    for key in (
        "score_requests",
        "reader_requests",
        "score_input",
        "reader_input",
        "score_output",
        "reader_output",
        "remote_reader_input",
        "local_score",
        "local_reader",
        "score_nano",
        "reader_nano",
        "held_nano",
        "reader_local_out",
        "after",
        "wall_ns",
        "cpu_ns",
        "reader_wall_ns",
        "active_ns",
        "rss",
        "before",
        "wire",
        "trigger",
        "recovered",
        "repacked",
        "retained",
        "targets",
        "complete",
        "chain",
        "evidence",
        "file_hits",
        "files",
        "hunk_hits",
        "hunks",
        "steps",
        "tool_calls",
        "action_input",
        "action_output",
    ):
        values = [x[key] for x in cells if x.get(key) is not None]
        if values:
            result[key] = distribution(values)

    def volume(key):
        return sum(x.get(key) or 0 for x in cells)

    cost = sum(volume(k) for k in ("score_nano", "reader_nano", "held_nano"))
    result.update(
        total_nano=cost,
        per_accepted_usd=divide(cost, accepted * NANO),
        score_alpha=divide(volume("score_input"), volume("local_score")),
        reader_alpha=divide(volume("remote_reader_input"), volume("local_reader")),
        target_recall=divide(volume("retained"), volume("targets")),
        file_recall=divide(volume("file_hits"), volume("files")),
        hunk_recall=divide(volume("hunk_hits"), volume("hunks")),
    )
    return result


def counts(items, arms):
    ensure(len(items) > 0 and len({x["i"] for x in items}) == len(items))
    ensure(all(set(x["arms"]) == set(arms) for x in items))
    return {a: summarize([i["arms"][a] for i in items]) for a in arms}


def break_even(a, b):
    """Nonnegative reader input price per million at equal cost per full acceptance."""
    x, y = a["accepted"], b["accepted"]
    if not x or not y:
        return dict(direction="undefined", price=None)

    def vol(d, k):
        return d.get(k, {}).get("total", 0)

    fixed = y * (vol(a, "score_nano") + vol(a, "held_nano")) - x * (
        vol(b, "score_nano") + vol(b, "held_nano")
    )
    gain = x * vol(b, "reader_input") - y * vol(a, "reader_input")
    base = dict(fixed_nano=fixed, net_reader_tokens=gain)
    if gain == 0:
        return dict(**base, direction="all" if fixed <= 0 else "none", price=None)
    price = fixed / (gain * 1000)
    if price < 0:
        return dict(**base, direction="all" if gain > 0 else "none", price=None)
    return dict(**base, direction="minimum" if gain > 0 else "maximum", price=price)


def pair_terms(item, left, right, *, binary=False):
    a, b = (quality(item["arms"][k]) for k in (left, right))
    if binary:
        a, b = (None if x is None else float(x == 1) for x in (a, b))
    e = (a or 0) - (b or 0)
    return e, e - int(b is None), e + int(a is None)


def pairs(items, left, right):
    totals = Counter()
    for item in items:
        a, b = (quality(item["arms"][k]) for k in (left, right))
        totals["both" if a == b == 1 else "win" if a == 1 else "loss" if b == 1 else "neither"] += 1
        totals["missing_left"] += int(a is None)
        totals["missing_right"] += int(b is None)
        totals["missing_both"] += int(a is b is None)
    result = {
        k: totals[k]
        for k in ("both", "win", "loss", "neither", "missing_left", "missing_right", "missing_both")
    }
    ensure(sum(result[k] for k in ("both", "win", "loss", "neither")) == len(items))
    for field, binary in (("quality", False), ("success", True)):
        point, low, high = zip(
            *(pair_terms(it, left, right, binary=binary) for it in items), strict=True
        )
        result[field] = dict(delta=mean(point), adverse=[mean(low), mean(high)])
    return result


def clustered(items, left, right, field, k=3, n=RESAMPLES, *, binary=False):
    """Resample cluster IDs with replacement. Retain complete paired clusters and their sizes."""
    buckets = defaultdict(list)
    for row in items:
        buckets[row[field]].append(pair_terms(row, left, right, binary=binary))
    clusters = sorted(buckets)
    if len(clusters) < 2:
        return dict(clusters=len(clusters), ci=None, adverse_ci=None, leave_one_out=None)
    groups = [
        (len(buckets[c]), *(math.fsum(v) for v in zip(*buckets[c], strict=True))) for c in clusters
    ]
    count = len(items)
    total = math.fsum(g[1] for g in groups)
    loo = {str(c): (total - g[1]) / (count - g[0]) for c, g in zip(clusters, groups, strict=True)}
    rng = random.Random(BOOTSTRAP)
    estimates = []
    worst = []
    best = []
    draws = len(groups)
    for _ in range(n):
        sample = rng.choices(groups, k=draws)
        size = 0
        d = lo = hi = 0.0
        for g, x, y, z in sample:
            size += g
            d += x
            lo += y
            hi += z
        estimates.append(d / size)
        worst.append(lo / size)
        best.append(hi / size)
    return dict(
        clusters=draws,
        comparisons=k,
        replicates=n,
        ci=interval(estimates, k),
        adverse_ci=[interval(worst, k)[0], interval(best, k)[1]],
        leave_one_out=loo if field != "i" else None,
    )


def gate(a, b, estimate, engineering, integrity):
    left = a["per_accepted_usd"]
    right = b["per_accepted_usd"]
    ratio = left / right if left is not None and right is not None and right > 0 else None
    ci = estimate["cluster"]["adverse_ci"]
    lower = ci[0] if ci else None
    good = engineering["cluster"]["adverse_ci"]
    strong = bool(good and good[0] > 0)
    lift = estimate["quality"]["delta"] >= 0.03 and lower is not None and lower > 0
    cheap = lower is not None and lower >= -0.02
    quality_route = bool(lift and left is not None and right is not None and left <= 1.25 * right)
    cost_route = bool(cheap and ratio is not None and ratio <= 0.85)
    return dict(
        cost_ratio=ratio,
        break_even=break_even(a, b),
        quality_route=quality_route,
        cost_route=cost_route,
        clear_over_previous=strong,
        integrity=integrity,
        passed=bool(integrity and strong and (quality_route or cost_route)),
    )


def compare(
    items,
    arms,
    *,
    field="d",
    integrity,
    controls=("bm25", "suffix", "edges"),
    n=RESAMPLES,
    item_sensitivity=True,
):
    totals = counts(items, arms)
    ensure(set(controls) < set(arms) and {"v05", "v04"} <= set(arms))
    eligible = [k for k in controls if totals[k]["observed"]]
    strongest = (
        min(eligible, key=lambda k: (-totals[k]["quality"], totals[k]["total_nano"], k))
        if eligible
        else None
    )
    results = {}
    for arm in ("v04", *controls):
        k = 1 if arm == "v04" else len(controls)
        rec = pairs(items, "v05", arm)
        rec["cluster"] = clustered(items, "v05", arm, field, k, n)
        if item_sensitivity:
            rec["item"] = clustered(items, "v05", arm, "i", k, n)
        if any((r["arms"][key].get("possible") or 1) > 1 for r in items for key in ("v05", arm)):
            rec["all_targets"] = clustered(items, "v05", arm, field, k, n, binary=True)
        results[arm] = rec
    for arm in controls:
        results[arm]["decision"] = gate(
            totals["v05"], totals[arm], results[arm], results["v04"], integrity
        )
    return dict(
        arms=totals,
        pairs=results,
        strongest=strongest,
        passed=bool(strongest and results[strongest]["decision"]["passed"]),
    )


def strata(items, field, arms):
    buckets = defaultdict(list)
    for x in items:
        buckets[x[field]].append(x)
    return {
        str(key): dict(
            arms=counts(group, arms),
            pairs={arm: pairs(group, "v05", arm) for arm in arms if arm != "v05"},
        )
        for key, group in sorted(buckets.items())
    }
