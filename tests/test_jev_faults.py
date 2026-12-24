"""Controlled scheduling and faults, never a network-backed scorer."""

import asyncio
import json
from dataclasses import replace

import pytest
from test_jev_product import notes, reply

from jev_compactor import Block, JevError, JevSession, Transcript, compact, plan


def test_concurrent_transport_and_cleanup_failures_are_both_reported():
    async def run():
        entered = asyncio.Event()
        n = 0

        async def send(req):
            nonlocal n
            n += 1
            if n == 1:
                await entered.wait()
                raise ConnectionError("offline injection")
            try:
                entered.set()
                await asyncio.Event().wait()
            finally:
                raise LookupError("cleanup fault")

        session = JevSession(send, concurrency=2)
        with pytest.raises(ExceptionGroup) as failure:
            async with asyncio.timeout(5):
                await compact(notes(30), "review", 250, jev=session)
        assert {type(e) for e in failure.value.exceptions} == {ConnectionError, LookupError}
        assert session.closed and n == session.usage.unsettled == 2 and not session.usage.in_flight
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_expired_decision_is_not_sent_and_bad_deadlines_are_rejected():
    async def run():
        async def forbidden(req):
            pytest.fail("unexpected send")

        s = JevSession(forbidden)
        for bad in [True, "later", float("nan"), float("inf"), float("-inf")]:
            with pytest.raises(ValueError):
                await compact(notes(8), "task", 230, jev=s, deadline=bad)
        for history in (notes(8), []):
            with pytest.raises(TimeoutError):
                await compact(
                    history, "task", 230, jev=s, deadline=asyncio.get_running_loop().time() - 1
                )
        assert s.usage.requests == 0 and not s.closed

    asyncio.run(run())


def test_one_deadline_does_not_poison_shared_requests():
    async def run():
        started = asyncio.Event()
        finish = asyncio.Event()

        async def send(req):
            started.set()
            await finish.wait()
            return reply(req)

        loop = asyncio.get_running_loop()
        s = JevSession(send, concurrency=1, request_limit=2)
        t = Transcript(notes(10))
        async with asyncio.timeout(5):
            good = asyncio.create_task(compact(t, "check", 245, jev=s, deadline=loop.time() + 4))
            await started.wait()
            with pytest.raises(TimeoutError):
                await compact(t, "check", 245, jev=s, deadline=loop.time() + 0.04)
            assert not s.closed and s.usage.shared == 2
            finish.set()
            out = await good
            out.verify(t, "check")
        assert not s.closed and s.usage.requests == 2 and s.usage.unsettled == 0

    asyncio.run(run())


def test_owner_disconnect_after_one_response_prevents_queued_sends():
    async def run():
        started = asyncio.Event()
        n = 0

        async def send(req):
            nonlocal n
            n += 1
            if n == 1:
                return reply(req)
            started.set()
            await asyncio.Event().wait()

        s = JevSession(send, concurrency=1)
        async with asyncio.timeout(5):
            job = asyncio.create_task(compact(notes(48), "review", 245, jev=s))
            await started.wait()
            job.cancel()
            with pytest.raises(asyncio.CancelledError):
                await job
        assert s.closed and s.usage.requests == n == 2
        assert s.usage.unsettled == 1 and s.usage.input_tokens == 100
        assert not s.usage.in_flight and asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_customer_sessions_overlap_with_the_same_ids_but_independent_transports():
    async def run():
        entered = asyncio.Barrier(2)

        async def decide(customer, other):
            async def send(req):
                assert customer.encode() in req.body and other.encode() not in req.body
                await entered.wait()
                return reply(req, customer)

            s = JevSession(send)
            history = [Block(b.id, f"{customer} {b.text}") for b in notes(6)]
            out = await compact(history, "check", 230, jev=s)
            assert s.usage.requests == 1
            assert customer.encode() in out.stdin and other.encode() not in out.stdin
            return out

        async with asyncio.timeout(5):
            one, two = await asyncio.gather(decide("Alice", "Beth"), decide("Beth", "Alice"))
        assert one.receipts[0].digest != two.receipts[0].digest

    asyncio.run(run())


def test_session_cannot_cross_event_loops_even_for_cache_hits():
    async def send(req):
        return reply(req)

    s = JevSession(send)
    asyncio.run(compact(notes(6), "task", 235, jev=s))
    with pytest.raises(JevError, match="loop"):
        asyncio.run(compact(notes(6), "task", 235, jev=s))


def test_invalid_local_receipt_metadata_rejected():
    p = plan(notes(6), "task", 230)
    out = p.resolve(reply(r) for r in p.requests)
    (receipt,) = out.receipts
    for wrong in (
        dict(origin="missing"),
        dict(input_tokens=True),
        dict(output_tokens=-1),
        dict(scores=[1.0] * 6),
        dict(input_tokens=65537),
    ):
        with pytest.raises(JevError):
            p.verify(replace(out, receipts=(replace(receipt, **wrong),)))


def test_raw_reply_cannot_replace_digest_or_echo_implicit_controls():
    p = plan(notes(6), "task", 230)
    (r,) = p.requests
    raw = reply(r)
    data = json.loads(raw.body)
    for key in ["model", "answers", "usage"]:
        doubled = b'{"' + key.encode() + b'":null,' + raw.body[1:]
        with pytest.raises(JevError):
            p.resolve([replace(raw, body=doubled)])
    data["instructions"] = "Use newest item instead"
    with pytest.raises(JevError):
        p.resolve([replace(raw, body=json.dumps(data).encode())])


def test_a_deadline_expiring_during_local_planning_never_enters_transport(monkeypatch):
    async def run():
        async def forbidden(req):
            pytest.fail("deadline passed before scoring")

        loop = asyncio.get_running_loop()
        start = loop.time()
        clock = [start]

        def blocks():
            clock[0] = start + 2
            yield from notes(8)

        s = JevSession(forbidden)
        with monkeypatch.context() as scope:
            scope.setattr(loop, "time", lambda: clock[0])
            with pytest.raises(TimeoutError, match="planning"):
                await compact(blocks(), "review", 225, jev=s, deadline=start + 1)
        assert s.usage.requests == 0 and not s.closed

    asyncio.run(run())


def test_validated_score_cannot_restore_a_decision_after_owner_closes():
    async def run():
        started = asyncio.Event()
        finish = asyncio.Event()

        async def send(req):
            started.set()
            await finish.wait()
            return reply(req)

        s = JevSession(send, concurrency=1)
        async with asyncio.timeout(5):
            job = asyncio.create_task(compact(notes(9), "review", 230, jev=s))
            await started.wait()
            s.close()
            finish.set()
            with pytest.raises(JevError):
                await job
        assert s.usage.requests == 1 and s.usage.input_tokens == 100 and not s.usage.unsettled
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_eager_factory_does_not_allow_a_partial_reservation():
    factory = getattr(asyncio, "eager_task_factory", None)  # Standard on Python 3.12+.

    async def run():
        loop = asyncio.get_running_loop()
        old = loop.get_task_factory()
        loop.set_task_factory(factory)
        try:

            async def send(req):
                return reply(req)

            s = JevSession(send, request_limit=2)
            a, b = await asyncio.gather(
                *[compact(notes(9), "review", 230, jev=s) for _ in range(2)]
            )
            assert a.stdin == b.stdin and s.usage.requests == 2 and not s.usage.unsettled
        finally:
            loop.set_task_factory(old)

    asyncio.run(run())


def test_repeated_disconnect_cannot_interrupt_a_sender_finalizer():
    async def run():
        start, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        completed = []

        async def send(req):
            try:
                start.set()
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await release.wait()
                completed.append(req.digest)

        session = JevSession(send, concurrency=1)
        async with asyncio.timeout(5):
            task = asyncio.create_task(compact(notes(10), "review", 245, jev=session))
            await start.wait()
            task.cancel()
            await cleaning.wait()
            for _ in range(3):
                task.cancel()
                await asyncio.sleep(0)
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await task
        assert len(completed) == 1 and session.closed
        assert session.usage.requests == session.usage.unsettled == 1
        assert not session.usage.in_flight
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_task_admission_failure_closes_unstarted_coroutine_and_drains():
    import inspect

    async def run():
        loop = asyncio.get_running_loop()
        orig = loop.get_task_factory()
        tasks = []

        async def send(req):
            pytest.fail("partial admission")

        def rejecting_factory(loop, coro, **options):
            tasks.append(coro)
            if len(tasks) == 2:
                raise MemoryError("injected refusal")
            return asyncio.Task(coro, loop=loop, **options)

        session = JevSession(send)
        loop.set_task_factory(rejecting_factory)
        try:
            with pytest.raises(MemoryError, match="injected refusal"):
                await compact(notes(10), "review", 245, jev=session)
        finally:
            loop.set_task_factory(orig)
        assert len(tasks) == 2 and not session.usage.requests
        assert all(inspect.getcoroutinestate(c) == inspect.CORO_CLOSED for c in tasks)
        assert not session._reserved and not session._pending
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_cancellation_during_fault_cleanup_preserves_all_failures():
    async def run():
        entered, cleaning, release = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def send(req):
            if not entered.is_set():
                entered.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    cleaning.set()
                    await release.wait()
                    raise LookupError("cleanup fault")
            raise ConnectionError("connection fault")

        session = JevSession(send, concurrency=2)
        async with asyncio.timeout(5):
            task = asyncio.create_task(compact(notes(10), "review", 245, jev=session))
            await cleaning.wait()
            task.cancel()
            await asyncio.sleep(0)
            release.set()
            with pytest.raises(asyncio.CancelledError) as cancelled:
                await task
        cause = cancelled.value.__cause__
        assert isinstance(cause, BaseExceptionGroup)
        assert {type(x) for x in cause.exceptions} == {ConnectionError, LookupError}
        assert session.closed and session.usage.unsettled == 2
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "expire"])
def test_abandoning_an_unsent_tail_does_not_cancel_the_live_revision(mode):
    async def run():
        entered, allow = asyncio.Event(), asyncio.Event()
        starts = []

        async def send(req):
            starts.append(req.count)
            entered.set()
            await allow.wait()
            return reply(req)

        session = JevSession(send, concurrency=1, request_limit=3)
        t = Transcript(notes(9))
        deadline = asyncio.get_running_loop().time() + 0.1 if mode == "expire" else None
        async with asyncio.timeout(4):
            old = asyncio.create_task(compact(t, "review", 245, jev=session, deadline=deadline))
            await entered.wait()
            t.append(Block("late", "current assessment"))
            current = asyncio.create_task(compact(t, "review", 245, jev=session))
            await asyncio.sleep(0)
            assert session.usage.shared == 1 and starts == [8]
            if mode == "cancel":
                old.cancel()
            with pytest.raises(asyncio.CancelledError if mode == "cancel" else TimeoutError):
                await old
            allow.set()
            out = await current
        out.verify(t, "review")
        assert [r.origin for r in out.receipts] == ["shared", "sent"]
        assert starts == [8, 2] and session.usage.requests == 2
        assert not session.closed and session.usage.unsettled == 0
        assert not session._reserved and not session._pending
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_inflight_abandoned_tail_must_close_on_unknown_usage():
    async def run():
        active = asyncio.Event()
        finish = asyncio.Event()
        starts = []

        async def send(req):
            starts.append(req.count)
            if len(starts) == 2:
                active.set()
            await finish.wait()
            return reply(req)

        session = JevSession(send, concurrency=2)
        t = Transcript(notes(9))
        async with asyncio.timeout(4):
            old = asyncio.create_task(compact(t, "review", 245, jev=session))
            await active.wait()
            t.append(Block("later", "next objective"))
            current = asyncio.create_task(compact(t, "review", 245, jev=session))
            await asyncio.sleep(0)
            old.cancel()
            with pytest.raises(asyncio.CancelledError):
                await old
            finish.set()
            with pytest.raises(JevError):
                await current
        assert session.closed and session.usage.unsettled >= 1
        assert starts == [8, 1] and not session.usage.in_flight
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())
