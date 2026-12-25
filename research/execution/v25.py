"""Closed-set incident classification. Each distinct packet is submitted at most once."""

import asyncio
import json
import time
from dataclasses import asdict

from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from . import v23, v24
from .analysis import responses
from .choice import question
from .journal import Study, binding, check, sha
from .v16 import outcome
from .v20 import waves

PROTOCOL = DATA / "jev-v25-plan.json"
PARENT = DATA / "jev-v24-measured.json"
ARMS = ("jev", "pair", "line", "char3", "bm25", "recency", "full")


async def build(events, base, additional, prior, extra):
    unique = {}
    rows = []
    fixed = json.loads((DATA / "jev-v23-manifest.json").read_bytes())["rows"]
    for i, e in enumerate(events):
        c = e.task
        p = v23.prepared(e)
        original = v24.resolve(p, base, c)
        _, short = v24.finalists(p, c.task, original, False)
        compared = v24.resolve(short, additional, c)
        controls = await v23.controls(c, p)
        full = plan(c.history, c.task, p.before).resolve()
        check(full.source_sha256 == fixed[i]["source"])
        selected = dict(**controls, full=full, jev=original, pair=compared)
        records = {}
        for arm in ARMS:
            out = selected[arm]
            result = outcome(c, out)
            if arm in controls:
                check(json.loads(dumps(result)) == fixed[i]["baseline"][arm])
            check(out.source_sha256 == full.source_sha256)
            q = question(out, routing=True)
            check(unique.setdefault(q.digest, q) == q)
            cost = 0
            if arm in ("jev", "pair"):
                cost = sum(prior[r.digest] for r in p.requests)
            if arm == "pair":
                cost += extra[short.requests[0].digest]
            records[arm] = dict(**result, reader=q.digest, score_input=cost)
        rows.append(
            dict(
                index=i,
                domain=c.domain,
                objective=c.variant,
                same_batch=e.same,
                source=full.source_sha256,
                cap=c.cap,
                before=p.before,
                arms=records,
            )
        )
    return rows, tuple(unique.values())


def metadata():
    spec, reqs, _ = v24.prepare()
    original, base = v24.base()
    record = json.loads(PARENT.read_bytes())
    check(asdict(spec) == record["definition"] and record["complete"])
    additional = responses(reqs, record)

    def usage(data):
        return {a["digest"]: a["result"]["input_tokens"] for a in data["attempts"]}

    rows, unique = asyncio.run(
        build(v23.corpus(), base, additional, usage(original), usage(record))
    )
    check(len(rows) == 64 and len(unique) == len({r.body for r in unique}) <= 448)
    return dict(
        study="jev-routing-v25",
        protocol=sha(PROTOCOL.read_bytes()),
        v23=sha(v24.PARENT.read_bytes()),
        v24=sha(PARENT.read_bytes()),
        requests=[binding(q) for q in unique],
        rows=rows,
    ), unique


def prepare():
    raw = (DATA / "jev-v25-manifest.json").read_bytes()
    data, reqs = metadata()
    check(raw == (dumps(data) + "\n").encode())
    spec = Study("jev-routing-v25", sha(raw), 100_000_000, len(reqs), 4, 1800)

    async def execute(send):
        async def read(i, q):
            t = time.perf_counter_ns()
            await send.read_choice(q)
            return i, time.perf_counter_ns() - t

        await waves(send, reqs, read, spacing=0.6)

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata()[0]))
