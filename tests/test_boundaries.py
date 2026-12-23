"""Adversarial cases at the application boundary, independent of research labels."""

import asyncio
from dataclasses import replace

import pytest

import jev_compactor as jc
from jev_compactor import Block, BudgetError, Transcript
from research.controls import compact, word_overlap


def test_snapshot_can_pin_a_completed_dependency_for_one_objective_only():
    batch = (
        Block.call("a", "stock", "{}"),
        Block.call("b", "quote", "{}"),
        Block.result("z", "b", "price"),
        Block.result("y", "a", "in stock"),
    )
    t = Transcript(batch)
    t.append(Block("late", "irrelevant"))
    frozen = t.snapshot(required_ids=["y"])
    assert tuple(frozen)[3].pinned and not tuple(t)[3].pinned
    t.append(Block("pending", "approval needed", unresolved=True))
    assert len(tuple(frozen)) == 5
    cap = asyncio.run(compact(batch, "why", 1000)).after
    out = asyncio.run(compact(frozen, "why", cap))
    assert out.ids == ("a", "b", "z", "y")
    assert out == asyncio.run(compact(tuple(frozen), "why", cap))
    out.verify(frozen, "why")
    with pytest.raises(BudgetError):
        asyncio.run(compact(frozen, "why", cap - 1))
    with pytest.raises(jc.EvidenceError):
        t.snapshot(required_ids=["missing"])
    for bad in ["y", ["y", "y"], [3]]:
        with pytest.raises(ValueError):
            t.snapshot(required_ids=bad)


def test_refuse_dispatch_at_missing_evidence_boundary():
    t = Transcript(
        [Block.call("a", "read", "{}"), Block.result("b", "a", "海" * 3000), Block("later", "ok")]
    )
    out = asyncio.run(compact(t, "lookup", 400))
    assert out.ids[:2] == ("a", "b")
    out.verify(t, "lookup", required_ranges=[("b", 0, 3)])
    for missing in [[("b", 1500, 1512)], [("unknown", 0, 1)]]:
        with pytest.raises(jc.EvidenceError):
            out.verify(t, "lookup", required_ranges=missing)
    for i, j in [(True, 3), (0, 2), (1, 3), (-1, 3), (3, 3), (0, 9001), (3, 0)]:
        with pytest.raises(ValueError):
            out.verify(t, "lookup", required_ranges=[("b", i, j)])


def test_flag_downgrade_cannot_be_mistaken_for_an_identical_snapshot():
    t = [Block("a", "first", pinned=True), Block("b", "second")]
    out = asyncio.run(compact(t, "task", 1000))
    with pytest.raises(ValueError):
        out.verify([replace(t[0], pinned=False), t[1]], "task")


def test_long_flat_unicode_log_centers_on_a_match_instead_of_the_line_midpoint():
    line = "数据 42 " * 2200 + "carrier_failure code=932" + " 状态 2" * 8200
    t = Transcript([Block.call("c", "read", "{}"), Block.result("r", "c", line)])
    out = asyncio.run(compact(t, "carrier_failure", 600, excerpts="query"))
    out.verify(t, "carrier_failure")
    assert b"carrier_failure code=932" in out.stdin


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "invalid"},
        {"type": "string"},
        {"type": []},
        {"required": "n"},
        {"required": ["a", "a"]},
        {"properties": []},
        {"properties": {"x": {"type": "typo"}}},
        {"items": 42},
        {"type": ["object", "object"]},
        {"enum": []},
    ],
)
def test_reject_malformed_tool_contract_before_scoring(schema):
    with pytest.raises(ValueError):
        asyncio.run(compact([], "task", 500, tools={"look": schema}))


def test_two_scoring_defects_are_both_observable():
    async def fail(task, c):
        if c.id == "a":
            await asyncio.sleep(0)
            raise LookupError("first")
        try:
            await asyncio.Event().wait()
        finally:
            raise RuntimeError("cleanup")

    with pytest.raises(ExceptionGroup) as caught:
        asyncio.run(compact([Block("a", "a"), Block("b", "b")], "task", 200, scorer=fail))
    assert {type(e) for e in caught.value.exceptions} == {LookupError, RuntimeError}


def test_skip_recounting_rejected_anchor_widths_across_objectives(monkeypatch):
    import jev_compactor.views as views

    raw = "event=heartbeat state=ready\n" * 400
    data = (Block.call("x", "read", "{}"), Block.result("r", "x", raw))
    t = Transcript(data)
    expected = asyncio.run(compact(data, "state", 480, excerpts="query"))
    first = asyncio.run(compact(t, "read", 480))
    calls = []
    original = views.count_tokens

    def track(line):
        calls.append(len(line))
        return original(line)

    monkeypatch.setattr(views, "count_tokens", track)
    result = asyncio.run(compact(t, "state", 480, excerpts="query"))
    assert first.ids == result.ids and result == expected
    assert max(calls, default=0) < 2000
    # A later larger cap must restore the wider view.
    assert asyncio.run(compact(t, "state", 1200)) == asyncio.run(compact(data, "state", 1200))


def test_cached_rejections_never_change_a_parallel_query_or_custom_budget():
    text = "\n".join(f"{i} engine ☁️ 測試" for i in range(600))
    history = (
        Block.call("c", "log", "{}"),
        Block.call("d", "read", "{}"),
        Block.result("r", "d", text),
        Block.result("s", "c", text[::-1]),
    )
    t = Transcript(history)

    async def check():
        for cap in [220, 530, 880, 350, 3000, 810, 1100, 440, 9000]:
            for mode, task in [
                ("anchors", "log"),
                ("query", "190 測試"),
                ("query", "87"),
                ("query", "093"),
            ]:
                opts = dict(scorer=word_overlap, excerpts=mode)
                a = await compact(t, task, cap, **opts)
                b = await compact(history, task, cap, measure=lambda s: jc.count_tokens(s), **opts)
                assert a == replace(b, counting_mode=a.counting_mode)
                a.verify(t, task)
        assert await compact(t, "new", 1700, measure=len) == await compact(
            history, "new", 1700, measure=len
        )

    asyncio.run(check())


def test_worker_bounds_oversized_frames_and_preserves_the_next_line(monkeypatch):
    import io

    import jev_compactor.cli as cli

    source = io.BytesIO(b"12345678\n0123456789a\nok\nlast")
    assert hasattr(cli, "_frames")
    assert list(cli._frames(source, 8)) == [b"12345678", None, b"ok", b"last"]
