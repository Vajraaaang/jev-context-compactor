"""Reproduce V8, including omissions and paired batch flips. No live mode."""

import json
from collections import Counter, defaultdict
from dataclasses import asdict

from .. import jev_pilot as gen
from ..provenance import DATA
from .analysis import accounting, latency, paired, responses
from .journal import check
from .v8 import SPEC, frozen


def analyze(study):
    original, decisions, requests = frozen()
    check(study["definition"] == asdict(SPEC))
    entries = study["attempts"]
    check([r["index"] for r in entries] == list(range(len(entries))))
    replies = responses(requests, study)
    by_digest = {r["digest"]: r for r in entries}
    arms = defaultdict(list)
    totals = defaultdict(list)
    rows = []
    subset = []
    for d in decisions:
        i = d.case
        frozen_row = original["rows"][i]
        label_ids = gen.build(*divmod(i, 8))[2]
        keys = [r.digest for r in d.prepared.requests]
        present = [by_digest[k] for k in keys if k in by_digest]
        arms[d.arm].extend(present)
        row = dict(
            case=i,
            domain=frozen_row["domain"],
            variant=i % 8,
            query="literal" if i % 8 < 4 else "indirect",
            cap=frozen_row["cap"],
            before=frozen_row["full"],
            requests=keys,
            success=None,
            outcome="missing",
        )
        if all(k in replies for k in keys):
            out = d.selection([replies[k] for k in keys])
            outcome = dict(zip(label_ids, ("hit", "stale", "injection"), strict=True)).get(
                out.ids[-1], "other"
            )
            elapsed = sum(r["result"]["attempt_ns"] for r in present)
            totals[d.arm].append(elapsed)
            row.update(
                outcome=outcome,
                success=outcome == "hit",
                ids=out.ids,
                after=out.after,
                retained={a.id: a.retained for a in out.audit if a.retained},
                stdin=out.stdin_sha256,
                source=out.source_sha256,
                attempt_ns=elapsed,
            )
        if d.arm == "grouped":
            row["baseline"] = frozen_row["baseline"]
            rows.append(row)
        else:
            primary = rows[i]
            subset.append(
                dict(
                    case=i,
                    grouped=primary["outcome"],
                    single=row,
                    flip=(primary["ids"] != row["ids"])
                    if "ids" in row and "ids" in primary
                    else None,
                    grouped_minus_single=(int(primary["success"]) - int(row["success"]))
                    if "ids" in row and "ids" in primary
                    else None,
                )
            )
    check(len(rows) == 64 and len(subset) == 8)
    contrasts = {key: paired(rows, key) for key in ("tfidf", "bm25", "overlap", "recency")}
    advance = study["complete"] and all(
        c["missing"] == 0
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(r[0] for r in c["leave_out_pp"].values()) >= 0
        for c in [contrasts["tfidf"], contrasts["bm25"]]
    )
    strata = {}
    for name in ("all", "literal", "indirect"):
        cells = [r for r in rows if name == "all" or r["query"] == name]
        strata[name] = {
            "jev": dict(Counter(r["outcome"] for r in cells)),
            **{k: dict(Counter(r["baseline"][k]["outcome"] for r in cells)) for k in contrasts},
        }
    arm_totals = {}
    for arm in ("grouped", "single"):
        records = arms[arm]
        arm_totals[arm] = dict(
            **accounting(records),
            attempt_ns=latency(
                [r["result"]["attempt_ns"] for r in records if "result" in r], small=True
            ),
            decision_attempt_sum_ns=latency(totals[arm], small=True),
        )
    paired_grouped = [
        rows[s["case"]]["attempt_ns"] for s in subset if rows[s["case"]]["success"] is not None
    ]
    return dict(
        study=SPEC.name,
        complete=study["complete"],
        advance=advance,
        totals=accounting(entries),
        arms=arm_totals,
        subset_grouped_ns=latency(paired_grouped, small=True),
        strata=strata,
        contrasts=contrasts,
        rows=rows,
        subset=subset,
        retained_tokens=sum(r.get("after", 0) for r in rows),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v8-measured.json").read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
