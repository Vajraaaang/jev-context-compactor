"""Predeclared comparisons on the fourteen relationship interventions."""

import json
import sys

from . import actions, v45, v46
from .analysis import latency
from .audit import measurement
from .journal import RATE
from .linked_results import stats


def comparisons(rows):
    return {
        k: actions.contrast(rows, k, primary="bundle", comparisons=2) for k in ("joint", "join")
    }


def strata(rows):
    yield "all", rows
    for k in ("literal", "indirect"):
        yield k, [r for r in rows if r["variant"] == k]


def packets():
    record, rows, _ = v46.packets()
    for row in rows:
        for k in v45.METHODS:
            cell = row["arms"].setdefault(k, {})
            cell["correct"] = all(cell["hits"]) if "hits" in cell else None
    table = {}
    for label, group in strata(rows):
        table[label] = {}
        for k in v45.METHODS:
            ok = [r["arms"][k] for r in group if r["arms"][k]["correct"] is not None]
            table[label][k] = dict(
                assigned=len(group),
                observed=len(ok),
                complete=sum(t["correct"] for t in ok),
                hits=sum(sum(t["hits"]) for t in ok),
                score_input=sum(t["score_input"] for t in ok),
                local=sum(t["after"] for t in ok),
                attempt_ns=latency([t["attempt_ns"] for t in ok if t["attempt_ns"]]),
            )
    controls = comparisons(rows)
    both = table["all"]
    return dict(
        **stats(record),
        summary=table,
        rows=rows,
        contrasts=controls,
        advance=record["complete"]
        and all(not c["losses"] for c in controls.values())
        and 100 * both["bundle"]["score_input"] <= 85 * both["joint"]["score_input"],
    )


def reader():
    record = measurement(46)
    answers = actions.decisions(record, v46.prepare)
    _, evidence, _ = v46.packets()
    rows = []
    for (w, _), data in zip(v45.situations(), evidence, strict=True):
        arms = {}
        for k, c in data["arms"].items():
            choice, n = answers.get(c["reader"], (None, None))
            arms[k] = dict(
                reader=c["reader"],
                tokens=c["after"],
                supported=all(c["hits"]),
                choice=choice,
                correct=choice == w.action if choice else None,
                score_input=c["score_input"],
                reader_input=n,
                total_nano=(c["score_input"] + n) * RATE if n is not None else None,
            )
        rows.append(dict(domain=data["domain"], variant=data["variant"], truth=w.action, arms=arms))
    table = {name: {k: actions.per_arm(r, k) for k in v45.METHODS} for name, r in strata(rows)}
    contrasts = comparisons(rows)
    all_cases = table["all"]
    candidate = all_cases["bundle"]

    def economic(alternate):
        gain = candidate["correct"] - alternate["correct"]
        delta = candidate["logical_nano"] - alternate["logical_nano"]
        return dict(
            gain=gain,
            extra_nano=delta,
            nano_per_extra=delta / gain if gain > 0 else None,
            cheaper=bool(
                candidate["correct"]
                and alternate["correct"]
                and candidate["logical_nano"] * alternate["correct"]
                < alternate["logical_nano"] * candidate["correct"]
            ),
        )

    costs = (
        {k: economic(t) for k, t in all_cases.items() if k != "bundle"}
        if record["complete"]
        else {}
    )
    indirect = table["indirect"]["bundle"]
    return dict(
        **stats(record),
        rows=rows,
        summary=table,
        contrasts=contrasts,
        costs=costs,
        advance=record["complete"]
        and not contrasts["joint"]["losses"]
        and candidate["false_proceed"] <= all_cases["joint"]["false_proceed"]
        and 2 * indirect["supported_correct"] >= indirect["assigned"]
        and all(v["cheaper"] for v in costs.values()),
    )


if __name__ == "__main__":
    data = {"v45": packets, "v46": reader}[sys.argv[1]]()
    print(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
