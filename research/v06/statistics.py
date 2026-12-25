"""Paired decision rules for the separately frozen candidate. No operational dependencies."""

from collections import Counter

from research.v05.public import ensure
from research.v05.statistics import (
    RESAMPLES,
    break_even,
    clustered,
    counts,
    distribution,
    gate,
    pairs,
    strata,
)


def compare(items, left, right, field, k, n=RESAMPLES):
    values = pairs(items, left, right)
    values.update(
        cluster=clustered(items, left, right, field, k, n),
        item=clustered(items, left, right, "i", k, n),
    )
    if any(x["arms"][left]["possible"] > 1 or x["arms"][right]["possible"] > 1 for x in items):
        values["binary"] = clustered(items, left, right, field, k, n, binary=True)
    return values


def summary(items, prior, controls, *, field="d", integrity=True, n=RESAMPLES):
    ensure(items and prior == "v05" and controls)
    methods = tuple(items[0]["arms"])
    ensure({"intact", prior, *controls} <= set(methods))
    scores = counts(items, methods)
    for arm, m in scores.items():
        rows = [x["arms"][arm] for x in items]
        for row in rows:
            ensure(row["score_nano"] == row["score_input"] * 21 and row["held_nano"] >= 0)
            ensure(row["reader_nano"] == row.get("remote_reader_input", 0) * 21)
            ensure(row["earned"] is None or row["status"] == "graded")
        for key in (
            "cached_nano",
            "warm_nano",
            "host_ns",
            "warm_ns",
            "adapter_ns",
            "base_input",
            "judgment_input",
            "judgment_calls",
            "fetch_bytes",
            "displaced",
            "forced_nano",
            "verification_ns",
            "idle_ns",
            "mlx_peak",
        ):
            values = [r[key] for r in rows if r.get(key) is not None]
            if values:
                m[key] = distribution(values)
        if all("confident" in r for r in rows):
            flagged = [r for r in rows if r["confident"] and r["earned"] is not None]
            errors = sum(not r["earned"] for r in flagged)
            m["confidence"] = dict(
                high=len(flagged),
                errors=errors,
                per_assigned=errors / len(rows),
                per_high=errors / len(flagged) if flagged else None,
            )
        if any("gate" in r for r in rows):
            m["support"] = dict(Counter(r.get("gate", "unavailable") for r in rows))
            m["forced"] = sum(r.get("forced") or 0 for r in rows)
            m["supported_wrong"] = sum(
                r.get("gate") == "estimated_supported" and r.get("forced") == 0 for r in rows
            )
            m["unnecessarily_withheld"] = sum(
                r.get("gate") != "estimated_supported" and r.get("forced") == 1 for r in rows
            )
    k = len(methods) - 1
    comparisons = {}
    for arm in methods:
        if arm == "intact":
            continue
        values = compare(items, "intact", arm, field, k, n)
        a, b = scores["intact"], scores[arm]
        values["break_even"] = break_even(a, b)
        comparisons[arm] = values
    eligible = [x for x in controls if scores[x]["observed"]]
    best = (
        min(eligible, key=lambda x: (-scores[x]["quality"], scores[x]["total_nano"], x))
        if eligible
        else None
    )
    for name in controls:
        comparisons[name]["decision"] = gate(
            scores["intact"], scores[name], comparisons[name], comparisons[prior], integrity
        )
    needed = {best} if best is not None else set()
    if "full" in controls:
        needed.add("full")
        # A positive full-context comparison cannot bypass the simple selector control.
        other = [k for k in eligible if k != "full"]
        if other:
            needed.add(
                min(other, key=lambda k: (-scores[k]["quality"], scores[k]["total_nano"], k))
            )
    numerical = bool(needed and all(comparisons[x]["decision"]["passed"] for x in needed))
    return dict(
        arms=scores,
        pairs=comparisons,
        strongest=best,
        numerical_gate=numerical,
        integrity=integrity,
        strata={f: strata(items, f, methods) for f in ("d", "l")},
    )


def ablation(items, levels, *, n=RESAMPLES):
    methods = tuple(items[0]["arms"])
    scores = counts(items, methods)
    pairs_to_test = [
        ("intact", "v05"),
        ("fine", "intact"),
        ("joint", "intact"),
        ("check", "intact"),
        ("recover", "check"),
        ("recover", "intact"),
        ("combined", "joint"),
        ("combined", "recover"),
    ]
    result = {}
    for u, v in pairs_to_test:
        r = compare(items, u, v, "d", len(pairs_to_test), n)
        r["delta_nano"] = scores[u]["total_nano"] - scores[v]["total_nano"]
        r["break_even"] = break_even(scores[u], scores[v])
        result[f"{u}_{v}"] = r
    reference = scores["intact"]["per_accepted_usd"]
    candidates = [
        k
        for k in levels
        if scores[k]["accepted"]
        and reference is not None
        and scores[k]["per_accepted_usd"] <= 1.25 * reference
    ]
    best = (
        min(
            candidates,
            key=lambda x: (-scores[x]["quality"], scores[x]["per_accepted_usd"], levels.index(x)),
        )
        if candidates
        else None
    )
    regressions = {}
    for group in ("win", "loss", "other"):

        def classify(it):
            left = bool(it["arms"]["v05"]["earned"])
            right = bool(it["arms"]["bm25"]["earned"])
            return "other" if left == right else "win" if left else "loss"

        panel = [it for it in items if classify(it) == group]
        ensure(len(panel) == dict(win=82, loss=47, other=374)[group])
        regressions[group] = dict(
            n=len(panel),
            successes={k: sum(it["arms"][k]["earned"] or 0 for it in panel) for k in methods},
        )
    return dict(contrasts=result, economic_choice=best, regressions=regressions)


def cost_floor(arm, reference):
    """Necessary reduction at fixed reader use, and the bound with perfect free reading."""
    unit = reference["per_accepted_usd"]
    fixed = arm["score_nano"]["total"]
    reader = arm["reader_nano"]["total"]
    if unit is None or fixed <= 0:
        return None
    room = unit * 1.25 * arm["accepted"] * 1e9 - reader
    return dict(
        max_scoring_nano=room,
        required_cut=max(0, 1 - room / fixed),
        optimistic_usd=fixed / arm["assigned"] / 1e9,
    )
