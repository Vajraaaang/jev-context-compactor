"""Build the measured Markdown rows from records. Never run a scorer or update evidence."""

import argparse
import asyncio
import json
from hashlib import sha256

from pilot.replay import recording, report

from .provenance import DATA, ROOT

NAMES = {
    "suffix": "Strict suffix",
    "recency": "Greedy recency",
    "overlap": "Word overlap",
    "bm25": "BM25",
    "recency+query": "Recency + query",
    "overlap+query": "Word overlap + query",
    "bm25+query": "BM25 + query",
    "jev-recorded": "Jev, recorded v1",
    "tfidf+query": "TF-IDF + query",
    "mask": "Mask oldest observations",
}


def read(name):
    return json.loads((DATA / f"{name}.json").read_bytes())


def section(text, key, lines):
    start, end = f"<!-- begin {key} -->", f"<!-- end {key} -->"
    if text.count(start) != 1 or text.count(end) != 1 or text.index(start) > text.index(end):
        raise ValueError(f"missing or ambiguous table {key}")
    header = text.split(start)[1].split(end)[0].strip().splitlines()[:2]
    if (
        len(header) != 2
        or not header[1].startswith("| ---")
        or any(line.count("|") != header[0].count("|") for line in lines)
    ):
        raise ValueError(f"malformed columns in {key}")
    return "\n".join(
        [text.split(start)[0] + start, "", *header, *lines, "", end + text.split(end)[1]]
    )


def row(*fields):
    return "| " + " | ".join(map(str, fields)) + " |"


def interval(pair, places=2):
    return " to ".join(f"{x:.{places}f}" for x in pair)


def historical():
    v1 = asyncio.run(report(recording()))
    by_name = dict(
        zip(
            v1["summary"],
            [
                "Jev 1.16.0 (recorded)",
                "Recency",
                "Word overlap",
                "All scores tied",
                "Reversed overlap",
            ],
            strict=True,
        )
    )
    yield (
        "recorded",
        [
            row(
                by_name[k],
                f"{s['all']}/{v1['matched']}",
                f"{s['on_scored']}/{v1['scored_cases']}",
                f"{s['tokens']:,}",
            )
            for k, s in v1["summary"].items()
        ],
    )
    v2 = read("local-quality-v2")
    full = [r for r in v2["observations"] if r["level"] == "original"]
    total = sum(r["full"] for r in full)
    n = len(full)
    spans = sum(r["required"] for r in full)
    original = [
        row("Full history, unconstrained", f"{n}/{n}", f"{spans}/{spans}", f"{total:,}", "0%")
    ]
    curve = []
    for p in v2["points"]:
        if p["level"] == "original":
            original.append(
                row(
                    NAMES[p["method"]],
                    f"{p['all']}/{n}",
                    f"{p['clues']}/{spans}",
                    f"{p['tokens']:,}",
                    f"{1 - p['tokens'] / total:.1%}",
                )
            )
    yield "original", original
    for level, label in zip(
        ("1/8", "1/4", "1/2", "3/4", "all"), ("12.5%", "25%", "50%", "75%", "100%"), strict=True
    ):
        cap = sum(r["cap"] for r in v2["observations"] if r["level"] == level)
        scores = {p["method"]: p["all"] for p in v2["points"] if p["level"] == level}
        for suffix in ("", "+query"):
            if scores["bm25" + suffix] != scores["overlap" + suffix]:
                raise ValueError("lexical policies diverge")
        curve.append(
            row(
                label,
                f"{cap:,}",
                *(
                    scores[m]
                    for m in ("suffix", "recency", "recency+query", "overlap", "overlap+query")
                ),
            )
        )
    yield "curve", curve
    yield (
        "sensitivity",
        [
            row(
                NAMES[p["right"]],
                f"{p['wins']} / {p['losses']} / {p['ties']}",
                f"{p['delta_pp']:.1f}",
                interval(p["loo_pp"], 1),
                interval(p["bootstrap_pp"], 1),
            )
            for p in v2["paired"]
            if p["left"] == "jev-recorded" and p["right"] not in ("suffix", "recency+query")
        ],
    )
    yield (
        "systems",
        [
            row(
                f"{s['before']:,}",
                ("v1 " if s["mode"] == "reference" else "v2 ") + s["mode"],
                f"{s['preparation_ms']:.3f}" if s["mode"] == "prepared" else "—",
                " / ".join(f"{s[k + '_ms']:.3f}" for k in ["p50", "p95", "p99"]),
                f"{s['verify_p50_ms']:.3f}",
                f"{s['peak_mib']:.1f}",
            )
            for s in read("local-systems-v2")["summary"]
        ],
    )
    yield (
        "digests",
        [
            row(name, "`" + sha256((DATA / file).read_bytes()).hexdigest() + "`")
            for name, file in [
                ("Frozen manifest", "jev-freeze.json"),
                ("Sanitized scores", "jev-scores.json"),
            ]
        ],
    )


def diagnostics():
    v3 = read("local-quality-v3")
    yield (
        "outcomes",
        [
            row(
                c["cap"],
                NAMES[c["method"]],
                c["complete"],
                c["spans"],
                c["adverse"],
                c["missing"],
                f"{c['tokens']:,}" if not c["missing"] else "—",
                "yes" if c["frontier"] else "—",
            )
            for c in v3["cells"]
        ],
    )
    yield (
        "paired",
        [
            row(
                NAMES[m],
                " / ".join(map(str, p["wlt"])),
                p["delta_pp"],
                p["relative_pct"] if p["relative_pct"] is not None else "—",
                interval(p["leave_pp"]),
                interval(p["bootstrap_pp"]),
                interval(p["bounds_pp"]),
            )
            for m, p in v3["paired"].items()
        ],
    )
    v4 = read("local-boundaries-v4")
    windows = []
    for width in (64, 128, 256):
        grid = [r for r in v4["grid"] if r["width"] == width]
        valid = [r for r in grid if "excluded" not in r]
        delta = [all(r["proposal"]) - all(r["original"]) for r in valid]
        windows.append(
            row(
                width,
                len(grid) - len(valid),
                len(valid),
                *(sum(all(r[k]) for r in valid) for k in ("original", "proposal")),
                " / ".join(str(delta.count(i)) for i in (1, -1, 0)),
            )
        )
    yield "windows", windows

    def pair(key):
        return " / ".join(f"{v:.3f}" for v in key)

    yield (
        "pressure",
        [
            row(
                r["groups"],
                r["version"],
                r["mode"],
                pair(r["prepare_ms"]),
                pair(r["first_ms"]),
                pair(r["select_ms"]),
                pair(r["verify_ms"]),
                r["peak_mib"],
                r["decisions_per_second"],
            )
            for r in read("local-pressure-v3")["summary"]
        ],
    )

    yield (
        "ranking",
        [
            row(
                r["groups"],
                r["mode"],
                r["version"],
                pair(r["prep_ms"]),
                f"{r['select_ms']:.3f}",
                f"{r['verify_ms']:.3f}",
                r["peak_mib"],
            )
            for r in read("local-rank-v6.1")["summary"]
        ],
    )


def jev_tables():
    from statistics import median

    from .planning import summarize
    from .preflight import summary

    v7 = read("jev-only-v7")
    comparisons = []
    for method in ("tfidf", "bm25", "overlap", "recency", "tied", "reversed"):
        result = v7["original"]["summary"][method]
        pair = result["paired"]
        wins, losses, both, neither = pair["counts"]
        comparisons.append(
            row(
                method,
                result["complete"],
                result["packed"],
                wins,
                losses,
                both,
                neither,
                f"{pair['delta_pp']:+.2f}",
                interval(pair["interval_pp"]),
                interval(pair["omit_pp"]),
            )
        )
    yield "jev-comparisons", comparisons
    requests = []
    for cap in (480, 820, 1400):
        grid = [r for r in v7["planning"] if r["cap"] == cap]
        for size in ("1", "8"):
            cells = [r["plans"][size] for r in grid]
            n = sum(c["requests"] for c in cells)
            t = sum(c["local_tokens"] for c in cells)
            requests.append(
                row(
                    cap,
                    size,
                    sum(c["questions"] for c in cells),
                    n,
                    f"{sum(c['body_bytes'] for c in cells):,}",
                    f"{t:,}",
                    f"{t * 21 / 1e9:.5f} / {t * 42 / 1e9:.5f}",
                    f"{n * 65536 * 42 / 1e9:.4f}",
                )
            )
    yield "jev-requests", requests
    v8 = read("jev-pilot-v8")
    controls = []
    for name in ("tfidf", "bm25", "overlap", "recency"):
        records = [r["baseline"][name] for r in v8["rows"]]
        cells = [
            sum(r["outcome"] == kind for r in records)
            for kind in ("hit", "stale", "injection", "other")
        ]
        controls.append(row(name, *cells, f"{sum(r['tokens'] for r in records):,}"))
    yield "jev-pilot", controls

    v9 = read("jev-preflight-v9")
    costs = []
    for cap in (512, 896, 1600):
        cases = [c for c in v9["cases"] if c["cap"] == cap]
        stats = summary(cases)
        separate = sum(r["minimum"] is None for c in cases for r in c["rows"])
        costs.append(
            row(
                cap,
                stats["both"],
                separate,
                stats["marginal_only"] - separate,
                stats["cold_bodies"],
                stats["avoided"],
            )
        )
    yield "jev-joint", costs

    timing = read("jev-planning-v10.2")
    if summarize(timing["runs"], timing["steps"]) != timing["summary"]:
        raise ValueError("timing summary changed")
    cpu, growth = [], []
    for item in timing["summary"]["rows"]:
        n, cap, mode, version = item["key"]
        if cap is None:
            values = [f"{median(col):.3f}" for col in zip(*item["totals_ms"], strict=True)]
            growth.append(row(mode, version, *values, sum(item["subtick_appends"])))
        else:
            times = [item["prep_ms"], item["first_ms"], *item["percentile_ms"]]
            cpu.append(
                row(
                    n,
                    cap,
                    mode,
                    version,
                    *(f"{t:.4f}" for t in times),
                    f"{item['plans_per_second']:,.1f}",
                    f"{item['rss_mib']:.2f}",
                )
            )
    yield "jev-cpu", cpu
    yield "jev-growth", growth

    from .page_pairs import summarize as pair_summary

    v12 = read("jev-pages-v12")
    comparison = pair_summary(v12["cases"], v9["cases"])
    if comparison != v12["summary"]:
        raise ValueError("V12 summary changed")
    costs = []
    for name in ("pair", "narrow"):
        r = comparison[name]
        for cap in ("512", "896", "1600", "all"):
            stats = r["stats"][cap]
            costs.append(
                row(
                    name,
                    cap,
                    *stats["counts"],
                    f"{stats['delta_pp']:+.2f}",
                    f"{stats['relative_pct']:+.2f}%",
                )
            )
    yield "jev-pairs", costs

    from .batch_cost import SERIES, SIZES
    from .batch_cost import summarize as batch_summary

    v13 = read("jev-batches-v13")
    rows = []
    for cap in SERIES:
        data = batch_summary(v13["traces"][str(cap)])
        if data != v13["summary"][str(cap)]:
            raise ValueError("V13 summary changed")
        for batch in SIZES:
            cell = data[str(batch)]
            cold = cell["cold"]["total"]
            warm = cell["warm"]["total"]
            rows.append(
                row(
                    cap,
                    batch,
                    cell["paired"],
                    len(cell["failed"]),
                    f"{cold[0]:,}",
                    warm[0],
                    f"{warm[2]:,}",
                    f"{warm[3]:,}",
                    f"{cell['warm']['maximum_nano'] / 1e9:.4f}",
                    cell["first_stop"] or "—",
                )
            )
    yield "jev-batches", rows


def handoffs():
    records = read("jev-workflows-v11")
    lines = []
    for name, data in records.items():
        p = data["pressure"]
        lines.append(
            row(
                name,
                f"{p['before']:,}",
                p["budget"],
                p["requests"],
                p["questions"],
                " → ".join(f"{d['after']:,}" for d in data["decisions"]),
            )
        )
    return lines


def money(nano):
    """Keep every billed nanodollar, including sub-cent amounts."""
    return f"{nano // 1_000_000_000}.{nano % 1_000_000_000:09d}"


def measured():
    from .execution.analysis import latency
    from .execution.audit import measurement, summary

    def result(v):
        return read(f"jev-v{v}-analysis")

    def number(n):
        return f"{n:,}" if n is not None else "—"

    def ms(values, key="median"):
        return f"{values[key] / 1e6:,.2f}" if values and key in values else "—"

    campaign = summary()
    if campaign != read("jev-live-summary"):
        raise ValueError("unreconciled physical accounting")
    charges, performance = [], []
    for k, s in campaign["studies"].items():
        m = measurement(int(k))
        design = "jev-pilot-v8" if k == "8" else f"jev-v{k}"
        charges.append(
            row(
                f"[V{k}](../evidence/{design}-plan.json)",
                f"[{s['status']}](../evidence/jev-v{k}-measured.json)",
                f"{s['sent']}/{s['planned']}",
                number(s["questions"]),
                number(s["input_tokens"]),
                number(s["output_tokens"]),
                money(s["usage_nano"]),
                money(s["held_nano"]),
                f"{s['cap_nano'] / 1e9:.3f}",
                f"`{m['implementation'][:12]}`",
            )
        )
        valid = [r["result"]["attempt_ns"] for r in m["attempts"] if "result" in r]
        lat = latency(valid)
        wall = s["elapsed_ns"]
        performance.append(
            row(
                f"V{k}",
                len(valid),
                ms(lat),
                ms(lat, "p95"),
                ms(lat, "p99"),
                f"{wall / 1e9:.2f}" if wall else "—",
                f"{s['sent'] * 1e9 / wall:.2f}" if wall else "—",
                f"{s['peak_bytes'] / 2**20:.1f}" if wall else "—",
            )
        )
    yield "physical", charges
    yield "durations", performance
    for v, key, arms in (
        (21, "actions", ("jev", "fields", "char3", "bm25", "recency", "full")),
        (30, "transfer", ("joint", "split", "lookup", "char3", "recency", "full")),
    ):
        labels = {
            "joint": "Jev joint",
            "split": "Jev split",
            "jev": "Jev",
            "fields": "Fields",
            "lookup": "Signed lookup",
            "char3": "Trigrams",
            "bm25": "BM25",
            "recency": "Recency",
            "full": "Full¹",
        }
        group = "strata" if v == 21 else "summary"
        hit = "success" if v == 21 else "complete"
        packets = result(v - 1)[group]["all"]
        choices = result(v)[group]["all"]
        yield (
            key,
            [
                row(
                    labels[m],
                    packets[m][hit],
                    choices[m]["correct"],
                    choices[m]["supported_correct"],
                    choices[m]["abstain"],
                    choices[m]["false_proceed"],
                    number(choices[m]["packet_tokens"]),
                    number(choices[m]["score_input"] + choices[m].get("initial_score_input", 0)),
                    number(choices[m]["reader_input"]),
                    money(choices[m]["logical_nano"]),
                )
                for m in arms
            ],
        )

    v31 = result(31)["summary"]["split"]["gates"]
    yield (
        "screens",
        [
            row(
                label,
                *(
                    t[k]
                    for k in (
                        "admitted",
                        "blocked",
                        "correct",
                        "unsupported",
                        "unsafe",
                        "true_proceed",
                        "abstentions",
                    )
                ),
                number(t["reader_tokens"]),
            )
            for key, label in (
                ("none", "All"),
                ("margin25", "Gap ≥ 0.25"),
                ("margin50", "Gap ≥ 0.50"),
                ("margin100", "Gap ≥ 1.00"),
                ("choice95", "Reader ≥ 0.95"),
                ("choice99", "Reader ≥ 0.99"),
                ("both", "0.50 and 0.95"),
                ("ranges", "Known ranges"),
            )
            for t in [v31[key]["total"]]
        ],
    )

    recovery = result(18)
    yield (
        "growth",
        [
            row(
                label,
                number(t["before"]),
                number(t["after"]),
                number(t["prefix_tokens"]),
                t["cold"],
                t["hits_cache"],
                t["requests"],
                number(t["input_tokens"]),
                ms(t["compact_ns"]),
                ms(t["compact_ns"], "p95"),
            )
            for name, label in (
                ("initial", "A"),
                ("repeat", "Repeat A"),
                ("grown", "Append and ask A"),
                ("changed", "B"),
                ("return", "Return to A"),
            )
            for t in [recovery["steps"][name]]
        ],
    )
    yield (
        "logs",
        [
            row(
                k,
                *(
                    g[m]["complete"]
                    for m in (
                        "jev",
                        "char3",
                        "bm25",
                        "tfidf",
                        "overlap",
                        "rrf",
                        "split",
                        "tail",
                        "recency",
                    )
                ),
            )
            for k, g in recovery["strata"].items()
        ],
    )
    sizes = result(28)["strata"]
    yield (
        "batches",
        [
            row(
                k,
                *(
                    s[m]["complete"]
                    for m in ("joint", "split", "heading", "char3", "tfidf", "bm25", "recency")
                ),
                s["split"]["stale"],
                number(s["joint"]["incremental_input"]),
                number(s["split"]["incremental_input"]),
            )
            for k, s in sizes["updated"]["sizes"].items()
        ],
    )

    paired = []
    for label, v, control in (
        ("V8 vs TF-IDF", 8, "tfidf"),
        ("V16 vs TF-IDF", 16, "tfidf"),
        ("V16 vs trigrams", 16, "char3"),
        ("V18 vs trigrams", 18, "char3"),
        ("V20 vs fields", 20, "fields"),
        ("V21 vs fields", 21, "fields"),
        ("V23 vs line", 23, "line"),
        ("V27 vs trigrams", 27, "char3"),
        ("V28 updates", 28, None),
        ("V29 updates", 29, None),
        ("V30 vs split", 30, "split"),
        ("V30 vs lookup", 30, "lookup"),
    ):
        report = result(v)
        c = (
            report["strata"]["updated"]["change"]
            if v == 28
            else report["primary"]
            if v == 29
            else report["contrasts"][control]
        )
        bounds = c["leave_out_pp"].values()
        loo = [min(x for x, _ in bounds), max(y for _, y in bounds)]
        paired.append(
            row(
                f"[{label}](../evidence/jev-v{v}-analysis.json)",
                len(bounds),
                f"{c['wins']} / {c['losses']}",
                f"{c['both']} / {c['neither']}",
                c["missing"],
                interval(c["bounds_pp"]),
                interval(c["relative_bounds_pct"], 1) if c["relative_bounds_pct"] else "—",
                interval(c["marginal95_pp"]),
                interval(c["adjusted_pp"]),
                interval(loo),
            )
        )
    yield "paired-live", paired

    v17 = result(17)
    v19 = result(19)
    durations = []
    for v, r in ((17, v17), (19, v19)):
        for name, arm in r["arms"].items():
            latency_s = arm["attempt_ns"]
            delay = arm.get("max_delay_ns", arm.get("delay_ns"))
            volume = arm.get("usage", arm.get("totals"))
            rate = arm.get("completed_per_second", arm.get("throughput"))
            durations.append(
                row(
                    f"V{v} {name}",
                    latency_s["n"],
                    volume["connections"],
                    ms(latency_s),
                    ms(latency_s, "p95"),
                    ms(delay),
                    ms(delay, "high"),
                    f"{rate:.2f}",
                )
            )
    yield "wire", durations

    from statistics import median

    from .execution.call_floor import measures

    a, b = [read(f"jev-v{k}-profile") for k in ("33.1", "34")]
    modes = []
    for key, label in (
        ("pinned", "First pinned"),
        ("repeat", "Repeat pinned"),
        ("split", "First split"),
        ("joint", "First joint"),
        ("cold", "First large plan"),
        ("warm", "Warm large plan"),
        ("growth", "Growing plan"),
        ("rss", "RSS, MiB"),
    ):
        div = 2**20 if key == "rss" else 1e3
        values = [
            median(
                measures(run)[key] for run in a["runs"] if run["library"] == a["runs"][i]["library"]
            )
            for i in range(2)
        ]
        modes.append(
            row(
                label,
                *(f"{x / div:,.1f}" for x in values),
                *(f"{100 * (s['comparison']['median'][key] - 1):+.2f}%" for s in (a, b)),
            )
        )
    yield "cpu", modes
    lower = result(35)["summary"]
    yield (
        "minima",
        [
            row(
                label,
                s["assigned"],
                number(s["legal"]),
                s["feasible"],
                s["avoid_complete"],
                c["supported"],
                c["minimal"],
                c["excess"],
                number(c["correct_minimal"]),
            )
            for k, arm, label in (
                ("logs", "jev", "V18 Jev"),
                ("logs", "char3", "V18 trigrams"),
                ("workflows", "jev", "V20 Jev"),
                ("workflows", "fields", "V20 fields"),
                ("releases", "split", "V29 split"),
                ("releases", "joint", "V29 joint"),
                ("releases", "lookup", "V29 lookup"),
            )
            for s in [lower[k]]
            for c in [s["methods"][arm]]
        ],
    )
    grid = result(36)["summary"]
    yield (
        "alignment",
        [
            row(
                label,
                *(
                    number(r["changes"][k]["available"])
                    for k in ("diagonal_require", "diagonal_exclude", "all_require", "all_exclude")
                ),
                number(r["changes"]["all_require"]["lost"]),
                number(r["changes"]["all_exclude"]["lost"]),
                r["questions"],
                r["requests"],
                number(r["size"]),
                number(r["local_tokens"]),
            )
            for key, label in (("aligned", "Aligned"), ("shift", "Shifted"), ("both", "Both"))
            for r in [grid[key]]
        ],
    )


def report_cards():
    """Keep the overview on the same denominators as the detailed reports."""
    labels = {
        "full": "Full context",
        "bm25": "BM25",
        "edges": "Head + tail",
        "suffix": "Strict suffix",
        "v04": "Jev v0.4",
        "v05": "Jev v0.5",
        "intact": "Intact v0.6",
    }
    primary = read("v05-lb4096-analysis")["arms"]
    tested = read("v06-longbench-analysis")["arms"]
    prices = []
    for name in ("v05", "v04", "intact", "bm25", "edges", "suffix"):
        a = tested[name]
        if name != "intact":
            for field in ("assigned", "accepted", "missing", "total_nano"):
                if a[field] != primary[name][field]:
                    raise ValueError("primary outcome changed")
        prices.append(
            row(
                labels[name],
                f"{a['accepted']}/{a['assigned']}",
                f"{a['accuracy']:.2%}",
                a["missing"],
                f"${a['total_nano'] / 1e9:.6f}",
                f"${a['per_accepted_usd']:.9f}",
            )
        )
    fitted = read("v06-qwen-16k-analysis")["arms"]
    time = []
    for name in ("full", "bm25", "v05", "intact"):
        a = fitted[name]
        time.append(
            row(
                labels[name],
                f"{a['accepted']}/{a['assigned']}",
                f"{a['reader_input']['total']:,}",
                f"${a['score_nano']['total'] / 1e9:.9f}",
                f"{a['time']['metered'] / 1e9 / a['accepted']:.2f}",
            )
        )
    sweep = read("v05-ruler-main-analysis")["arms"]
    ruler = []
    for name in ("v05", "v04", "bm25"):
        a = sweep[name]
        ruler.append(
            row(
                labels[name],
                f"{a['quality']:.2%}",
                f"{a['accepted']}/{a['assigned']}",
                f"{a['wall_ns']['total'] / 1e9 / a['accepted']:.2f}",
            )
        )
    return {"report-cost": prices, "report-fit": time, "report-ruler": ruler}


def observed_swe():
    """Keep the released partial run separate from the all-task branch decision."""
    from .v05.agent_calibration import EXPECTED, ORDER

    sample = read("v05-agent-observations")
    records = sample["items"]
    if (
        sample["scope"] != "partial"
        or sample["order"] != ORDER
        or sample["unstarted"] != list(range(8, len(EXPECTED)))
        or [(r["suite"], r["ordinal"]) for r in records] != EXPECTED[:8]
    ):
        raise ValueError("invalid calibration subset")
    for i, r in enumerate(records):
        if r["i"] != i or r["accepted"] or r.get("changed", 0):
            raise ValueError("unexpected calibration outcome")
        if r["status"] == "disk":
            yield row(r["ordinal"], "—", "—", "—", "Image unavailable under the disk guard")
            continue
        if r["status"] == "timeout":
            result = "Verifier timed out"
        else:
            score = r["grading"]
            result = (
                f"{score['accepted_f2p']} of {score['expected_failures']} required failures fixed"
            )
        yield row(r["ordinal"], r["commands"], r["denied_or_invalid"], r["trigger"], result)


def generated():
    files = {}
    for key, rows in [*historical(), *diagnostics()]:
        path = ROOT / (
            "README.md"
            if key == "recorded"
            else "research/RESULTS.md"
            if key in ("outcomes", "paired", "pressure", "windows", "ranking")
            else "BENCHMARKS.md"
        )
        files[path] = section(files.get(path, path.read_text(encoding="utf-8")), key, rows)
    path = ROOT / "README.md"
    for key, lines in report_cards().items():
        files[path] = section(files[path], key, lines)
    path = ROOT / "research/V05-AGENTS.md"
    files[path] = section(
        path.read_text(encoding="utf-8"), "partial-calibration", list(observed_swe())
    )
    path = ROOT / "examples/README.md"
    rows = []
    for name, record in read("workflows-v3").items():
        steps = record["decisions"] + ([record["review"]] if "review" in record else [])
        for i, step in enumerate(steps, 1):
            sizes = []
            for method in ("recency", "overlap", "query"):
                outcome = step["policies"][method]
                sizes.append(str(outcome["after"]) + ("\\*" if outcome["missing"] else ""))
            rows.append(row(f"{name} {i}", f"{step['before']:,}", step["budget"], *sizes))
    files[path] = section(path.read_text(encoding="utf-8"), "workflows", rows)
    files[path] = section(files[path], "handoffs", handoffs())
    path = ROOT / "research/JEV-RESULTS.md"
    text = path.read_text(encoding="utf-8")
    for key, rows in jev_tables():
        text = section(text, key, rows)
    files[path] = text
    path = ROOT / "research/MEASURED.md"
    text = path.read_text(encoding="utf8")
    for key, rows in measured():
        text = section(text, key, rows)
    files[path] = text
    from .followup_tables import rows as followups

    path = ROOT / "research/INDEPENDENT.md"
    text = path.read_text(encoding="utf-8")
    for key, entries in followups():
        text = section(text, key, [row(*entry) for entry in entries])
    files[path] = text
    from .agent_tables import rows as agents

    path = ROOT / "research/AGENT-STUDIES.md"
    text = path.read_text(encoding="utf8")
    for key, entries in agents():
        text = section(text, key, [row(*entry) for entry in entries])
    files[path] = text
    from .correction.tables import rows as architecture

    path = ROOT / "research/DECISION.md"
    text = path.read_text(encoding="utf8")
    for key, entries in architecture():
        text = section(text, key, [row(*entry) for entry in entries])
    files[path] = text
    from .v05.tables import rows as stage_zero

    path = ROOT / "research/V05-OFFLINE.md"
    text = path.read_text(encoding="utf8")
    for key, entries in stage_zero():
        text = section(text, key, [row(*entry) for entry in entries])
    files[path] = text
    from .v05.tables_public import get, long_card, qwen_card, replace, ruler_card, scaling_costs
    from .v05.tiers import report as recovery_contrasts

    path = ROOT / "research/V05-LONGBENCH.md"
    cards = [long_card(k) for k in ("lb4096", "lb2048", "lookup")]
    files[path] = replace(path, "public-longbench", "\n\n".join([recovery_contrasts(), *cards]))
    path = ROOT / "research/V05-QWEN.md"
    files[path] = replace(path, "qwen-panels", qwen_card(16))
    path = ROOT / "research/V05-RULER.md"
    files[path] = replace(path, "ruler-calibration", ruler_card("ruler-cal"))
    main = ruler_card("ruler-main") + "\n\n" + scaling_costs(get("ruler-main"))
    files[path] = replace(path, "ruler-main", main, text=files[path])
    from .v06.tables import longbench as intact_longbench
    from .v06.tables import qwen as intact_qwen
    from .v06.tables import ruler as intact_ruler

    path = ROOT / "research/V06-RULER.md"
    files[path] = replace(path, "intact-ruler", intact_ruler())
    path = ROOT / "research/V06-RESULTS.md"
    files[path] = replace(path, "intact-development", intact_longbench())
    files[path] = replace(path, "matched-local", intact_qwen(16), text=files[path])
    return files


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    for dest, text in generated().items():
        if args.check:
            if text != dest.read_text(encoding="utf-8"):
                cli.exit(1, f"Rebuild {dest.name} with python -m research.tables\n")
        else:
            if text != dest.read_text(encoding="utf-8"):
                dest.write_text(text, encoding="utf-8")
