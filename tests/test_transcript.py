"""The append-only optimization must preserve every byte of the stateless path."""

import asyncio

import pytest

from jev_compactor import Block, Transcript
from research.controls import compact
from research.controls.fixtures import cases
from research.controls.synthetic import overlap


def test_preparation_is_lossless_for_every_existing_case():
    async def run():
        for case in cases():
            transcript = Transcript(case.history)
            assert tuple(transcript) == case.history
            assert len(transcript) == len(case.history)
            for scorer in (None, overlap):
                result = await compact(transcript, case.task, case.budget, scorer=scorer)
                assert result == await compact(case.history, case.task, case.budget, scorer=scorer)
                result.verify(transcript, case.task)
                result.verify(case.history, case.task)

    asyncio.run(run())


def test_extending_is_atomic_on_pending_calls_and_duplicates():
    first = Block("first", "visible", pinned=True)
    t = Transcript([first])
    call = Block.call("c", "get", "{}")
    result = Block.result("r", "c", "ok")
    for batch in ([call], [result], [call, result, first], [Block("next", "x"), first]):
        with pytest.raises(ValueError):
            t.extend(batch)
        assert tuple(t) == (first,)
    t.extend([call, result])
    t.append(Block("next", "a"))
    assert [b.id for b in t] == ["first", "c", "r", "next"]


def test_changing_objectives_and_custom_counting():
    base = cases()[4]
    t = Transcript(base.history)

    async def run():
        p = await compact(t, base.task, base.budget, scorer=overlap)
        q = await compact(t, cases()[5].task, base.budget, scorer=overlap)
        assert p.ids == ("hatch",) and q.ids == ("radio",)
        args = {"measure": len, "tools": {"read": {"type": "object"}}}
        a = await compact(t, base.task, 1100, **args)
        assert a == await compact(tuple(t), base.task, 1100, **args)
        a.verify(t, base.task, **args)

    asyncio.run(run())


def test_scorer_can_yield_while_another_turn_appends():
    case = cases()[0]
    t = Transcript(case.history)

    async def score(task, candidate):
        if len(t) == len(case.history):
            t.append(Block("extra", "new event", pinned=True))
        await asyncio.sleep(0)
        return await overlap(task, candidate)

    a = asyncio.run(compact(t, case.task, case.budget, scorer=score))
    assert len(t) == len(case.history) + 1 and "extra" not in a.ids
    a.verify(case.history, case.task)
    with pytest.raises(ValueError):
        a.verify(t, case.task)
    assert "extra" in asyncio.run(compact(t, case.task, case.budget)).ids
