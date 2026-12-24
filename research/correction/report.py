"""Reaggregate the sanitized V64 record. No worker, original inputs or model access."""

import json
import math
import random
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]


def check(test, why="inconsistent comparison record"):
    if not test:
        raise ValueError(why)


def percentile(xs, p):
    return sorted(xs)[math.ceil(p * len(xs)) - 1]


def effect(families):
    """Two-sided descriptive intervals. Resample entire families at their original sizes."""
    check(len(families) > 1 and all(families))
    pairs = [pair for group in families for pair in group]
    check(
        all(type(x) is bool for pair in pairs for x in pair), "missing outcome, withhold comparison"
    )
    wins = sum(a and not b for a, b in pairs)
    losses = sum(b and not a for a, b in pairs)
    observations = [(sum(a - b for a, b in group), len(group)) for group in families]

    def pp(groups):
        return 100 * sum(x for x, _ in groups) / sum(n for _, n in groups)

    rng = random.Random(6403)
    draws = sorted(pp(rng.choices(observations, k=len(families))) for _ in range(10000))
    leave = [pp(observations[:i] + observations[i + 1 :]) for i in range(len(families))]
    return dict(
        pairs=len(pairs),
        families=len(families),
        wins=wins,
        losses=losses,
        delta_pp=pp(observations),
        ci95_pp=[draws[249], draws[9749]],
        leave_out_pp=[min(leave), max(leave)],
    )


def _quality(contract, data):
    arms = contract["arms"]
    projects = data["projects"]
    histories = data["v40"]
    bundles = data["v45"]
    check(len(histories) == 8 and len(bundles) == 14)
    check(len(projects) == len(data["graphs"]) == 12)
    check(all(set(s) == set(contract["validation_states"]) for s in projects))
    check(all(set(s) == set(contract["graph_states"]) for s in data["graphs"]))
    validation = {}
    for label in ("A0", *arms):
        entries = [row[label] for project in projects for row in project.values()]
        validation[label] = dict(
            correct=sum(r["correct"] for r in entries),
            outcomes=dict(Counter(r["status"] for r in entries)),
            unsafe=sum(not r["correct"] and r["status"] != "block" for r in entries),
            false_refusal=sum(not r["correct"] and r["status"] == "block" for r in entries),
            **{k: sum(r[k] for r in entries) for k in ("score_local", "after", "requests", "wire")},
        )
    validation_delta = effect(
        [
            [(row["A"]["correct"], row["A0"]["correct"]) for row in project.values()]
            for project in projects
        ]
    )
    all_states = [s for family in data["graphs"] for s in family.values()]
    check(
        all(
            [p["mode"] for p in s["probes"]] == ["coherent", "competing"] * 3 + ["tied"]
            for s in all_states
        )
    )
    probes = [p for s in all_states for p in s["probes"]]
    check(
        all(p["arms"]["T"] == p["arms"]["W"] == p["arms"]["T+"] == p["arms"]["W+"] for p in probes),
        "structural parity",
    )
    modes = {}
    for mode in contract["score_probes"]:
        eligible = [p for p in probes if p["mode"] == mode and p["valid"]]
        invalid = [p for p in probes if p["mode"] == mode and not p["valid"]]
        modes[mode] = dict(
            valid=len(eligible),
            invalid=len(invalid),
            arms={
                k: dict(
                    complete=sum(p["arms"][k]["complete"] for p in eligible),
                    adverse=sum(p["arms"][k]["adverse"] for p in eligible),
                    incomplete_issued=sum(
                        not p["arms"][k]["blocked"] and not p["arms"][k]["complete"]
                        for p in eligible
                    ),
                    false_refusal=sum(p["arms"][k]["blocked"] for p in eligible),
                    blocked=sum(p["arms"][k]["blocked"] for p in invalid),
                    invalid_issued=sum(not p["arms"][k]["blocked"] for p in invalid),
                    wrong_root_complete=sum(
                        p["arms"][k]["complete"] and not p["target"] for p in eligible
                    ),
                )
                for k in arms
            },
        )
    contrasts = {}
    for mode in contract["score_probes"]:
        contrasts[mode] = effect(
            [
                [
                    (p["arms"]["T"]["complete"], p["arms"]["A"]["complete"])
                    for s in family.values()
                    for p in s["probes"]
                    if p["valid"] and p["mode"] == mode
                ]
                for family in data["graphs"]
            ]
        )
    controls = {}
    for k in all_states[0]["controls"]:
        methods = [s["controls"][k] for s in all_states]
        controls[k] = dict(
            root=None if k == "full" else sum(m["root"] for m in methods),
            **{
                name: sum(m[name] for m in methods)
                for name in ("complete", "abstain", "adverse", "after")
            },
        )
    check(
        all(
            s["controls"]["known"]["complete"] == s["controls"]["full"]["complete"]
            for s in all_states
        )
    )
    valid_groups = [s for s in all_states if s["grouped"] is not None]
    traffic = {
        key: {
            metric: sum(s[key][metric] for s in valid_groups)
            for metric in ("requests", "questions", "wire", "score_local")
        }
        for key in ("joint", "grouped", "compact")
    }
    historical = dict(
        workflows={k: sum(s[k]["complete"] for s in histories) for k in ("A", "T", "W")},
        bundles={k: sum(s[k]["complete"] for s in bundles) for k in ("A", "T", "W")},
        roots={k: sum(s["roots"][k] for s in bundles) for k in bundles[0]["roots"]},
        same_grouped=sum(s["same_grouped"] for s in bundles),
        grouped_complete=sum(s["grouped_complete"] for s in bundles),
    )
    historical["root_pairs"] = {
        k: effect([[(s["roots"]["joint_root"], s["roots"][k])] for s in bundles])
        for k in ("tfidf", "bm25", "char3", "rrf")
    }
    return dict(
        validation=validation,
        validation_pairs=validation_delta,
        historical=historical,
        routes=modes,
        structural_pairs=contrasts,
        controls=controls,
        grouped_states=len(valid_groups),
        traffic=traffic,
    )


def _totals(rows):
    return {
        name: sum(r[name] for r in rows)
        for name in ("misses", "hits", "wire", "score_local", "after", "questions", "views")
    }


def _system(arm, runs):
    values = []
    by_case = []
    signature = None
    for run in runs:
        answer = run["answer"]
        check(answer["arm"] == arm and len(answer["small"]) == 12)
        small = []
        for trace in answer["small"]:
            rows = trace["rows"]
            check(
                len(rows) == 4 and rows[1]["packet"] == rows[3]["packet"] and rows[2]["hits"] == 0
            )
            small.extend(rows)
        wide = answer["wide"]["rows"]
        check(
            len(wide) == 2
            and all(r["before"] >= 1000000 and r["after"] <= 16384 and r["hits"] == 0 for r in wide)
        )
        check(all(r["after"] <= 670 for r in small))
        all_rows = small + wide
        for r in all_rows:
            check(sum(r["stage_ns"]) == r["wall_ns"] > 0 and r["cpu_ns"] > 0 and r["peak"] <= 4)
            check(0 <= r["requests"] <= 512 and r["requests"] == r["hits"] + r["misses"])
            check(len(r["queue_ns"]) == r["misses"] and r["wire"] <= 8 * 2**20)
        identity = [
            (r["source"], r["scope"], r["packet"], r["after"], r["misses"], r["score_local"])
            for r in all_rows
        ]
        if signature is not None:
            check(signature == identity, "non-repeatable requests or packets")
        signature = identity
        clocks = [r["wall_ns"] for r in small]
        queued = [ns for r in small for ns in r["queue_ns"]]
        setup = answer["setup_ns"]
        work = sum(r["wall_ns"] for r in all_rows)
        generation = (
            sum(t["generation_ns"] for t in answer["small"]) + answer["wide"]["generation_ns"]
        )
        values.append(
            dict(
                setup_ns=setup,
                small_median_ns=median(clocks),
                p95_ns=percentile(clocks, 0.95),
                small_queue_p95_ns=percentile(queued, 0.95),
                cpu_ns=sum(r["cpu_ns"] for r in all_rows),
                wide_switch_ns=wide[1]["wall_ns"],
                cold_ns=setup + work + generation,
                per_second=1e9 * len(all_rows) / work,
                including_audit_ns=run["wall_ns"],
                **{
                    k: sum(r["stage_ns"][i] for r in all_rows)
                    for i, k in enumerate(
                        ("prepare_ns", "plan_ns", "resolution_ns", "pack_ns", "verify_ns")
                    )
                },
            )
        )
        by_case.append((_totals(small), _totals(wide), wide[1]["before"], wide[1]["misses"]))
    check(len(runs) == 5 and all(x == by_case[0] for x in by_case))
    small, wide, source, switch = by_case[0]
    timing = {k: median(v[k] for v in values) for k in values[0]}
    return dict(
        small=small,
        wide=wide,
        switch=switch,
        source=source,
        floor_ms=max(switch - 1, 0) * 160,
        timing=timing,
        peak_rss=max(r["rss"] for r in runs),
        repeats=values,
    ), signature


def summarize(contract, record):
    jobs = record["jobs"]
    check(
        len(jobs) == 26
        and jobs[0]["job"] == "quality"
        and record["provider_requests"] == record["spend_nano"] == 0
    )
    check(0 < record["elapsed_ns"] < contract["limits"]["seconds"] * 10**9)
    check(all(0 < r["rss"] < contract["limits"]["peak_rss"] for r in jobs))
    arms = contract["arms"]
    check(
        [r["job"] for r in jobs[1:]] == [f"{i}:{k}" for i in range(5) for k in arms[i:] + arms[:i]]
    )
    quality = _quality(contract, jobs[0]["answer"])
    systems = {}
    identities = {}
    for name in arms:
        systems[name], identities[name] = _system(
            name, [j for j in jobs[1:] if j["answer"]["arm"] == name]
        )
    check(
        identities["A"] == identities["T"] == identities["W"]
        and identities["T+"] == identities["W+"],
        "cross-engine parity",
    )
    check(
        [r[0:1] + r[2:4] for r in identities["T"]] == [r[0:1] + r[2:4] for r in identities["T+"]],
        "changed tie packets",
    )
    gates = contract["gates"]
    mechanical = all(
        quality["validation"][k]["correct"] == gates["validation_correct"] for k in arms
    )
    structural = (
        mechanical
        and all(
            s["losses"] <= gates["valid_route_losses"] for s in quality["structural_pairs"].values()
        )
        and quality["structural_pairs"]["competing"]["delta_pp"] >= gates["competing_gain_pp"]
        and all(v["arms"]["T"]["invalid_issued"] == 0 for v in quality["routes"].values())
        and quality["historical"]["workflows"]["T"] == quality["historical"]["workflows"]["A"]
    )
    contrasts = {}
    for b, k in [("T", "W"), ("T", "T+"), ("W", "W+"), ("T+", "W+")]:
        x, y = systems[b], systems[k]
        ratios = {m: y["timing"][m] / x["timing"][m] for m in ("p95_ns", "cold_ns")}
        ratios.update(
            rss=y["peak_rss"] / x["peak_rss"],
            score=y["small"]["score_local"] / x["small"]["score_local"],
            switch=y["switch"] / x["switch"],
        )
        rewrite = k.removesuffix("+") == "W" and b.startswith("T")
        if rewrite:
            passed = (
                structural
                and max(ratios["p95_ns"], ratios["cold_ns"]) <= gates["rewrite_latency_ratio"]
                and ratios["rss"] <= gates["rewrite_memory_ratio"]
            )
        else:
            passed = (
                structural
                and ratios["score"] <= gates["score_ratio"]
                and ratios["switch"] <= gates["switch_ratio"]
                and max(ratios[m] for m in ("p95_ns", "cold_ns", "rss")) <= gates["max_regression"]
            )
        contrasts[k + " vs " + b] = dict(ratios=ratios, passed=passed)
    return dict(
        quality=quality,
        systems=systems,
        contrasts=contrasts,
        structural=structural,
        mechanical=mechanical,
    )


def check_record():
    path = ROOT / "evidence"

    def get(suffix):
        return json.loads((path / f"jev-v64-{suffix}.json").read_bytes())

    check(summarize(get("contract"), get("record")) == get("analysis"))
    print("V64 numeric reduction and matched gates verified")


if __name__ == "__main__":
    check_record()
