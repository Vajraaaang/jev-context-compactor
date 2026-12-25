"""Provider input fidelity and immutable recovery controls, using only authored examples."""

import asyncio
import json
from dataclasses import replace

import pytest
from test_bfcl_static import declaration
from test_jev_product import reply
from test_v05_regressions import TOOLS, log, pair

from examples.agent_window import CheckpointEpoch, EvidenceStore, Window
from jev_compactor import (
    Block,
    BudgetError,
    EvidenceError,
    JevSession,
    Transcript,
    count_tokens,
    plan,
)
from jev_compactor.protocol import dumps


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_native_parallel_items_preserve_ids_declared_tools_and_renderer(provider):
    calls = (
        Block.call("one", "read", '{ "path": "a" }'),
        Block.call("two", "read", '{"path":"b"}'),
    )
    h = (*calls, Block.result("out.b", "two", "β"), Block.result("out.a", "one", "Å"))
    w = Window(h, "audit", 2048, tools=TOOLS, provider=provider)
    items, selected = asyncio.run(w.select(w.items(), w.instructions, None))
    assert selected.policy == "full" and selected.ids == tuple(b.id for b in h)
    assert selected.before == selected.after
    assert not selected.manifest and not selected.receipts
    payload = w.payload(selected)
    assert payload["tools"] and len(payload["tools"]) == 2
    assert dumps(payload).encode() == selected.stdin
    assert selected.after == count_tokens(dumps(payload)) + count_tokens(selected.schema.decode())
    if provider == "chat":
        assert items[0]["role"] == "system"
        assert [i["id"] for i in items[1]["tool_calls"]] == ["one", "two"]
        assert items[1]["tool_calls"][0]["function"]["arguments"] == calls[0].text
        assert [i["tool_call_id"] for i in items[2:4]] == ["two", "one"]
    elif provider == "responses":
        assert [i["call_id"] for i in items[:-1]] == ["one", "two", "two", "one"]
        assert items[0]["arguments"] == calls[0].text
    else:
        uses = items[0]["content"]
        assert json.loads(uses[0]["text"])["raw"] == calls[0].text
        assert [i["id"] for i in uses[1:]] == ["one", "two"]
        assert [i["tool_use_id"] for i in items[1]["content"]] == ["two", "one"]
    assert items[-1] == {"role": "user", "content": "audit"}
    with pytest.raises(ValueError):
        w.payload(replace(selected, stdin=selected.stdin + b" "))
    with pytest.raises(ValueError):
        w.payload(
            replace(
                selected, audit=tuple(replace(r, reason="unauthorized") for r in selected.audit)
            )
        )
    with pytest.raises(ValueError):
        w.payload(replace(selected, schema=b"{}"))
    items[-1]["content"] = "mutated after transfer"
    assert w.project(selected) == w.items()


@pytest.mark.parametrize("provider", ["chat", "responses", "anthropic"])
def test_excerpts_of_arguments_are_inert_even_in_parallel(provider):
    h = (
        Block.call("a", "read", dumps({"path": log(26239)})),
        Block.call("b", "read", "{}"),
        Block.result("y", "b", "safe"),
        Block.result("x", "a", "ok"),
    )
    opts = dict(provider=provider, manifest=True, tools=TOOLS)
    p = plan(h, "audit", 1600, **opts)
    out = p.resolve(reply(q) for q in p.requests)
    p.verify(out)
    out.verify(h, "audit", **opts)
    assert out.ids == ("a", "b", "y", "x") and out.audit[0].gaps
    assert not any(b in out.stdin for b in (b'"function_call"', b'"tool_use"', b'"tool_calls"'))
    payload = [x for x in out.blocks if x["role"] == "user"]
    rows = json.loads(payload[0]["content"])["historical_exchange"]
    assert [r["id"] for r in rows] == list(out.ids)
    assert len(rows[0]["excerpts"]) >= 2


@pytest.mark.parametrize("provider", ["jsonl", "chat", "responses", "anthropic"])
def test_declared_dialects_converted_only_in_schema_positions(provider):
    d = declaration()
    frozen = dumps(d)
    out = plan([], "audit", 4000, provider=provider, tools=[d]).resolve()
    out.verify([], "audit", provider=provider, tools=[d])
    data = json.loads(out.stdin.splitlines()[0])
    if provider == "jsonl":
        schema = data["tools"]["measure"]
    else:
        tool = data["tools"][0]
        spec = tool.get("function", tool)
        schema = spec.get("input_schema", spec.get("parameters"))
    assert schema["type"] == "object"
    assert schema["properties"]["amount"]["type"] == "number"
    assert schema["properties"]["readings"]["items"]["properties"]["field"]["default"] == "float"
    assert schema["x-bfcl-response"] == d["response"] and dumps(d) == frozen


def test_declarations_and_limits_fail_before_sending():
    allowed = dict(name="read", parameters=TOOLS["read"], strict=True)
    chat = [{"type": "function", "function": allowed}]
    for tools in [
        chat,
        [{"type": "function", **allowed}],
        [{"name": "read", "input_schema": TOOLS["read"]}],
    ]:
        p = plan([], "test", 4096, tools=tools, provider="chat")
        assert p.before > plan([], "test", 4096, provider="chat").before
        with pytest.raises(BudgetError):
            plan([], "test", p.before - 1, tools=tools, provider="chat")
    for bad in (
        [*chat, *chat],
        {"tool": {"oneOf": [1]}},
        {"tool": {"$ref": "https://invalid.invalid"}},
        {"tool": {"prefixItems": []}},
        {"tool": {"items": {"minItems": True}}},
        {"tool": {"$defs": {"bad": {"type": "nonsense"}}}},
        {"fetch_evidence": {"type": "object"}},
    ):
        with pytest.raises(ValueError):
            plan([], "test", 4096, tools=bad, provider="responses", manifest=True)


def test_manifest_visibility_and_host_source_revalidation():
    h = (*pair("s", "PRIVATE_SENTINEL"), Block("p", "host", pinned=True))
    tags = {"rs": ("asset.1", 3)}
    opts = dict(manifest=True, resources=tags)
    big = (*pair("a", log(30000)), *h)
    p = plan(big, "audit", 800, mandatory_only=True, **opts)
    out = p.resolve()
    p.verify(out)
    assert b"PRIVATE_SENTINEL" not in out.stdin
    assert out.ids == ("p",) and [r.id for r in out.manifest] == ["ca", "ra", "cs", "rs"]
    assert b"asset.1" in out.stdin and b"fetch_evidence" in out.stdin
    with pytest.raises(ValueError):
        replace(out, manifest=()).verify(big, "audit", **opts)
    for altered in ({"rs": ("asset.2", 3)}, {"rs": ("asset.1", 2)}, {"rs": ("bad\nkey", 3)}):
        with pytest.raises(ValueError):
            out.verify(big, "audit", manifest=True, resources=altered)
    with pytest.raises(BudgetError):
        plan(big, "audit", out.after - 1, mandatory_only=True, **opts)


def test_fetch_is_bounded_generation_safe_and_atomic():
    s = EvidenceStore()
    s.append(pair("a", "日🙂" + log(20000)), generation=5, resources={"ra": "item"})
    snapshot = s.resources
    with pytest.raises(ValueError):
        s.append(pair("a", "new"), generation=6)
    with pytest.raises(ValueError):
        s.append(pair("b", "x"), generation=6, resources={"rb": "x\nrole"})
    assert s.history == pair("a", "日🙂" + log(20000))
    assert s.fetch_evidence("ra", 0, 7, generation=5) == "日🙂"
    for kw in [
        dict(start=1, end=7),
        dict(start=False, end=3),
        dict(start=0, end=7, generation=4),
        dict(start=0, end=17000),
    ]:
        with pytest.raises(EvidenceError):
            s.fetch_evidence("ra", **kw)
    s.append(pair("b", "text"), generation=6)
    assert snapshot != s.resources
    s.revoke()
    with pytest.raises(EvidenceError):
        s.fetch_evidence("ra", 0, 3)


def test_floor_can_exceed_full_when_pointers_cost_more_but_no_trigger_still_wins():
    h = tuple(Block(f"b{i}", "") for i in range(40))
    opts = dict(manifest=True, provider="responses")
    p = plan(h, "q", 50000, **opts)
    assert p.minimum > p.before
    held = plan(h, "q", p.before, **opts)
    assert not held.requests and held.resolve().ids == tuple(b.id for b in h)


def test_epoch_reruns_on_new_pin_and_veto_does_not_change_scoring():
    async def run():
        async def send(q):
            return reply(q)

        s = JevSession(send)
        e = CheckpointEpoch(high=5000, low=3000)
        h = Transcript((*pair("a", "early"), *pair("b", log(40000))))
        a = await e.select(h, "first", s)
        assert "ra" not in a.ids
        with pytest.raises(EvidenceError):
            await e.select(h, "first", s, required_ranges=[("ra", 0, 1)])
        before = s.usage.requests
        p = h.snapshot(required_ids=["ra"])
        second = await e.select(p, "first", s)
        assert "ra" in second.ids and e.checkpoints == 2 and s.usage.requests == before
        await e.select(p, "second", s)
        assert e.checkpoints == 3 and s.usage.requests > before
        with pytest.raises(BudgetError):
            await e.select(h.snapshot(required_ids=["rb"]), "second", s)

    asyncio.run(run())
