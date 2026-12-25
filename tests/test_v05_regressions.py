"""Contract frozen before the v0.5 implementation. No model or public inputs."""

import asyncio
import json
from dataclasses import asdict, replace

import pytest
from test_jev_product import notes, reply

import jev_compactor as jc
from jev_compactor import Block, EvidenceError, JevSession, Transcript, compact, count_tokens, plan
from jev_compactor.protocol import dumps


def log(n):
    line = "step 4203 status=failed file=main.py:913 frame 🐞\n"
    return line * (n // len(line.encode())) + "." * (n % len(line.encode()))


def pair(key, text):
    return Block.call("c" + key, "read", "{}"), Block.result("r" + key, "c" + key, text)


def score(history, cap, high=None, **kwargs):
    p = plan(history, "audit", cap, **kwargs)
    out = p.resolve(reply(r, high) for r in p.requests)
    p.verify(out)
    out.verify(history, "audit", **kwargs)
    return p, out


def test_pin_rotation_has_two_hits_and_no_duplicate_bodies():
    async def run():
        seen = []

        async def send(q):
            seen.append(q.body)
            return reply(q)

        session = JevSession(send)
        h = Transcript(notes(16))
        for t in ("t1", "t2"):
            h.append(Block(t, "new observation"))
            snapshot = h.snapshot(required_ids=[t])
            out = await compact(snapshot, "audit", 290, jev=session)
            plan(snapshot, "audit", 290).verify(out)
            out.verify(snapshot, "audit")
            assert t in out.ids
        assert len(seen) == len(set(seen)) == 3
        assert session.usage.cache_hits == 2
        await compact(snapshot, "changed", 290, jev=session)
        assert len(seen) == 6

    asyncio.run(run())


def test_pin_growth_does_not_retile_earlier_logs():
    history = Transcript((*pair("a", log(45000)), *pair("b", log(4200)), *pair("c", log(4200))))
    ordinary = plan(history, "audit", 4000)
    pinned = plan(history.snapshot(required_ids=["rb", "rc"]), "audit", 4000)
    assert len(pinned.requests) <= len(ordinary.requests)
    assert {q.body for q in pinned.requests} <= {q.body for q in ordinary.requests}
    assert all(b'"rb"' not in q.body and b'"rc"' not in q.body for q in pinned.requests)


def test_large_inputs_fill_reader_window_and_stay_within_wire_bounds():
    h = [*pair("a", log(25500)), *pair("b", log(102000))]
    p, _ = score(h, 32000)
    assert 1 <= sum(g.index == 0 for g in p._options) <= 2
    p, out = score(pair("a", log(102000)), 16000)
    assert 12000 <= out.after <= 16000
    wide = plan(pair("x", log(502000)), "audit", 32000)
    assert 0 < len(wide.requests) <= 64
    assert max(len(q.body) for q in (*p.requests, *wide.requests)) <= 24000


@pytest.mark.parametrize("role", ["call", "user", "assistant"])
@pytest.mark.parametrize("budget", [1600, 14000])
def test_large_optional_roles_scored_completely_and_excerpted(role, budget):
    big = log(26239)
    blocks = (
        (Block.call("x", "write_file", dumps({"text": big})), Block.result("r", "x", "ok"))
        if role == "call"
        else (Block("x", big, role),)
    )
    p, out = score((*blocks, *pair("y", log(60000))), budget, "4203")
    assert p.requests and all(len(q.body) <= 24000 for q in p.requests)
    first = out.audit[0]
    assert first.score is not None and first.unexamined == ()
    if budget < 2000:
        _, one = score(blocks, budget)
        assert one.audit[0].retained and one.audit[0].gaps
        assert all(row.retained for row in one.audit)


def test_spare_space_packs_scored_part_of_another_exchange():
    h = (*pair("a", log(25100)), *pair("b", log(25100)))
    p, out = score(h, 12000)
    assert len(p._options) >= 4
    assert out.ids == ("ca", "ra", "cb", "rb")
    assert out.audit[1].gaps and not out.audit[3].gaps
    assert out.after >= 11000


def test_equal_score_separated_clues_and_short_sibling_once():
    text = "FIRST_CLUE_ALPHA" + log(10000) + "SECOND_CLUE_OMEGA"
    h = (
        Block.call("a", "read", "{}"),
        Block.call("b", "read", "{}"),
        Block.result("s", "b", "UNIQUE_SHORT_SIBLING" + "." * 180),
        Block.result("r", "a", text),
    )
    p, out = score(h, 1800)
    assert sum(q.body.count(b"UNIQUE_SHORT_SIBLING") for q in p.requests) == 1
    assert len(out.audit[-1].retained) >= 2
    assert b"FIRST_CLUE_ALPHA" in out.stdin and b"SECOND_CLUE_OMEGA" in out.stdin
    assert out.ids == tuple(b.id for b in h)
    with pytest.raises(ValueError):
        replace(out, stdin=out.stdin + b"x").verify(h, "audit")
    changed = replace(out.audit[-1], gaps=())
    with pytest.raises(ValueError):
        replace(out, audit=(*out.audit[:-1], changed)).verify(h, "audit")


TOOLS = {
    "read": {
        "type": "object",
        "$defs": {"file": {"type": "string", "minLength": 1}},
        "properties": {"path": {"anyOf": [{"$ref": "#/$defs/file"}, {"type": "null"}]}},
        "additionalProperties": False,
    }
}


@pytest.mark.parametrize("provider", ["responses", "chat", "anthropic"])
def test_native_projection_is_the_counted_verified_payload(provider):
    from examples.agent_window import Window

    h = pair("a", "BEGIN" + log(10000) + "END")

    async def send(q):
        return reply(q)

    w = Window(h, "audit", 1800, provider=provider, tools=TOOLS)
    items, out = asyncio.run(w.select(w.items(), w.instructions, JevSession(send)))
    assert items == w.project(out)
    assert len(out.audit[-1].retained) > 1
    wire = json.loads(out.stdin)
    assert items == wire["input" if provider == "responses" else "messages"]
    assert wire["tools"] and b"$defs" in out.stdin and b"excerpts" in out.stdin
    assert out.after == count_tokens(out.stdin.decode()) + count_tokens(out.schema.decode())
    assert out.after <= out.budget == w.budget
    with pytest.raises((EvidenceError, ValueError)):
        replace(w, tools={"other": {"type": "object"}}).project(out)


def test_trusted_manifest_and_recovery_never_promote_text():
    from examples.agent_window import EvidenceStore

    h = (
        Block.call("a", "read", '{"path":"SECRET_NAME"}'),
        Block.result("b", "a", "🙂DO_NOT_COPY" + log(43000)),
        *pair("x", log(13000)),
    )
    store = EvidenceStore()
    store.append(h, generation=9, resources={"b": "artifact7"})
    p = plan(h, "audit", 2600, manifest=True, resources=store.resources)
    out = p.resolve(reply(q, '"rx"') for q in p.requests)
    p.verify(out)
    out.verify(h, "audit", manifest=True, resources=store.resources)
    meta = dumps([asdict(x) for x in out.manifest])
    assert "SECRET_NAME" not in meta and "DO_NOT_COPY" not in meta
    assert "artifact7" in meta and b"artifact7" in out.stdin and "b" in out.omitted_ids
    assert store.fetch_evidence("b", 0, 4) == "🙂"
    for args in [("b", 0, 2), ("a", -1, 1), ("b", 0, 999999), ("foreign", 0, 4)]:
        with pytest.raises(ValueError):
            store.fetch_evidence(*args)


def test_epochs_append_identical_prefix_before_next_watermark():
    from examples.agent_window import CheckpointEpoch

    async def run():
        async def send(q):
            return reply(q)

        epoch = CheckpointEpoch(high=4500, low=2400)
        session = JevSession(send)
        h = Transcript(pair("a", log(42000)))
        first = await epoch.select(h, "audit", session)
        attempts = session.usage.requests
        assert attempts and first.after <= 2400
        h.extend(pair("b", log(900)))
        second = await epoch.select(h, "audit", session)
        assert second.stdin.startswith(first.stdin.rsplit(b'{"task":', 1)[0])
        assert "rb" in second.ids and session.usage.requests == attempts
        assert second.after <= 4500 and epoch.checkpoints == 1
        h.extend(pair("c", log(12000)))
        third = await epoch.select(h, "audit", session)
        assert third.after <= 2400 and epoch.checkpoints == 2

    asyncio.run(run())


@pytest.mark.parametrize("status", [429, 503, None])
def test_settled_receipts_survive_refusal_or_uncertain_cancellation(status):
    async def run():
        event = asyncio.Event()
        active = asyncio.Event()

        async def send(q):
            if not event.is_set():
                event.set()
                return reply(q)
            if status:
                return jc.JevReply(q.digest, b"", status)
            active.set()
            await asyncio.Event().wait()

        s = JevSession(send, concurrency=1)
        await compact(notes(8), "a", 260, jev=s)
        job = asyncio.create_task(compact(notes(8), "b", 260, jev=s))
        async with asyncio.timeout(3):
            if status is None:
                await active.wait()
                job.cancel()
            with pytest.raises(asyncio.CancelledError if status is None else jc.JevError):
                await job
        assert s.closed and len(s.settled) == 1
        assert s.usage.unsettled == int(status is None)
        assert s.usage.refusals == int(status is not None)
        assert s.usage.requests == 2 and s.usage.input_tokens == 100

    asyncio.run(run())


def test_resolving_earlier_exchange_does_not_shift_following_tiles():
    h = notes(25)
    held = [replace(h[0], unresolved=True), *h[1:]]
    a = plan(held, "audit", 330)
    b = plan(h, "audit", 330)
    assert [q.body for q in a.requests[1:]] == [q.body for q in b.requests[1:]]
    assert len(a.requests) == len(b.requests) == 4


def test_all_edits_and_suites_bound_to_generation_before_transfer():
    from examples.validation import ObligationLedger

    ledger = ObligationLedger(("visible", "security"))
    edits = {"one.py": pair("1", "changed"), "two.py": pair("2", "changed")}
    ledger.edit("r1", edits)
    old = ledger.launch("security")
    ledger.finish(ledger.launch("visible"), pair("3", "PASS"), True)
    pending = ledger.launch("security")
    assert not ledger.audit().passed
    ledger.finish(pending, pair("4", "actually FAIL"), False)
    failed = ledger.audit()
    assert not failed.passed and set(failed.ids) >= {"c1", "c2", "c3", "c4"}
    with pytest.raises(EvidenceError):
        ledger.authorize(failed)
    ledger.edit("r2", {"one.py": pair("5", "updated")})
    ledger.finish(old, pair("6", "late PASS"), True)
    assert not ledger.audit().passed and "c6" not in ledger.audit().ids
    for k, suite in enumerate(("security", "visible"), start=7):
        ledger.finish(ledger.launch(suite), pair(str(k), "passed"), True)
    ready = ledger.audit()
    assert ready.passed and {"c2", "c5", "c7", "c8"} <= set(ready.ids)
    ledger.authorize(ready)
    ledger.edit("r3", {"two.py": pair("9", "changed")})
    with pytest.raises(EvidenceError):
        ledger.authorize(ready)


def test_v67_equal_cache_has_no_return_eviction_or_volume_advantage():
    from research.v05.equal_cache import reduce_record

    for capacity in (512, 4096):
        JevSession(reply, cache_size=capacity)
    results = reduce_record(capacity=512)
    native, fill = results["native"], results["fill"]
    assert native["return_misses"] == fill["return_misses"] == 0
    assert native["score_local"] == 14137732 and fill["score_local"] == 14316165
    assert native["questions"] == 2560 and fill["questions"] == 3875
    assert fill["misses"] < native["misses"]
