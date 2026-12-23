"""Offline v3 paired evidence diagnostics. No external data or inference."""

import asyncio
import hashlib
import json
import math
import random
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path

from jev_compactor import Transcript
from jev_compactor.views import snapshot
from research.controls import compact, word_overlap

from .ablation import bm25, suffix, terms
from .measure import fingerprint, percentile
from .pairs import workload
from .provenance import DATA, PLAN

DESIGN = PLAN["design"]
REFERENCE = "overlap+query"
UNLIMITED = 2**63 - 1


def tfidf(task, candidates):
    docs = {}
    for candidate in candidates:
        counts = Counter()
        for row in map(json.loads, candidate.text.rstrip("\n").split("\n")):
            counts.update(terms(row.get("text", "")))
            for part in row.get("excerpts", []):
                counts.update(terms(part["text"]))
        docs[candidate.id] = counts
    df = Counter(t for doc in docs.values() for t in doc)

    def vector(counts):
        weights = {
            t: (1 + math.log(n)) * (1 + math.log((1 + len(docs)) / (1 + df[t])))
            for t, n in counts.items()
            if t in df
        }
        norm = math.sqrt(math.fsum(w * w for w in weights.values())) or 1
        return {k: w / norm for k, w in weights.items()}

    query = vector(Counter(terms(task)))
    return {
        k: min(3.0, 3 * math.fsum(w * query.get(t, 0) for t, w in vector(doc).items()))
        for k, doc in docs.items()
    }


async def mask(problem, cap):
    """Oldest observation first. Never credit the marker as original evidence."""
    history = list(problem.history)
    masked = []
    out = await compact(history, problem.task, UNLIMITED)
    for index, block in enumerate(history):
        if out.after <= cap:
            break
        if block.role == "result":
            history[index] = replace(block, text="[masked]")
            masked.append(block.id)
            out = await compact(history, problem.task, UNLIMITED)
    out.verify(history, problem.task)
    return out, masked


async def choose(problem, cap, method, floor):
    # The selector gets no label, family or variant.
    if method == "suffix":
        return await suffix(problem, cap, floor), []
    if method == "mask":
        return await mask(problem, cap)
    rank, _, mode = method.partition("+")
    args = (problem.history, problem.task, cap)
    opts = {"excerpts": mode or "anchors"}
    scorer = word_overlap if rank == "overlap" else None
    if rank in ("bm25", "tfidf"):
        candidates = []

        async def collect(task, candidate):
            candidates.append(candidate)
            return 1.5

        await compact(*args, scorer=collect, **opts)
        weights = (bm25 if rank == "bm25" else tfidf)(problem.task, candidates)

        async def score(task, candidate):
            return weights[candidate.id]

        scorer = score
    out = await compact(*args, scorer=scorer, **opts)
    out.verify(problem.history, problem.task)
    return out, []


def observe(problem, out, masked, cap, positive, adverse):
    if out.after > cap:
        if not masked:
            raise ValueError("unexpected overflow")
        return {"failure": "mask_floor", "minimum": out.after}
    decisions = {d.id: d for d in out.audit}
    kept = {d.id: d.retained for d in out.audit if d.retained and d.id not in masked}
    for g in snapshot(problem.history):
        count = sum(v.block.id in out.ids for v in g.views)
        if count not in (0, len(g.views)) or (
            g.protection and any(v.block.id not in kept for v in g.views)
        ):
            raise ValueError("broken group or obligation")

    def hits(spans):
        return [any(i <= a and b <= j for i, j in kept.get(key, ())) for key, a, b in spans]

    record = dict(
        after=out.after,
        sha256=out.stdin_sha256,
        kept=kept,
        masked=masked,
        hits=hits(positive),
        adverse=hits(adverse),
    )
    if out.policy == "ranked":
        weights = {d.group: d.group_score for d in out.audit if d.group_score is not None}
        ordered = sorted(reversed(weights), key=lambda k: -weights[k])
        ranks = {k: i + 1 for i, k in enumerate(ordered)}
        record["rank"] = [ranks.get(decisions[k].group) for k, _, _ in positive]
        record["visible"] = [
            decisions[k].score is not None
            and not any(i < b and a < j for i, j in decisions[k].unexamined)
            for k, a, b in positive
        ]
        record["candidates"] = out.coverage.scored
    return record


def contrast(rows):
    """Left minus right. Missing is failure for point estimates only."""
    groups = {}
    differences = []
    low = high = control = 0
    for family, left, right in rows:
        delta = int(bool(left)) - int(bool(right))
        differences.append(delta)
        control += bool(right)
        groups.setdefault(family, []).append(delta)
        low += int(bool(left)) - int(right is not False)
        high += int(left is not False) - int(bool(right))
    total = sum(differences)
    n = len(rows)
    pairs = [(sum(g), len(g)) for g in groups.values()]
    rng = random.Random(42)

    def percentage(x, d=n):
        return round(100 * x / d, 2)

    samples = []
    for _ in range(10000):
        draw = rng.choices(pairs, k=len(pairs))
        samples.append(percentage(sum(x for x, _ in draw), sum(y for _, y in draw)))
    leave = [percentage(total - x, n - y) for x, y in pairs]
    return dict(
        wlt=[differences.count(i) for i in (1, -1, 0)],
        delta_pp=percentage(total),
        relative_pct=percentage(total, control) if control else None,
        bounds_pp=[percentage(low), percentage(high)],
        leave_pp=[min(leave), max(leave)],
        bootstrap_pp=[percentile(samples, p) for p in (2.5, 97.5)],
    )


def cells(rows):
    summary = []
    for cap, method in product(DESIGN["caps"], DESIGN["methods"]):
        entries = [r["results"][str(cap)][method] for r in rows]
        valid = [e for e in entries if "failure" not in e]
        summary.append(
            dict(
                cap=cap,
                method=method,
                missing=len(rows) - len(valid),
                complete=sum(all(e["hits"]) for e in valid),
                spans=sum(sum(e["hits"]) for e in valid),
                adverse=sum(sum(e["adverse"]) for e in valid),
                tokens=sum(e["after"] for e in valid),
            )
        )
    for a in summary:
        a["frontier"] = (
            None
            if a["missing"]
            else not any(
                not b["missing"]
                and b["tokens"] <= a["tokens"]
                and b["complete"] >= a["complete"]
                and (b["tokens"] < a["tokens"] or b["complete"] > a["complete"])
                for b in summary
            )
        )
    return summary


def comparisons(rows):
    def outcome(row, method):
        r = row["results"][str(DESIGN["primary_cap"])][method]
        return None if "failure" in r else all(r["hits"])

    return {
        m: contrast([(r["family"], outcome(r, REFERENCE), outcome(r, m)) for r in rows])
        for m in DESIGN["methods"]
        if m != REFERENCE
    }


async def evaluate():
    rows = []
    recovery = []
    cap0 = DESIGN["primary_cap"]
    for family, pos, var in product(DESIGN["families"], DESIGN["positions"], DESIGN["variants"]):
        problem, labels, adverse = workload(family, pos, var)
        required = [v.block for g in snapshot(problem.history) if g.protection for v in g.views]
        floor = (await compact(required, problem.task, UNLIMITED)).after
        full = await compact(problem.history, problem.task, UNLIMITED)
        full.verify(problem.history, problem.task, required_ranges=labels)
        row = dict(
            family=family,
            position=pos,
            variant=var,
            labels=labels,
            adverse=adverse,
            floor=floor,
            full=full.after,
            source=full.source_sha256,
            results={},
        )
        for cap in DESIGN["caps"]:
            results = {}
            for method in DESIGN["methods"]:
                out, masked = await choose(problem, cap, method, floor)
                results[method] = observe(problem, out, masked, cap, labels, adverse)
            row["results"][str(cap)] = results
        rows.append(row)
        if family == "objective" and var == 1:
            first, _, _ = workload(family, pos, 0)
            if first.history != problem.history:
                raise ValueError("task pair source drift")
            prepared = Transcript(first.history).snapshot()
            for method in DESIGN["methods"]:
                trace = []
                for original in (rows[-2], rows[-1], rows[-2]):
                    p = first if original["variant"] == 0 else problem
                    out, _ = await choose(
                        replace(p, history=prepared), cap0, method, original["floor"]
                    )
                    expected = original["results"][str(cap0)][method]
                    if out.after <= cap0 and out.stdin_sha256 != expected["sha256"]:
                        raise ValueError("prepared and stateless selection disagree")
                    trace.append(out)
                a, b, c = trace
                if a != c:
                    raise ValueError("failed return to objective A")
                if any(o.after > cap0 for o in trace):
                    recovery.append(dict(position=pos, method=method, failure="mask_floor"))
                    continue
                recovery.append(
                    dict(
                        position=pos,
                        method=method,
                        prefix_bytes=next(
                            (
                                i
                                for i, (x, y) in enumerate(zip(a.stdin, b.stdin, strict=False))
                                if x != y
                            ),
                            min(len(a.stdin), len(b.stdin)),
                        ),
                        sizes=[len(o.stdin) for o in trace],
                        tokens=[o.after for o in trace],
                        digests=[o.stdin_sha256 for o in trace],
                        restored=sorted(set(c.ids) - set(b.ids)),
                    )
                )
    if len(rows) != DESIGN["cases"]:
        raise ValueError("wrong number of histories")
    sources = [
        Path(__file__),
        Path(__file__).with_name("pairs.py"),
        Path(__file__).with_name("ablation.py"),
        DATA / "offline-v3-plan.json",
    ]
    return dict(
        study=PLAN["study"],
        library_sha256=fingerprint(),
        sources={f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in sources},
        cases=rows,
        cells=cells(rows),
        paired=comparisons(rows),
        recovery=recovery,
    )


if __name__ == "__main__":
    print(json.dumps(asyncio.run(evaluate()), sort_keys=True, separators=(",", ":")))
