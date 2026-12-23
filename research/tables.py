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
