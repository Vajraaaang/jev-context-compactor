"""Simulate closed protocols with an in-memory HTTP backend and a scratch journal."""

import asyncio
import json
import resource
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack
from dataclasses import asdict

from .journal import (
    AGENT_STUDIES,
    MAX_CHARGE,
    V8,
    V17,
    V20,
    V21,
    V23,
    V24,
    V25,
    V29,
    V30,
    V37,
    V38,
    V39,
    V45,
    V46,
    V52,
    V53,
    V54,
    V55,
    V57,
    V58,
    V59,
    check,
    preflight,
    sha,
)
from .transport import Sender, check_dummy, transport


def _frozen_sequence(spec, bound):
    """A valid request in the wrong cohort or position is still inadmissible."""
    from ..provenance import DATA
    from . import audit

    if spec.name == V8:
        raw = (DATA / "jev-pilot-v8.json").read_bytes()
        check(sha(raw) == spec.manifest)
        expected = [
            (q["body"], q["digest"], q["questions"])
            for row in json.loads(raw)["rows"]
            for arm in ("grouped", "single")
            for q in row.get(arm, ())
        ]
    else:
        versions = (*audit.CAMPAIGNS, *audit.FOLLOW_UP, 52, 53, 56, 57, 58, 59)
        version = next((v for v in versions if spec.name.endswith(f"-v{v}")), None)
        check(version is not None and version not in audit.STOPPED, "no closed simulation fixture")
        record = (
            audit.measurement(version)
            if version < 52
            else json.loads((DATA / f"agent-v{version}-measured.json").read_bytes())
        )
        check(record["complete"] and record["definition"] == asdict(spec))
        check(spec.manifest == audit.allowed(version))
        rows = sorted(record["attempts"], key=lambda row: row["index"])
        check([r["index"] for r in rows] == list(range(spec.count)))
        expected = [(r["body"], r["digest"], r["count"]) for r in rows]
    check(bound == expected, "request sequence differs from the frozen cohort")


async def collect(owner, spec, requests, execute, credential, *, protocol_width=16):
    """Exercise the historical protocol offline. Never receive a live credential."""
    check_dummy(credential)
    requests, bound = preflight(spec, requests, protocol_width=protocol_width)
    _frozen_sequence(spec, bound)
    owner.check_start(spec, requests, protocol_width=protocol_width, transport=True)
    if spec.name == V8:
        check(not owner.studies, "V8 must be first and fresh")
    else:
        check(
            owner.studies.get(V8, {}).get("complete")
            or owner.studies.get(V8, {}).get("withheld") == MAX_CHARGE,
            "V8 unresolved without a sealed loss bound",
        )
    if spec.name in AGENT_STUDIES:
        check(owner.amended, "requires the amended grant")
    start = time.perf_counter_ns()
    async with asyncio.timeout(spec.duration), AsyncExitStack() as stack:

        async def channel(width, keep, writer=None):
            pool = await stack.enter_async_context(transport(width, keep))
            return Sender(owner, pool, credential, width=width, writer=writer)

        if spec.name == V17:
            from .v17 import ARMS

            channels = {arm: await channel(int(arm[-1]), arm.startswith("reuse")) for arm in ARMS}
        elif spec.name == "jev-scheduling-v19":
            writer = stack.enter_context(
                ThreadPoolExecutor(max_workers=1, thread_name_prefix="durable")
            )
            channels = {"inline": await channel(4, True), "worker": await channel(4, True, writer)}
        elif spec.name in (
            V20,
            V21,
            V23,
            V24,
            V25,
            V29,
            V30,
            V37,
            V38,
            V39,
            V45,
            V46,
            *AGENT_STUDIES,
            "jev-wide-v44",
            "jev-workflows-v40",
            "jev-lifecycle-v27",
            "jev-joint-v28",
        ):
            parent = {
                V21: V20,
                V24: V23,
                V25: V24,
                V30: V29,
                V38: V37,
                V46: V45,
                V53: V52,
                V55: V54,
                V58: V57,
                V59: V58,
            }.get(spec.name)
            if parent:
                check(owner.studies.get(parent, {}).get("complete"), "incomplete packet stage")
            writer = stack.enter_context(
                ThreadPoolExecutor(max_workers=1, thread_name_prefix="durable")
            )
            channels = {"default": await channel(spec.parallel, True, writer)}
        else:
            channels = {"default": await channel(spec.parallel, True)}
        owner.start(spec, requests, protocol_width=protocol_width, transport=True)
        try:
            await execute(channels.get("default", channels))
            check(all(s.peak <= spec.parallel for s in channels.values()), "fan-out exceeded")
        except BaseException:
            owner.halt()
            raise
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    owner.finish(time.perf_counter_ns() - start, peak * (1 if sys.platform == "darwin" else 1024))


def sanitized(owner, name):
    """Keep measurement fields, without account, grant, headers or raw exchanges."""
    study = owner.studies[name]
    return {
        k: study[k]
        for k in ("definition", "attempts", "complete", "elapsed_ns", "peak_bytes", "timings")
        if k in study
    }
