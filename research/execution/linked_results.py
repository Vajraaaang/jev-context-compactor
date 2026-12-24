"""Matched analysis for the V37 selector and V38 reader, including adverse missing bounds."""

import json
import sys
from collections import Counter

from jev_compactor.tokens import _encoding

from . import actions, v37, v38
from .analysis import accounting, latency, paired
from .audit import measurement
from .journal import RATE, check
from .v18_results import common


def groups(rows):
    yield "all", rows
    for key in ("variant", "area", "point"):
        for label in sorted({r[key] for r in rows}):
            yield f"{key}_{label}", [r for r in rows if r[key] == label]


def stats(record):
    valid = [x["result"] for x in record["attempts"] if "result" in x]
    return dict(
        complete=record["complete"],
        usage=accounting(record["attempts"]),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        attempt_ns=latency([x["attempt_ns"] for x in valid]),
        wire_ns=latency([x["wire_ns"] for x in valid]),
    )


def gate(c):
    return (
        c["missing"] == 0
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(d[0] for d in c["leave_out_pp"].values()) >= 0
    )


def evidence():
    record, rows, readers = v38.packets()
    table = {}
    for label, group in groups(rows):
        table[label] = {}
        for m in ("jev", *v37.ARMS, "full"):
            valid = [r["arms"][m] for r in group if m in r["arms"]]
            table[label][m] = dict(
                assigned=len(group),
                observed=len(valid),
                complete=sum(all(c["hits"]) for c in valid),
                hits=[sum(c["hits"][k] for c in valid) for k in range(3)],
                adverse=sum(any(c["risk"]) for c in valid),
                unsigned=sum(c["risk"][0] for c in valid),
                stale=sum(any(c["risk"][1:]) for c in valid),
                packed=sum(c["after"] for c in valid),
            )
    samples = [
        dict(
            domain=r["domain"],
            success=all(r["arms"]["jev"]["hits"]) if "jev" in r["arms"] else None,
            baseline=r["arms"],
        )
        for r in rows
    ]
    contrasts = {k: paired(samples, k, comparisons=len(v37.ARMS)) for k in v37.ARMS}
    timings = record.get("timings", [])
    t = {(x[0], x[1]): x[2:] for x in timings}
    check(len(t) == len(timings) <= 144 and (not record["complete"] or len(t) == 144))
    instructions = {r.digest: json.loads(r.body)["state"]["stdin"] for r in readers}
    encoding = _encoding().encode_ordinary
    phases = {}
    traces = []
    for i in range(24):
        previous = []
        for j, point in enumerate(v37.STEPS):
            r = rows[4 * i + point]
            check(r["point"] == point)
            if "jev" not in r["arms"]:
                continue
            cell = r["arms"]["jev"]
            tokens = encoding(instructions[cell["reader"]])
            check(
                len(tokens) + len(encoding(json.loads(readers[0].body)["state"]["schema"]))
                == cell["after"]
            )
            traces.append(
                dict(
                    domain=r["domain"],
                    step=v37.NAMES[j],
                    before=r["before"],
                    after=cell["after"],
                    hash=cell["stdin"],
                    shared_prefix=common(previous, tokens),
                    cached=j in (1, 5),
                    score_input=0 if j in (1, 5) else cell["score_input"],
                )
            )
            previous = tokens
    if record["complete"]:
        check(
            sum(x["score_input"] for x in traces) == accounting(record["attempts"])["input_tokens"]
        )
        for j, name in enumerate(v37.NAMES):
            points = [t[i, j] for i in range(24)]
            subset = [r for r in traces if r["step"] == name]
            phases[name] = dict(
                prepare_ns=latency([a for a, _, _, _ in points]) if j == 0 else None,
                snapshot_ns=latency([a for _, a, _, _ in points]),
                compact_ns=latency([a for _, _, a, _ in points]),
                verify_ns=latency([a for _, _, _, a in points]),
                **{
                    k: sum(r[k] for r in subset)
                    for k in ("before", "after", "shared_prefix", "score_input", "cached")
                },
            )
    else:
        traces = []
    ranks = [r["ranks"] for r in rows if r["ranks"]]
    all_cells = table["all"]
    literal = table["variant_literal"]
    return dict(
        **stats(record),
        rows=rows,
        summary=table,
        steps=phases,
        traces=traces,
        contrasts=contrasts,
        rank=dict(best=dict(Counter(map(min, ranks))), worst=dict(Counter(map(max, ranks)))),
        median_cold_ns=latency([v[2] for (_, j), v in t.items() if j not in (1, 5)]),
        exact_repeat_ns=latency([v[2] for (_, j), v in t.items() if j in (1, 5)]),
        advance=record["complete"]
        and gate(contrasts["join"])
        and literal["jev"]["complete"] >= literal["join"]["complete"]
        and all(
            all_cells["jev"][k] <= all_cells["join"][k] for k in ("adverse", "unsigned", "stale")
        ),
    )


def changes(rows, method):
    totals = {}
    for name, i in (("changed", 0), ("unchanged", 1)):
        count = Counter()
        for n in range(0, 96, 4):
            a, b = rows[n + i], rows[n + i + 2]
            check(a["domain"] == b["domain"] and (a["truth"] != b["truth"]) == (not i))
            x, y = a["arms"][method], b["arms"][method]
            if None in (x["correct"], y["correct"]):
                count["missing"] += 1
                continue
            count["completed"] += 1
            count["both_correct"] += x["correct"] and y["correct"]
            count["answer_changed"] += x["choice"] != y["choice"]
            count["packet_changed"] += x["reader"] != y["reader"]
            count["lost"] += x["correct"] and not y["correct"]
            count["gained"] += y["correct"] and not x["correct"]
        totals[name] = dict(count)
    return totals


def reader():
    record = measurement(38)
    answers = actions.decisions(record, v38.prepare)
    _, packets, _ = v38.packets()
    rows = []
    for r, w in zip(packets, (w for unit in v37.series() for w in unit), strict=True):
        arms = {}
        for key in v37.READERS:
            c = r["arms"][key]
            selected, n = answers.get(c["reader"], (None, None))
            arms[key] = dict(
                considered=c["ids"],
                reader=c["reader"],
                choice=selected,
                correct=selected == w.world.action if selected else None,
                supported=all(c["hits"]),
                tokens=c["after"],
                score_input=c["score_input"],
                reader_input=n,
                total_nano=(n + c["score_input"]) * RATE if n is not None else None,
            )
        rows.append(
            dict(
                domain=r["domain"],
                area=r["area"],
                point=r["point"],
                variant=r["variant"],
                truth=w.world.action,
                arms=arms,
            )
        )
    table = {
        label: {m: actions.per_arm(group, m) for m in v37.READERS} for label, group in groups(rows)
    }
    contrasts = {k: actions.contrast(rows, k, comparisons=3) for k in ("join", "char3", "recency")}
    all_cells = table["all"]
    j, b = all_cells["jev"], all_cells["join"]
    ratio = bool(
        record["complete"]
        and j["correct"]
        and b["correct"]
        and j["logical_nano"] * b["correct"] < b["logical_nano"] * j["correct"]
    )
    return dict(
        **stats(record),
        rows=rows,
        summary=table,
        contrasts=contrasts,
        transitions={k: changes(rows, k) for k in v37.READERS},
        cheaper_per_correct=ratio,
        advance=record["complete"]
        and ratio
        and all(
            gate(c) and j["false_proceed"] <= all_cells[k]["false_proceed"]
            for k, c in contrasts.items()
        ),
    )


if __name__ == "__main__":
    data = {"v37": evidence, "v38": reader}[sys.argv[1]]()
    print(json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")))
