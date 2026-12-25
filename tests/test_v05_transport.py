"""Bridge the local decision digest to a separately verified transport identity."""

import asyncio
from dataclasses import replace

import pytest
from test_jev_product import notes, reply

from jev_compactor import JevError, JevReply, JevSession, Transcript, compact, plan
from jev_compactor.jev import build


def test_parent_and_evidence_and_objective_each_bind_cache():
    one = ("one", b"a" * 32)
    q = build("task", [one], b"scope-1")
    other = build("task", [one], b"scope-2")
    assert q.transport_key == other.transport_key and q.digest != other.digest
    assert (
        len(
            {
                q.transport_key,
                build("task", [("one", b"b" * 32)], b"scope-1").transport_key,
                build("task", [("two", b"a" * 32)], b"scope-1").transport_key,
                build("new", [one], b"scope-1").transport_key,
            }
        )
        == 4
    )


def test_shared_flight_rebinds_after_control_change_and_preserves_probabilities():
    async def run():
        gate = asyncio.Event()
        started = asyncio.Event()
        h = Transcript(notes(8))

        async def send(q):
            started.set()
            await gate.wait()
            return reply(q)

        s = JevSession(send, request_limit=1)
        async with asyncio.timeout(5):
            first = asyncio.create_task(compact(h, "review", 260, jev=s))
            await started.wait()
            next_ = asyncio.create_task(compact(h, "review", 270, instructions="new", jev=s))
            await asyncio.sleep(0)
            gate.set()
            a, b = await asyncio.gather(first, next_)
        p = plan(h, "review", 270, instructions="new")
        p.verify(b)
        assert s.usage.shared == s.usage.requests == 1
        assert s.usage.input_tokens == 100 and s.usage.output_tokens == 4
        assert a.receipts[0].digest != b.receipts[0].digest
        assert b.receipts[0].origin == "shared" and b.receipts[0].confidence == (1.0,) * 8
        assert b.receipts[0].probabilities == ((0.0, 1.0, 0.0, 0.0),) * 8
        with pytest.raises(JevError):
            p.verify(replace(b, receipts=a.receipts))
        for changes in ({"confidence": (True,) * 8}, {"probabilities": ((0.0,) * 4,) * 8}):
            with pytest.raises(JevError):
                p.verify(replace(b, receipts=(replace(b.receipts[0], **changes),)))
        s.close()
        assert not s.settled

    asyncio.run(run())


@pytest.mark.parametrize("case", ["other", "body", "ambiguous", "wrong_type"])
def test_untrusted_refusal_or_malformed_usage_retains_the_hold(case):
    async def run():
        async def send(q):
            return JevReply(
                "wrong" if case == "other" else q.digest,
                b'{"usage":{}}' if case == "body" else b"",
                500 if case == "ambiguous" else 429.0 if case == "wrong_type" else 429,
            )

        s = JevSession(send)
        with pytest.raises(JevError):
            await compact(notes(8), "inspect", 250, jev=s)
        assert s.closed and s.usage.requests == s.usage.unsettled == 1 and not s.usage.refusals

    asyncio.run(run())


def test_two_waves_rebind_all_cached_decisions():
    async def run():
        async def send(q):
            return reply(q)

        s = JevSession(send, cache_size=512, request_limit=257)
        h = notes(257)
        opts = dict(batch_size=1, max_requests=257, max_plan_bytes=2**20)
        await compact(h, "audit", 260, jev=s, **opts)
        p = plan(h, "audit", 270, **opts)
        out = await compact(h, "audit", 270, jev=s, **opts)
        p.verify(out)
        assert s.usage.cache_hits == s.usage.requests == len(s.settled) == 257
        assert {r.origin for r in out.receipts} == {"cache"}

    asyncio.run(run())


def test_evicted_or_parent_invalidated_body_cannot_be_rebilled():
    async def run():
        calls = []

        async def send(req):
            calls.append(req.body)
            return reply(req)

        session = JevSession(send, cache_size=1)
        a = build("task", [("body", b"a" * 32)], b"1")
        b = build("task", [("body", b"b" * 32)], b"2")
        await session._resolve((a,), None)
        with pytest.raises(JevError):
            await session._resolve((b,), None)
        c = build("new", [("body", b"a" * 32)], b"1")
        await session._resolve((c,), None)
        with pytest.raises(JevError):
            await session._resolve((a,), None)
        assert len(set(calls)) == len(calls) == 2

    asyncio.run(run())
