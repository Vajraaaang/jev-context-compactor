"""Stage-specific replay, disclosure and paired estimates for V29 and V30."""

import json
import sys
from collections import Counter

from ..provenance import DATA
from . import actions, v29, v30
from .analysis import accounting, latency
from .journal import RATE, check
from .v29 import ARMS, MATCHED, SCENARIOS


def subsets(rows):
    yield "all", rows
    yield "updated", [x for x in rows if x["scenario"] in SCENARIOS[:2]]
    yield "unchanged", [x for x in rows if x["scenario"] in SCENARIOS[2:]]
    for scenario in SCENARIOS:
        yield scenario, [x for x in rows if x["scenario"] == scenario]


def contrasts(rows, count=4):
    return {k: actions.contrast(rows, k, primary="joint", comparisons=count) for k in MATCHED}


def passed(c, delta):
    return (
        not c["missing"]
        and c["bounds_pp"][0] >= delta
        and c["adjusted_pp"][0] > 0
        and min(lo for lo, _ in c["leave_out_pp"].values()) >= 0
    )


def stats(record):
    return dict(
        complete=record["complete"],
        usage=accounting(record["attempts"]),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        attempt_ns=latency(
            [r["result"]["attempt_ns"] for r in record["attempts"] if "result" in r]
        ),
    )


def evidence():
    record, rows, _ = v30.packets()
    for row in rows:
        for method in ARMS:
            cell = row["arms"].setdefault(method, {})
            cell["correct"] = cell["outcome"] == "hit" if "outcome" in cell else None
    estimates = contrasts(rows)
    report = {}
    for name, group in subsets(rows):
        report[name] = {}
        for method in ARMS:
            valid = [r["arms"][method] for r in group if r["arms"][method]["correct"] is not None]
            report[name][method] = dict(
                assigned=len(group),
                observed=len(valid),
                complete=sum(x["correct"] for x in valid),
                packed=sum(x["after"] for x in valid),
                prior_or_misleading_arrival=sum(any(x["risk"][:2]) or x["risk"][3] for x in valid),
                injected=sum(x["risk"][2] for x in valid),
                score_input=sum(x["score_input"] for x in valid),
            )
    subset = dict(subsets(rows))
    primary = actions.contrast(subset["updated"], "split", primary="joint", comparisons=1)
    unchanged = actions.contrast(subset["unchanged"], "split", primary="joint", comparisons=1)
    timing = {t[0]: t[1:] for t in record.get("timings", [])}
    arms = [a for unit in v29.releases() for _, a, _, _ in v29.layouts(unit)]
    if record["complete"]:
        check(set(timing) == set(range(288)))
    measured = {
        a: dict(
            compact_ns=latency([t[0] for k, t in timing.items() if arms[k] == a]),
            verify_ns=latency([t[1] for k, t in timing.items() if arms[k] == a]),
        )
        for a in ("joint", "split", "prefix")
    }
    return dict(
        **stats(record),
        primary=primary,
        unchanged=unchanged,
        summary=report,
        rows=rows,
        contrasts=estimates,
        arms=measured,
        transfer=record["complete"] and passed(primary, 10) and unchanged["bounds_pp"][0] >= -5,
    )


def reader():
    record = json.loads((DATA / "jev-v30-measured.json").read_bytes())
    answers = actions.decisions(record, v30.prepare)
    manifest = json.loads((DATA / "jev-v30-manifest.json").read_bytes())
    rows = []
    for prior, w in zip(
        manifest["rows"], (w for r in v29.releases() for w in r.changes), strict=True
    ):
        arms = {}
        for method, p in prior["arms"].items():
            choice, n = answers.get(p["reader"], (None, None))
            # Charge each policy once for the initial prefix, amortized over its four variants.
            prefix = prior["prefix_input"] if method in ("joint", "split") else 0
            arms[method] = dict(
                supported=p["outcome"] == "hit",
                choice=choice,
                correct=choice == w.action if choice else None,
                tokens=p["after"],
                score_input=p["score_input"],
                prefix_input=prefix,
                reader_input=n,
                total_nano=(p["score_input"] + n) * RATE if n is not None else None,
            )
        rows.append(
            dict(
                domain=prior["domain"],
                key=prior["key"],
                scenario=prior["scenario"],
                truth=w.action,
                arms=arms,
            )
        )
    estimates = contrasts(rows)
    summary = {}
    for name, group in subsets(rows):
        summary[name] = {}
        for method in ARMS:
            report = actions.per_arm(group, method)
            if name == "all":
                initial = sum(r["arms"][method]["prefix_input"] for r in group[::4])
                report["initial_score_input"] = initial
                if report["logical_nano"] is not None:
                    report["logical_nano"] += initial * RATE
                report["complete_workflows"] = sum(
                    all(x["arms"][method]["correct"] for x in group[i : i + 4])
                    for i in range(0, 128, 4)
                )
            report["confusion"] = dict(
                Counter(str(r["truth"]) + "/" + str(r["arms"][method]["choice"]) for r in group)
            )
            summary[name][method] = report
    totals = summary["all"]
    eligible = record["complete"] and all(
        passed(c, 5) and totals["joint"]["false_proceed"] <= totals[k]["false_proceed"]
        for k, c in estimates.items()
    )
    # Do not assign an economic win without measured marginal value of failures.
    return dict(
        **stats(record),
        rows=rows,
        summary=summary,
        contrasts=estimates,
        decision_gate=eligible,
        economic_advantage=None,
    )


if __name__ == "__main__":
    out = {"v29": evidence, "v30": reader}[sys.argv[1]]()
    print(json.dumps(out, sort_keys=True, separators=(",", ":"), allow_nan=False))
