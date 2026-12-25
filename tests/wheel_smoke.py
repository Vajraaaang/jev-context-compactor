"""Run outside the source tree in a runtime-only environment under the offline guard."""

import asyncio
import json
import sys
from dataclasses import replace
from importlib import metadata, util
from pathlib import Path

import jev_compactor as jc
from jev_compactor.cli import request


def installation():
    if not Path(jc.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("library imported outside the clean installation")
    dist = metadata.distribution("jev-context-compactor")
    package = {
        Path(f).name
        for f in dist.files
        if str(f).startswith("jev_compactor/") and not str(f).endswith(".pyc")
    }
    expected = {
        "__init__.py",
        "checkpoint.py",
        "cli.py",
        "engine.py",
        "jev.py",
        "projection.py",
        "protocol.py",
        "py.typed",
        "selection.py",
        "tiles.py",
        "tokens.py",
        "views.py",
    }
    if package != expected or any(
        util.find_spec(k) for k in ("pilot", "research", "typesafe_sdk", "httpx2", "pytest")
    ):
        raise RuntimeError("unexpected installation contents")
    return dist.version


async def check():
    history = jc.Transcript([jc.Block("rule", "No deployment", pinned=True)])
    history.extend([jc.Block.call("ci", "test", "{}"), jc.Block.result("r", "ci", "clock failure")])
    task = "Prepare review."
    out = await jc.compact(history, task, 500)
    out.verify(history, task, required_ranges=[("r", 0, 5)])
    if out.policy != "full" or out.after != out.before or out.receipts:
        raise RuntimeError("unexpected full-history decision")
    data = dict(
        task=task,
        history=[dict(id=f"id{i}", text=f"Inspect job {i}") for i in range(10)],
        input_budget=250,
    )
    joint = await request(json.dumps({**data, "batch_size": "joint"}).encode())
    single = jc.plan([jc.Block(**row) for row in data["history"]], task, 250, batch_size="joint")
    if (
        joint["ok"]
        or len(single.requests) != 1
        or joint["error"]["requests"]
        != [{"digest": single.requests[0].digest, "body": single.requests[0].body.decode()}]
    ):
        raise RuntimeError("installed worker did not expose the same joint plan")
    for expected_code, override in (
        ("jev_required", {}),
        ("invalid_request", {"ranking": "recency"}),
        ("budget", {"input_budget": 1}),
    ):
        result = await request(json.dumps({**data, **override}).encode())
        if result["ok"] or result["error"]["code"] != expected_code:
            raise RuntimeError("worker no longer fails closed")

    await provider_check()


async def provider_check():
    async def dummy(q):
        data = json.loads(q.body)
        answers = {
            k: dict(
                type="score",
                score=2,
                confidence=1,
                probabilities={str(i): int(i == 2) for i in range(4)},
                legend=dict(enumerate(v["criteria"])),
            )
            for k, v in data["questions"].items()
        }
        response = dict(
            model=data["model"], usage=dict(input_tokens=7, output_tokens=0), answers=answers
        )
        return jc.JevReply(q.digest, json.dumps(response).encode())

    h = (
        jc.Block("policy", "read only", pinned=True),
        jc.Block.call("c", "read", "{}"),
        jc.Block.result("r", "c", "first " + "step 203 🌐 warning\n" * 2100 + " last"),
    )
    session = jc.JevSession(dummy)
    for provider in ("responses", "anthropic", "chat"):
        opts = dict(provider=provider, manifest=True, tools={"read": {"type": "object"}})
        out = await jc.compact(h, "review", 3200, jev=session, **opts)
        jc.plan(h, "review", 3200, **opts).verify(out)
        out.verify(h, "review", **opts)
        if (
            len(out.audit[-1].retained) < 2
            or out.after > 3200
            or b"excerpts" not in out.stdin
            or b"fetch_evidence" not in out.stdin
            or out.manifest[0].id != "r"
        ):
            raise RuntimeError("native delivery mismatch")
        try:
            replace(out, stdin=out.stdin + b"x").verify(h, "review", **opts)
        except ValueError:
            pass
        else:
            raise RuntimeError("changed native input accepted")
    if not session.usage.cache_hits or session.usage.unsettled:
        raise RuntimeError("local receipt reuse failed")
    session.close()


if __name__ == "__main__":
    version = installation()
    asyncio.run(check())
    print(f"wheel {version} · verified UTF-8 handoff and offline refusals")
