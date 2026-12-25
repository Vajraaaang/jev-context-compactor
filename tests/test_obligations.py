"""Production evidence gates. Only isolated transport tests use artificial replies."""

import asyncio
import json
from dataclasses import asdict

import pytest
from test_jev_product import notes, reply

from jev_compactor import Block, EvidenceError, JevSession, Transcript, compact, count_tokens, plan
from jev_compactor.cli import request


def test_joint_floor_rejected_before_dispatch_with_no_hidden_pinning():
    history = notes(6)
    cap = plan(history[:1], "task", 1000).before
    pair = [("b0", 0, 1), ("b1", 0, 1)]
    plain = plan(history, "task", cap)
    for item in pair:
        assert plan(history, "task", cap, required_ranges=[item]).requests == plain.requests

    async def forbidden(req):
        pytest.fail("dispatched before proving joint admissibility")

    session = JevSession(forbidden)
    with pytest.raises(EvidenceError, match="together"):
        asyncio.run(compact(history, "task", cap, jev=session, required_ranges=pair))
    assert not session.closed and not session.usage.requests
    # Custom measures can be non-additive. Avoid summing per-group costs.
    custom = plan(history, "task", cap, measure=lambda s: count_tokens(s), required_ranges=pair)
    with pytest.raises(EvidenceError, match="absent"):
        custom.resolve(reply(r) for r in custom.requests)


def test_an_optional_range_vetoes_the_result_without_changing_jev_priority():
    history = notes(6)
    cap = plan(history[:1], "task", 1000).before
    requirement = ["b0", 0, 1]
    gated = plan(history, "task", cap, required_ranges=iter([requirement]))
    requirement[0] = "b5"
    plain = plan(history, "task", cap)
    assert gated.requests == plain.requests
    replies = [reply(r, "sensor 5") for r in plain.requests]
    assert plain.resolve(replies).ids == ("b5",)
    with pytest.raises(EvidenceError, match="absent"):
        gated.resolve(replies)
    ok = gated.resolve(reply(r, "sensor 0") for r in gated.requests)
    assert ok.ids == ("b0",)
    gated.verify(ok)


def test_preflight_checks_joint_pages_including_parallel_siblings():
    source = [
        Block.call("a", "read", "{}"),
        Block.call("b", "read", "{}"),
        Block.result("y", "b", "status 1\n" * 600),
        Block.result("x", "a", "status 2\n" * 600),
    ]
    beginning = ("x", 0, 5)
    for other in ["y", "x"]:
        end = (other, 5395, 5400)
        for item in [beginning, end]:
            assert plan(source, "find", 540, required_ranges=[item]).requests
        # Separate endpoints can now coexist. Neither endpoint may affect the ranking.
        p = plan(source, "find", 540, required_ranges=[beginning, end])
        assert p.requests == plan(source, "find", 540).requests
        out = p.resolve(reply(r) for r in p.requests)
        out.verify(source, "find", required_ranges=[beginning, end])
    # Transport pages are only separate judgments when the full group fits.
    long = [Block.call("c", "log", "{}"), Block.result("z", "c", "status 1\n" * 3000)]
    cap = plan(long, "find", 100000).before
    p = plan([*long, Block("m", "note")], "find", cap, required_ranges=[("z", 0, 27000)])
    out = p.resolve(reply(r, "status 1") for r in p.requests)
    assert out.ids == ("c", "z") and out.after == cap


def test_full_and_mandatory_only_paths_cannot_bypass_range_validation():
    history = Transcript([Block("x", "éé"), Block("y", "z", unresolved=True)])
    floor = plan(history, "q", 500).minimum
    for cap in [floor, 1000]:
        for bad in [("x", 0, 1), ("y", 1, 1), ("y", 0, True), ("x", 0, 5), ("y", -1, 1)]:
            with pytest.raises(ValueError):
                plan(history, "q", cap, required_ranges=[bad])
        with pytest.raises(EvidenceError):
            plan(history, "q", cap, required_ranges=[("absent", 0, 1)])
        assert "y" in plan(history, "q", cap, required_ranges=[("y", 0, 1)]).resolve().ids
    with pytest.raises(EvidenceError):
        plan(history, "q", floor, required_ranges=[("x", 0, 2)])


def test_worker_enforces_preflight_and_final_obligations():
    history = notes(6)
    cap = plan(history[:1], "task", 1000).before

    def call(ranges, **opts):
        frame = dict(
            history=[asdict(b) for b in history],
            task="task",
            input_budget=cap,
            required_ranges=ranges,
            **opts,
        )
        return asyncio.run(request(json.dumps(frame).encode()))

    need = [("b0", 0, 1)]
    assert call(need)["error"]["code"] == "jev_required"
    assert call([*need, ("b1", 0, 1)]) == {"ok": False, "error": {"code": "evidence"}}
    for malformed in [None, False, {}, "b0", [[0, 1]], [{"id": "b0"}], [["b0", 0, False]]]:
        assert call(malformed)["error"]["code"] == "invalid_request"
    replies = {
        r.digest: json.loads(reply(r, "sensor 1").body) for r in plan(history, "task", cap).requests
    }
    assert call(need, replies=replies)["error"]["code"] == "evidence"
    assert call([("b1", 0, 1)], replies=replies)["ok"]
