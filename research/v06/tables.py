"""Render the exact-unit ablation from the checked numerical records only."""

import json

from research.provenance import DATA
from research.v05.public import ensure, file_digest
from research.v05.tables_public import LABELS, crossing, interval, pc, price, table, total
from research.v06.longbench import ARMS

NAMES = {
    **LABELS,
    "full": "Full",
    "intact": "Intact",
    "fine": "Fine",
    "joint": "Joint",
    "check": "Check",
    "recover": "Recover",
    "combined": "Combined",
}


def read(tag):
    path = DATA / f"v06-{tag}.json"
    report = json.loads((DATA / f"v06-{tag}-analysis.json").read_bytes())
    ensure(report.pop("source") == file_digest(path))
    return json.loads(path.read_bytes()), report


def card(s, order):
    rows = []
    for k in order:
        r = s["arms"][k]
        rows.append(
            [
                NAMES[k],
                r["assigned"],
                r["accepted"],
                pc(r["quality"]),
                r["missing"],
                f"{total(r, 'score_input'):,}",
                f"{total(r, 'reader_input'):,}",
                price(r["total_nano"] / 1e9),
                price(r["per_accepted_usd"]),
                f"{total(r, 'wall_ns') / 1e9 / r['accepted']:.2f}" if r["accepted"] else "—",
            ]
        )
    return table(
        [
            "Method",
            "N",
            "Correct",
            "Score",
            "Missing",
            "Selection inputs",
            "Reader inputs",
            "USD",
            "USD / correct",
            "Active s / correct",
        ],
        rows,
    )


def pairs(s, order):
    rows = []
    for k in order:
        r = s["pairs"][k]
        rows.append(
            [
                NAMES[k],
                r["win"],
                r["loss"],
                r["both"],
                r["neither"],
                f"{100 * r['quality']['delta']:+.2f}",
                interval(r["quality"]["adverse"]),
                interval(r["cluster"]["ci"]),
                interval(r["cluster"]["adverse_ci"]),
                interval(r["item"]["ci"]),
                crossing(r["break_even"]),
            ]
        )
    return table(
        [
            "Intact vs",
            "Wins",
            "Losses",
            "Both",
            "Neither",
            "Δ pp",
            "Bounds",
            "Cluster CI",
            "Adverse CI",
            "Item CI",
            "Break-even / M",
        ],
        rows,
    )


def timings(s, order):
    rows = []
    for name in order:
        r = s["arms"][name]
        rows.append(
            [
                NAMES[name],
                f"{r['wall_ns']['p50'] / 1e6:,.2f}",
                f"{r['wall_ns']['p95'] / 1e6:,.2f}",
                f"{total(r, 'cpu_ns') / 1e9:,.2f}",
                f"{r['rss']['peak'] / 2**20:,.1f}",
                f"{r['score_alpha']:.4f}" if r["score_alpha"] is not None else "—",
                f"{r['reader_alpha']:.4f}" if r["reader_alpha"] is not None else "—",
                f"{total(r, 'score_output'):,}",
                f"{total(r, 'reader_output') + total(r, 'reader_local_out'):,}",
            ]
        )
    return table(
        [
            "Method",
            "p50 ms",
            "p95 ms",
            "CPU s",
            "RSS MiB",
            "Selector inflation",
            "Reader inflation",
            "Selection outputs",
            "Reader outputs",
        ],
        rows,
    )


def ruler():
    _, s = read("ruler")
    order = ("intact", "v05", "v04", "bm25", "suffix", "edges")
    sections = [card(s, order), pairs(s, order[1:]), timings(s, order)]
    rows = []
    for band in sorted(s["strata"]["l"], key=int):
        g = s["strata"]["l"][band]["arms"]
        rows.append([band + "K", g["intact"]["assigned"], *[pc(g[k]["quality"]) for k in order]])
    sections.append(table(["Length", "N", *[NAMES[k] for k in order]], rows))
    sections.extend(
        [
            "### Higher bands with no prior reader decisions",
            card(s["unstarted"], order),
            pairs(s["unstarted"], order[1:]),
        ]
    )
    return "\n\n".join(sections)


def qwen(window):
    raw, s = read(f"qwen-{window}k")
    order = ("full", "bm25", "v05", "intact")
    sections = [
        f"### {window}K · {len(raw['items'])} questions",
        card(s, order),
        pairs(s, order[:3]),
        timings(s, order),
    ]
    rows = []
    for k in order:
        if k == "intact":
            continue
        pair = s["pairs"][k]
        for code in ("reader", "ready", "metered", "continuous", "warm"):
            c = pair["time"][code]
            rows.append(
                [
                    NAMES[k],
                    code,
                    pc(pair["input_saved"]),
                    pc(c["saved"]),
                    pc(c["saved_per_correct"]),
                    crossing(c),
                ]
            )
    sections.append(
        table(
            [
                "Intact vs",
                "Basis",
                "Inputs saved",
                "Time saved",
                "Time saved / correct",
                "Break-even / h",
            ],
            rows,
        )
    )
    rows = []
    for k in order[:3]:
        for level, temp in s["pairs"][k]["time_uncertainty"].items():
            rows.append(
                [
                    NAMES[k],
                    level,
                    interval(temp["time_ci"]),
                    interval(temp["conditional_per_success_ci"]),
                    temp["no_ratio"],
                ]
            )
    sections.append(
        table(
            [
                "Intact vs",
                "Resampling",
                "Metered time saved CI (%)",
                "Per success CI (%)",
                "Undefined draws",
            ],
            rows,
        )
    )
    return "\n\n".join(sections)


def longbench():
    _, s = read("longbench")
    order = (*ARMS, "v05", "v04", "bm25", "suffix", "edges")
    sections = [card(s, order), pairs(s, order[1:]), timings(s, order)]
    rows = []
    for k in order:
        a = s["arms"][k]
        c = a["confidence"]
        rows.append(
            [
                NAMES[k],
                c["errors"],
                c["high"],
                pc(c["per_high"]),
                pc(c["per_assigned"]),
                f"{total(a, 'judgment_calls'):,}",
                price(total(a, "warm_nano") / 1e9 / a["accepted"] if a["accepted"] else None),
                f"{total(a, 'warm_ns') / 1e9 / a['accepted']:.2f}" if a["accepted"] else "—",
            ]
        )
    sections.append(
        table(
            [
                "Method",
                "High-confidence wrong",
                "High confidence",
                "Error given high",
                "Wrong and high / N",
                "Extra judgments",
                "Warm USD / correct",
                "Warm s / correct",
            ],
            rows,
        )
    )
    rows = []
    for k, r in s["ablation"]["contrasts"].items():
        left, right = k.split("_")
        rows.append(
            [
                NAMES[left],
                NAMES[right],
                r["win"],
                r["loss"],
                interval(r["cluster"]["ci"]),
                interval(r["cluster"]["adverse_ci"]),
                price(r["delta_nano"] / 1e9),
            ]
        )
    sections.extend(
        [
            "### Incremental value",
            table(
                [
                    "Change",
                    "Compared with",
                    "Wins",
                    "Losses",
                    "Cluster CI",
                    "Adverse CI",
                    "Change in USD",
                ],
                rows,
            ),
        ]
    )
    rows = []
    for name in ("check", "recover", "combined"):
        r = s["checks"][name]
        rows.append(
            [
                NAMES[name],
                r["checked"],
                r["supported"],
                r["still_wrong"],
                r["offered"],
                r["fetched"],
                r.get("already_right", 0),
                r["forced_correct"],
                s["arms"][name]["accepted"],
            ]
        )
    sections.append(
        table(
            [
                "Method",
                "Checked",
                "Claimed support",
                "Then wrong",
                "Lookup offered",
                "Retrieved",
                "Prior correct",
                "Forced correct",
                "Released correct",
            ],
            rows,
        )
    )
    rows = []
    for key, label in (("win", "v0.5 only"), ("loss", "BM25 only"), ("other", "Other pairs")):
        r = s["ablation"]["regressions"][key]
        rows.append([label, r["n"], *[r["successes"][a] for a in ARMS]])
    sections.extend(
        [
            "### Preservation of prior wins",
            table(["Primary slice", "N", *[NAMES[k] for k in ARMS]], rows),
        ]
    )
    return "\n\n".join(sections)
