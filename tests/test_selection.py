import asyncio
import json
from dataclasses import FrozenInstanceError

import pytest

from jev_compactor import Block, count_tokens
from research.controls import ScoringUnavailable, compact


def choose(history, budget, scorer=None, task="find"):
    return asyncio.run(compact(history, task, budget, scorer=scorer))


def notes(n):
    return [Block(f"b{i}", f"note {i}") for i in range(n)]


def test_highest_sibling_decides_but_retention_is_chronological():
    group = [
        Block.call("left", "check", "{}"),
        Block.call("right", "check", "{}"),
        Block.result("second", "right", "trace"),
        Block.result("first", "left", "key"),
    ]
    seen = []

    async def score(task, c):
        seen.append(c)
        return {"first": 2.01, "second": 0}.get(c.id, 2)

    history = [*group, *notes(7)]
    budget = choose([*group, notes(7)[-1]], 999).after
    ranked = choose(history, budget, score)
    assert ranked.ids == ("left", "right", "second", "first", "b6")
    assert ranked.audit[1].group_score == 2.01
    assert ranked.audit[1].score == 0
    assert len(seen) == ranked.coverage.scored == ranked.coverage.attempted == 9
    assert [json.loads(line)["id"] for line in seen[0].text.splitlines()] == ["right", "second"]
    assert all("pinned" not in c.text for c in seen)
    assert "left" not in choose(history, budget).ids


def test_ties_reduce_to_recency_and_skip_nonfitting_groups():
    async def tie(*_):
        return 1.5

    history = [Block("s", "small"), Block("big", "large " * 1000), Block("t", "tiny")]
    out = choose(history, 225, tie)
    assert out.ids == ("s", "t")
    assert out.stdin == choose(history, 225).stdin
    assert out.audit[1].reason == "too_large"
    assert out.coverage.requested == 2


def test_task_switches_do_not_share_scores_or_mutable_outputs():
    data = notes(5)
    original = tuple(data)
    seen = set()

    async def score(task, c):
        seen.add((task, c.id))
        await asyncio.sleep(0)
        return 3 if c.id == task else 0

    async def both():
        return await asyncio.gather(
            *(compact(data, task, 205, scorer=score) for task in ("b0", "b1"))
        )

    a, b = asyncio.run(both())
    assert a.ids == ("b0",) and b.ids == ("b1",)
    assert len(seen) == 10
    a.blocks[0]["text"] = "tampered"
    assert a.blocks[0]["text"] == original[0].text
    data.clear()
    assert b.blocks[0]["text"] == original[1].text
    with pytest.raises(FrozenInstanceError):
        a.policy = "edited"


def test_partial_coverage_discards_all_scores_for_packing():
    async def score(task, c):
        if c.id == "b2":
            raise ScoringUnavailable("private provider details")
        return 3 if c.id == "b0" else 0

    history = notes(9)
    out = choose(history, 205, score)
    assert out.policy == "fallback" and out.fallback_reason == "scorer_unavailable"
    assert (out.coverage.requested, out.coverage.attempted, out.coverage.scored) == (9, 4, 3)
    assert out.stdin == choose(history, 205).stdin
    assert out.ids == ("b8",)
    assert out.audit[0].score == 3 and out.audit[0].group_score is None
    assert "private" not in str(out.to_dict())


@pytest.mark.parametrize("value", [-0.001, 3.1, float("nan"), float("inf"), None, True, "2"])
def test_invalid_scores_never_rank(value):
    async def score(*_):
        return value

    with pytest.raises(ValueError, match="finite"):
        choose(notes(3), 205, score)


def test_fatal_error_stops_pending_work_without_retry_or_fallback():
    active = peak = 0
    started = []

    async def score(task, c):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        started.append(c.id)
        try:
            if c.id == "b1":
                await asyncio.sleep(0)
                raise PermissionError
            await asyncio.Event().wait()
        finally:
            active -= 1

    with pytest.raises(PermissionError):
        choose(notes(12), 205, score)
    assert active == 0 and peak == 4 and sorted(started) == ["b0", "b1", "b2", "b3"]


def test_excerpt_ranges_round_trip_even_inside_unicode_and_empty_siblings():
    raw = ("🛠️☀️a\n" * 1000 + "BUG=901\n" + "🛠️☀️a\n" * 1000).encode()
    history = [
        Block.call("read", "read", "{}"),
        Block.call("list", "list", "{}"),
        Block.result("r", "read", raw.decode()),
        Block.result("s", "list", ""),
    ]
    seen = []

    async def score(task, c):
        seen.append(c)
        return 1.25

    out = choose(history, 485, score)
    assert out.stdin == choose(history, 485).stdin
    assert out.ids == ("read", "list", "r", "s")
    assert out.blocks[3]["text"] == ""
    d = out.audit[2]
    assert len(d.retained) == 3 and len(d.gaps) == 2
    assert d.gaps == d.unexamined
    assert "BUG=901" in seen[0].text
    assert d.retained[0][0] == 0 and d.retained[-1][1] == len(raw)
    for part, (i, j) in zip(out.blocks[2]["excerpts"], d.retained, strict=True):
        assert part == {"start": i, "end": j, "text": raw[i:j].decode()}
    assert sum(j - i for i, j in d.retained + d.gaps) == len(raw)
    assert out.before > out.budget >= out.after
    assert out.after == count_tokens(out.stdin.decode()) + count_tokens(out.schema.decode())
    assert choose(history, 225).ids == ()


def test_tight_budget_and_synthetic_scorer_never_cut_prose():
    seen = []

    async def score(task, c):
        seen.append(c.id)
        return 3

    out = choose([Block("u", "a " * 2000), Block("v", "ok")], 205, score)
    assert seen == ["v"] and out.ids == ("v",)
    assert out.audit[0].gaps == out.audit[0].unexamined == ((0, 4000),)


@pytest.mark.parametrize("measure", [lambda _: -1, lambda _: 0.01, lambda _: True])
def test_bad_measures(measure):
    with pytest.raises(ValueError):
        asyncio.run(compact([], "task", 90, measure=measure))
