"""V32.1 local overhead and bounded pressure. No credential, network or live request path."""

import asyncio
import json
import platform
import resource
import sys
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter_ns as clock

import jev_compactor as jc
from jev_compactor.protocol import dumps

from .. import planning
from ..measure import fingerprint
from ..provenance import DATA
from . import v29
from .analysis import latency, responses
from .journal import check, sha
from .veto import registry

PROTOCOL = DATA / "jev-v32.1-plan.json"
MODES = ("split", "joint", "pinned")
FIELDS = ("prepare", "first", "verify", "serialize", "repeat")
GROWTH = ("append", "plan", "full", "verify")


async def pressure():
    """No score production. Block slots to expose the actual peak admission boundary."""
    entered = asyncio.Event()
    active = set()

    async def stall(req):
        active.add(req.digest)
        try:
            if len(active) == 4:
                entered.set()
            await asyncio.Event().wait()
        finally:
            active.remove(req.digest)

    tracemalloc.start()
    try:
        history = jc.Transcript(jc.Block(str(i), f"sensor {i} health good") for i in range(256))
        s = jc.JevSession(stall, request_limit=320)

        def decide(i):
            return jc.compact(history, f"inspect desk {i}", 245, batch_size=4, jev=s)

        async with asyncio.timeout(10):
            tasks = [asyncio.create_task(decide(i)) for i in range(4)]
            try:
                await entered.wait()
                queued = len(s._pending)
                check(queued == 256 and s.usage.in_flight == len(active) == 4)
                try:
                    await decide(4)
                except jc.JevLimitError as error:
                    check("four Jev decisions" in str(error))
                else:
                    raise ValueError("missing backpressure")
            finally:
                for task in tasks:
                    task.cancel()
                errors = await asyncio.gather(*tasks, return_exceptions=True)
        check(all(isinstance(err, asyncio.CancelledError) for err in errors))
        check(
            not active and s.closed and not s._pending and not s._reserved and not s.usage.in_flight
        )
        check(
            s.usage.unsettled == s.usage.requests == 4
            and asyncio.all_tasks() == {asyncio.current_task()}
        )
        _, peak = tracemalloc.get_traced_memory()
        return dict(peak_pending=queued, callbacks=s.usage.requests, traced_peak_bytes=peak)
    finally:
        tracemalloc.stop()


async def one(c, item, method, read, saved):
    async def run():
        ids = [k for k, _, _ in registry(c.history, item)] if method == "pinned" else []
        snapshot = source.snapshot(required_ids=ids)
        return snapshot, await jc.compact(snapshot, c.task, c.cap, batch_size=batch, jev=session)

    batch = "joint" if method == "joint" else 8
    t = clock()
    source = jc.Transcript(c.history)
    session = jc.JevSession(read, request_limit=2)
    try:
        t1 = clock()
        snapshot, out = await run()
        t2 = clock()
        out.verify(snapshot, c.task)
        t3 = clock()
        encoded = dumps(out.to_dict())
        t4 = clock()
        _, again = await run()
        t5 = clock()
        again.verify(snapshot, c.task)
        check(out.stdin_sha256 == again.stdin_sha256 == saved["stdin"])
        check(out.after == again.after == saved["after"] <= c.cap and len(encoded) > len(out.stdin))
        count = {"split": 2, "joint": 1, "pinned": 0}[method]
        check(
            session.usage.requests == session.usage.cache_hits == count
            and not session.usage.unsettled
        )
        return [t1 - t, t2 - t1, t3 - t2, t4 - t3, t5 - t4]
    finally:
        session.close()


async def local(rep, data, observed):

    async def read(req):
        return observed[req.digest]

    times = {key: [] for key in MODES}
    for n, release in enumerate(v29.releases()):
        order = (rep + n) % 3
        for i, world in enumerate(release.changes):
            row = data["jev-v29-analysis.json"]["rows"][4 * n + i]
            check(row["key"] == release.key and row["scenario"] == world.case.variant)
            for m in (*MODES[order:], *MODES[:order]):
                saved = row["arms"]["joint" if m == "pinned" else m]
                times[m].append(await one(world.case, release.key, m, read, saved))
    return times


def inputs():
    protocol = json.loads(PROTOCOL.read_bytes())
    data = {}
    for name, digest in protocol["inputs"].items():
        raw = (DATA / name).read_bytes()
        check(sha(raw) == digest)
        data[name] = json.loads(raw)
    return data


def measure(rep):
    check(0 <= rep < 3)
    t = clock()
    jc.count_tokens("cold")
    cold = clock() - t
    data = inputs()
    _, reqs, _ = v29.prepare()
    observed = responses(reqs, data["jev-v29-measured.json"])
    handoffs = asyncio.run(local(rep, data, observed))
    source = [planning.batch(jc, i) for i in range(96)]
    growth = planning.growth(jc, "prepared", source)
    fixed = planning.fixed(jc, "prepared", source, 1440)
    prior = data["jev-planning-v10.2.json"]
    check(growth["steps"] == prior["steps"])
    expected = next(
        r["decisions"] for r in prior["runs"] if r["key"] == [96, 1440, "prepared", "candidate", 0]
    )
    check(fixed.pop("decisions") == expected)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    limits = asyncio.run(pressure())
    elapsed = clock() - t
    check(elapsed < 180 * 10**9)
    return dict(
        rep=rep,
        cold=cold,
        elapsed=elapsed,
        peak_bytes=rss,
        pressure=limits,
        handoffs=handoffs,
        growth=growth["timings"],
        fixed=fixed,
        requests_sent=0,
        library=fingerprint(),
        script=sha(Path(__file__).read_bytes()),
        protocol=sha(PROTOCOL.read_bytes()),
        python=platform.python_version(),
        system=platform.system(),
        machine=platform.machine(),
    )


def stats(groups, n):
    check(len(groups) == 3 and all(len(g) == n and min(g) > 0 for g in groups))
    medians = [median(g) for g in groups]
    all_values = [v for g in groups for v in g]
    return dict(
        **latency(all_values),
        rep_medians=medians,
        operations_per_s=len(all_values) * 1e9 / sum(all_values),
    )


def summarize(runs):
    check([r["rep"] for r in runs] == [0, 1, 2])
    check(all(r["protocol"] == sha(PROTOCOL.read_bytes()) and not r["requests_sent"] for r in runs))
    check(
        all(r["pressure"]["peak_pending"] == 256 and r["pressure"]["callbacks"] == 4 for r in runs)
    )
    check(all(0 < r["cold"] < r["elapsed"] < 180 * 10**9 for r in runs))
    for key in ("library", "script", "python", "system", "machine"):
        check(len({r[key] for r in runs}) == 1)

    def columns(groups, fields, n):
        check(all(len(row) == len(fields) for g in groups for row in g))
        return {
            name: stats([[row[i] for row in g] for g in groups], n) for i, name in enumerate(fields)
        }

    phases = {m: columns([r["handoffs"][m] for r in runs], FIELDS, 128) for m in MODES}
    return dict(
        phases=phases,
        first_minus_pinned_ns={
            m: [
                a - b
                for a, b in zip(
                    phases[m]["first"]["rep_medians"],
                    phases["pinned"]["first"]["rep_medians"],
                    strict=True,
                )
            ]
            for m in ("joint", "split")
        },
        growth=columns([r["growth"] for r in runs], GROWTH, 96),
        warm=stats([r["fixed"]["samples"] for r in runs], 100),
    )


if __name__ == "__main__":
    if not any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path):
        raise SystemExit("run under tests/guard")
    arg = sys.argv[1:]
    if len(arg) == 1:
        result = measure(int(arg[0]))
    elif len(arg) == 3:
        runs = [json.loads(Path(name).read_bytes()) for name in arg]
        result = dict(
            runs=runs,
            summary=summarize(runs),
            unit="nanoseconds",
            handoff_fields=FIELDS,
            growth_fields=GROWTH,
        )
    else:
        raise SystemExit("pass a worker index or all three worker records")
    print(json.dumps(result, separators=(",", ":"), allow_nan=False, sort_keys=True))
