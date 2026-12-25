"""Materialize only the exact packet hashes from the prerequisite, complete V20 trial."""

import asyncio
import json
from dataclasses import asdict
from time import perf_counter_ns

from jev_compactor.protocol import dumps
from research.legacy import plan

from ..provenance import DATA
from . import v20
from .analysis import responses
from .choice import question
from .journal import Study, binding, check, sha
from .v16 import outcome

PROTOCOL = DATA / "jev-v21-plan.json"
PARENT = DATA / "jev-v20-measured.json"


async def build(worlds, reqs, record):
    frozen = json.loads((DATA / "jev-v20-manifest.json").read_bytes())
    replies = responses(reqs, record)
    unique = {}
    rows = []
    for i, (w, row) in enumerate(zip(worlds, frozen["rows"], strict=True)):
        c = w.case
        p = plan(c.history, c.task, c.cap)
        assigned = await v20.packets(c, p)
        if reqs[i].digest in replies:
            selected = p.resolve([replies[reqs[i].digest]])
            p.verify(selected)
            check(selected.source_sha256 == row["source"])
            assigned["jev"] = selected
        observations = {}
        for arm in v20.ARMS:
            if arm not in assigned:
                continue
            out = assigned[arm]
            result = outcome(c, out)
            if arm != "jev":
                check(json.loads(dumps(result)) == row["baseline"][arm])
            q = question(out)
            check(unique.setdefault(q.digest, q) == q)
            observations[arm] = dict(**result, reader=q.digest)
        rows.append(
            dict(
                index=i,
                domain=c.domain,
                layout=c.variant,
                before=p.before,
                cap=c.cap,
                score_request=reqs[i].digest,
                arms=observations,
            )
        )
    return rows, tuple(unique.values())


def packets():
    spec, reqs, _ = v20.prepare()
    record = json.loads(PARENT.read_bytes())
    check(record["definition"] == asdict(spec))
    return asyncio.run(build(v20.worlds(), reqs, record))


def metadata():
    record = json.loads(PARENT.read_bytes())
    check(record["complete"])
    rows, reqs = packets()
    check(len(rows) == 128 and all(len(r["arms"]) == 6 for r in rows) and len(reqs) <= 768)
    check(len({r.body for r in reqs}) == len(reqs))
    return dict(
        study="jev-actions-v21",
        protocol=sha(PROTOCOL.read_bytes()),
        parent=sha(PARENT.read_bytes()),
        requests=[binding(r) for r in reqs],
        rows=rows,
    ), reqs


def prepare():
    raw = (DATA / "jev-v21-manifest.json").read_bytes()
    manifest, reqs = metadata()
    check(raw == (dumps(manifest) + "\n").encode())
    spec = Study("jev-actions-v21", sha(raw), 80_000_000, len(reqs), 4, 1200)

    async def execute(send):
        async def read(i, q):
            t = perf_counter_ns()
            await send.read_choice(q)
            return i, perf_counter_ns() - t

        await v20.waves(send, reqs, read)

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata()[0]))
