"""Secondary v2 check. Measure append, select and verify together on a growing transcript."""

import asyncio
import json
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from jev_compactor import Block, Transcript, compact, count_tokens
from jev_compactor.fixtures import cases

from .measure import LOAD, fingerprint, guard


async def trace(run):
    log = next(c for c in cases() if c.name == "log-center")
    call, result = log.history[:2]
    tasks = (log.task, "Which scheduler ticks completed?")
    histories = {"stateless": [], "prepared": Transcript()}
    digest = sha256()
    times = {k: [] for k in histories}
    counts = []
    for i in range(max(LOAD["groups"])):
        batch = (
            Block.call(f"c{i}", call.name, call.text),
            Block.result(f"r{i}", f"c{i}", result.text),
        )
        task = tasks[(i // 16) % 2]
        order = list(histories)
        if (i + run) % 2:
            order.reverse()
        out = {}
        for name in order:
            history = histories[name]
            start = perf_counter_ns()
            history.extend(batch)
            picked = await compact(history, task, LOAD["cap"])
            picked.verify(history, task)
            times[name].append(perf_counter_ns() - start)
            out[name] = picked
        if out["prepared"] != out["stateless"]:
            raise ValueError("non-identical selection or audit")
        digest.update(picked.stdin)
        counts.append([picked.before, picked.after])
    return {"stdin_trace_sha256": digest.hexdigest(), "counts": counts, "times_ns": times}


async def main():
    count_tokens("warm")
    runs = [await trace(i) for i in range(3)]
    if len({row["stdin_trace_sha256"] for row in runs}) != 1:
        raise ValueError("unstable outputs")
    return runs


if __name__ == "__main__":
    sys.addaudithook(guard)
    runs = asyncio.run(main())
    print(
        json.dumps(
            {
                "protocol": "offline-v2-growth",
                "library_sha256": fingerprint(),
                "script_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
                "runs": runs,
            },
            separators=(",", ":"),
        )
    )
