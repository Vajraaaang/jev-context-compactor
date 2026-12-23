"""Differential checks on counting, packing, provenance and immutable caller state."""

import asyncio
import json
import random
from dataclasses import replace
from hashlib import sha256

import pytest
import tiktoken
from tiktoken_ext import openai_public

from jev_compactor import Block, BudgetError, count_tokens, tokens
from research.controls import compact
from research.controls.synthetic import tied

PIECES = (
    " e\u0301",
    "é",
    "€",
    "العربية",
    "空",
    "🌒",
    "it's",
    "\n",
    "\r",
    "\u2028",
    '"',
    "\\",
    "<|endoftext|>",
    "ß",
    "🚶‍♂️",
    "({[]})",
    "\t",
    "33.2",
    "\x00",
)


def test_offline_pattern_matches_pinned_reference_without_invoking_asset_loader(monkeypatch):
    local = tokens._encoding()

    def use_installed_data(url, expected_hash):
        assert url.endswith("/o200k_base.tiktoken")
        assert expected_hash == tokens.RANKS_SHA256
        return local._mergeable_ranks

    monkeypatch.setattr(openai_public, "load_tiktoken_bpe", use_installed_data)
    reference = tiktoken.Encoding(**openai_public.o200k_base())
    assert local._pat_str == reference._pat_str
    rng = random.Random(42)
    for _ in range(150):
        sample = "".join(rng.choices(PIECES, k=64))
        assert local.encode_ordinary(sample) == reference.encode_ordinary(sample)


def test_incremental_packing_matches_independent_full_recounts():
    rng = random.Random(417)

    async def check():
        for _ in range(60):

            def content(n):
                return "".join(rng.choices(PIECES, k=rng.randrange(n)))

            history = [Block("pin", content(10), pinned=True)]
            for i in range(rng.randint(3, 9)):
                if rng.random() < 0.45:
                    count = rng.randint(1, 3)
                    calls = [
                        Block.call(f"call{i}-{j}", "read", json.dumps({"k": j}))
                        for j in range(count)
                    ]
                    history.extend(calls)
                    history.extend(
                        Block.result(f"out{c.id}", c.id, content(200)) for c in reversed(calls)
                    )
                else:
                    history.append(Block(f"u{i}", content(18)))
            task = "inspect" + content(4)
            budget = rng.randrange(160, 600)
            args = (tuple(history), task, budget)
            try:
                out = await compact(*args)
            except BudgetError as ex:
                assert (await compact(history[:1], task, 5000)).after == ex.required > budget
                continue
            # The custom measure path renders every prospective pack in full.
            slow = await compact(*args, measure=lambda s: count_tokens(s))
            ranked = await compact(*args, scorer=tied)
            assert out.stdin == slow.stdin == ranked.stdin
            assert (out.before, out.after) == (slow.before, slow.after)
            assert ranked.coverage.eligible == ranked.coverage.scored
            assert out.after <= budget and out.ids[0] == "pin"
            out.verify(history, task)
            assert out.ids == tuple(b.id for b in history if b.id not in out.omitted_ids)
            for block, d in zip(history, out.audit, strict=True):
                source = block.text.encode()
                assert sum(j - i for i, j in d.retained + d.gaps) == len(source)
                assert b"".join(source[i:j] for i, j in sorted(d.retained + d.gaps)) == source
                if block.call_id:
                    assert (block.call_id in out.ids) == (block.id in out.ids)
                for i, j in d.retained:
                    source[i:j].decode()

    asyncio.run(check())


def test_source_hash_detects_an_edit_to_omitted_history_of_equal_length():
    history = [Block("a", "one"), Block("b", "two")]
    out = asyncio.run(compact(history, "task", 200))
    assert out.ids == ("b",)
    out.verify(history, "task")
    history[0] = Block("a", "six")
    with pytest.raises(ValueError):
        out.verify(history, "task")
    assert "two" not in repr(out) and "six" not in repr(history[0])


def test_cannot_forge_a_partial_exchange_even_with_new_hash():
    history = [
        Block.call("c", "run", "{}"),
        Block.result("r", "c", "complete"),
        Block("x", "noise " * 150),
    ]
    out = asyncio.run(compact(history, "task", 260))
    assert out.ids == ("c", "r")
    rows = out.stdin.splitlines(keepends=True)
    partial = b"".join([*rows[:2], rows[-1]])
    a, b, c = out.audit
    forged = replace(
        out,
        stdin=partial,
        stdin_bytes=len(partial),
        stdin_sha256=sha256(partial).hexdigest(),
        after=count_tokens(partial.decode()) + count_tokens(out.schema.decode()),
        audit=(a, replace(b, retained=(), gaps=b.retained), c),
    )
    with pytest.raises(ValueError, match="partial tool exchange"):
        forged.verify(history, "task")


def test_new_task_and_tool_changes_require_new_input():
    history = [Block("e", "evidence")]
    tools = {"lookup": {"type": "object", "properties": {"x": {"type": "number"}}}}
    result = asyncio.run(compact(history, "why?", 500, tools=tools))
    with pytest.raises(ValueError):
        result.verify(history, "how?", tools=tools)
    tools["lookup"]["properties"]["x"]["type"] = "string"
    with pytest.raises(ValueError):
        result.verify(history, "why?", tools=tools)
    with pytest.raises(ValueError):
        asyncio.run(compact(history, "task", 500, tools={"read": {1: 2, "1": 1}}))
