"""Offline boundary and fault tests. Artificial replies are never study observations."""

import asyncio
import json

import pytest

import jev_compactor as jc
from jev_compactor import Block, Transcript, compact
from jev_compactor.cli import request


def notes(n):
    return [Block(f"b{i}", f"sensor {i} healthy") for i in range(n)]


def reply(req, chosen=None):
    obj = json.loads(req.body)
    result = {}
    for key, q in obj["questions"].items():
        high = chosen and chosen in obj["state"]["evidence"][key]
        level = 3 if high else 1
        result[key] = dict(
            type="score",
            score=level,
            confidence=1,
            probabilities={str(i): int(i == level) for i in range(4)},
            legend=dict(enumerate(q["criteria"])),
        )
    return jc.JevReply(
        req.digest,
        json.dumps(
            dict(model=obj["model"], usage=dict(input_tokens=100, output_tokens=4), answers=result)
        ).encode(),
    )


def test_no_generic_ranker_or_implicit_recency_on_production_path():
    with pytest.raises(TypeError):
        asyncio.run(compact(notes(6), "check", 230, scorer="tfidf"))
    assert not hasattr(jc, "word_overlap")
    with pytest.raises(jc.JevRequired):
        asyncio.run(compact(notes(6), "check", 230))
    assert asyncio.run(compact(notes(2), "check", 1000)).policy == "full"


def test_score_only_exact_eligible_group_content_and_bind_response():
    source = [*notes(9), Block("policy", "PRIVATE", unresolved=True)]
    options = dict(instructions="SECRET", tools={"internal": {"type": "object"}})
    cap = jc.plan([source[0], source[-1]], "check", 1000, **options).before
    plan = jc.plan(source, "check", cap, **options)
    assert len(plan.requests) == 2
    for r in plan.requests:
        assert b"PRIVATE" not in r.body and b"SECRET" not in r.body and b"internal" not in r.body
        assert "sensor" not in repr(r)
        assert len(r.body) <= 24000
    answers = [reply(r, "sensor 0") for r in reversed(plan.requests)]
    out = plan.resolve(answers)
    out.verify(source, "check", **options)
    assert out.ids == ("b0", "policy") and out.policy == "jev"
    assert out.coverage.scored == 9
    assert sum(r.input_tokens for r in out.receipts) == 200
    assert "sensor" not in repr(plan)
    for malformed in (answers[:-1], answers + answers, [jc.JevReply("bad", b"{}"), answers[0]]):
        with pytest.raises(jc.JevError):
            plan.resolve(malformed)


def test_all_utf8_pages_exposed_and_parallel_group_preserved():
    raw = "l=23 🛰\n" * 270 + "decisive-detail\n" + "scheduler ok\n" * 830
    blocks = [
        Block.call("a", "log", "{}"),
        Block.call("b", "db", "{}"),
        Block.result("s", "b", "healthy"),
        Block.result("r", "a", raw),
    ]
    p = jc.plan(blocks, "investigate", 475)
    pages = [
        json.loads(lines.split("\n")[-2])
        for req in p.requests
        for lines in json.loads(req.body)["state"]["evidence"].values()
    ]
    spans = [row["excerpts"][0] for row in pages]
    covered = bytearray(len(raw.encode()))
    for part in spans:
        start, end = part["start"], part["end"]
        assert part["text"].encode() == raw.encode()[start:end]
        covered[start:end] = b"x" * (end - start)
    assert all(covered)
    out = p.resolve([reply(r, "decisive-detail") for r in p.requests])
    assert out.ids == ("a", "b", "s", "r") and b"decisive-detail" in out.stdin
    assert out.audit[-1].unexamined == () and out.audit[-1].gaps
    out.verify(blocks, "investigate")
    with pytest.raises(jc.EvidenceError):
        out.verify(blocks, "investigate", required_ranges=[("r", 0, len(raw.encode()))])


def test_job_requires_complete_jev_reply_no_fallback():
    async def run():
        async def send(req):
            return jc.JevReply(req.digest, b"{}")

        client = jc.JevSession(send)
        with pytest.raises(jc.JevError):
            await compact(notes(20), "check", 230, jev=client)
        assert client.closed
        with pytest.raises(jc.JevError):
            await compact(notes(20), "check", 230, jev=client)

    asyncio.run(run())


def test_worker_refuses_all_local_policies_and_handles_roundtrip():
    obj = dict(
        task="check", input_budget=235, history=[dict(id=x.id, text=x.text) for x in notes(10)]
    )

    def call(**options):
        return asyncio.run(request(json.dumps({**obj, **options}).encode()))

    for name in ("recency", "tfidf", "overlap", "custom"):
        assert call(ranking=name)["error"]["code"] == "invalid_request"
    result = call()
    assert result["error"]["code"] == "jev_required"
    frames = result["error"]["requests"]
    plan = jc.plan(notes(10), "check", 235)
    assert [entry["digest"] for entry in frames] == [r.digest for r in plan.requests]
    replies = {r.digest: json.loads(reply(r).body) for r in plan.requests}
    assert call(replies=replies)["result"]["policy"] == "jev"


def test_reuse_is_bound_to_source_batch_and_task_with_local_scope_rebinding():
    async def run():
        sent = []

        async def send(req):
            sent.append(req.digest)
            return reply(req)

        j = jc.JevSession(send)
        t = Transcript(notes(12))
        a = await compact(t, "check", 240, jev=j)
        assert len(sent) == 2
        t.append(Block("next", "arrived"))
        b = await compact(t, "check", 240, jev=j)
        assert len(sent) == 3 and [r.origin for r in b.receipts] == ["cache", "sent"]
        await compact(t, "check", 240, jev=j)
        assert len(sent) == 3
        for task, cap, opts, misses in [
            ("other", 240, {}, 2),
            ("check", 241, {}, 0),
            ("check", 240, {"instructions": "different"}, 0),
        ]:
            n = len(sent)
            other = await compact(t, task, cap, **opts, jev=j)
            jc.plan(t, task, cap, **opts).verify(other)
            assert other.receipts[0].digest != b.receipts[0].digest
            assert len(sent) == n + misses
        full = t.snapshot(required_ids=["b9"])
        prev = len(sent)
        await compact(full, "check", 240, jev=j)
        assert len(sent) == prev + 1
        assert a.receipts[0].digest == b.receipts[0].digest
        j.close()
        with pytest.raises(jc.JevError):
            await compact(t, "check", 240, jev=j)

    asyncio.run(run())


def test_a_hidden_sibling_page_edit_invalidates_existing_page_receipts():
    def plans(tail):
        data = [Block.call("c", "read", "{}"), Block.result("r", "c", "event=1\n" * 600 + tail)]
        return jc.plan(data, "q", 365, batch_size=1)

    p, q = plans("left"), plans("east")
    assert p.requests[0].body == q.requests[0].body
    assert p.requests[0].digest != q.requests[0].digest


def test_duplicate_requests_share_a_flight_and_one_cancellation_does_not_cancel_another():
    async def run():
        gate = asyncio.Event()
        started = asyncio.Event()
        live = peak = sent = 0

        async def send(req):
            nonlocal live, peak, sent
            live += 1
            sent += 1
            peak = max(peak, live)
            started.set()
            try:
                await gate.wait()
                return reply(req)
            finally:
                live -= 1

        j = jc.JevSession(send, concurrency=2)
        t = Transcript(notes(22))
        frozen = t.snapshot()
        async with asyncio.timeout(3):
            jobs = [asyncio.create_task(compact(frozen, "find", 240, jev=j)) for _ in range(4)]
            await started.wait()
            t.append(Block("z", "superseded", pinned=True))
            with pytest.raises(jc.JevLimitError):
                await compact(frozen, "find", 240, jev=j)
            jobs[0].cancel()
            with pytest.raises(asyncio.CancelledError):
                await jobs[0]
            gate.set()
            outs = await asyncio.gather(*jobs[1:])
            assert live == 0 and peak == 2 and sent == 3 and not j.closed
            for out in outs:
                out.verify(frozen, "find")
                assert out.stdin == outs[0].stdin
                with pytest.raises(ValueError):
                    out.verify(t, "find")
            assert j.usage.requests == 3 and j.usage.input_tokens == 300
            assert j.usage.in_flight == 0
        assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["cancel", "timeout", "connection", "partial"])
def test_last_disconnect_and_transport_fault_halt_and_drain(mode):
    async def run():
        entered = asyncio.Event()
        starts = []
        exits = []

        async def send(req):
            starts.append(req.digest)
            try:
                entered.set()
                if mode == "connection":
                    raise ConnectionError("offline synthetic")
                if mode == "partial":
                    return jc.JevReply(req.digest, b'{"answers":{}')
                await asyncio.Event().wait()
            finally:
                exits.append(req.digest)

        j = jc.JevSession(send, concurrency=1, timeout=0.03 if mode == "timeout" else 10)
        async with asyncio.timeout(4):
            job = asyncio.create_task(compact(notes(40), "task", 280, jev=j))
            await entered.wait()
            if mode == "cancel":
                job.cancel()
            with pytest.raises(
                (asyncio.CancelledError, TimeoutError, ConnectionError, jc.JevError)
            ):
                await job
            assert len(starts) == 1 and starts == exits and j.closed
            assert j.usage.unsettled == 1 and j.usage.in_flight == 0
            assert asyncio.all_tasks() == {asyncio.current_task()}

    asyncio.run(run())


def test_no_dispatch_until_limits_and_all_preconditions_pass():
    async def run():
        async def forbidden(req):
            pytest.fail("attempted dispatch")

        j = jc.JevSession(forbidden)
        with pytest.raises(jc.JevLimitError):
            await compact(notes(257), "check", 235, jev=j)
        with pytest.raises(jc.JevLimitError):
            await compact(notes(65), "check", 235, jev=j, batch_size=1)
        with pytest.raises(jc.BudgetError):
            await compact([Block("pin", "x " * 1000, pinned=True)], "q", 250, jev=j)
        with pytest.raises(ValueError):
            await compact([Block.call("a", "read", "{}")], "q", 250, jev=j)
        assert (await compact(notes(2), "q", 999, jev=j)).policy == "full"
        big = [Block("huge", "x " * 1000)]
        with pytest.raises(jc.JevRequired):
            await compact(big, "q", 250)
        assert (await compact(big, "q", 250, jev=j, mandatory_only=True)).policy == "mandatory"
        assert not j.closed

    asyncio.run(run())


def test_cache_eviction_and_cold_session_isolation():
    async def run():
        count = 0

        async def send(r):
            nonlocal count
            count += 1
            return reply(r)

        t = Transcript(notes(5))
        for capacity in (1, 2, 0):
            n = count
            session = jc.JevSession(send, cache_size=capacity)
            for task in ("A", "B"):
                await compact(t, task, 240, jev=session)
            if capacity == 2:
                await compact(t, "A", 240, jev=session)
                assert session.usage.cache_hits == 1
            else:
                with pytest.raises(jc.JevLimitError, match="consumed"):
                    await compact(t, "A", 240, jev=session)
            assert count - n == 2

    asyncio.run(run())


@pytest.mark.parametrize(
    "fault",
    [
        "model",
        "usage",
        "status",
        "type",
        "bool",
        "nan",
        "range",
        "omitted",
        "wrong-key",
        "legend",
        "probs",
        "duplicate-key",
        "mean",
    ],
)
def test_strict_jev_reply_contract(fault):
    from dataclasses import replace

    p = jc.plan(notes(5), "q", 230)
    good = reply(p.requests[0])
    data = json.loads(good.body)
    answer = data["answers"]["q0"]
    if fault == "model":
        data["model"] = "latest"
    if fault == "usage":
        data["usage"]["input_tokens"] = True
    if fault == "type":
        answer["type"] = "choice"
    if fault == "bool":
        answer["score"] = True
    if fault == "nan":
        answer["score"] = float("nan")
    if fault == "range":
        answer["score"] = 3.1
    if fault == "omitted":
        data["answers"].pop("q0")
    if fault == "wrong-key":
        data["answers"]["z"] = data["answers"].pop("q0")
    if fault == "legend":
        answer["legend"]["3"] = "other"
    if fault == "probs":
        answer["probabilities"]["2"] = -0.2
    if fault == "mean":
        answer["score"] = 3
    raw = json.dumps(data).encode()
    if fault == "duplicate-key":
        raw = b'{"model":"no",' + raw[1:]
    with pytest.raises(jc.JevError):
        p.resolve([replace(good, body=raw, status=429 if fault == "status" else 200)])


def test_repeated_preparation_avoids_known_impossible_page_counts(monkeypatch):
    import jev_compactor.views as views

    t = Transcript([Block.call("x", "read", "{}"), Block.result("y", "x", "1 data 🚀\n" * 1500)])
    first = jc.plan(t, "tag", 350)
    original = views.count_tokens
    counted = []

    def record(line):
        counted.append(len(line))
        return original(line)

    monkeypatch.setattr(views, "count_tokens", record)
    assert jc.plan(t, "tag", 350).requests == first.requests
    assert counted == []  # Both rejected widths and the last accepted layout are known.
    assert jc.plan(t, "tag", 800).requests == jc.plan(tuple(t), "tag", 800).requests


def test_complete_host_index_skips_scoring_but_optional_prose_does_not():
    source = [Block("impossible", "big " * 3000), *notes(4)]
    floor = jc.plan(source[1:], "why", 999).before

    async def forbidden(req):
        pytest.fail("sent a request without a choice")

    indexed = Transcript(source).snapshot(required_ids=[b.id for b in source[1:]])
    result = asyncio.run(compact(indexed, "why", floor, jev=jc.JevSession(forbidden)))
    assert result.ids == ("b0", "b1", "b2", "b3") and not result.receipts
    assert result.policy == "mandatory" and result.coverage.scored == 0
    result.verify(indexed, "why")
    with pytest.raises(jc.JevRequired):
        asyncio.run(compact(source, "why", floor))
    with pytest.raises(jc.JevRequired):
        asyncio.run(compact(source, "why", floor - 1))


def test_session_ceiling_admits_complete_cold_plan_and_allows_exact_cache_hits_only():
    async def run():
        calls = []

        async def send(req):
            calls.append(req.digest)
            return reply(req)

        s = jc.JevSession(send, request_limit=2)
        with pytest.raises(jc.JevLimitError):
            await compact(notes(17), "q", 230, jev=s)
        assert not calls
        a = await compact(notes(9), "q", 230, jev=s)
        b = await compact(notes(9), "q", 230, jev=s)
        assert a.stdin == b.stdin and s.usage.cache_hits == 2
        with pytest.raises(jc.JevLimitError):
            await compact(notes(10), "q", 230, jev=s)
        assert len(calls) == 2 and s.usage.unsettled == 0

    asyncio.run(run())


def test_plan_verification_detects_changed_audit_and_reordered_batch_receipts():
    from dataclasses import replace

    data = notes(9)
    p = jc.plan(data, "task", 230)
    chosen = p.resolve(reply(r) for r in p.requests)
    p.verify(chosen)
    for wrong in (
        replace(chosen, receipts=chosen.receipts[::-1]),
        replace(chosen, audit=(replace(chosen.audit[0], score=2.0), *chosen.audit[1:])),
        replace(chosen, policy="recency"),
        replace(chosen, receipts=()),
    ):
        with pytest.raises(jc.JevError):
            p.verify(wrong)


def test_sdk_serializes_the_planned_batch_without_auth_or_network():
    import httpx2
    from typesafe_sdk import AsyncTypeSafeClient, RetryPolicy, Score

    called = []
    p = jc.plan(notes(7), "clock", 230)
    (req,) = p.requests

    async def handler(r):
        called.append(1)
        assert r.url.path == "/v1/systemone"
        assert json.loads(r.content) == json.loads(req.body)
        return httpx2.Response(200, content=reply(req).body)

    async def run():
        async with (
            httpx2.AsyncClient(
                transport=httpx2.MockTransport(handler), trust_env=False, follow_redirects=False
            ) as http,
            AsyncTypeSafeClient(
                api_key="test-only",
                model="jev-1.16.0",
                base_url="https://invalid.invalid",
                http_client=http,
                compression=False,
                retry=RetryPolicy(max_retries=0),
            ) as client,
        ):
            data = json.loads(req.body)
            result = await client.system_one(
                state=data["state"],
                questions={
                    k: Score(instructions=q["instructions"], criteria=q["criteria"])
                    for k, q in data["questions"].items()
                },
            )
            assert len(result.scores) == 7 and result.usage.input_tokens == 100

    asyncio.run(run())
    assert called == [1]


def test_competing_objectives_cannot_spend_each_others_reserved_requests():
    async def run():
        calls = []
        gate = asyncio.Event()
        started = asyncio.Event()

        async def send(req):
            calls.append(json.loads(req.body)["state"]["task"])
            started.set()
            await gate.wait()
            return reply(req)

        # A has two batches, one waiting behind the semaphore. B needs two.
        session = jc.JevSession(send, concurrency=1, request_limit=3)
        first = asyncio.create_task(compact(notes(9), "A", 230, jev=session))
        await started.wait()
        second = asyncio.create_task(compact(notes(9), "B", 230, jev=session))
        await asyncio.sleep(0)
        gate.set()
        await first
        with pytest.raises(jc.JevLimitError):
            await second
        assert calls == ["A", "A"]
        await compact(notes(6), "C", 230, jev=session)
        assert calls == ["A", "A", "C"] and not session.closed

    asyncio.run(run())


def test_full_plan_pins_cache_hits_before_an_earlier_batch_evicts_them():
    async def run():
        calls = []

        async def send(req):
            calls.append(req.digest)
            return reply(req)

        session = jc.JevSession(send, cache_size=1, request_limit=9)
        history = notes(33)
        first = await compact(history, "q", 230, jev=session)
        with pytest.raises(jc.JevLimitError, match="consumed"):
            await compact(history, "q", 230, jev=session)
        # Four genuinely new bodies compete with a cached tail. No rebilling.
        for i in (0, 8, 16, 24):
            history[i] = Block(history[i].id, "new observation")
        second = await compact(history, "q", 230, jev=session)
        assert first.stdin == second.stdin and len(set(calls)) == len(calls) == 9
        assert second.receipts[-1].origin == "cache"

    asyncio.run(run())


def test_oversize_reader_admissible_result_can_be_scored_in_pages():
    data = [Block.call("c", "read", "{}"), Block.result("r", "c", "data 1 " * 4000 + "END")]
    cap = jc.plan(data, "task", 100000).before
    assert not jc.plan(data, "task", cap).requests
    history = [*data, Block("extra", "other")]
    p = jc.plan(history, "task", cap)
    assert all(len(r.body) <= 24000 for r in p.requests)
    result = p.resolve(reply(r, "END") for r in p.requests)
    result.verify(history, "task", required_ranges=[("r", 28000, 28003)])
    assert result.ids == ("c", "r") and result.after == cap


def test_cross_objective_shared_session_out_of_order_and_exact_batch_reuse():
    async def run():
        first = asyncio.Event()
        release = asyncio.Event()

        async def send(req):
            task = json.loads(req.body)["state"]["task"]
            if task == "A":
                first.set()
                await release.wait()
            return reply(req, "sensor 0" if task == "A" else "sensor 1")

        s = jc.JevSession(send, request_limit=2)
        t = Transcript(notes(7))
        a = asyncio.create_task(compact(t, "A", 230, jev=s))
        await first.wait()
        b = await compact(t, "B", 230, jev=s)
        release.set()
        old = await a
        assert "b0" in old.ids and "b1" not in old.ids
        assert "b1" in b.ids and "b0" not in b.ids
        assert (await compact(t, "A", 230, jev=s)).stdin == old.stdin
        assert s.usage.cache_hits == 1

    asyncio.run(run())


def test_wire_limit_preserves_greedy_boundaries_with_json_escapes():
    from jev_compactor.jev import MAX_BYTES, batches, build

    items = [(('🧭\n"\\\t' * (i * 47)), bytes([i]) * 32) for i in range(1, 34)]
    for size in range(1, 9):
        expected = []
        start = 0
        while start < len(items):
            n = min(size, len(items) - start)
            while len((req := build("雪", items[start : start + n], b"")).body) > MAX_BYTES:
                n -= 1
            expected.append(req)
            start += n
        assert batches("雪", items, b"", size) == tuple(expected)


def test_more_than_256_optional_records_need_explicit_wide_admission_or_host_index():
    source = notes(260)
    budget = jc.plan(source, "task", 100000).before
    h = Transcript([*source, Block("large", "log " * budget)])
    with pytest.raises(jc.JevLimitError):
        jc.plan(h, "task", budget)
    result = jc.plan(h.snapshot(required_ids=[b.id for b in source]), "task", budget).resolve()
    assert result.after == budget and result.policy == "mandatory"


def test_late_reply_cannot_turn_a_timed_out_attempt_into_a_selection():
    async def run():
        async def send(req):
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return reply(req)

        session = jc.JevSession(send, timeout=0.01)
        with pytest.raises(TimeoutError):
            await compact(notes(6), "q", 230, jev=session)
        assert session.closed and session.usage.requests == 1
        assert session.usage.input_tokens == 100 and session.usage.unsettled == 0

    asyncio.run(run())


def test_page_token_reuse_is_bounded_and_matches_fresh_plans(monkeypatch):
    import jev_compactor.views as views

    t = Transcript(
        [
            Block.call("c", "fetch", "{}"),
            Block.result("r", "c", "item: 🌎 ☄ note\n" * 400),
        ]
    )
    counted = []
    original = views.count_tokens

    def record(text):
        counted.append(len(text))
        return original(text)

    monkeypatch.setattr(views, "count_tokens", record)
    first = jc.plan(t, "task", 480)
    # Only the fixed call floor, no speculative reader counts for scorer tiles.
    assert counted == [len(views.snapshot(t)[0].views[0].line)] and first.requests
    counted.clear()
    assert jc.plan(t, "task", 480).requests == first.requests
    assert not counted
    for cap in (910, 380, 480, 1800, 910, 480):
        for task in ("other", "task", "雪雪"):
            cached = jc.plan(t, task, cap)
            fresh = jc.plan(tuple(t), task, cap, measure=lambda text: jc.count_tokens(text))
            assert fresh.requests == cached.requests
            assert len(views.snapshot(t)[0].page_counts) <= 1
            a = cached.resolve(reply(r) for r in cached.requests)
            b = fresh.resolve(reply(r) for r in fresh.requests)
            assert a.stdin == b.stdin and a.audit == b.audit
            a.verify(t, task)
