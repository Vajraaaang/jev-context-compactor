"""Isolated, preregistered scoring of a host-produced immutable transcript."""

import asyncio
from time import perf_counter_ns as clock

from jev_compactor import Block, JevSession, Transcript
from jev_compactor.protocol import load_object
from research.legacy import compact, plan

from . import agent, scale
from .journal import check, sha

LIMITS = dict(max_requests=128, max_plan_bytes=8 * 2**20)


def sessions(raw):
    worlds = load_object(raw.decode())["sessions"]
    check(len(worlds) == 4)
    for w in worlds:
        blocks = [Block(**b) for b in w["history"]]
        check(
            [s["phase"] for s in w["steps"]] == ["identity", "replay", "return", "patch", "verify"]
        )
        yield blocks, w["steps"]


def plans(raw):
    for h, steps in sessions(raw):
        for d in steps:
            prefix = h[: d["prefix"]]
            yield d, prefix, plan(prefix, d["task"], d["cap"], **LIMITS)


def metadata(raw):
    rows = []
    requests = []
    for d, _, p in plans(raw):
        check(p.requests and p.before > d["cap"])
        requests.extend(p.requests)
        rows.append(
            dict(
                phase=d["phase"],
                site=d["site"],
                source=p._ctx.source_hash,
                before=p.before,
                minimum=p.minimum,
                views=len(p._options),
                batches=len(p.requests),
            )
        )
    return agent.manifest(52, requests, snapshots=sha(raw), rows=rows)


def prepare(raw):
    spec, reqs = agent.freeze(52, metadata(raw))
    expected = {q.digest: q for q in reqs}

    async def execute(send):
        sent = set()
        gate = asyncio.Lock()
        last = 0

        async def submit(q):
            nonlocal last
            check(q == expected[q.digest] and q.digest not in sent and scale.rss() < 2**31)
            sent.add(q.digest)
            async with gate:
                wait = 65_000_000 - (clock() - last)
                if wait > 0:
                    await asyncio.sleep(wait * 1e-9)
                last = clock()
            return await send(q)

        for i, (blocks, steps) in enumerate(sessions(raw)):
            history = Transcript()
            session = JevSession(submit, timeout=60, request_limit=192, cache_size=192)
            try:
                prior = None
                for j, d in enumerate(steps):
                    t = clock()
                    history.extend(blocks[len(history) : d["prefix"]])
                    prefix = history.snapshot()
                    start = clock()
                    out = await compact(prefix, d["task"], d["cap"], jev=session, **LIMITS)
                    stop = clock()
                    out.verify(prefix, d["task"])
                    plan(prefix, d["task"], d["cap"], **LIMITS).verify(out)
                    end = clock()
                    check(all(r.origin == ("cache" if j == 2 else "sent") for r in out.receipts))
                    if j == 0:
                        prior = out.stdin
                    if j == 2:
                        check(out.stdin == prior)
                    send.note(
                        i,
                        j,
                        start - t,
                        stop - start,
                        end - stop,
                        out.before,
                        out.after,
                        len(out.receipts),
                    )
                check(not session.usage.unsettled)
            finally:
                session.close()
        check(len(sent) == spec.count)

    return spec, reqs, execute
