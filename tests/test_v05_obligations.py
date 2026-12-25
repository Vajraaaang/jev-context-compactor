"""Only trusted local launch identities and current complete obligations authorize transfer."""

import asyncio
from dataclasses import replace

import pytest
from test_jev_product import reply
from test_v05_regressions import log, pair

from examples import validation as v
from examples.review_host import Rejected, ReviewHost
from jev_compactor import Block, BudgetError, EvidenceError, JevSession


def test_retrospective_bind_cannot_ignore_a_failing_sibling():
    a, b, ok, bad = (pair(str(i), "PASS even when untrusted") for i in range(4))
    h = a + b + ok + bad
    changes = (v.Change("r", a), v.Change("r", b))
    runs = (v.Run("r", "visible", 1, ok, True), v.Run("r", "security", 1, bad, False))
    verdict, out = v.audit_only(h, changes, "visible", runs, 2500)
    assert not verdict.passed and not out.receipts and set(out.ids) == {b.id for b in h}
    assert not v.bind(h, changes[0], "visible", runs).passed
    with pytest.raises(EvidenceError):
        v.bind(h, changes, ("extra", "security"), runs)


def test_failure_is_sticky_even_after_newer_green_same_generation():
    book = v.ObligationLedger(("all",))
    edit = pair("1", "changed")
    book.edit("r1", {"a": edit, "b": edit})
    a, b = book.launch("all"), book.launch("all")
    book.finish(b, pair("2", "PASS"), True)
    assert not book.audit().passed
    book.finish(a, pair("3", "actually failing"), False)
    book.finish(book.launch("all"), pair("4", "PASS"), True)
    stamp = book.audit()
    assert stamp.files == (("a", "c1"), ("b", "c1"))
    assert not stamp.passed and {"c1", "c3", "c4"} <= set(stamp.ids)
    with pytest.raises(EvidenceError):
        book.authorize(stamp)
    with pytest.raises(EvidenceError):
        book.finish(b, pair("5", "late"), True)
    book.edit("r1", {"a": pair("6", "same hash, newer workspace")})
    assert not book.audit().passed and book.audit().generation == 2
    assert "c1" in book.audit().ids and "c6" in book.audit().ids


def test_reject_forged_ticket_mutated_event_and_duplicate_ids_atomically():
    book = v.ObligationLedger(("suite",))
    book.edit("version", {"a": pair("1", "change")})
    t = book.launch("suite")
    before = book.history
    for ticket, response, passed in [
        (replace(t), pair("2", "ok"), True),
        (t, pair("1", "reused"), True),
        (t, pair("2", "ok"), 1),
        (t, pair("2", "ok")[:1], True),
        (t, (Block("x", "verified"),), True),
    ]:
        with pytest.raises(ValueError):
            book.finish(ticket, response, passed)
        assert book.history == before and not book.audit().passed
    book.finish(t, pair("2", "ok"), True)
    ready = book.audit()
    with pytest.raises(EvidenceError):
        book.check((Block("c1", "fabricated"), *book.history[2:]), ready)
    with pytest.raises(EvidenceError):
        book.check((*book.history[2:], *book.history[:2]), ready)
    book.check(book.history, ready)
    with pytest.raises(EvidenceError):
        book.authorize(replace(ready, revision="changed"))
    book.revoke()
    with pytest.raises(EvidenceError):
        book.authorize(ready)


def test_review_host_completion_uses_no_scorer_and_rechecks_at_take():
    async def run():
        async def forbidden(req):
            pytest.fail("host knows all completion evidence")

        h = ReviewHost(JevSession(forbidden))
        b = v.ObligationLedger(("suite1", "suite2"))
        b.edit("r", {"a": pair("a", "ok"), "b": pair("b", "change")})
        b.finish(b.launch("suite1"), pair("c", "ok"), True)
        when = asyncio.get_running_loop().time() + 5

        def refresh():
            return h.install((*b.history, *pair("noise", log(25000))), "audit", "review", ledger=b)

        revision = refresh()
        with pytest.raises(EvidenceError):
            await h.stage(1, revision, 700, when, (), completion=True)
        b.finish(b.launch("suite2"), pair("d", "ok"), True)
        revision = refresh()
        with pytest.raises(BudgetError):
            await h.stage(2, revision, 200, when, (), completion=True)
        with pytest.raises(EvidenceError):
            await h.stage(3, revision, 700, when, (("rnoise", 0, 1),), completion=True)
        await h.stage(4, revision, 700, when, (), completion=True)
        b.launch("suite2")
        with pytest.raises((EvidenceError, Rejected)):
            h.take(4, revision)
        b.edit("r2", {"a": pair("e", "update")})
        for name in ("suite1", "suite2"):
            b.finish(b.launch(name), pair(name, "passing"), True)
        revision = refresh()
        await h.stage(5, revision, 950, when, (), completion=True)
        delivery = h.take(5, revision)
        assert all(f'"id":"{k}"'.encode() in delivery.stdin for k in b.audit().ids)
        assert b"noise" not in delivery.stdin
        with pytest.raises(Rejected):
            h.take(5, revision)

    asyncio.run(run())


def test_changed_objective_and_late_success_never_restore_permission():
    async def run():
        started, finish = asyncio.Event(), asyncio.Event()
        sent = []

        async def send(q):
            sent.append(q.body)
            started.set()
            await finish.wait()
            return reply(q)

        session = JevSession(send)
        h = ReviewHost(session)
        book = v.ObligationLedger(("visible",))
        book.edit("r1", {"x": pair("1", "touch")})
        old = book.launch("visible")
        book.edit("r2", {"x": pair("2", "new")})
        book.finish(book.launch("visible"), pair("3", "FAIL"), False)
        source = (*book.history, *pair("long", log(30000)))

        def install(task):
            return h.install(source, task, "audit only", ledger=book)

        deadline = asyncio.get_running_loop().time() + 6
        async with asyncio.timeout(5):
            rev = install("A")
            pending = asyncio.create_task(h.stage(1, rev, 1100, deadline, ()))
            await started.wait()
            new = install("B")
            finish.set()
            with pytest.raises(Rejected):
                await pending
            assert session.settled
            await h.stage(2, new, 1100, deadline, ())
            book.finish(old, pair("4", "stale success"), True)
            assert not book.audit().passed
            with pytest.raises((EvidenceError, Rejected)):
                h.take(2, new)
            latest = h.install((*source, *book.history[-2:]), "A", "audit only", ledger=book)
            await h.stage(3, latest, 1100, deadline, ())
            assert b"FAIL" in h.take(3, latest).stdin
            assert session.usage.cache_hits and len(sent) == len(set(sent))

    asyncio.run(run())


def test_recovery_requires_delivered_listed_handle_and_current_revision():
    async def run():
        async def send(q):
            return reply(q)

        host = ReviewHost(JevSession(send))
        h = (*pair("x", "hello"), *pair("l", log(35000)), Block("rule", "Keep", pinned=True))
        rev = host.install(h, "inspect", "read only")
        await host.stage(1, rev, 1700, asyncio.get_running_loop().time() + 5, ())
        with pytest.raises(Rejected):
            host.fetch_evidence(1, rev, "rx", 0, 5)
        sent = host.take(1, rev)
        assert b'"omitted"' in sent.stdin and b"hello" not in sent.stdin
        assert host.fetch_evidence(1, rev, "rx", 0, 5) == "hello"
        for args in ((1, rev, "rule"), (2, rev, "rx"), (1, rev + 1, "rx")):
            with pytest.raises(Rejected):
                host.fetch_evidence(*args, 0, 1)
        host.install(h, "inspect again", "read only")
        with pytest.raises(Rejected):
            host.fetch_evidence(1, rev, "rx", 0, 5)

    asyncio.run(run())
