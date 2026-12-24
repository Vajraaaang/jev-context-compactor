"""Independent offline evidence, head-to-head comparisons and reader-utility checks."""

import json
import sys
from collections import Counter
from dataclasses import asdict

from ..provenance import DATA
from . import actions, choice, v23, v24, v25
from .analysis import accounting, latency, paired, responses
from .journal import RATE, check
from .v16 import outcome


def summarize(rows, methods):
    results = {}
    for subset in ("all", "literal", "symptom", "same", "separate"):
        items = [
            r
            for r in rows
            if subset in ("all", r["task"], "same" if r["same_batch"] else "separate")
        ]
        results[subset] = {}
        for key in methods:
            cells = [r["arms"][key] for r in items if key in r["arms"]]
            results[subset][key] = dict(
                assigned=len(items),
                observed=len(cells),
                hits=sum(c["outcome"] == "hit" for c in cells),
                decoy=sum(c["risk"][0] for c in cells),
                packed=sum(c["after"] for c in cells),
            )
    return results


def header(record):
    valid = [x["result"] for x in record["attempts"] if "result" in x]
    return dict(
        complete=record["complete"],
        usage=accounting(record["attempts"]),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        request_ns=latency([v["attempt_ns"] for v in valid]),
        decision_ns=latency([t[1] for t in record.get("timings", [])]),
    )


def original():
    record, replies = v24.base()
    source = json.loads((DATA / "jev-v23-manifest.json").read_bytes())["rows"]
    rows = []
    for i, (e, r) in enumerate(zip(v23.corpus(), source, strict=True)):
        c = e.task
        p = v23.prepared(e)
        out = v24.resolve(p, replies, c)
        arms = dict(full=r["full"], **r["baseline"])
        row = dict(
            index=i,
            domain=c.domain,
            task=c.variant,
            same_batch=e.same,
            arms=arms,
            success=None,
            baseline=r["baseline"],
            overlap=r["overlap"],
        )
        if out is not None:
            check(out.source_sha256 == r["source"])
            arms["jev"] = outcome(c, out)
            rank = v24.ranked(out)
            scores = [v for receipt in out.receipts for v in receipt.scores]
            row.update(
                success=arms["jev"]["outcome"] == "hit",
                target_rank=1 + rank.index(r["page"]),
                decoy_rank=1 + rank.index(r["decoy"]),
                tied=scores[rank[0]] == scores[rank[1]],
                top=rank[:2],
                scores=scores,
            )
            check(row["success"] == (row["target_rank"] == 1))
        rows.append(row)
    contrasts = {k: paired(rows, k, comparisons=8) for k in v23.METHODS}
    gate = record["complete"] and all(
        c["missing"] == 0
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(x[0] for x in c["leave_out_pp"].values()) >= 0
        for c in contrasts.values()
    )
    for r in rows:
        del r["baseline"]
    return dict(
        **header(record),
        advance=gate,
        contrasts=contrasts,
        rows=rows,
        summary=summarize(rows, ("jev", *v23.METHODS, "full")),
        target_rank=dict(Counter(str(r["target_rank"]) for r in rows if "target_rank" in r)),
    )


def comparisons():
    spec, requests, _ = v24.prepare()
    record = json.loads(v25.PARENT.read_bytes())
    check(asdict(spec) == record["definition"])
    answers = responses(requests, record)
    before = original()
    rows = []
    for i, c, top, p in v24.selection_list():
        if len(rows) == i:
            previous = before["rows"][i]
            rows.append(
                dict(
                    index=i,
                    domain=c.domain,
                    task=c.variant,
                    same_batch=previous["same_batch"],
                    arms={"jev": previous["arms"]["jev"]},
                    shortlisted=previous["target_rank"] <= 2,
                    success=None,
                    baseline={"jev": previous["arms"]["jev"]},
                )
            )
        r = rows[i]
        method = "pair" if top[0] < top[1] else "reverse"
        out = v24.resolve(p, answers, c)
        if out is not None:
            cell = outcome(c, out)
            scores = out.receipts[0].scores
            cell.update(order=top, scores=scores, tied=scores[0] == scores[1])
            r["arms"][method] = cell
            if method == "pair":
                r["success"] = cell["outcome"] == "hit"
    contrast = paired(rows, "jev", comparisons=1)
    comparable = [r for r in rows if len(r["arms"]) == 3]
    flips = [
        r["index"]
        for r in comparable
        if r["arms"]["pair"]["stdin"] != r["arms"]["reverse"]["stdin"]
    ]
    sizes = {
        name: accounting([x for x in record["attempts"] if x["index"] % 2 == i])
        for i, name in enumerate(("pair", "reverse"))
    }
    summary = summarize(rows, ("jev", "pair", "reverse"))
    token_ratio = sizes["pair"]["input_tokens"] / before["usage"]["input_tokens"]
    gate = (
        record["complete"]
        and len(comparable) == 64
        and len(flips) / 64 <= 0.05
        and token_ratio <= 0.25
        and contrast["bounds_pp"][0] >= 5
        and contrast["marginal95_pp"][0] > 0
        and min(x[0] for x in contrast["leave_out_pp"].values()) >= 0
        and all(
            summary[s]["pair"]["hits"] >= summary[s]["jev"]["hits"] for s in ("literal", "symptom")
        )
    )
    for r in rows:
        del r["baseline"]
    return dict(
        **header(record),
        advance=gate,
        contrast=contrast,
        flips=flips,
        complete_pairs=len(comparable),
        shortlist=sum(r["shortlisted"] for r in rows),
        additional_input_ratio=token_ratio,
        stages=sizes,
        summary=summary,
        rows=rows,
    )


def classify():
    record = json.loads((DATA / "jev-v25-measured.json").read_bytes())
    decisions = actions.decisions(record, v25.prepare, choice.ROUTES)
    data = json.loads((DATA / "jev-v25-manifest.json").read_bytes())
    rows = []
    for e, row in zip(v23.corpus(), data["rows"], strict=True):
        arms = {}
        for method, p in row["arms"].items():
            decision, n = decisions.get(p["reader"], (None, None))
            score = p["score_input"]
            arms[method] = dict(
                supported=p["outcome"] == "hit",
                choice=decision,
                correct=decision == e.truth if decision is not None else None,
                tokens=p["after"],
                score_input=score,
                reader_input=n,
                total_nano=(score + n) * RATE if n is not None else None,
            )
        rows.append(
            dict(
                index=row["index"],
                domain=e.task.domain,
                task=e.task.variant,
                same_batch=e.same,
                truth=e.truth,
                arms=arms,
            )
        )
    strata = {}
    for s in ("all", "literal", "symptom", "same", "separate"):
        part = [
            r for r in rows if s in ("all", r["task"], "same" if r["same_batch"] else "separate")
        ]
        strata[s] = {}
        for method in v25.ARMS:
            result = actions.per_arm(part, method)
            for key in ("false_proceed", "unsupported_proceed"):
                del result[key]
            result["wrong"] = result["observed"] - result["correct"] - result["abstain"]
            result["changed"] = sum(
                row["arms"][method]["choice"] != row["arms"]["jev"]["choice"]
                for row in part
                if row["arms"][method]["choice"] is not None
                and row["arms"]["jev"]["choice"] is not None
            )
            strata[s][method] = result
    pairs = {
        f"{a}_vs_{b}": actions.contrast(rows, b, primary=a, comparisons=5)
        for a, b in [
            ("pair", "jev"),
            ("jev", "line"),
            ("jev", "char3"),
            ("jev", "bm25"),
            ("jev", "recency"),
        ]
    }
    c = pairs["pair_vs_jev"]
    gate = (
        record["complete"]
        and not c["missing"]
        and c["bounds_pp"][0] >= 5
        and c["adjusted_pp"][0] > 0
        and min(x[0] for x in c["leave_out_pp"].values()) >= 0
    )
    first = json.loads((DATA / "jev-v24-analysis.json").read_bytes())
    return dict(
        **header(record),
        rows=rows,
        strata=strata,
        contrasts=pairs,
        downstream=gate,
        promote=gate and first["advance"],
    )


if __name__ == "__main__":
    analyze = {"v23": original, "v24": comparisons, "v25": classify}[sys.argv[1]]
    print(json.dumps(analyze(), separators=(",", ":"), allow_nan=False, sort_keys=True))
