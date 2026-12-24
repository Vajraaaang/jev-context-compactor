"""Post hoc, frozen route comparison. Disjoint additional reader bodies only."""

import asyncio
import json
from collections import Counter

from jev_compactor.protocol import dumps

from ..controls import matched
from ..controls.views import Candidate
from . import agent, v54, v57, v58
from .analysis import paired
from .journal import RATE, binding, check, sha
from .lineage_results import classify, truth

METHODS = ("bm25", "tfidf", "char3", "rrf")


async def first_hop(cue, paths):
    pool = [Candidate(str(i), g[0].views[1].line) for i, g in enumerate(paths)]
    scores = dict(
        bm25=matched.bm25(cue, pool),
        tfidf=await matched.tfidf(cue, pool),
        char3=matched.trigram(cue, pool),
    )
    orders = {name: matched.order(v, [g[0] for g in paths]) for name, v in scores.items()}
    fused = Counter()
    for order in orders.values():
        for j, i in enumerate(order, 1):
            fused[str(i)] += 1 / (60 + j)
    orders["rrf"] = matched.order(fused, [g[0] for g in paths])
    return {name: indices[0] for name, indices in orders.items()}


def candidates():
    for w in v57.worlds():
        p, groups, _ = v57.variants(w)
        paths = groups["linked"]
        choices = []
        for path in paths:
            out = v54.select(p, path)
            out.verify(w.history, w.task)
            check(out.after <= w.cap)
            choices.append((out, v58.question(out)))
        yield w, paths, choices


def metadata():
    old = v58.metadata()
    agent.load(58, old)
    observed = {r.digest: r for r in old[1]}
    seen = {}
    fresh = []
    rows = []
    for _, _, choices in candidates():
        row = []
        for _, q in choices:
            check(seen.setdefault(q.digest, q) == q)
            if q.digest in observed:
                check(q == observed[q.digest])
            elif q not in fresh:
                fresh.append(q)
            row.append(q.digest)
        rows.append(row)
    check(len(seen) == 80 and not {binding(q)[0] for q in fresh} & {binding(q)[0] for q in old[1]})
    return agent.manifest(
        59, fresh, rows=rows, reused=len(seen) - len(fresh), parent=sha(agent.read(58, "measured"))
    )


def prepare():
    return agent.batch(59, metadata(), reader=True)


async def compare(usage):
    rows = []
    for w, paths, choices in candidates():
        selected = await first_hop(w.cue, paths)
        outcomes = [classify(w, out, {}, usage) for out, _ in choices]
        (oracle,) = [i for i, a in enumerate(outcomes) if a["complete"]]
        rows.append(
            dict(
                domain=w.domain,
                truth=truth(w),
                indices={**selected, "known": oracle},
                paths=outcomes,
            )
        )
    return rows


def analyze():
    base = agent.load(58, v58.metadata())[1]
    fresh = agent.load(59, metadata())[1]
    check(not set(base) & set(fresh))
    rows = asyncio.run(compare(base | fresh))
    totals = {}
    pairs = {}
    for method in (*METHODS, "known"):
        cells = [r["paths"][r["indices"][method]] for r in rows]
        compared = [
            dict(
                domain=r["domain"],
                success=r["paths"][r["indices"]["known"]]["supported"],
                baseline={method: dict(outcome="hit" if a["supported"] else "miss")},
            )
            for r, a in zip(rows, cells, strict=True)
        ]
        if method != "known":
            pairs[method] = paired(compared, method, comparisons=4)
        t = {
            k: sum(a[k] for a in cells)
            for k in (
                "complete",
                "correct",
                "supported",
                "false_proceed",
                "abstain",
                "unsupported",
                "reader_in",
            )
        }
        t["cost_nano"] = t["reader_in"] * RATE
        t["per_correct_nano"] = t["cost_nano"] / t["correct"] if t["correct"] else None
        totals[method] = t
    old = json.loads(agent.read(58, "analysis"))
    for row, original in zip(rows, old["rows"], strict=True):
        check(
            row["paths"][row["indices"]["known"]]["reader"] == original["arms"]["linked"]["reader"]
        )
    linked = old["summary"]["totals"]["linked"]
    totals["linked"] = linked
    wrong = [p for r in rows for p in r["paths"] if not p["complete"]]
    return dict(
        rows=rows,
        totals=totals,
        pairs=pairs,
        additional=len(fresh),
        reused=80 - len(fresh),
        duplicate_logical=16,
        wrong_path={
            k: sum(a[k] for a in wrong)
            for k in ("correct", "abstain", "false_proceed", "unsupported")
        },
        pass_gate=all(
            pairs[k]["adjusted_pp"][0] > 0
            and totals[k]["correct"]
            and linked["per_correct_nano"] < totals[k]["per_correct_nano"]
            for k in METHODS
        ),
    )


if __name__ == "__main__":
    print(dumps(analyze()))
