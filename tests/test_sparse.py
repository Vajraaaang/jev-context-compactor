"""TF-IDF equivalence on the frozen internal cases and non-fixture edge conditions."""

import asyncio
import json
from dataclasses import asdict

import pytest

from jev_compactor import Block, Transcript
from jev_compactor.cli import request
from research.challenge import DESIGN, choose
from research.controls import compact
from research.pairs import workload
from research.provenance import DATA


def test_native_matches_every_v3_tfidf_decision():
    data = json.loads((DATA / "local-quality-v3.json").read_bytes())

    async def run():
        n = 0
        for row in data["cases"]:
            problem, _, _ = workload(row["family"], row["position"], row["variant"])
            t = Transcript(problem.history)
            for cap in DESIGN["caps"]:
                control, _ = await choose(problem, cap, "tfidf+query", row["floor"])
                out = await compact(t, problem.task, cap, scorer="tfidf", excerpts="query")
                out.verify(t, problem.task)
                assert out == control
                assert out.stdin_sha256 == row["results"][str(cap)]["tfidf+query"]["sha256"]
                n += 1
        assert n == 144

    asyncio.run(run())


def test_research_tfidf_is_rejected_by_product_worker_even_on_parallel_unicode():
    blocks = [
        Block.call("a", "search", "{}"),
        Block.call("b", "read", "{}"),
        Block.result("d", "b", "🧭"),
        Block.result("c", "a", "配送 遅延"),
        *[Block(f"n{i}", "status") for i in range(12)],
    ]
    out = asyncio.run(compact(blocks, "配送", 330, scorer="tfidf"))
    out.verify(blocks, "配送")
    assert out.ids[:4] == ("a", "b", "d", "c") and out.audit[3].score > 0
    payload = dict(
        history=[asdict(b) for b in blocks], task="配送", ranking="tfidf", input_budget=330
    )
    result = asyncio.run(request(json.dumps(payload).encode()))
    assert result == {"ok": False, "error": {"code": "invalid_request"}}


def test_unknown_score_policy_is_never_silently_accepted():
    with pytest.raises(ValueError, match="scorer"):
        asyncio.run(compact([], "task", 999, scorer="bad"))


def test_zero_content_and_absent_terms_tie_with_recency_without_using_ids():
    blocks = [Block("target", "")] + [Block(f"s{i}", "!!!") for i in range(20)]
    args = blocks, "target", 240
    ranked = asyncio.run(compact(*args, scorer="tfidf"))
    assert all(d.score == 0 for d in ranked.audit)
    assert ranked.stdin == asyncio.run(compact(*args)).stdin


def test_normal_log_scan_avoids_allocating_a_match_per_word(monkeypatch):
    import re

    from research.controls import _focus

    original = re.finditer

    def monitor(pattern, value, *args):
        assert pattern != r"\w+"
        return original(pattern, value, *args)

    monkeypatch.setattr(re, "finditer", monitor)
    assert _focus("alpha beta\nBETA one", {"beta", "one"}) == 15


def test_large_local_rank_can_be_cancelled_without_a_partial_result():
    async def run():
        t = Transcript(Block(f"b{i}", f"note {i}") for i in range(512))
        job = asyncio.create_task(compact(t, "note", 350, scorer="tfidf"))
        await asyncio.sleep(0)
        job.cancel()
        with pytest.raises(asyncio.CancelledError):
            await job
        assert not [j for j in asyncio.all_tasks() if j != asyncio.current_task()]

    asyncio.run(run())
