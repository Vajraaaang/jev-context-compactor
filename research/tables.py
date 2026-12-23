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
            dest.write_text(text, encoding="utf-8")
