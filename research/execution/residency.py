"""V47. Isolated memory and overlap schedule with exact archived V37 receipts."""

import asyncio
import gc
import json
import platform
import sys
import time
import tracemalloc
import weakref
from itertools import permutations
from pathlib import Path
from statistics import median

from jev_compactor import JevLimitError, JevSession, Transcript, compact

from ..measure import fingerprint
from ..provenance import DATA
from . import v37
from .analysis import responses
from .audit import measurement
from .journal import check, sha
from .scale import rss

PROTOCOL = DATA / "jev-v47-plan.json"
ORDERS = tuple(permutations(range(3)))


async def session(unit, seen, answers, order):
    start = asyncio.Event()
    grew = asyncio.Event()
    gates = [asyncio.Event() for _ in range(3)]
    done = []
    index = {v37.decision(item).requests[0].digest: i for i, item in enumerate(unit[:3])}
    live = set()

    async def replay(req):
        i = index[req.digest]
        check(i not in live)
        live.add(i)
        if len(live) == 2:
            start.set()
        if len(live) == 3:
            grew.set()
        await gates[i].wait()
        done.append(i)
        return answers[req.digest]

    client = JevSession(replay, concurrency=3, cache_size=1, request_limit=3)
    history = Transcript(unit[0].world.case.history)
    previous = history.snapshot()

    def choose(i, source):
        c = unit[i].world.case
        return compact(source, c.task, c.cap, batch_size="joint", jev=client)

    async with asyncio.TaskGroup() as jobs:
        a = jobs.create_task(choose(0, previous))
        duplicate = jobs.create_task(choose(0, previous))
        b = jobs.create_task(choose(1, previous))
        await start.wait()
        history.extend(unit[2].world.case.history[-2:])
        new = history.snapshot()
        updated = jobs.create_task(choose(2, new))
        await grew.wait()
        try:
            await choose(2, new)
        except JevLimitError as error:
            check("four Jev decisions" in str(error))
        else:
            raise ValueError("exceeded decision bound")
        duplicate.cancel()
        await asyncio.sleep(0)
        for j in order:
            gates[j].set()
            await asyncio.sleep(0)
    check(duplicate.cancelled() and tuple(done) == order)
    for i, t in enumerate((a, b, updated)):
        out = t.result()
        c = unit[i].world.case
        out.verify(previous if i < 2 else new, c.task)
        check(out.stdin_sha256 == seen[i])
        if i < 2:
            try:
                out.verify(new, c.task)
            except ValueError:
                continue
            raise ValueError("stale snapshot accepted")
    check(not client.closed and client.usage.requests == 3 and client.usage.shared == 1)
    check(not client.usage.in_flight and not client.usage.unsettled and len(client._cache) == 1)
    check(
        not client._active and not client._pending and not client._reserved and not client._draining
    )
    client.close()
    check(not client._cache)
    return weakref.ref(client)


async def cycle(units, expected, answers, cohort):
    refs = []
    for i in range(0, len(units), 4):
        refs.extend(
            await asyncio.gather(
                *(
                    session(units[j], expected[j], answers, ORDERS[(cohort + j) % 6])
                    for j in range(i, i + 4)
                )
            )
        )
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    gc.collect()
    remaining = sum(r() is not None for r in refs)
    check(asyncio.all_tasks() == {asyncio.current_task()})
    return remaining


async def run(units, expected, answers, rep):
    samples = []
    async with asyncio.timeout(160):
        for i in range(12):
            t = time.perf_counter_ns()
            remaining = await cycle(units, expected, answers, i + rep)
            elapsed = time.perf_counter_ns() - t
            active, peak = tracemalloc.get_traced_memory()
            row = dict(
                index=i, elapsed=elapsed, remaining=remaining, active=active, peak=peak, rss=rss()
            )
            samples.append(row)
            print(json.dumps(row), file=sys.stderr, flush=True)
            check(remaining == 0 and peak < 64 * 2**20 and row["rss"] < 512 * 2**20)
    return samples


def worker(rep):
    start = time.monotonic()
    _, reqs, _ = v37.prepare()
    answers = responses(reqs, measurement(37))
    units = list(v37.series())
    recorded = json.loads((DATA / "jev-v37-analysis.json").read_bytes())["rows"]
    expected = [[r["arms"]["jev"]["stdin"] for r in recorded[i : i + 3]] for i in range(0, 96, 4)]
    check(len(units) == len(expected) == 24)
    tracemalloc.start()
    try:
        samples = asyncio.run(run(units, expected, answers, rep))
    finally:
        tracemalloc.stop()
    check(time.monotonic() - start < 180)
    return dict(
        rep=rep,
        cohorts=samples,
        script=sha(Path(__file__).read_bytes()),
        library=fingerprint(),
        system=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        requests_sent=0,
    )


def summarize(workers):
    check([w["rep"] for w in workers] == [0, 1, 2])
    for w in workers:
        check([t["index"] for t in w["cohorts"]] == list(range(12)) and w["requests_sent"] == 0)
    data = [row for w in workers for row in w["cohorts"]]
    drift = [
        median(t["active"] for t in w["cohorts"][-3:])
        - median(t["active"] for t in w["cohorts"][2:5])
        for w in workers
    ]
    live = sum(t["remaining"] for t in data)
    high = max(t["rss"] for t in data)
    peak = max(t["peak"] for t in data)
    return dict(
        sessions=len(data) * 24,
        verified=len(data) * 72,
        stale_rejections=len(data) * 48,
        over_limit=len(data) * 24,
        retained=live,
        process_peak=high,
        traced_peak=peak,
        drift=drift,
        passed=not live and max(drift) < 2**20 and high < 512 * 2**20 and peak < 64 * 2**20,
    )


if __name__ == "__main__":
    if not any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path):
        raise SystemExit("run under the offline guard")
    if len(sys.argv) == 2:
        result = worker(int(sys.argv[1]))
    elif len(sys.argv) == 4:
        workers = [json.loads(Path(name).read_bytes()) for name in sys.argv[1:]]
        result = dict(
            study="jev-residency-v47",
            protocol=sha(PROTOCOL.read_bytes()),
            workers=workers,
            summary=summarize(workers),
        )
    else:
        raise SystemExit("pass a worker index or all three records")
    print(json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":")))
