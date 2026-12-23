"""Offline trace reconstruction, including adverse retention and exact cache accounting."""

import json
from collections import Counter
from dataclasses import asdict

from jev_compactor.tokens import _encoding

from ..controls.matched import CONTROLS, order
from ..provenance import DATA
from .analysis import accounting, latency, paired, responses
from .journal import check
from .v16 import contains, outcome
from .v18 import STEPS, prepare, traces, views

ARMS = (*CONTROLS, "tail")


def common(a, b):
    return next(
        (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
    )


def stage(case, p, out):
    values = [s for receipt in out.receipts for s in receipt.scores]
    by_rank = order({str(i): s for i, s in enumerate(values)}, p._options)

    def supports(i):
        return contains({v.block.id: v.ranges for v in p._options[i].views}, case.required[0])

    rank = next(n for n, i in enumerate(by_rank, 1) if supports(i))
    chosen = next(i for i in by_rank if p._options[i].index == 1)
    survived = "source0" in out.ids
    kept = outcome(case, out)
    check((kept["outcome"] == "hit") == (survived and supports(chosen)))
    return dict(
        **kept,
        success=kept["outcome"] == "hit",
        best_rank=rank,
        correct_page=supports(chosen),
        exchange=survived,
        winning_page=chosen,
        siblings_tied=sum(
            s == values[chosen] and p._options[i].index == 1 for i, s in enumerate(values)
        )
        > 1,
    )


def summary(rows):
    counts = {}
    for arm in ("jev", *ARMS):
        chosen = [r if arm == "jev" else r["baseline"][arm] for r in rows]
        valid = [r for r in chosen if r["outcome"] != "missing"]
        counts[arm] = dict(
            assigned=len(rows),
            observed=len(valid),
            complete=sum(r["outcome"] == "hit" for r in valid),
            packed=sum(r["after"] for r in valid),
            risks=[sum(r["risk"][i] for r in valid) for i in range(3)],
        )
    valid = [r for r in rows if r["outcome"] != "missing"]
    counts["jev"].update(
        visible=len(rows),
        correct_page=sum(r["correct_page"] for r in valid),
        exchange_omitted=sum(not r["exchange"] for r in valid),
        wrong_page_kept=sum(r["exchange"] and not r["success"] for r in valid),
        top_overall=sum(r["best_rank"] == 1 for r in valid),
        ties=sum(r["siblings_tied"] for r in valid),
    )
    return counts


def analyze(record):
    spec, requests, _ = prepare()
    check(record["definition"] == asdict(spec))
    manifest = json.loads((DATA / "jev-v18-manifest.json").read_bytes())
    replies = responses(requests, record)
    entries = record["attempts"]
    charges = {e["digest"]: e["result"] for e in entries if "result" in e}
    timings = record.get("timings", [])
    clock = {(t[0], t[1]): t[2:] for t in timings}
    check(len(clock) == len(timings) <= 240 and (not record["complete"] or len(clock) == 240))
    rows = []
    primary = []
    restore = Counter()
    examined = set()
    for i, (trace, frozen) in enumerate(zip(traces(), manifest["rows"], strict=True)):
        previous = []
        outputs = []
        cache = set()
        for j, c in enumerate(trace.decisions):
            f = frozen["cases"][(0, 0, 1, 2, 1)[j]]
            p = views(c, trace.width)
            keys = [r.digest for r in p.requests]
            check(keys == f["digests"])
            row = dict(
                index=i,
                domain=c.domain,
                objective=c.variant,
                step=STEPS[j],
                width=trace.width,
                cap=c.cap,
                before=p.before,
                source=f["source"],
                success=None,
                outcome="missing",
                cold=len(keys),
            )
            if j in (2, 3):
                row["baseline"] = f["baseline"]
                primary.append(row)
            if (i, j) in clock:
                prep, append, elapsed, verify, sends, hits, shared, inp, output = clock[i, j]
                check(
                    min(elapsed, verify) > 0
                    and shared == 0
                    and (prep > 0) == (j == 0)
                    and (append > 0) == (j == 0)
                )
                new = [k for k in keys if k not in cache]
                check(
                    sends == len(new)
                    and sends + hits == len(keys)
                    and not examined.intersection(new)
                )
                check(all(k in charges for k in keys))
                check(inp == sum(charges[k]["input_tokens"] for k in new))
                check(output == sum(charges[k]["output_tokens"] for k in new))
                cache.update(keys)
                examined.update(new)
                out = p.resolve([replies[k] for k in keys])
                p.verify(out)
                check(f["source"] == out.source_sha256)
                tokens = _encoding().encode_ordinary(out.stdin.decode())
                row.update(
                    **stage(c, p, out),
                    prefix_tokens=common(previous, tokens),
                    cold_cost_nano=sum(charges[k]["input_tokens"] for k in keys) * 21,
                    requests=sends,
                    hits_cache=hits,
                    input_tokens=inp,
                    output_tokens=output,
                    prep_ns=prep,
                    append_ns=append,
                    compact_ns=elapsed,
                    verify_ns=verify,
                )
                previous = tokens
                if j in (1, 4):
                    check(row["stdin"] == outputs[0 if j == 1 else 2]["stdin"] and sends == 0)
                if j == 4:
                    missing = not contains(outputs[3]["retained"], c.required[0])
                    restore["completed"] += 1
                    restore["absent_in_B"] += missing
                    restore["recovered"] += missing and row["success"]
                    restore["lost_after_append"] += (
                        outputs[0]["success"] and not outputs[2]["success"]
                    )
                    restore["gained_after_append"] += (
                        not outputs[0]["success"] and outputs[2]["success"]
                    )
                    restore["changed_payload"] += outputs[2]["stdin"] != outputs[3]["stdin"]
                    restore["stale_on_return"] += row["risk"][0]
            rows.append(row)
            outputs.append(row)
    check(len(primary) == 96 and (not record["complete"] or examined == set(charges)))
    contrasts = {name: paired(primary, name, comparisons=len(ARMS)) for name in ARMS}
    strata = {
        f"{w}-{t}": summary([r for r in primary if r["width"] == w and r["objective"] == t])
        for w in (512, 1024)
        for t in ("A", "B")
    }
    by_step = {}
    for step in STEPS:
        ok = [r for r in rows if r["step"] == step and r["success"] is not None]
        by_step[step] = dict(
            n=len(ok),
            **{
                k: sum(r[k] for r in ok)
                for k in (
                    "before",
                    "after",
                    "cold",
                    "requests",
                    "hits_cache",
                    "input_tokens",
                    "output_tokens",
                    "prefix_tokens",
                    "cold_cost_nano",
                )
            },
            **{
                k: latency([r[k] for r in ok if r[k]])
                for k in ("prep_ns", "append_ns", "compact_ns", "verify_ns")
            },
        )
    advance = record["complete"] and all(
        c["missing"] == 0
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(b[0] for b in c["leave_out_pp"].values()) >= 0
        for c in contrasts.values()
    )
    return dict(
        study=spec.name,
        complete=record["complete"],
        advance=advance,
        summary=summary(primary),
        strata=strata,
        contrasts=contrasts,
        restore=dict(restore),
        rows=rows,
        steps=by_step,
        totals=accounting(entries),
        peak_bytes=record.get("peak_bytes"),
        elapsed_ns=record.get("elapsed_ns"),
        attempts=latency([r["attempt_ns"] for r in charges.values()]),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v18-measured.json").read_bytes())),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    )
