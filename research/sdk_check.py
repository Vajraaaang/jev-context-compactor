"""Optional SDK interoperability check. Run in an offline sandbox with no inherited secrets."""

import asyncio
import hashlib
import json
import sys
from importlib.metadata import version
from typing import TypedDict


class State(TypedDict, total=False):
    source: list
    selected: list
    digest: str


async def exercise(window, replies):
    from agents import Agent, RunConfig, RunContextWrapper
    from agents.run_config import ModelInputData
    from agents.run_internal.turn_preparation import maybe_filter_model_input
    from langgraph.graph import END, START, StateGraph

    from jev_compactor import JevSession
    from research.execution.journal import check

    source = window.items()

    async def replay(q):
        check(q.digest in replies)
        return replies[q.digest]

    sdk_session = JevSession(replay)
    graph_session = JevSession(replay)
    verified = []

    async def before_call(data):
        native = data.model_data
        items, selection = await window.select(native.input, native.instructions, sdk_session)
        verified.append(selection.stdin_sha256)
        return ModelInputData(input=items, instructions=native.instructions)

    async def node(state: State):
        items, selection = await window.select(state["source"], window.instructions, graph_session)
        return {"selected": items, "digest": selection.stdin_sha256}

    try:
        config = RunConfig(call_model_input_filter=before_call, tracing_disabled=True)
        result = await maybe_filter_model_input(
            agent=Agent(name="Local boundary check"),
            run_config=config,
            context_wrapper=RunContextWrapper(context=None),
            input_items=source,
            system_instructions=window.instructions,
        )
        graph = StateGraph(State)
        graph.add_node("decide", node)
        graph.add_edge(START, "decide")
        graph.add_edge("decide", END)
        state = await graph.compile().ainvoke({"source": source})
        check(state["source"] == source == window.items() and state["selected"] == result.input)
        check(verified == [state["digest"]] and result.instructions == window.instructions)
        check(sdk_session.usage == graph_session.usage)
        return dict(
            stdin=state["digest"],
            source_count=len(source),
            retained_count=len(result.input),
            replayed_per_host=sdk_session.usage.requests,
            items=hashlib.sha256(json.dumps(result.input, sort_keys=True).encode()).hexdigest(),
        )
    finally:
        sdk_session.close()
        graph_session.close()


async def run(raw):
    from research.legacy_window import Window
    from jev_compactor import Block
    from research.execution import agent, v52
    from research.execution.journal import check

    versions = {
        k: version(k) for k in ("openai-agents", "openai", "langgraph", "tiktoken", "puretiktoken")
    }
    check(versions["openai-agents"] == "0.29.0" and versions["langgraph"] == "1.3.6")
    replies, _ = agent.scores(52, v52.metadata(raw))
    measured = json.loads(agent.read(53, "analysis"))
    rows = []
    for i, (d, h, _) in enumerate(v52.plans(raw)):
        if d["phase"] != "patch":
            continue
        window = Window(tuple(h), d["task"], d["cap"], required=tuple(map(tuple, d["required"])))
        result = await exercise(window, replies)
        check(result["stdin"] == measured["steps"][i]["methods"]["jev"]["sha256"])
        rows.append(result)
    h = (
        Block.call("a", "list", "{}"),
        Block.call("b", "read", "{}"),
        Block.result("y", "b", "β"),
        Block.result("x", "a", "\u03b1"),
    )
    rows.append(await exercise(Window(h, "verify both", 1024), {}))
    check(len(rows) == 5 and rows[-1]["retained_count"] == 5)
    return dict(versions=versions, cases=rows, provider_requests=0)


if __name__ == "__main__":
    # The optional dependencies must be importable, so install a local audit guard
    # with the same network/process boundary as ordinary offline examples.
    import os
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
    from guard.sitecustomize import PROCESS, network

    def guard(event, args):
        # urllib3 checks local IPv6 support on import and handles OSError.
        # Deny creation itself, before a socket descriptor is allocated.
        if event == "socket.__new__" and network(event, args):
            raise PermissionError("network disabled")
        if network(event, args) or event in PROCESS:
            print("Blocked by offline guard", event, file=sys.stderr, flush=True)
            os._exit(91)

    sys.addaudithook(guard)
    if sys.argv[1:] == ["--imports"]:
        import importlib

        for module in ("agents.run_internal.turn_preparation", "langgraph.graph"):
            importlib.import_module(module)

        print("imports ready")
    elif not sys.argv[1:]:
        print(
            json.dumps(asyncio.run(run(sys.stdin.buffer.read(1 << 20))), sort_keys=True, indent=2)
        )
    else:
        raise ValueError("unknown mode")
