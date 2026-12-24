"""Verified incident-free release packets for a real downstream Choice comparison."""

import asyncio
import json
import time
from collections import defaultdict
from dataclasses import asdict

from jev_compactor.protocol import dumps

from ..provenance import DATA
from . import v29
from .analysis import responses
from .choice import question
from .journal import Study, binding, check, sha
from .v16 import outcome
from .v20 import waves
from .v24 import resolve

PROTOCOL = DATA / "jev-v30-plan.json"
PARENT = DATA / "jev-v29-measured.json"


async def assemble(record, reqs):
    replies = responses(reqs, record)
    usage = {e["digest"]: e["result"]["input_tokens"] for e in record["attempts"] if "result" in e}
    controls = json.loads((DATA / "jev-v29-manifest.json").read_bytes())["releases"]
    world_rows = []
    unique = {}
    for index, unit in enumerate(v29.releases()):
        rows = defaultdict(dict)
        costs = defaultdict(dict)
        source = controls[index]
        for i, arm, c, p in v29.layouts(unit):
            fixed = source[str(i)]
            if i >= 0 and not rows[i]:
                baseline = await v29.baselines(c, p, unit.key)
                for method, out in baseline.items():
                    check(json.loads(dumps(outcome(c, out))) == fixed["baseline"][method])
                    rows[i][method] = out
            out = resolve(p, replies, c)
            if out is not None:
                check(fixed["source"] == out.source_sha256)
                rows[i][arm] = out
                costs[i][arm] = usage[p.requests[-1].digest]
        for i, world in enumerate(unit.changes):
            c = world.case
            arms = {}
            for method in v29.ARMS:
                if method not in rows[i]:
                    continue
                out = rows[i][method]
                q = question(out)
                check(unique.setdefault(q.digest, q) == q)
                arms[method] = dict(
                    **outcome(c, out), reader=q.digest, score_input=costs[i].get(method, 0)
                )
            world_rows.append(
                dict(
                    domain=c.domain,
                    key=unit.key,
                    scenario=c.variant,
                    source=source[str(i)]["source"],
                    cap=c.cap,
                    before=source[str(i)]["before"],
                    prefix_input=costs[-1].get("prefix"),
                    arms=arms,
                )
            )
    return world_rows, tuple(unique.values())


def packets():
    spec, reqs, _ = v29.prepare()
    record = json.loads(PARENT.read_bytes())
    check(asdict(spec) == record["definition"])
    rows, unique = asyncio.run(assemble(record, reqs))
    check(len(rows) == 128)
    return record, rows, unique


def metadata():
    record, rows, reqs = packets()
    check(record["complete"] and all(len(row["arms"]) == 6 for row in rows))
    check(len(reqs) == len({r.body for r in reqs}) <= 768)
    return dict(
        study="jev-transfer-actions-v30",
        protocol=sha(PROTOCOL.read_bytes()),
        parent=sha(PARENT.read_bytes()),
        requests=[binding(r) for r in reqs],
        rows=rows,
    ), reqs


def prepare():
    raw = (DATA / "jev-v30-manifest.json").read_bytes()
    manifest, reqs = metadata()
    check((dumps(manifest) + "\n").encode() == raw)
    spec = Study("jev-transfer-actions-v30", sha(raw), 80_000_000, len(reqs), 4, 1200)

    async def execute(send):
        async def read(i, q):
            t = time.perf_counter_ns()
            await send.read_choice(q)
            return i, time.perf_counter_ns() - t

        await waves(send, reqs, read)

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata()[0]))
