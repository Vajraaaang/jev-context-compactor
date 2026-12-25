"""Stage 0A tables. Preserve all assignments, even when a refusal lacks probe fields."""

import json

from research.v05.cases import ARMS, CAPS, FAMILIES, SIZES
from research.v05.report import FILE, verify_artifact

NAMES = dict(
    zip(ARMS, ("v0.4", "v0.5", "Masking", "BM25", "Dependency BM25", "Suffix"), strict=True)
)


def rows():
    data = json.loads(FILE.read_bytes())
    verify_artifact(data)
    summary = data["paired_summary"]
    arms = summary["arms"]
    services = data["services_summary"]
    traffic = []
    performance = []
    for arm, name in NAMES.items():
        a = arms[arm]
        traffic.append(
            (
                name,
                *(
                    f"{a[k]:,}"
                    for k in (
                        "misses",
                        "hits",
                        "duplicates",
                        "questions",
                        "wire",
                        "scoring",
                        "reader",
                    )
                ),
                sum(a["refusals"].values()),
            )
        )
        wt, cpu = a["wall_ns"], a["cpu_ns"]
        performance.append(
            (
                name,
                *(f"{d[k] / 1e6:,.2f}" for d in (wt, cpu) for k in ("p50", "p95", "total")),
                f"{a['peak_bytes']:,}",
            )
        )
    yield "v05-traffic", traffic
    yield "v05-timing", performance
    by_family = []
    for f in FAMILIES:
        a, b = (arms[k]["families"][f] for k in ("v04", "v05"))
        diff = f"{1 - b['misses'] / a['misses']:.2%}" if a["misses"] else "—"
        by_family.append(
            (
                f,
                a["triggered"],
                a["assignments"] - a["triggered"],
                f"{a['misses']:,}",
                f"{b['misses']:,}",
                diff,
                f"{a['scoring']:,}",
                f"{b['scoring']:,}",
            )
        )
    yield "v05-families", by_family
    log_rows = []
    for size in SIZES:
        cells = {
            arm: [r for r in data["paired"]["logs-" + arm]["rows"] if r["timeline"] == str(size)]
            for arm in ARMS
        }
        assert all(
            cells["mask"]
            and [(r["cap"], r["after"], r["retained"]) for r in cells[arm]]
            == [(r["cap"], r["after"], r["retained"]) for r in cells["mask"]]
            for arm in ("bm25", "linked", "suffix")
        )

        def results(arm, cells=cells):
            rows = cells[arm]
            assert [r["cap"] for r in rows] == list(CAPS)
            return " / ".join(f"{r['after']:,}" if "refusal" not in r else "refused" for r in rows)

        log_rows.append(
            (
                f"{size:,}",
                f"{cells['v05'][0]['before']:,}",
                *(results(a) for a in ("v04", "v05", "mask")),
            )
        )
    yield "v05-logs", log_rows
    checkpoints = []
    for k in ("turn", "epoch"):
        s = services[k]
        p = s["prefix"]
        checkpoints.append(
            (
                k,
                s["reset"],
                f"{p['stable']}/{p['transitions']}",
                f"{p['fraction']:.2%}",
                f"{p['shared_bytes']:,} / {p['previous_bytes']:,}",
                s["misses"],
                f"{s['after']:,}",
                f"{s['recovered']:,} / {s['omitted']:,}",
            )
        )
    yield "v05-prefix", checkpoints
