import asyncio
import json
from dataclasses import asdict, replace

import pytest

from jev_compactor import Block, BudgetError, ScoringUnavailable, Transcript, compact, word_overlap
from jev_compactor.cli import request
from jev_compactor.fixtures import cases


def test_query_only_changes_the_opted_in_view_and_round_trips_utf8():
    case = next(c for c in cases() if c.name == "log-gap")
    seen = []

    async def score(task, candidate):
        seen.append(candidate.text)
        return await word_overlap(task, candidate)

    old = asyncio.run(compact(case.history, case.task, case.budget, scorer=word_overlap))
    out = asyncio.run(compact(case.history, case.task, case.budget, scorer=score, excerpts="query"))
    assert b"Offset applied twice" not in old.stdin
    assert b"Offset applied twice" in out.stdin
    assert any("Offset applied twice" in text for text in seen)
    assert len(out.audit[1].retained) == 4
    assert out.audit[1].unexamined == out.audit[1].gaps
    out.verify(case.history, case.task)
    with pytest.raises(ValueError):
        replace(out, excerpts="anchors").verify(case.history, case.task)


def test_task_switches_unicode_and_adversarial_distractors():
    noise = " 🧭 e\u0301 普通\n" * 100
    text = noise + "航海 信号 青空\n" + noise * 2 + "harbor radio frequency 42\n" + noise
    t = Transcript([Block.call("c", "log", "{}"), Block.result("r", "c", text)])
    for task, expected in [("航海 信号", "青空"), ("harbor frequency", "frequency 42")]:
        result = asyncio.run(compact(t, task, 565, excerpts="query"))
        result.verify(t, task)
        assert result.ids == ("c", "r") and expected.encode() in result.stdin
        for part in result.blocks[1]["excerpts"]:
            assert part["text"].encode() == text.encode()[part["start"] : part["end"]]
    assert tuple(t)[1].text == text


def test_optional_window_does_not_force_loss_of_a_minimal_exchange():
    raw = "." * 800 + "\nneedle word\n" + "x" * 1100 + "EVIDENCE" + "e" * 1030
    blocks = [Block.call("c", "test", "{}"), Block.result("r", "c", raw)]
    result = asyncio.run(compact(blocks, "needle word", 1075, measure=len, excerpts="query"))
    assert result.ids == ("c", "r")
    assert len(result.audit[1].retained) == 3
    result.verify(blocks, "needle word", measure=len)


def test_fourth_range_can_displace_a_decisive_word_at_a_tight_cap():
    # Negative control. A match far away from a useful middle line takes some of its space.
    text = "." * 800 + "\nneedle word\n" + "x" * 740 + "WITNESS" + "e" * 1450
    blocks = [Block.call("c", "test", "{}"), Block.result("r", "c", text)]
    fixed = asyncio.run(compact(blocks, "needle word", 1450, measure=len))
    query = asyncio.run(compact(blocks, "needle word", 1450, measure=len, excerpts="query"))
    assert b"WITNESS" in fixed.stdin and b"WITNESS" not in query.stdin
    assert b"needle word" in query.stdin
    query.verify(blocks, "needle word", measure=len)


def test_query_respects_protection_and_atomic_parallel_exchanges():
    history = [
        Block.call("a", "log", "{}"),
        Block.call("b", "log", "{}"),
        Block.result("r2", "b", "short"),
        Block.result("r1", "a", "abc\n" * 2000),
    ]
    out = asyncio.run(compact(history, "abc", 500, excerpts="query"))
    assert out.ids == ("a", "b", "r2", "r1") and out.blocks[2]["text"] == "short"
    out.verify(history, "abc")
    history[2] = replace(history[2], unresolved=True)
    with pytest.raises(BudgetError):
        asyncio.run(compact(history, "abc", 500, excerpts="query"))


def test_identical_view_on_recoverable_scoring_failure():
    case = next(c for c in cases() if c.name == "log-gap")

    async def fail(*_):
        raise ScoringUnavailable

    args = case.history, case.task, case.budget
    error = asyncio.run(compact(*args, excerpts="query", scorer=fail))
    local = asyncio.run(compact(*args, excerpts="query"))
    assert error.policy == "fallback" and error.stdin == local.stdin
    error.verify(case.history, case.task)


def test_worker_only_allows_explicit_local_rankings():
    c = next(c for c in cases() if c.name == "log-gap")
    data = dict(
        history=[asdict(b) for b in c.history],
        task=c.task,
        input_budget=c.budget,
        ranking="overlap",
        excerpts="query",
    )

    def send(**kwargs):
        return asyncio.run(request(json.dumps({**data, **kwargs}).encode()))

    result = send()
    assert result["ok"] and "Offset applied twice" in result["result"]["stdin"]
    for extra in (
        {"ranking": "live"},
        {"ranking": None},
        {"excerpts": "custom"},
        {"excerpts": True},
    ):
        assert not send(**extra)["ok"]
