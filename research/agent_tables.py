"""Table rows for the agent integration report, using only archived numeric results."""

from statistics import median

from .execution import repeated
from .followup_tables import charge, ms, number, result
from .tables import read


def methods():
    data = result(58)["summary"]["totals"]
    controls = result(59)["totals"]
    return [
        ("Grouped Jev", data["linked"]),
        ("Jev joint", data["joint"]),
        ("Jev pages", data["segmented"]),
        ("Signed lookup", data["join"]),
        ("Header lookup", data["section"]),
        ("BM25", data["bm25"]),
        ("Trigrams", data["char3"]),
        ("Issue BM25", controls["bm25"]),
        ("Issue TF-IDF", controls["tfidf"]),
        ("Issue trigrams", controls["char3"]),
        ("Issue fusion", controls["rrf"]),
        ("Known path", controls["known"]),
        ("Full", data["full"]),
    ]


def rows():
    catalog = result(53)["totals"]
    labels = {
        "jev": "Jev",
        "directory": "Current directory",
        "bm25": "BM25",
        "tfidf": "TF-IDF",
        "char3": "Trigrams",
        "overlap": "Overlap",
        "rrf": "Rank fusion",
        "split": "Clause split",
        "recency": "Greedy recency",
        "suffix": "Strict suffix",
        "masked": "Mask older observations",
        "permuted": "Permutation",
        "full": "Full",
    }
    yield (
        "patch53",
        [
            (
                name,
                d["complete"],
                d["stale"],
                number(d["tokens"]),
                number(d.get("passed")),
                number(d.get("abstain")),
                charge(d.get("patch_exposure_nano", 0), d.get("passed")),
            )
            for k, name in labels.items()
            for d in [catalog[k]]
        ],
    )
    yield (
        "paths58",
        [
            (
                label,
                d["complete"],
                d["correct"],
                d["supported"],
                d["abstain"],
                d["false_proceed"],
                d["unsupported"],
                number(d.get("score_in", 0)),
                number(d["reader_in"]),
                charge(d.get("charge_nano", d.get("cost_nano")), d["correct"]),
            )
            for label, d in methods()
        ],
    )
    yield (
        "switch56",
        [
            (
                d["size"],
                "AB"[d["objective"]],
                number(d["before"]),
                number(d["after"]),
                d["requests"],
                d["reused"],
                number(d["provider_input"]),
                *(
                    ms(d["ns"][k])
                    for k in ("prepare", "plan", "resolve", "pack", "verify", "total")
                ),
            )
            for d in result(56)["rows"]
        ],
    )
    entries = []
    for v, d in read("agent-usage")["studies"].items():
        if not d["sent"]:
            continue
        times = d["attempt_ns"]
        entries.append(
            (
                f"[V{v}](../evidence/agent-v{v}-measured.json)",
                d["sent"],
                number(d["questions"]),
                number(d["input_tokens"]),
                number(d["output_tokens"]),
                charge(d["usage_nano"]),
                ms(times["median"]),
                ms(times.get("p95")),
                ms(times.get("p99")),
                d["new_connections_valid"],
                f"{d['sent'] * 1e9 / d['elapsed_ns']:.2f}",
                f"{d['peak_bytes'] / 2**20:.1f}",
            )
        )
    yield "usage59", entries
    profile = read("jev-v61-profile")
    entries = []
    for field in (*repeated.NAMES, "verified"):
        values = []
        for arm in ("base", "candidate"):
            metrics = [repeated.metrics(pair[arm]) for pair in profile["runs"]]
            values += [
                ms(median(m[field] for m in metrics)),
                ms(median(m[field + "_cold"] for m in metrics)) if field != "verified" else "—",
            ]
        entries.append(
            (field, *values, f"{100 * (profile['analysis']['medians'][field] - 1):+.2f}%")
        )
    yield "performance61", entries
