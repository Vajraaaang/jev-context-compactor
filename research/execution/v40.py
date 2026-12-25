"""V40: separate sender-side preparation, no import of an example or private data source."""

import asyncio
from time import perf_counter_ns as clock

from jev_compactor import Block, EvidenceError, JevSession, Transcript
from jev_compactor.protocol import dumps, load_object
from research.legacy import compact, plan

from ..provenance import DATA
from .journal import Study, binding, check, sha

PROTOCOL = DATA / "jev-v40-plan.json"


def plans(raw):
    for data in load_object(raw.decode())["snapshots"]:
        history = tuple(Block(**item) for item in data.pop("history"))
        task, rule, cap = data["task"], data["rule"], data["cap"]
        p = plan(history, task, cap, instructions=rule)
        check(p.requests and p.before > cap)
        try:
            required = plan(history, task, cap, instructions=rule, required_ranges=data["required"])
        except EvidenceError:
            data["feasible"] = False
        else:
            check(p.requests == required.requests)
            data["feasible"] = True
        prefix = Transcript(history).snapshot(
            required_ids=list(dict.fromkeys(k for k, _, _ in data["required"]))
        )
        floor = plan(prefix, task, 1000000, instructions=rule).minimum
        out = plan(
            prefix, task, floor, instructions=rule, required_ranges=data["required"]
        ).resolve()
        out.verify(prefix, task, instructions=rule, required_ranges=data["required"])
        yield data, history, p, dict(after=out.after, stdin=out.stdin_sha256)


def facts(data, history, out):
    out.verify(history, data["task"], instructions=data["rule"])
    try:
        out.verify(
            history, data["task"], instructions=data["rule"], required_ranges=data["required"]
        )
    except EvidenceError:
        sufficient = False
    else:
        sufficient = True
    kept = {d.id: d.retained for d in out.audit if d.retained}
    found = [any(x <= i < j <= y for x, y in kept.get(k, ())) for k, i, j in data["required"]]
    check(all(found) == sufficient)
    return dict(
        complete=sufficient, after=out.after, stdin=out.stdin_sha256, found=found, kept=kept
    )


async def build(raw):
    from ..controls import matched

    examples = list(plans(raw))
    check(len(examples) == 8)
    rows = []
    requests = []
    for d, h, p, pinned in examples:
        controls = await matched.score(d["task"], p)
        control = {k: facts(d, h, matched.control(p, weights)) for k, weights in controls.items()}
        rows.append(
            dict(
                work=d["work"],
                source=p._ctx.source_hash,
                before=p.before,
                minimum=p.minimum,
                cap=d["cap"],
                feasible=d["feasible"],
                required=d["required"],
                pinned=pinned,
                controls=control,
                requests=len(p.requests),
                mandatory=[
                    any(k == v.block.id for g in p._ctx.protected for v in g.views)
                    for k, _, _ in d["required"]
                ],
            )
        )
        requests.extend(p.requests)
    check(len(requests) == len({q.body for q in requests}) <= 60)
    return dict(
        protocol=sha(PROTOCOL.read_bytes()),
        snapshots=sha(raw),
        rows=rows,
        requests=[binding(q) for q in requests],
    ), tuple(requests)


def metadata(raw):
    return asyncio.run(build(raw))


def prepare(raw):
    sealed = (DATA / "jev-v40-manifest.json").read_bytes()
    check(sha(raw) == load_object(sealed.decode())["snapshots"])
    data, reqs = metadata(raw)
    check(sealed == (dumps(data) + "\n").encode())

    async def execute(send):
        samples = list(plans(raw))
        for start in range(0, len(samples), 2):
            session = JevSession(send, timeout=60, request_limit=64)
            try:
                original = None
                for i in (start, start + 1, start):
                    d, history, p, _ = samples[i]
                    t0 = clock()
                    prefix = Transcript(history).snapshot()
                    t1 = clock()
                    out = await compact(
                        prefix, d["task"], d["cap"], instructions=d["rule"], jev=session
                    )
                    t2 = clock()
                    p.verify(out)
                    outcome = facts(d, history, out)
                    t3 = clock()
                    again = i == start and original is not None
                    check(all(r.origin == ("cache" if again else "sent") for r in out.receipts))
                    if again:
                        check(original == out.stdin)
                    elif i == start:
                        original = out.stdin
                    send.note(i, int(again), t1 - t0, t2 - t1, t3 - t2, int(outcome["complete"]))
                check(session.usage.unsettled == session.usage.in_flight == 0)
            finally:
                session.close()

    return Study("jev-workflows-v40", sha(sealed), 50000000, len(reqs), 4, 1200), reqs, execute
