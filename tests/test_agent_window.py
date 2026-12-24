"""Native item projection must never silently erase a relationship or hidden state."""

import asyncio

import pytest
from test_jev_product import notes, reply

from examples.agent_window import Window
from jev_compactor import Block, EvidenceError, JevSession, plan


def test_foreign_or_malformed_history_never_translates():
    h = (Block.call("a", "fetch", "{}"), Block.result("b", "a", "reply"))
    with pytest.raises(ValueError):
        Window(h[:1], "review", 512)
    w = Window(h, "review", 512)
    for items in [[*w.items(), {"type": "reasoning"}], list(reversed(w.items())), w.items()[1:]]:
        with pytest.raises(EvidenceError):
            asyncio.run(w.select(items, w.instructions, None))
    with pytest.raises(EvidenceError):
        asyncio.run(w.select(w.items(), "override", None))
    selected, out = asyncio.run(w.select(w.items(), w.instructions, None))
    assert selected == w.items() and not out.receipts
    assert selected[0]["call_id"] == selected[1]["call_id"] == "a"


def test_no_partial_native_results():
    h = (Block.call("a", "fetch", "{}"), Block.result("b", "a", "observed result " * 500))
    w = Window(h, "read", 480)
    p = plan(h, w.task, w.budget)
    out = p.resolve(reply(q) for q in p.requests)
    assert out.ids == ("a", "b")
    with pytest.raises(EvidenceError):
        w.project(out)


def test_reject_edit_while_awaiting():
    w = Window(tuple(notes(8)), "review", 245)

    async def run():
        items = w.items()

        async def send(q):
            items[0]["content"] = "new"
            return reply(q)

        session = JevSession(send)
        try:
            with pytest.raises(EvidenceError, match="input changed"):
                await w.select(items, w.instructions, session)
        finally:
            session.close()

    asyncio.run(run())
