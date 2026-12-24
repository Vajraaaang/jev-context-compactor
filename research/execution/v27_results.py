"""Reconstruct the different objectives, corrections and charged physical work."""

import json
from collections import Counter
from dataclasses import asdict

from ..provenance import DATA
from .analysis import accounting, latency, paired, responses
from .journal import check
from .v16 import outcome
from .v24 import resolve
from .v27 import CONTROLS, histories, plans, prepare


def analyze(record):
    spec, reqs, _ = prepare()
    check(record["definition"] == asdict(spec))
    entries = record["attempts"]
    replies = responses(reqs, record)
    usage = accounting(entries)
    manifest = json.loads((DATA / "jev-v27-manifest.json").read_bytes())
    records = record.get("timings", [])
    orders = {x[0]: x[1:] for x in records if len(x) == 9}
    stats = {x[0]: x[1:] for x in records if len(x) == 16}
    check(len(orders) + len(stats) == len(records))
    for order in orders.values():
        check(sorted(order) == list(range(8)))
    if record["complete"]:
        check(set(orders) == set(range(0, 32, 2)) and set(stats) == set(range(32)))
        check(
            sum(r[3] for r in stats.values()) == usage["input_tokens"]
            and sum(r[4] for r in stats.values()) == usage["output_tokens"]
        )
    rows = []
    for i, series in enumerate(histories()):
        if i in stats:
            check(stats[i][:3] == [4, 3, 1] and min(stats[i][5:]) > 0)
        for k, (c, p) in enumerate(zip(series.cases, plans(series), strict=True)):
            baseline = manifest["rows"][4 * i + k]
            item = dict(
                index=4 * i + k,
                domain=c.domain,
                stage=c.variant,
                source=baseline["source"],
                baseline=baseline["baseline"],
                success=None,
                outcome="missing",
                objective="AB"[k % 2],
            )
            if i in stats and 2 * (i // 2) in orders:
                out = resolve(p, replies, c)
                check(out and out.source_sha256 == item["source"] and out.after <= c.cap)
                item.update(outcome(c, out))
                item.update(success=item["outcome"] == "hit", before=out.before, cap=out.budget)
            rows.append(item)
    quality = {}
    for stage in ("all", "initial", "unchanged", "updated"):
        part = [x for x in rows if stage in ("all", x["stage"])]
        observed = [x for x in part if x["success"] is not None]
        quality[stage] = dict(
            assigned=len(part),
            observed=len(observed),
            jev=sum(x["success"] for x in observed),
            stale=sum(any(x["risk"]) for x in observed),
            controls={
                name: sum(x["baseline"][name]["outcome"] == "hit" for x in part)
                for name in CONTROLS
            },
        )
    deltas = Counter()
    for i in range(0, len(rows), 4):
        for a, b in zip(rows[i : i + 2], rows[i + 2 : i + 4], strict=True):
            if a["success"] is not None and b["success"] is not None:
                deltas[
                    b["stage"]
                    + "-"
                    + (
                        "both"
                        if a["success"] and b["success"]
                        else "lost"
                        if a["success"]
                        else "recovered"
                        if b["success"]
                        else "neither"
                    )
                ] += 1
    timing = {}
    for label, steps in (("original", (0, 1)), ("repeat", (2,)), ("grown", (3, 4))):
        timing[label] = {
            key: latency([s[5 + 2 * k + j] for s in stats.values() for k in steps])
            for j, key in enumerate(("compact_ns", "verify_ns"))
        }
    return dict(
        complete=record["complete"],
        assigned_pairs=16,
        verified_pairs=len(orders),
        usage=usage,
        joins=sum(s[2] for s in stats.values()),
        cache_hits=sum(s[1] for s in stats.values()),
        cancelled_waiters=2 * len(orders),
        completion_order_changes=sum(o != list(range(8)) for o in orders.values()),
        timing=timing,
        peak_bytes=record.get("peak_bytes"),
        elapsed_ns=record.get("elapsed_ns"),
        quality=quality,
        changes=dict(deltas),
        rows=rows,
        contrasts={k: paired(rows, k) for k in CONTROLS},
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v27-measured.json").read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
