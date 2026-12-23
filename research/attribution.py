"""CPU attribution under deterministic local load. Profiling changes timings."""

import asyncio
import cProfile
import hashlib
import json
import platform
import sys
from pathlib import Path

from jev_compactor import (
    Block,
    Decision,
    Selection,
    Transcript,
    count_tokens,
)
from jev_compactor.selection import _source, _wire
from jev_compactor.views import view
from research.controls import _focus, compact, word_overlap
from research.controls.views import Candidate, choices

from .measure import fingerprint
from .provenance import DATA

TASKS = (
    "Which job had a billing warning?",
    "Show the scheduler lag.",
    "Which deployment finished reconciliation?",
)
STAGES = {
    "append": Transcript.extend,
    "tokenizer": count_tokens,
    "view": view,
    "focus": _focus,
    "candidate": Candidate.__init__,
    "rank": word_overlap,
    "wire": _wire,
    "audit": Decision.__init__,
    "source": _source,
    "choices": choices,
    "verify": Selection.verify,
    "compact": compact,
}


def extract(profile):
    names = {f.__code__: name for name, f in STAGES.items()}
    result = {}
    for entry in profile.getstats():
        name = names.get(entry.code)
        if name:
            result[name] = dict(
                calls=entry.callcount,
                self_ms=round(entry.inlinetime * 1000, 4),
                inclusive_ms=round(entry.totaltime * 1000, 4),
            )
    return result


def history():
    for i in range(64):
        rows = [f"t={i * 300 + j} job={i} thread={j % 7} phase=normal" for j in range(300)]
        rows[35] = f"t={i * 300 + 35} job={i} billing warning {i + 1}"
        rows[162] = f"t={i * 300 + 162} scheduler lag {i} ms"
        rows[224] = f"t={i * 300 + 224} deployment {i} finished reconciliation"
        yield (
            Block.call(f"a{i}", "trace", json.dumps({"job": i})),
            Block.result(f"b{i}", f"a{i}", "\n".join(rows)),
        )


async def profile(plan):
    count_tokens("warm")
    batches = list(history())
    blocks = tuple(b for batch in batches for b in batch)
    results = {}
    for policy in plan["policies"]:
        t = Transcript()
        with cProfile.Profile() as prep:
            for batch in batches:
                t.extend(batch)
        options = dict(
            scorer=None if policy == "recent" else word_overlap,
            excerpts="query" if policy.endswith("+query") else "anchors",
        )
        reference = {}
        for task in TASKS:
            baseline = await compact(blocks, task, plan["cap"], **options)
            reference[task] = baseline
            if await compact(t, task, plan["cap"], **options) != baseline:
                raise ValueError("warmup mismatch")
        select, verify = cProfile.Profile(), cProfile.Profile()
        for task in TASKS * 4:
            with select:
                out = await compact(t, task, plan["cap"], **options)
            with verify:
                out.verify(t, task)
            if out != reference[task]:
                raise ValueError("changed payload or audit")
        measured = extract(select)
        for name in ("compact", "audit", "wire", "tokenizer"):
            if name not in measured:
                raise ValueError("missing stage")
        if policy.endswith("+query") and "focus" not in measured:
            raise ValueError("no query scan")
        results[policy] = dict(
            prep=extract(prep),
            select=measured,
            verify=extract(verify),
            controls=[
                (r.before, r.after, r.source_sha256, r.stdin_sha256) for r in reference.values()
            ],
        )
    return results


if __name__ == "__main__":
    path = DATA / "offline-v5-plan.json"
    plan = json.loads(path.read_bytes())
    print(
        json.dumps(
            dict(
                study=plan["study"],
                python=platform.python_version(),
                system=sys.platform,
                machine=platform.machine(),
                library=fingerprint(),
                script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                plan=hashlib.sha256(path.read_bytes()).hexdigest(),
                results=asyncio.run(profile(plan)),
            ),
            separators=(",", ":"),
        )
    )
