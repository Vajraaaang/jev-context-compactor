"""Live paired host-scheduling profile with the existing accounting and HTTP guards."""

import asyncio
import random
import time
from dataclasses import dataclass

from jev_compactor import Block
from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from .journal import Study, binding, check, sha

TOPICS = (
    "garden counter",
    "toll display",
    "paper feeder",
    "train clock",
    "lobby bell",
    "studio console",
    "book scanner",
    "laundry scale",
    "garage light",
    "loading ramp",
    "aisle indicator",
    "shelf trolley",
)
ASK = (
    "Which report calls for another inspection?",
    "What did the last person on shift observe?",
    "What measurement supports the previous diagnosis?",
    "What changed between morning and evening?",
)
ARMS = ("inline", "worker")
PROTOCOL = DATA / "jev-v19-plan.json"


@dataclass(frozen=True)
class Run:
    block: int
    arm: str
    requests: tuple


def request(i, k, lane, topic, question):
    text = [
        f"At dawn the {topic} reported error {60 + k}.",
        f"At midday the {topic} was cleared for testing.",
        "The incident form listed the wrong floor.",
        f"Observer {k} reported a different pattern before closing.",
        "Earlier maintenance work was delayed because of a missing part.",
        "The dispatcher confirmed a call was received at five.",
        f"Power measured {210 + k} units during the last trial.",
        "The coordinator requested an independent reading at opening time.",
    ]
    task = f"Assess record {60000 + 8 * i + 4 * lane + k} for the {topic}. {question}"
    history = [Block(f"s{j}", t) for j, t in enumerate(text[k:] + text[:k])]
    (req,) = plan(history, task, 275).requests
    check(req.count == 8)
    return req


def design():
    rng = random.Random(691)
    for i, topic in enumerate(TOPICS):
        for j, q in enumerate(ASK):
            block = 4 * i + j
            first = rng.randrange(2)
            for arm in ARMS[:: 1 if block % 2 == 0 else -1]:
                lane = (first + ARMS.index(arm)) % 2
                yield Run(block, arm, tuple(request(block, k, lane, topic, q) for k in range(4)))


def metadata():
    return dict(
        study="jev-scheduling-v19",
        protocol=sha(PROTOCOL.read_bytes()),
        runs=[
            dict(block=x.block, arm=x.arm, requests=[binding(r) for r in x.requests])
            for x in design()
        ],
    )


def prepare():
    raw = (DATA / "jev-v19-manifest.json").read_bytes()
    check(raw == (dumps(metadata()) + "\n").encode())
    groups = tuple(design())
    requests = tuple(r for g in groups for r in g.requests)
    check(len(requests) == 384 == len({r.body for r in requests}))
    spec = Study("jev-scheduling-v19", sha(raw), 100_000_000, 384, 4, 1200)

    async def execute(senders):
        for group in groups:
            await timed(group, senders[group.arm])

    return spec, requests, execute


async def timed(group, send):
    loop = asyncio.get_running_loop()
    delays = []
    order = []

    def beat(due):
        nonlocal timer
        now = loop.time()
        delays.append(round(max(0, now - due) * 1e9))
        timer = loop.call_at(now + 0.005, beat, now + 0.005)

    async def call(i, req):
        await send(req)
        order.append(i)

    then = loop.time()
    timer = loop.call_at(then + 0.005, beat, then + 0.005)
    start = time.perf_counter_ns()
    try:
        async with asyncio.TaskGroup() as tg:
            for i, req in enumerate(group.requests):
                tg.create_task(call(i, req))
        elapsed = time.perf_counter_ns() - start
        delays.append(round(max(0, loop.time() - timer.when()) * 1e9))
    finally:
        timer.cancel()
    check(sorted(order) == list(range(4)) and send.peak == 4)
    send.note(group.block, ARMS.index(group.arm), elapsed, max(delays), *order)
    await asyncio.sleep(max(0, then + 0.2 - loop.time()))


if __name__ == "__main__":
    print(dumps(metadata()))
