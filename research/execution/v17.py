"""Blocked response precision and real HTTP transport measurements."""

import asyncio
import random
import time
from dataclasses import dataclass

from jev_compactor import Block
from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from .journal import Study, binding, check, sha
from .v15 import acceptable

ARMS = ("fresh1", "reuse1", "fresh4", "reuse4")
SETTINGS = (
    "ice dispenser",
    "lane counter",
    "movie scanner",
    "dock clock",
    "press sensor",
    "retail display",
    "shop sign",
    "exhibit chime",
)
TASKS = (
    "Is there enough evidence to retire the unit?",
    "Does the last manual reading agree with the electronic record?",
    "What should the next shift review before accepting the repair?",
    "Which earlier explanation was questioned by the follow-up?",
)
PROTOCOL = DATA / "jev-v17-plan.json"


@dataclass(frozen=True)
class BlockRun:
    block: int
    arm: str
    requests: tuple


def make(setting, task, code, slot):
    text = [
        f"The {setting} stopped twice. Both incidents were recorded during the handover.",
        f"Manual check under load returned {34 + slot} units, within the old tolerance.",
        "The contractor suggested replacing a worn component, pending inspection.",
        "A separate incident was resolved by correcting a misread label.",
        f"Electronic verification measured {33 + slot % 2} units under a different configuration.",
        "A second opinion attributes the symptoms to routine drift.",
        "The work order mentions a change of supplier, without a completion date.",
        "The shift supervisor disputed that conclusion and requested a further trial.",
    ]
    rows = text[slot:] + text[:slot]
    p = plan(
        [Block(f"m{i}", row) for i, row in enumerate(rows)],
        f"Case {code} for the {setting}. {task}",
        270,
    )
    (req,) = p.requests
    check(req.count == 8)
    return req


def design():
    rng = random.Random(917)
    schedule = list(ARMS)
    rng.shuffle(schedule)
    for i, setting in enumerate(SETTINGS):
        for j, task in enumerate(TASKS):
            b = 4 * i + j
            lanes = list(range(4))
            rng.shuffle(lanes)
            for k in range(4):
                arm = schedule[(k + j) % 4]
                lane = lanes[ARMS.index(arm)]
                reqs = tuple(
                    make(setting, task, 10000 + 16 * b + 4 * lane + slot, slot) for slot in range(4)
                )
                yield BlockRun(b, arm, reqs)


def metadata(runs):
    return dict(
        study="jev-wire-v17",
        protocol=sha(PROTOCOL.read_bytes()),
        blocks=[
            dict(block=row.block, arm=row.arm, requests=[binding(r) for r in row.requests])
            for row in runs
        ],
    )


async def run_block(batch, sender):
    stamps = []
    done = []
    loop = asyncio.get_running_loop()

    def beat(due):
        nonlocal timer
        now = loop.time()
        stamps.append(round(max(0, now - due) * 1e9))
        timer = loop.call_at(now + 0.005, beat, now + 0.005)

    async def one(i, req):
        data = await sender.diagnose(req, observe=True)
        check(acceptable(data), "response outside V17 bounds")
        done.append(i)

    then = loop.time()
    timer = loop.call_at(then + 0.005, beat, then + 0.005)
    t0 = time.perf_counter_ns()
    try:
        if batch.arm.endswith("1"):
            for i, r in enumerate(batch.requests):
                await one(i, r)
        else:
            async with asyncio.TaskGroup() as jobs:
                for i, r in enumerate(batch.requests):
                    jobs.create_task(one(i, r))
        elapsed = time.perf_counter_ns() - t0
        stamps.append(round(max(0, loop.time() - timer.when()) * 1e9))
    finally:
        timer.cancel()
    check(sorted(done) == [0, 1, 2, 3])
    sender.note(batch.block, ARMS.index(batch.arm), elapsed, max(stamps), sender.peak, *done)
    await asyncio.sleep(max(0, then + 0.2 - loop.time()))


def prepare():
    runs = list(design())
    raw = (DATA / "jev-v17-manifest.json").read_bytes()
    check(raw == (dumps(metadata(runs)) + "\n").encode())
    reqs = tuple(r for row in runs for r in row.requests)
    check(len(reqs) == len({r.body for r in reqs}) == 512)
    spec = Study("jev-wire-v17", sha(raw), 150_000_000, len(reqs), 4, 1800)

    async def execute(senders):
        for row in runs:
            await run_block(row, senders[row.arm])

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata(design())))
