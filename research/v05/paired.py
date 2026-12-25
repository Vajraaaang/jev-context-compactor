"""Frozen worker for a matched offline comparison, run with a pinned import path."""

import asyncio
import json
import resource
import sys
import time
from hashlib import sha256
from pathlib import Path

import jev_compactor as jc
from jev_compactor import JevLimitError, JevSession, Transcript, count_tokens, plan
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS
from jev_compactor.selection import Coverage, _finish, _prepare
from research.ablation import bm25
from research.controls.views import Candidate
from research.correction.exercises import artificial
from research.v05.cases import ARMS, CAPS, CASES, FAMILIES

WIDE = dict(max_requests=512, max_plan_bytes=8 * 2**20)


def digest(raw):
    return sha256(raw).hexdigest()


def control(arm, frame, source, cap):
    ctx = _prepare(source, frame.task, cap, count_tokens, DEFAULT_INSTRUCTIONS, None)
    optional = [g for g in ctx.groups if not g.protection]
    selected = []
    if ctx.before > cap:
        if arm in ("suffix", "mask"):
            left = cap - ctx.minimum
            observed = any(g.protection and g.views[0].block.role == "call" for g in ctx.groups)
            for g in reversed(optional):
                if arm == "mask" and g.views[0].block.role == "call":
                    if observed:
                        continue
                    observed = True
                if g.tokens > left:
                    if arm == "suffix":
                        break
                    continue
                selected.append(g)
                left -= g.tokens
        else:
            ranks = bm25(frame.task, [Candidate(g.id, g.lines) for g in optional])
            linked = dict(frame.links) if arm == "linked" else {}
            index = {g.id: g for g in ctx.groups}
            protected = {g.id for g in ctx.protected}
            claimed = protected.copy()
            left = cap - ctx.minimum
            roots = [*ctx.protected, *sorted(optional, key=lambda g: (-ranks[g.id], -g.index))]
            for g in roots:
                ids = dict.fromkeys([g.id, *([linked[g.id]] if g.id in linked else [])])
                members = [index[k] for k in ids if k not in claimed]
                cost = sum(x.tokens for x in members)
                if cost <= left:
                    selected.extend(members)
                    claimed.update(ids)
                    left -= cost
    return _finish(ctx, selected, {}, {}, "control", Coverage(0, 0, 0, 0))


def common(a, b):
    """Count exact bytes through the first change, excluding the terminal task record."""
    return next(
        (i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b))
    )


async def timeline(arm, family, label, frames, cap):
    sent = []
    objects = set()

    async def send(q):
        if len(q.body) > 24000:
            raise ValueError("wire overflow")
        sent.append(q)
        return artificial(q)

    session = JevSession(send, cache_size=4096 if arm == "v05" else 256, request_limit=50000)
    history = Transcript()
    prior = None
    rows = []
    for n, frame in enumerate(frames):
        old = session.usage
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        history.extend(frame.blocks[len(history) :])
        frozen = history.snapshot(required_ids=frame.pins)
        options = {} if family == "logs" else WIDE
        error = None
        try:
            if arm in ("v04", "v05"):
                p = plan(frozen, frame.task, cap, **options)
                out = (
                    p._select(await session._resolve(p.requests, None))
                    if p.requests
                    else p.resolve()
                )
                p.verify(out)
            else:
                out = control(arm, frame, frozen, cap)
            out.verify(frozen, frame.task)
        except JevLimitError as exc:
            error = str(exc)
        cpu = time.process_time_ns() - cpu
        wall = time.perf_counter_ns() - start
        if tuple(history) != frame.blocks:
            raise ValueError("non-append input")
        row = dict(family=family, timeline=label, cap=cap, turn=n, cpu_ns=cpu, wall_ns=wall)
        if error:
            if session.usage != old:
                raise ValueError("partial dispatch")
            row.update(refusal=error, before=plan(frozen, frame.task, 10**9).before, after=0)
            prior = None
        else:
            if frame.full_digest and out.source_sha256 != frame.full_digest:
                raise ValueError("archived source changed")
            audit = {d.id: d for d in out.audit}
            kept = {k: d.retained for k, d in audit.items()}
            hits = sum(any(i <= a < b <= j for i, j in kept[key]) for key, a, b in frame.probes)
            if any(not kept[key] or audit[key].gaps for key in frame.pins):
                raise ValueError("pin missing")
            body = out.stdin.rsplit(b'{"task":', 1)[0]
            row.update(
                before=out.before,
                after=out.after,
                source=out.source_sha256,
                packet=out.stdin_sha256,
                trigger=out.before > cap,
                spans=sum(len(ranges) > 1 for ranges in kept.values()),
                probes=len(frame.probes),
                retained=hits,
                omissions=len(out.omitted_ids),
                prefix_bytes=common(prior, body) if prior is not None else 0,
                previous=len(prior) if prior is not None else 0,
            )
            prior = body
        calls = sent[old.requests :]
        before = len(objects)
        objects.update(digest(q.body) for q in calls)
        row.update(
            misses=len(calls),
            hits=session.usage.cache_hits - old.cache_hits,
            duplicates=len(calls) - len(objects) + before,
            questions=sum(q.count for q in calls),
            scoring=sum(count_tokens(q.body.decode()) for q in calls),
            wire=sum(len(q.body) for q in calls),
        )
        if session.usage.unsettled or session.usage.requests != len(sent):
            raise ValueError("unreconciled fake transport")
        rows.append(row)
    session.close()
    return rows


def worker(arm, family):
    if arm not in ARMS or family not in FAMILIES:
        raise ValueError("unknown cell")
    count_tokens("warm tokenizer")
    rows = []
    for label, frames in CASES[family]():
        for cap in CAPS:
            rows.extend(asyncio.run(timeline(arm, family, label, frames, cap)))
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    runtime = Path(jc.__file__).parent
    files = {p.name: digest(p.read_bytes()) for p in sorted(runtime.glob("*.py"))}
    return dict(
        arm=arm,
        family=family,
        runtime=files,
        rows=rows,
        peak_bytes=rss if sys.platform == "darwin" else 1024 * rss,
    )


if __name__ == "__main__":
    if "sitecustomize" not in sys.modules or not hasattr(sys.modules["sitecustomize"], "guard"):
        raise SystemExit("offline guard required")
    print(json.dumps(worker(*sys.argv[1:]), separators=(",", ":")))
