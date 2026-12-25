"""Human-readable scorecards derived entirely from numeric records."""

import json
from pathlib import Path

from research.provenance import DATA
from research.v05.public import ARMS, DIFFICULTY, DOMAINS, LENGTH, ensure, file_digest
from research.v05.ruler import CATEGORIES, FAMILIES
from research.v05.statistics import break_even

LABELS = {
    "v05": "v0.5 Jev",
    "v04": "v0.4 Jev",
    "bm25": "BM25",
    "suffix": "Suffix",
    "edges": "Head + tail",
    "mask": "Masking",
    "linked": "Dependency BM25",
    "full": "Uncapped full",
}


def get(tag, folder=DATA):
    data = folder / f"v05-{tag}.json"
    report = json.loads((folder / f"v05-{tag}-analysis.json").read_bytes())
    ensure(report.pop("source") == file_digest(data))
    return report


def table(header, body):
    def line(row):
        ensure(len(row) == len(header))
        return "| " + " | ".join(map(str, row)) + " |"

    return "\n".join(
        [line(header), line(["---", *(["---:"] * (len(header) - 1))]), *(line(row) for row in body)]
    )


def pc(x):
    return f"{100 * x:.2f}%" if x is not None else "—"


def price(x):
    return f"${x:.9f}" if x is not None else "undefined"


def interval(x):
    return f"{x[0] * 100:+.2f} to {x[1] * 100:+.2f}" if x else "—"


def ratio(x):
    return f"{x:.3f}x" if x is not None else "—"


def crossing(record):
    if record["price"] is None:
        return {"all": "all prices", "none": "no nonnegative price", "undefined": "undefined"}[
            record["direction"]
        ]
    direction = "≥" if record["direction"] == "minimum" else "≤"
    return f"{direction} ${record['price']:.6f}"


def total(d, key):
    return d.get(key, {}).get("total", 0)


def scorecard(report, arms=ARMS):
    values = []
    for k in arms:
        d = report["arms"][k]
        values.append(
            [
                LABELS[k],
                f"{d['accepted']}/{d['assigned']}",
                pc(d["quality"]),
                d["missing"],
                f"{total(d, 'score_requests'):,}",
                f"{total(d, 'reader_requests'):,}",
                f"{total(d, 'score_input'):,}",
                f"{total(d, 'reader_input'):,}",
                price(d["total_nano"] / 1e9),
                price(d["per_accepted_usd"]),
            ]
        )
    return table(
        [
            "Arm",
            "Full credit",
            "Score",
            "Missing",
            "Score calls",
            "Remote reads",
            "Score input",
            "Reader input",
            "Standalone USD",
            "USD / acceptance",
        ],
        values,
    )


def performance(report, arms=ARMS):
    values = []
    for k in arms:
        d = report["arms"][k]

        def ms(field, stat, d=d):
            return f"{d[field][stat] / 1e6:,.2f}" if d.get(field) else "—"

        values.append(
            [
                LABELS[k],
                total(d, "trigger"),
                f"{total(d, 'after'):,}",
                ratio(d["score_alpha"]),
                ratio(d["reader_alpha"]),
                ms("wall_ns", "p50"),
                ms("wall_ns", "p95"),
                ms("cpu_ns", "total"),
                f"{d['rss']['peak'] / 2**20:,.1f}" if d.get("rss") else "—",
            ]
        )
    return table(
        [
            "Arm",
            "Triggers",
            "Delivered",
            "Score inflation",
            "Choice inflation",
            "p50 ms",
            "p95 ms",
            "CPU ms",
            "Peak MiB",
        ],
        values,
    )


def paired(report, controls=("v04", "bm25", "suffix", "edges")):
    values = []
    for k in controls:
        c = report["pairs"][k]
        values.append(
            [
                LABELS[k],
                c["win"],
                c["loss"],
                c["both"],
                c["neither"],
                f"{c['quality']['delta'] * 100:+.2f}",
                interval(c["quality"]["adverse"]),
                interval(c["cluster"]["ci"]),
                interval(c["cluster"]["adverse_ci"]),
                interval(c.get("item", {}).get("ci")),
            ]
        )
    return table(
        [
            "Against",
            "Wins",
            "Losses",
            "Both",
            "Neither",
            "Δ pp",
            "Missing bounds",
            "Cluster CI",
            "Adverse CI",
            "Item CI",
        ],
        values,
    )


def economics(report):
    values = []
    for k, c in report["pairs"].items():
        if "decision" not in c:
            continue
        a = c["decision"]
        ref = report["design"][k]
        at = a["break_even"]
        values.append(
            [
                LABELS[k],
                ratio(a["cost_ratio"]),
                crossing(at),
                f"{at.get('fixed_nano', 0):,}" if "fixed_nano" in at else "—",
                f"{at.get('net_reader_tokens', 0):,}" if "net_reader_tokens" in at else "—",
                pc(ref["mde"]),
                "yes" if a["passed"] else "no",
            ]
        )
    return table(
        [
            "Control",
            "Cost ratio",
            "Break-even / M",
            "Fixed difference (nano)",
            "Token difference",
            "MDE",
            "Pass",
        ],
        values,
    )


def breakdown(report, field, names, *, binary=True):
    values = []
    for key, label in names:
        if str(key) not in report["strata"][field]:
            continue
        dataset = report["strata"][field][str(key)]
        row = [label, dataset["arms"]["v05"]["assigned"]]
        for arm in ARMS:
            v = dataset["arms"][arm]
            row.append(f"{v['accepted']} ({pc(v['quality'])})" if binary else pc(v["quality"]))
        values.append(row)
    return table(["Stratum", "N", *[LABELS[k] for k in ARMS]], values)


def sensitivity(report):
    """Post hoc deployment sensitivities, kept outside the win decision."""
    rows = []

    def add(label, arms, control):
        a, b = arms["v05"], arms[control]
        difference = a["accepted"] - b["accepted"]
        gap = a["total_nano"] - b["total_nano"]
        left, right = a["per_accepted_usd"], b["per_accepted_usd"]
        rows.append(
            [
                label,
                LABELS[control],
                f"{difference:+d}",
                ratio(left / right if left is not None and right else None),
                crossing(break_even(a, b)),
                price(gap / 1e9 / difference) if difference > 0 else "—",
            ]
        )

    add("All vs previous", report["arms"], "v04")
    for field, labels in (("d", DOMAINS), ("l", LENGTH)):
        for i, label in enumerate(labels):
            if str(i) not in report["strata"][field]:
                continue
            arms = report["strata"][field][str(i)]["arms"]
            best = min(
                ("bm25", "suffix", "edges"),
                key=lambda a: (-arms[a]["quality"], arms[a]["total_nano"], a),
            )
            add(label, arms, best)
    return table(
        [
            "Group",
            "Comparator",
            "Net correct",
            "Cost ratio",
            "Break-even / M",
            "USD / extra correct",
        ],
        rows,
    )


def feasibility(tag):
    """A matched feasibility diagnostic, never the primary denominator."""
    data = json.loads((DATA / f"v05-{tag}.json").read_bytes())
    arms = ("v05", "v04")
    cohorts = {}
    for item in data["items"]:
        pair = tuple(item["arms"][k] for k in arms)
        state = tuple(x["earned"] is not None for x in pair)
        cohorts.setdefault(state, []).append(pair)
    fields = []
    for key, label in (
        ((1, 1), "Both answered"),
        ((1, 0), "Only v0.5"),
        ((0, 1), "Only v0.4"),
        ((0, 0), "Neither"),
    ):
        values = cohorts.get(key, [])
        row = [label, len(values)]
        for i in range(2):
            correct = sum((pair[i]["earned"] or 0) for pair in values)
            cost = (
                sum(
                    pair[i]["score_nano"] + pair[i]["reader_nano"] + pair[i]["held_nano"]
                    for pair in values
                )
                / 1e9
            )
            row.extend([correct, price(cost), price(cost / correct) if correct else "—"])
        fields.append(row)
    ensure(sum(v[1] for v in fields) == data["assigned"])
    return table(
        [
            "Availability",
            "N",
            "v0.5 correct",
            "v0.5 USD",
            "v0.5 / correct",
            "v0.4 correct",
            "v0.4 USD",
            "v0.4 / correct",
        ],
        fields,
    )


def long_card(tag):
    summary = get(tag)
    prev = summary["arms"]["v04"]
    current = summary["arms"]["v05"]
    top = LABELS[summary["strongest"]]
    title = {
        "lb4096": "Primary · 4,096 tokens",
        "lb2048": "Pressure · 2,048 tokens",
        "lookup": "One optional fetch · code and dialogue",
    }[tag]
    sections = ["## " + title, scorecard(summary)]
    if tag != "lookup":
        full = summary["arms"]["full"]
        check = summary["outside_calibration"]["arms"]
        sections.append(
            f"The uncapped reference fit {full['observed']}/{full['assigned']}. "
            f"Outside the 30 calibration items v0.5 received {check['v05']['accepted']}/473, "
            f"v0.4 {check['v04']['accepted']}/473 and BM25 {check['bm25']['accepted']}/473."
        )
    else:
        sections.append(
            table(
                ["Arm", "Fetch requests", "Bytes retrieved", "Reader calls"],
                [
                    [
                        LABELS[k],
                        total(summary["arms"][k], "recovered"),
                        f"{total(summary['arms'][k], 'evidence'):,}",
                        total(summary["arms"][k], "reader_requests"),
                    ]
                    for k in ARMS
                ],
            )
        )
    sections.extend(
        [
            f"The strongest eligible baseline was {top}. v0.5 had {current['missing']} missing outcomes. v0.4 had {prev['missing']}.",
            paired(summary),
            economics(summary),
            performance(summary),
            "### What the two versions could answer",
            "These groups describe observed availability after selection. The main comparison above still counts every question.",
            feasibility(tag),
            "### Accuracy by group",
            breakdown(summary, "d", enumerate(DOMAINS)),
            breakdown(summary, "l", enumerate(LENGTH)),
            breakdown(summary, "h", enumerate(DIFFICULTY)),
        ]
    )
    sections.extend(
        [
            "### Where price could matter",
            "These exploratory comparisons choose the most accurate simple control within each group and use standalone costs. Each threshold holds behavior fixed. A dash in the last column means v0.5 added no net correct answers. No subgroup changes the primary decision.",
            sensitivity(summary),
        ]
    )
    if "marginals" in summary:
        sections.append(
            table(
                ["Answers by position", "A", "B", "C", "D", "Top probability tied", "Uniform"],
                [
                    [LABELS[k], *x["choices"], x["ties"], x["identical"]]
                    for k, x in summary["marginals"].items()
                ],
            )
        )
    return "\n\n".join(sections)


def scaling_costs(report):
    """Compare time, failure, multi-target coverage and billed selection on the same cases."""
    bands = report["strata"]["l"]
    rows = []
    for length in sorted(bands, key=int):
        for arm in ARMS:
            z = bands[length]["arms"][arm]
            rows.append(
                [
                    length + "K",
                    LABELS[arm],
                    z["assigned"],
                    z["accepted"],
                    pc(z["quality"]),
                    total(z, "complete"),
                    pc(z["target_recall"]),
                    z["missing"],
                    f"{total(z, 'score_input'):,}",
                    price(z["total_nano"] / 1e9),
                    f"{total(z, 'reader_wall_ns') / 1e9:,.2f}",
                    price(z["per_accepted_usd"]),
                ]
            )
    targeted = []
    for k in ("niah_multivalue", "niah_multiquery", "vt"):
        view = report["sweep"][str(FAMILIES.index(k))]
        for length in sorted(view, key=int):
            values = [view[length]["arms"][arm] for arm in ARMS]
            targeted.append(
                [
                    k,
                    length + "K",
                    values[0]["assigned"],
                    *[f"{total(z, 'complete')} / {z['accepted']}" for z in values],
                ]
            )
    return "\n\n".join(
        [
            "### Availability, evidence and cost at each length",
            "Complete means all target units appeared in the preserved source ranges. Presence counts individual target units. USD includes selection. Reader seconds use each arm's standalone workload, including cached outputs at their original measured duration.",
            table(
                [
                    "Length",
                    "Arm",
                    "N",
                    "Full credit",
                    "Score",
                    "Complete",
                    "Presence",
                    "Missing",
                    "Scorer inputs",
                    "USD",
                    "Reader s",
                    "USD / full credit",
                ],
                rows,
            ),
            "### Multi-span cases",
            "Each cell shows two counts on the same assignments. The first counts complete evidence and the second counts fully correct answers. They need not refer to the same cases.",
            table(["Task", "Length", "N", *[LABELS[a] for a in ARMS]], targeted),
        ]
    )


def ruler_card(tag):
    x = get(tag)
    series = sorted((int(i), i + "K") for i in x["strata"]["l"])
    lines = [["Length", "Task", "N", *[LABELS[a] for a in ARMS]]]
    for length, label in series:
        for i, f in enumerate(FAMILIES):
            r = x["sweep"].get(str(i), {}).get(str(length))
            if r:
                lines.append(
                    [
                        label,
                        f,
                        r["arms"]["v05"]["assigned"],
                        *[pc(r["arms"][a]["quality"]) for a in ARMS],
                    ]
                )
    return "\n\n".join(
        [
            scorecard(x),
            paired(x),
            economics(x),
            performance(x),
            breakdown(x, "l", series, binary=False),
            breakdown(x, "family", enumerate(CATEGORIES), binary=False),
            breakdown(x, "d", enumerate(FAMILIES), binary=False),
            table(
                [
                    "Arm",
                    "Evidence units",
                    "Presence",
                    "All units present",
                    "Generated tokens",
                    "Local reader seconds",
                ],
                [
                    [
                        LABELS[a],
                        f"{total(v, 'retained'):,}/{total(v, 'targets'):,}",
                        pc(v["target_recall"]),
                        total(v, "complete"),
                        f"{total(v, 'reader_local_out'):,}",
                        f"{total(v, 'reader_wall_ns') / 1e9:,.2f}",
                    ]
                    for a in ARMS
                    for v in [x["arms"][a]]
                ],
            ),
            table(lines[0], lines[1:]),
        ]
    )


def qwen_card(window):
    from research.v05.fit import ARMS as available

    label = f"qwen-{window}k"
    s = get(label)
    data = json.loads((DATA / f"v05-{label}.json").read_bytes())
    t = data["resources"]
    runs = t["runs"]
    method = {"bm25": "BM25", "full": "Full", "v05": "v0.5 Jev"}
    names = {
        "reader": "Reader",
        "ready": "Ready",
        "metered": "Metered",
        "block": "Continuous allocation",
    }
    a = s["arms"]
    rows = []
    work = []
    for key in available:
        arm = a[key]
        rows.append(
            [
                method[key],
                f"{arm['accepted']}/{arm['assigned']}",
                pc(arm["quality"]),
                f"{total(arm, 'reader_input'):,}",
                total(arm, "reader_local_out"),
                total(arm, "score_requests"),
                f"{total(arm, 'score_input'):,}",
                price(arm["total_nano"] / 1e9),
                price(arm["per_accepted_usd"]),
            ]
        )
        work.append(
            [
                method[key],
                f"{total(arm, 'reader_wall_ns') / 1e9:,.2f}",
                f"{total(arm, 'pack_ns') / 1e9:.3f}",
                f"{total(arm, 'active_ns') / 1e9:.3f}",
                f"{total(arm, 'network_span_ns') / 1e9:.3f}",
                f"{total(arm, 'cpu_ns') / 1e9:.2f}",
                f"{arm['wall_ns']['p50'] / 1e9:.2f}",
                f"{arm['wall_ns']['p95'] / 1e9:.2f}",
                f"{arm['rss']['peak'] / 2**30:.2f}",
                f"{arm['mlx_peak']['peak'] / 2**30:.2f}",
            ]
        )
    intervals = []
    scenarios = []
    bounds = []
    for key in ("v05_full", "bm25_full", "v05_bm25"):
        r = s["comparisons"][key]
        u, v = key.split("_")
        title = f"{method[u]} vs {method[v]}"
        for tag in ("domain", "item"):
            draw = r["metered_sensitivity"][tag]
            bounds.append(
                [
                    title,
                    tag,
                    interval(draw["time_ci"]),
                    interval(draw["conditional_per_success_ci"]),
                    draw["no_ratio"],
                ]
            )
        intervals.append(
            [
                title,
                r["win"],
                r["loss"],
                r["both"],
                r["neither"],
                f"{r['quality']['delta'] * 100:+.2f}",
                interval(r["domain"]["ci"]),
                interval(r["item"]["ci"]),
                f"{r['saved_fraction'] * 100:+.2f}%",
                crossing(r["per_million"]),
            ]
        )
        for k, mode in names.items():
            b = r["hourly"][k]
            scenarios.append(
                [
                    title,
                    mode,
                    f"{a[u]['scenarios'][k] / 1e9:,.2f}",
                    f"{a[v]['scenarios'][k] / 1e9:,.2f}",
                    pc(b["saved_fraction"]),
                    pc(b["per_success_saved"]),
                    crossing(b),
                ]
            )
    grid = [
        f"## {window}K window · {len(data['items'])} questions",
        f"[Numeric observations](../evidence/v05-{label}.json) · [Paired analysis](../evidence/v05-{label}-analysis.json)",
        table(
            [
                "Arm",
                "Correct",
                "Accuracy",
                "Native inputs",
                "Outputs",
                "Scorer calls",
                "Billed inputs",
                "Standalone USD",
                "USD / correct",
            ],
            rows,
        ),
        table(
            [
                "First vs second",
                "Wins",
                "Losses",
                "Both",
                "Neither",
                "Δ pp",
                "Domain CI",
                "Item CI",
                "Inputs saved",
                "Break-even / M",
            ],
            intervals,
        ),
        "Each interval is in percentage points. Savings use the second arm as denominator. Price boundaries indicate where the first arm costs no more per correct answer. Rates apply to either reader inputs or time, never both.",
        table(
            [
                "Arm",
                "Reader s",
                "Pack s",
                "Scoring active s",
                "Scoring span s",
                "CPU s",
                "Ready p50 s",
                "Ready p95 s",
                "RSS GiB",
                "MLX GiB",
            ],
            work,
        ),
        table(
            [
                "First vs second",
                "Basis",
                "First s",
                "Second s",
                "Time saved",
                "Time saved / correct",
                "Break-even / h",
            ],
            scenarios,
        ),
        table(
            [
                "Metered time",
                "Unit",
                "Time saved CI (%)",
                "Time saved / correct CI (%)",
                "Undefined draws",
            ],
            bounds,
        ),
        "Timing intervals keep the shared overhead per assignment fixed. A draw with zero correct answers in either arm has no per-success ratio. That interval is conditional on the remaining draws. Time savings exclude the dollar cost of selection.",
        f"The reader produced {3 * len(data['items'])} decisions. The model calls took {t['engine_ns'] / 1e9:,.2f} s. "
        f"Measured decision intervals totaled {t['host_ns'] / 1e9:,.2f} s. "
        f"The monitors covered {t['monitor_ns'] / 1e9:,.2f} s. This includes {t['setup_ready_ns'] / 1e9:,.2f} s for loads that reached readiness "
        f"and {t['remaining_ns'] / 1e9:,.2f} s for other overhead including any failed starts. "
        f"An additional {t['gap_ns'] / 1e9:,.2f} s elapsed outside active sessions.",
        table(
            [
                "Run",
                "Checks",
                "Seconds",
                "Peak pressure",
                "Warning checks",
                "Critical checks",
                "Peak wired GiB",
                "Docker MiB",
                "VM MiB",
                "Peak swap growth MiB",
                "New swap-out MiB",
                "Min disk GiB",
            ],
            [
                [
                    i + 1,
                    f"{r['checks']:,}",
                    f"{r['duration_ns'] / 1e9:,.2f}",
                    r["peak_pressure"],
                    r["warned"],
                    r["critical"],
                    f"{r['max_wired'] / 2**30:.2f}",
                    f"{r['max_docker_rss'] / 2**20:.1f}",
                    f"{r['max_vm_rss'] / 2**20:.1f}",
                    f"{r['max_swap_growth'] / 2**20:.2f}",
                    f"{r['new_swapout'] / 2**20:.2f}",
                    f"{r['min_disk'] / 2**30:.2f}",
                ]
                for i, r in enumerate(runs)
            ],
        ),
    ]
    return "\n\n".join(grid)


def replace(path, tag, region, *, text=None):
    begin = "<!-- begin " + tag + " -->"
    end = "<!-- end " + tag + " -->"
    if text is None:
        text = Path(path).read_text(encoding="utf8")
    ensure(text.count(begin) == text.count(end) == 1 and text.index(begin) < text.index(end))
    return text.split(begin)[0] + begin + "\n\n" + region + "\n\n" + end + text.split(end)[1]
