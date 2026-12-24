"""Co-rate exactly two Jev finalists. Neither rank nor prior score enters the body."""

import json
import time
from dataclasses import asdict, replace
from hashlib import sha256

from jev_compactor.jev import build
from jev_compactor.protocol import dumps

from ..provenance import DATA
from . import v23
from .analysis import responses
from .journal import Study, binding, check, sha
from .v20 import waves

PARENT = DATA / "jev-v23-measured.json"
PROTOCOL = DATA / "jev-v24-plan.json"


def resolve(p, replies, case):
    if any(r.digest not in replies for r in p.requests):
        return None
    result = p.resolve(replies[r.digest] for r in p.requests)
    p.verify(result)
    result.verify(case.history, case.task)
    return result


def ranked(out):
    values = [x for r in out.receipts for x in r.scores]
    return sorted(range(len(values)), key=lambda i: (-values[i], i))


def finalists(p, task, out, reverse):
    top = sorted(ranked(out)[:2], reverse=reverse)
    groups = tuple(p._options[i] for i in top)
    scope = sha256(dumps(["v24", out.source_sha256, out.budget, top]).encode()).digest()
    req = build(
        task,
        [(g.lines, sha256(p._ctx.groups[g.index].lines.encode()).digest()) for g in groups],
        scope,
    )
    check(list(json.loads(req.body)["state"]["evidence"].values()) == [g.lines for g in groups])
    return top, replace(p, requests=(req,), _options=groups)


def base():
    spec, reqs, _ = v23.prepare()
    record = json.loads(PARENT.read_bytes())
    check(asdict(spec) == record["definition"])
    return record, responses(reqs, record)


def selection_list():
    record, replies = base()
    check(record["complete"])
    for i, event in enumerate(v23.corpus()):
        c = event.task
        p = v23.prepared(event)
        out = resolve(p, replies, c)
        check(out is not None and len(ranked(out)) == 19)
        for reverse in (False, True):
            top, final = finalists(p, c.task, out, reverse)
            yield i, c, top, final


def metadata(rows):
    return dict(
        study="jev-compare-v24",
        protocol=sha(PROTOCOL.read_bytes()),
        source=sha(PARENT.read_bytes()),
        runs=[dict(index=i, order=top, request=binding(p.requests[0])) for i, _, top, p in rows],
    )


def prepare():
    rows = list(selection_list())
    raw = (DATA / "jev-v24-manifest.json").read_bytes()
    check(raw == (dumps(metadata(rows)) + "\n").encode())
    reqs = tuple(p.requests[0] for _, _, _, p in rows)
    check(len(reqs) == len({r.body for r in reqs}) == 128 and all(r.count == 2 for r in reqs))
    spec = Study("jev-compare-v24", sha(raw), 50_000_000, 128, 4, 900)

    async def execute(send):
        async def run(i, assignment):
            _, c, _, p = assignment
            start = time.perf_counter_ns()
            reply = await send(p.requests[0])
            out = p.resolve([reply])
            out.verify(c.history, c.task)
            p.verify(out)
            return i, time.perf_counter_ns() - start

        await waves(send, rows, run)

    return spec, reqs, execute


if __name__ == "__main__":
    print(dumps(metadata(selection_list())))
