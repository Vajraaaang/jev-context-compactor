"""Offline two-session wide ownership, cancellation and memory pressure exercise."""

import asyncio
import gc
import json
import platform
import tracemalloc
from statistics import median
from time import perf_counter_ns as now

from jev_compactor import Block, JevLimitError, JevSession, Transcript, compact
from jev_compactor.protocol import dumps

from ..measure import fingerprint
from . import agent, scale, v56
from .journal import check


async def encounter(index, objective, history, archive, record, cancel):
    reached = asyncio.Event()
    release = asyncio.Event()
    settled = set()
    active = 0

    async def deliver(req):
        nonlocal active
        check(req.digest in archive and req.digest not in settled)
        active += 1
        try:
            if active == 4:
                reached.set()
            await release.wait()
            settled.add(req.digest)
            return archive[req.digest]
        finally:
            active -= 1

    session = JevSession(deliver, request_limit=514)
    task = v56.TASKS[objective]
    prefix = history.snapshot()
    start = now()
    job = asyncio.create_task(compact(prefix, task, v56.CAP, jev=session, **v56.LIMITS))
    try:
        await reached.wait()
        # A real host must compare-and-set the current revision before publication.
        version = len(history)
        history.append(Block("later", f"withdrawal for isolated account {index}", unresolved=True))
        try:
            await compact(prefix, v56.TASKS[1 - objective], v56.CAP, jev=session, **v56.LIMITS)
        except JevLimitError as exc:
            check("owns" in str(exc) and session.usage.requests == 4)
        else:
            raise RuntimeError("competing caller admitted")
        if cancel:
            job.cancel()
            await asyncio.sleep(0)
            job.cancel()
            try:
                await job
            except asyncio.CancelledError:
                check(session.closed and session.usage.unsettled == 4 and not settled)
            else:
                raise RuntimeError("cancellation lost")
        else:
            release.set()
            selection = await job
            check(len(settled) == 257 and not session.usage.unsettled)
            selection.verify(prefix, task)
            check(selection.stdin_sha256 == record["stdin"] and not session.closed)
            check(len(history) != version and "later" not in selection.ids)
        check(
            not session._pending and not session._reserved and not session._exclusive and not active
        )
        return dict(
            task=objective,
            cancelled=cancel,
            attempts=session.usage.requests,
            unsettled=session.usage.unsettled,
            elapsed_ns=now() - start,
        )
    finally:
        session.close()
        if not job.done():
            job.cancel()
            await asyncio.gather(job, return_exceptions=True)


async def run():
    start = now()
    archive, _ = agent.scores(56, v56.metadata())
    original = json.loads(agent.read(56, "analysis"))["rows"][3:]
    initial = scale.initial()
    for g in v56.groups():
        initial.extend(g)
    rows = []
    gc.collect()
    tracemalloc.start()
    async with asyncio.timeout(120):
        for i in range(12):
            # Source blocks are immutable. Each application owns its own prepared transcript.
            histories = [Transcript(initial), Transcript(initial)]
            lag = []

            async def tick(lag=lag):
                while True:
                    t = now()
                    await asyncio.sleep(0.01)
                    lag.append(max(0, now() - t - 10000000))

            pulse = asyncio.create_task(tick())
            await asyncio.sleep(0)
            tasks = await asyncio.gather(
                *(
                    encounter(j, o, histories[j], archive, original[o], bool(i % 2 and j == 0))
                    for j, o in enumerate((i % 2, 1 - i % 2))
                )
            )
            await asyncio.sleep(0.012)
            pulse.cancel()
            await asyncio.gather(pulse, return_exceptions=True)
            del histories, pulse
            check(asyncio.all_tasks() == {asyncio.current_task()} and scale.rss() < 2**30)
            gc.collect()
            used, peak = tracemalloc.get_traced_memory()
            rows.append(
                dict(
                    round=i,
                    results=tasks,
                    post_gc=used,
                    traced_peak=peak,
                    rss=scale.rss(),
                    lag_ns=max(lag),
                )
            )
    tracemalloc.stop()
    elapsed = now() - start
    delta = median(r["post_gc"] for r in rows[-3:]) - median(r["post_gc"] for r in rows[1:4])
    return dict(
        library=fingerprint(),
        python=platform.python_version(),
        elapsed_ns=elapsed,
        runs=rows,
        retained_delta=delta,
        passed=delta <= 8 * 2**20 and elapsed < 120 * 10**9,
    )


if __name__ == "__main__":
    print(dumps(asyncio.run(run())))
