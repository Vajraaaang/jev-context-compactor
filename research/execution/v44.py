"""One bounded real scoring trace. No hidden segmentation, alternate task or local ranking."""

import asyncio
import json
from pathlib import Path
from time import perf_counter_ns as clock

from jev_compactor import JevLimitError, JevSession
from jev_compactor.protocol import dumps
from research.legacy import compact, plan

from ..provenance import DATA
from . import scale
from .journal import Study, binding, check, sha

PROTOCOL = DATA / "jev-v44-plan.json"
CAP = 24576
STEPS = (
    (8, 0),
    (8, 0),
    (8, 1),
    (8, 0),
    (32, 0),
    (64, 0),
    (128, 0),
    (192, 0),
    (192, 0),
    (192, 1),
    (192, 0),
)
REFUSAL = 9


def limits():
    check(scale.rss() < 2**31, "process high water")


def primary():
    history = scale.initial()
    for i in range(192):
        history.extend(scale.shard(i))
    return history


def targets(history, objective):
    index = {b.id: b for b in history}
    result = []
    for key in [(21, 113), (161, 137)] if not objective else [(5, 95)]:
        name = f"r{key[0]}"
        if name not in index:
            result.append(None)
            continue
        raw = index[name].text.encode()
        cue = scale.EVENTS[key].encode()
        check(raw.count(cue) == 1)
        start = raw.index(cue)
        result.append((name, start, start + len(cue)))
    return result


def wide(history, objective):
    return plan(history, scale.TASKS[objective], CAP, max_requests=192)


def metadata():
    check(json.loads(PROTOCOL.read_bytes())["generator"] == sha(Path(scale.__file__).read_bytes()))
    history = scale.initial()
    specs = []
    order = {}
    seen = set()
    current = 0
    for step, (n, objective) in enumerate(STEPS):
        for i in range(current, n):
            history.extend(scale.shard(i))
        current = n
        p = wide(history, objective)
        header = scale.describe(p)
        check(header["requests"] == header["questions"] == n)
        if step != REFUSAL:
            for req in p.requests:
                if req.digest not in order:
                    check(sha(req.body) not in seen)
                    seen.add(sha(req.body))
                    order[req.digest] = req
        specs.append(
            dict(
                **header,
                step=step,
                objective=objective,
                before=p.before,
                source=p._ctx.source_hash,
                minimum=p.minimum,
                admitted=step != REFUSAL,
            )
        )
    check(len(seen) == len(order) == 200 and specs[7]["before"] == 1_341_724)
    limits()
    requests = tuple(order.values())
    return dict(
        protocol=sha(PROTOCOL.read_bytes()), requests=[binding(q) for q in requests], steps=specs
    ), requests


class ObservedSession(JevSession):
    """Time the existing resolver. Leave planning, scheduling and all decisions unchanged."""

    async def _resolve(self, requests, deadline):
        self.enter = clock()
        self.assigned = requests
        try:
            return await super()._resolve(requests, deadline)
        finally:
            self.returned = clock()


def prepare():
    doc, requests = metadata()
    frozen = (DATA / "jev-v44-manifest.json").read_bytes()
    check((dumps(doc) + "\n").encode() == frozen)

    async def execute(send):
        await trace(send, doc, requests)

    return Study("jev-wide-v44", sha(frozen), 200000000, len(requests), 4, 1200), requests, execute


async def trace(send, doc, requests):
    numbers = {q.digest: i for i, q in enumerate(requests)}
    used = set()
    lock = asyncio.Lock()
    last = -140000000
    events = []

    async def submit(q):
        nonlocal last
        arrived = clock()
        k = numbers[q.digest]
        check(q == requests[k] and k not in used)
        used.add(k)
        async with lock:
            if (wait := last + 140000000 - clock()) > 0:
                await asyncio.sleep(wait / 1e9 + 0.001)
            limits()
            check(clock() - last >= 140000000)
            last = stamp = clock()
        response = await send(q)
        events.append([1, step, k, arrived - client.enter, stamp - arrived, clock() - stamp])
        return response

    history = scale.initial()
    client = ObservedSession(submit, timeout=60, cache_size=256, concurrency=4, request_limit=200)
    current = 0
    packets = {}
    try:
        for step, (n, obj) in enumerate(STEPS):
            gen = append = 0
            for i in range(current, n):
                t = clock()
                blocks = scale.shard(i)
                mid = clock()
                history.extend(blocks)
                gen += mid - t
                append += clock() - mid
            current = n
            before = client.usage
            t = clock()
            prefix = history.snapshot()
            at = clock()
            deadline = asyncio.get_running_loop().time() + 120
            try:
                out = await compact(
                    prefix, scale.TASKS[obj], CAP, max_requests=192, jev=client, deadline=deadline
                )
            except JevLimitError as err:
                check(step == REFUSAL and "remaining request limit" in str(err))
                check(client.usage == before and not client.closed)
                send.note(2, step, clock() - at)
                continue
            finish = clock()
            check(step != REFUSAL and len(out.receipts) == len(client.assigned) == n)
            out.verify(prefix, scale.TASKS[obj])
            verified = clock()
            check(asyncio.get_running_loop().time() < deadline)
            refs = doc["steps"][step]
            check(
                sha(dumps([[q.digest, sha(q.body)] for q in client.assigned]).encode())
                == refs["digest"]
            )
            check(
                out.source_sha256 == refs["source"]
                and out.before == refs["before"]
                and out.after <= CAP
            )
            check(packets.setdefault((n, obj), out.stdin_sha256) == out.stdin_sha256)
            stats = client.usage
            attempts = stats.requests - before.requests
            hits = stats.cache_hits - before.cache_hits
            check(attempts + hits == n and stats.in_flight == stats.unsettled == stats.shared == 0)
            check(
                attempts == len(events) and hits == sum(s.origin == "cache" for s in out.receipts)
            )
            send.note(
                0,
                step,
                gen,
                append,
                at - t,
                client.enter - at,
                client.returned - client.enter,
                finish - client.returned,
                verified - finish,
                attempts,
                hits,
                out.before,
                out.after,
                stats.input_tokens - before.input_tokens,
            )
            for event in events:
                send.note(*event)
            events.clear()
            limits()
        check(len(used) == len(numbers) == client.usage.requests == 200)
    finally:
        client.close()


if __name__ == "__main__":
    print(dumps(metadata()[0]))
