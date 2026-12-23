"""Offline selection, paired quality and exposure analysis. No model callbacks."""

import asyncio
import json
from collections import defaultdict
from dataclasses import asdict
from statistics import mean

from ..controls.matched import CONTROLS, order, score
from ..provenance import DATA
from .analysis import accounting, latency, paired, responses
from .journal import check
from .v16 import VARIANTS, outcome, prepare, staged


def rank(values, p, required):
    indices = order(values, p._options)
    position = {
        v.block.id: index + 1 for index, i in enumerate(indices) for v in p._options[i].views
    }
    return [position[key] for key, _, _ in required]


async def replay(record, spec, requests):
    manifest = json.loads((DATA / "jev-v16-manifest.json").read_bytes())
    check(record["definition"] == asdict(spec))
    entries = record["attempts"]
    check([r["index"] for r in entries] == list(range(len(entries))))
    replies = responses(requests, record)
    grouped = {}
    single = {}
    by_hash = {x["digest"]: x for x in entries}
    assigned = defaultdict(list)
    timings = record.get("timings", [])
    check(len(timings) <= 224 and (not record["complete"] or len(timings) == 224))
    for j, (i, case, arm, p) in enumerate(staged()):
        fixed = manifest["rows"][i]
        keys = [r.digest for r in p.requests]
        assigned[arm].extend(by_hash[k] for k in keys if k in by_hash)
        row = dict(
            index=i,
            domain=case.domain,
            variant=case.variant,
            success=None,
            outcome="missing",
            cap=case.cap,
            before=p.before,
            requests=keys,
        )
        if arm == "grouped":
            row["baseline"] = fixed["baseline"]
            fields = await score(case.task, p)
            for name, values in fields.items():
                row["baseline"][name]["rank"] = rank(values, p, case.required)
            grouped[i] = row
        else:
            single[i] = row
        if j < len(timings):
            t = timings[j]
            check(t[:2] == [i, int(arm == "single")] and len(t) == 5 and min(t[2:]) > 0)
            row.update(prep_ns=t[2], compact_ns=t[3], verify_ns=t[4])
        if all(k in replies for k in keys) and j < len(timings):
            out = p.resolve([replies[k] for k in keys])
            p.verify(out)
            check(out.source_sha256 == fixed["source"] and out.coverage.scored == 8)
            scores = [s for r in out.receipts for s in r.scores]
            values = {str(k): s for k, s in enumerate(scores)}
            row.update(**outcome(case, out), rank=rank(values, p, case.required))
            row["success"] = row["outcome"] == "hit"
            row["scores"] = scores
            check(row["success"] == (max(row["rank"]) <= len(case.required)))
        elif j < len(timings):
            raise ValueError("decision reported with missing physical response")
    return list(grouped.values()), single, assigned


def summarize(rows):
    methods = {}
    for method in ("jev", *CONTROLS):
        cells = [r if method == "jev" else r["baseline"][method] for r in rows]
        valid = [x for x in cells if x["outcome"] != "missing"]
        methods[method] = dict(
            assigned=len(rows),
            observed=len(valid),
            complete=sum(x["outcome"] == "hit" for x in valid),
            spans=sum(sum(x["hits"]) for x in valid),
            eligible=sum(len(x["hits"]) for x in valid),
            risks=sum(sum(x["risk"]) for x in valid),
            packed=sum(x["after"] for x in valid),
            mrr=round(mean(1 / min(x["rank"]) for x in valid), 6) if valid else None,
        )
    return methods


def analyze(record):
    spec, reqs, _ = prepare()
    rows, single, assigned = asyncio.run(replay(record, spec, reqs))
    check(len(rows) == 192 and len(single) == 32)
    contrasts = {k: paired(rows, k, comparisons=len(CONTROLS)) for k in CONTROLS}
    strata = {v: summarize([r for r in rows if r["variant"] == v]) for v in VARIANTS}
    comparisons = []
    for i, s in single.items():
        g = rows[i]
        valid = s["success"] is not None and g["success"] is not None
        comparisons.append(
            dict(
                index=i,
                single=s,
                grouped=g["outcome"],
                flipped=(s["ids"] != g["ids"]) if valid else None,
                difference=(int(g["success"]) - int(s["success"])) if valid else None,
            )
        )
    changes = {}
    for v in ("indirect", "revision", "injection", "switch"):
        pairs = [
            (a, b)
            for a, b in zip(rows[::6], rows[VARIANTS.index(v) :: 6], strict=True)
            if a["success"] is not None and b["success"] is not None
        ]
        changes[v] = dict(
            paired=len(pairs),
            flips=sum(a["ids"] != b["ids"] for a, b in pairs),
            lost=sum(a["success"] and not b["success"] for a, b in pairs),
            gained=sum(b["success"] and not a["success"] for a, b in pairs),
            both=sum(a["success"] and b["success"] for a, b in pairs),
        )
    by_arm = {}
    for arm, cases in (("grouped", rows), ("single", list(single.values()))):
        by_arm[arm] = dict(
            totals=accounting(assigned[arm]),
            timings={
                key: latency([r[key] for r in cases if key in r])
                for key in ("prep_ns", "compact_ns", "verify_ns")
            },
        )
    valid = [r["result"] for r in record["attempts"] if "result" in r]
    timing = {k: latency([r[k] for r in valid]) for k in ("attempt_ns", "exchange_ns", "wire_ns")}
    gate = record["complete"] and all(
        c["missing"] == 0
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(a for a, b in c["leave_out_pp"].values()) >= 0
        for c in contrasts.values()
    )
    return dict(
        study=spec.name,
        complete=record["complete"],
        advance=gate,
        totals=accounting(record["attempts"]),
        by_arm=by_arm,
        latency=timing,
        per_second=len(valid) * 1e9 / record["elapsed_ns"] if record["complete"] else None,
        peak_bytes=record.get("peak_bytes"),
        summary=summarize(rows),
        strata=strata,
        contrasts=contrasts,
        changes=changes,
        rows=rows,
        subset=comparisons,
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v16-measured.json").read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
