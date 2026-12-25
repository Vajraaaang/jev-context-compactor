"""One independent live integration trace with sparse, changing objectives."""

import asyncio
from dataclasses import replace
from time import perf_counter_ns as now

from jev_compactor import JevLimitError
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS
from research.legacy import compact, plan

from . import agent, pressure, scale
from .journal import check
from .v44 import ObservedSession

TASKS = (
    "Find the archived migration's Unicode boundary defect. Recover the original failure and the required byte offset.",
    "Switch to cache invalidation. Locate the test proving an out-of-date permission grant after eviction and the affected generation.",
)
EVENTS = {
    17: "FAIL parser: UTF-8 slice bisected a codepoint at byte offset 9071. Rewind to 9070.",
    241: "FAIL revoke: the memoized permit for generation 811 was accepted after its replacement left the LRU.",
}
STEPS = ((32, 0), (128, 0), (128, 0), (257, 0), (257, 1), (257, 0))
LIMITS = dict(max_requests=257, max_plan_bytes=8 * 2**20)
CAP = 16384


def groups():
    for i, (c, r) in enumerate(pressure.source("mixed")):
        if i == 257:
            break
        if i in EVENTS:
            lines = r.text.splitlines(True)
            lines[131] = EVENTS[i] + "\n"
            r = replace(r, text="".join(lines))
        yield c, r


def metadata():
    h = scale.initial()
    rows = []
    qs = []
    source = list(groups())
    pos = 0
    for n, task in STEPS:
        for g in source[pos:n]:
            h.extend(g)
        pos = n
        p = plan(h, TASKS[task], CAP, **LIMITS)
        desc = scale.describe(p)
        check(desc["requests"] == desc["questions"] == n)
        qs.extend(p.requests)
        rows.append(dict(**desc, before=p.before, minimum=p.minimum, source=p._ctx.source_hash))
    data = agent.manifest(56, qs, rows=rows)
    check(len(data[1]) == 514 and rows[3]["before"] > 1_000_000)
    return data


def prepare():
    data = metadata()
    spec, requests = agent.freeze(56, data)
    ids = {q.digest: i for i, q in enumerate(requests)}

    async def execute(send):
        seen = set()
        gate = asyncio.Lock()
        last = 0
        pending = []

        async def submit(q):
            nonlocal last
            arrive = now()
            i = ids[q.digest]
            check(i not in seen and q == requests[i] and scale.rss() < 2**30)
            seen.add(i)
            async with gate:
                wait = 160_000_000 - (now() - last)
                if wait > 0:
                    await asyncio.sleep(wait / 1e9 + 0.001)
                check(now() - last >= 160_000_000)
                last = start = now()
            reply = await send(q)
            pending.append((1, index, i, arrive - client.enter, start - arrive, now() - start))
            return reply

        client = ObservedSession(submit, timeout=60, request_limit=514, cache_size=256)
        h = scale.initial()
        src = iter(groups())
        pos = 0

        async def heartbeat():
            while True:
                t = now()
                await asyncio.sleep(0.01)
                lags.append(max(0, now() - t - 10_000_000))

        lags = []
        beat = asyncio.create_task(heartbeat())
        try:
            await asyncio.sleep(0)
            for index, (n, obj) in enumerate(STEPS):
                a = now()
                for _ in range(pos, n):
                    h.extend(next(src))
                pos = n
                t = now()
                usage = client.usage
                try:
                    out = await compact(h, TASKS[obj], CAP, jev=client, **LIMITS)
                except JevLimitError as exc:
                    check(
                        index == 5
                        and "remaining request limit" in str(exc)
                        and client.usage == usage
                    )
                    send.note(2, index, now() - t)
                    break
                b = now()
                check(index < 5)
                out.verify(h, TASKS[obj])
                c = now()
                p = plan(h, TASKS[obj], CAP, **LIMITS)
                p.verify(out)
                d = now()
                check(scale.describe(p)["digest"] == data[0]["rows"][index]["digest"])
                fresh = client.usage.requests - usage.requests
                check(fresh == (32, 96, 0, 129, 257)[index] and not client.usage.unsettled)
                check(len(pending) == fresh and scale.rss() < 2**30)
                await asyncio.sleep(0.012)
                send.note(
                    0,
                    index,
                    t - a,
                    client.enter - t,
                    client.returned - client.enter,
                    b - client.returned,
                    c - b,
                    d - c,
                    b - t,
                    out.before,
                    out.after,
                    fresh,
                    n - fresh,
                    max(lags),
                    len(lags),
                    scale.rss(),
                )
                lags.clear()
                await asyncio.to_thread(save_timings, send, tuple(pending))
                pending.clear()
            else:
                raise RuntimeError("budget refusal missing")
            check(len(seen) == 514 and client.usage.requests == 514)
        finally:
            client.close()
            beat.cancel()
            await asyncio.gather(beat, return_exceptions=True)

    return spec, requests, execute


def save_timings(send, rows):
    for row in rows:
        send.note(*row)


def targets(h):
    for i, text in EVENTS.items():
        key = f"r{i}"
        found = next((b for b in h if b.id == key), None)
        if found is None:
            yield None
        else:
            offset = found.text.encode().index(text.encode())
            yield key, offset, offset + len(text.encode())


def analyze():
    from ..ablation import bm25
    from ..controls import matched
    from ..controls.views import Candidate
    from .analysis import latency
    from .v40 import facts

    data = metadata()
    replies, usage = agent.scores(56, data)
    record, _ = agent.load(56, data)
    timings = record["timings"]
    calls = [t for t in timings if t[0] == 1]
    check(sorted(x[2] for x in calls) == list(range(514)))
    check(len([t for t in timings if t[0] == 2 and t[1] == 5]) == 1)
    src = iter(groups())
    h = scale.initial()
    pos = 0
    rows = []
    for t in (t for t in timings if t[0] == 0):
        index = t[1]
        n, obj = STEPS[index]
        for _ in range(pos, n):
            h.extend(next(src))
        pos = n
        task = TASKS[obj]
        p = plan(h, task, CAP, **LIMITS)
        out = p.resolve(replies[q.digest] for q in p.requests)
        p.verify(out)
        out.verify(h, task)
        check((out.before, out.after) == tuple(t[9:11]))
        expected = list(targets(h))

        def present(o, task=task, expected=expected):
            return [
                None
                if r is None
                else facts(dict(task=task, rule=DEFAULT_INSTRUCTIONS, required=[r]), h, o)[
                    "complete"
                ]
                for r in expected
            ]

        controls = {}
        if n == 257:
            pool = [Candidate(str(i), g.lines) for i, g in enumerate(p._options)]

            async def overlap(task=task, pool=pool):
                return {c.id: await matched.overlap(task, c) for c in pool}

            scores = dict(
                bm25=bm25(task, pool),
                recency={c.id: 0.0 for c in pool},
                overlap=asyncio.run(overlap()),
            )
            for name, values in scores.items():
                baseline = matched.control(p, values)
                controls[name] = dict(after=baseline.after, found=present(baseline))
        fresh = [r[2] for r in calls if r[1] == index]
        check(len(fresh) == t[11])
        rows.append(
            dict(
                size=n,
                objective=obj,
                before=p.before,
                after=out.after,
                stdin=out.stdin_sha256,
                retained=out.ids,
                found=present(out),
                controls=controls,
                requests=len(fresh),
                reused=t[12],
                provider_input=sum(usage[data[1][i].digest]["input_tokens"] for i in fresh),
                ns=dict(
                    zip(
                        ("prepare", "plan", "resolve", "pack", "verify", "replan_check", "total"),
                        t[2:9],
                        strict=True,
                    )
                ),
                lag_max_ns=t[13],
                samples=t[14],
                peak=t[15],
            )
        )
    check(len(rows) == 5 and rows[1]["stdin"] == rows[2]["stdin"])
    return dict(
        rows=rows,
        queue=latency([r[3] for r in calls]),
        pacing=latency([r[4] for r in calls]),
        service=latency([r[5] for r in calls]),
        refused=5,
    )


if __name__ == "__main__":
    from jev_compactor.protocol import dumps

    print(dumps(analyze()))
