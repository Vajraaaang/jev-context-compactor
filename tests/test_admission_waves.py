"""Fault injection for multi-wave admission, completion and ownership."""

import asyncio
import json
from dataclasses import asdict, replace

import pytest
from test_jev_product import notes, reply

from jev_compactor import JevError, JevLimitError, JevSession, compact, plan
from jev_compactor.cli import request

LIMITS = dict(max_requests=257, max_plan_bytes=1 << 20, batch_size=1)


def test_both_limits_before_dispatch_and_exact_worker_equivalence():
    h = notes(257)
    p = plan(h, "review", 260, **LIMITS)
    size = sum(len(r.body) for r in p.requests)
    assert (
        len(p.requests) == 257
        and p.requests[:256]
        == plan(h[:256], "review", 260, batch_size=1, max_requests=256).requests
    )
    for cap in [None, 0, True, -1, 1.1, 8388609]:
        with pytest.raises(ValueError):
            plan(h, "review", 260, batch_size=1, max_requests=257, max_plan_bytes=cap)
    with pytest.raises(JevLimitError, match="aggregate"):
        plan(h, "review", 260, **(LIMITS | dict(max_plan_bytes=size - 1)))
    assert plan(h, "review", 260, **(LIMITS | dict(max_plan_bytes=size))).requests == p.requests
    out = p.resolve(reply(r) for r in reversed(p.requests))
    out.verify(h, "review")
    p.verify(out)
    frame = dict(history=[asdict(b) for b in h], task="review", input_budget=260, **LIMITS)
    frame["replies"] = {r.digest: json.loads(reply(r).body) for r in p.requests}
    assert asyncio.run(request(json.dumps(frame).encode()))["result"]["stdin"] == out.stdin.decode()
    assert not plan(h, "review", p.before, max_plan_bytes=1).requests


def test_no_starvation_or_loss_of_cache_hits_between_waves():
    async def run():
        h = notes(257)
        start = asyncio.Event()
        gate = asyncio.Event()
        sent = []

        async def send(req):
            sent.append(req.digest)
            start.set()
            await gate.wait()
            return reply(req)

        too_few = JevSession(send, request_limit=256)
        with pytest.raises(JevLimitError):
            await compact(h, "a", 260, jev=too_few, **LIMITS)
        assert not sent
        live = JevSession(send, request_limit=258, cache_size=256)
        async with asyncio.timeout(10):
            t = asyncio.create_task(compact(h, "a", 260, jev=live, **LIMITS))
            await start.wait()
            assert len(live._pending) == 256 and len(sent) <= 4
            for history in (h, h[:8]):
                with pytest.raises(JevLimitError, match="owns"):
                    await compact(history, "b", 260, jev=live, **LIMITS)
            gate.set()
            result = await t
            assert len(set(sent)) == 257
            with pytest.raises(JevLimitError, match="consumed"):
                await compact(h, "a", 260, jev=live, **LIMITS)
            h[0] = replace(h[0], text="sensor 9 healthy")
            hit = await compact(h, "a", 260, jev=live, **LIMITS)
            assert (
                result.stdin == hit.stdin
                and live.usage.requests == 258
                and live.usage.cache_hits == 256
                and len(set(sent)) == 258
            )
            assert live.usage.unsettled == 0 and not live._pending and not live._exclusive

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["cancel", "invalid", "deadline"])
def test_second_wave_never_releases_partial_context(failure):
    async def run():
        gate = asyncio.Event()
        count = 0

        async def send(req):
            nonlocal count
            count += 1
            if count == 257:
                gate.set()
                if failure == "invalid":
                    raise JevError("invalid answer")
                await asyncio.Event().wait()
            return reply(req)

        live = JevSession(send, request_limit=257, timeout=0.2 if failure == "deadline" else 5)
        async with asyncio.timeout(10):
            t = asyncio.create_task(compact(notes(257), "a", 260, jev=live, **LIMITS))
            await gate.wait()
            if failure == "cancel":
                t.cancel()
            with pytest.raises(
                dict(cancel=asyncio.CancelledError, invalid=JevError, deadline=TimeoutError)[
                    failure
                ]
            ):
                await t
        assert live.closed and not live._reserved and not live._pending and not live._exclusive
        assert (
            live.usage.requests == 257 and live.usage.unsettled == 1 and live.usage.in_flight == 0
        )

    asyncio.run(run())


def test_two_competing_decisions_claim_complete_physical_capacity():
    async def run():
        entry = asyncio.Event()
        gate = asyncio.Event()

        async def send(req):
            entry.set()
            await gate.wait()
            return reply(req)

        s = JevSession(send, request_limit=2, concurrency=1)
        async with asyncio.timeout(3):
            a = asyncio.create_task(compact(notes(16), "one", 235, jev=s))
            await entry.wait()
            with pytest.raises(JevLimitError):
                await compact(notes(16), "two", 235, jev=s)
            gate.set()
            (await a).verify(notes(16), "one")
        assert s.usage.requests == 2

    asyncio.run(run())
