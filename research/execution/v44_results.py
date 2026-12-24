"""Reconstruct wide selections from all recorded replies, never a partial score list."""

import asyncio
import json
from dataclasses import asdict

from jev_compactor import EvidenceError
from jev_compactor.tokens import _encoding

from ..controls import matched
from . import scale, v44
from .analysis import latency, responses
from .audit import measurement
from .journal import RATE, check
from .linked_results import stats
from .v16 import contains
from .v18_results import common

TIMES = ("generate", "append", "snapshot", "plan", "resolve", "pack", "verify")
PHYSICAL = ("queue", "pace", "callback")


def assess(history, objective, out):
    task = scale.TASKS[objective]
    out.verify(history, task)
    ranges = {d.id: d.retained for d in out.audit if d.retained}
    targets = v44.targets(history, objective)
    hits = [contains(ranges, t) if t else None for t in targets]
    if all(targets):
        try:
            out.verify(history, task, required_ranges=targets)
        except EvidenceError:
            check(not all(hits))
        else:
            check(all(hits))
    return dict(
        hits=hits,
        complete=all(hits) if all(targets) else None,
        before=out.before,
        after=out.after,
        ids=out.ids,
        retained=ranges,
        source=out.source_sha256,
        stdin=out.stdin_sha256,
    )


async def controls(history):
    p = v44.wide(history, 0)
    baseline = await matched.score(scale.TASKS[0], p)
    return {k: assess(history, 0, matched.control(p, v)) for k, v in baseline.items()}


def analyze(record):
    spec, reqs, _ = v44.prepare()
    check(record["definition"] == asdict(spec))
    scores = responses(reqs, record)
    rows = record.get("timings", [])
    meta = {r[1]: r[2:] for r in rows if r[0] == 0}
    physical = {r[2]: r for r in rows if r[0] == 1}
    refused = [r[1:] for r in rows if r[0] == 2]
    check(len(rows) == len(meta) + len(physical) + len(refused))
    done = record["complete"]
    if done:
        check(
            len(meta) == 10
            and set(physical) == set(range(200))
            and len(refused) == 1
            and refused[0][0] == v44.REFUSAL
        )
    history = scale.initial()
    snapshots = []
    n0 = 0
    used = set()
    previous = []
    encode = _encoding().encode_ordinary
    prior = {}
    for step, (size, task) in enumerate(v44.STEPS):
        for i in range(n0, size):
            history.extend(scale.shard(i))
        n0 = size
        p = v44.wide(history, task)
        row = dict(
            step=step,
            size=size,
            objective=task,
            minimum=p.minimum,
            source=p._ctx.source_hash,
            before=p.before,
            slots=len(p.requests),
            coverage=None,
        )
        if step == v44.REFUSAL:
            row["refusal"] = refused[0][1] if refused else None
        elif step in meta:
            values = meta[step]
            ns = dict(zip(TIMES, values[:7], strict=True))
            sends, hits, before, after, billed = values[7:]
            receipts = [scores[q.digest] for q in p.requests]
            selected = p.resolve(receipts)
            p.verify(selected)
            check(selected.before == before and selected.after == after)
            selection = assess(history, task, selected)
            tokens = encode(selected.stdin.decode())
            check(prior.setdefault((size, task), selected.stdin_sha256) == selected.stdin_sha256)
            missing = [entry for entry in selected.receipts if entry.digest not in used]
            check(len(missing) == sends == len([v for v in physical.values() if v[1] == step]))
            check(hits + sends == size and billed == sum(q.input_tokens for q in missing))
            used.update(q.digest for q in missing)
            values = [s for q in selected.receipts for s in q.scores]
            ranked = sorted(range(len(values)), key=lambda k: (-values[k], -k))
            targets = v44.targets(history, task)
            ranks = [ranked.index(int(x[0][1:])) + 1 if x else None for x in targets]
            check(all(g.views[-1].block.id == f"r{i}" for i, g in enumerate(p._options)))
            row.update(
                coverage=selection,
                ns=ns,
                decision_ns=sum(ns[k] for k in ("plan", "resolve", "pack")),
                hits=hits,
                sends=sends,
                billed=billed,
                cost_nano=billed * RATE,
                shared=common(previous, tokens),
                ranks=ranks,
            )
            previous = tokens
        snapshots.append(row)
    if done:
        check(
            used == set(scores)
            and sum(x.get("billed", 0) for x in snapshots) == stats(record)["usage"]["input_tokens"]
        )
    phases = {k: latency([t[3 + i] for t in physical.values()]) for i, k in enumerate(PHYSICAL)}
    return dict(
        **stats(record),
        stages=snapshots,
        phases=phases,
        compared=asyncio.run(controls(history)),
        slots=sum(s["slots"] for s in snapshots if s["coverage"]),
        cache_hits=sum(s.get("hits", 0) for s in snapshots),
        operational=done and all(s["coverage"] is not None or s["refusal"] > 0 for s in snapshots),
        evidence=snapshots[7]["coverage"]["complete"] if snapshots[7]["coverage"] else None,
    )


if __name__ == "__main__":
    print(
        json.dumps(analyze(measurement(44)), sort_keys=True, separators=(",", ":"), allow_nan=False)
    )
