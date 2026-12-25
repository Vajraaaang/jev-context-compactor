"""Replay the four real V40 traces into a revocable, single-use handoff."""

import asyncio
import json
from hashlib import sha256

from jev_compactor import EvidenceError, JevSession
from research.execution import v40
from research.execution.analysis import responses
from research.execution.audit import measurement
from research.execution.journal import check
from research.legacy import compact as archived_compact
from research.provenance import DATA
from research.workflow_probe import collect

from .review_host import Rejected, ReviewHost


class ArchivedHost(ReviewHost):
    """Bind the V48 handoff to the original questions, including page widths."""

    _compact = staticmethod(archived_compact)
    _recoverable = False


# The application, not a span or a model, identifies the actual records to protect.
KNOWN = {
    "debugging": ("code2", "result3"),
    "incident": ("error", "link", "correction"),
    "support": ("ask", "amend", "promise", "state"),
    "researcher": ("r2",),
}


async def run_case(first, second, observations, archive):
    arrived, resume = asyncio.Event(), asyncio.Event()
    sends = set()
    allowed = {q.digest: q for cell in (first, second) for q in cell[2].requests}

    async def replay(req):
        check(req == allowed[req.digest] and req.digest not in sends)
        sends.add(req.digest)
        arrived.set()
        await resume.wait()
        return archive[req.digest]

    session = JevSession(replay, concurrency=2)
    host = ArchivedHost(session)
    deadline = asyncio.get_running_loop().time() + 30
    a, h1, _, _ = first
    b, h2, _, floor = second
    name = a["work"]
    check(name == b["work"])
    rev = host.install(h1, a["task"], a["rule"])

    async def old():
        try:
            await host.stage(1, rev, a["cap"], deadline, tuple(map(tuple, a["required"])))
        except Rejected as exc:
            check(str(exc) == "superseded")
            return "superseded"
        raise RuntimeError("published a past revision")

    async def current(new):
        try:
            await host.stage(2, new, b["cap"], deadline, tuple(map(tuple, b["required"])))
        except EvidenceError:
            check(not observations["selected"]["complete"])
            try:
                host.take(2, new)
            except Rejected:
                return "evidence_refused"
            raise RuntimeError("delivered an incomplete answer") from None
        data = host.take(2, new)
        check(sha256(data.stdin).hexdigest() == observations["selected"]["stdin"])
        try:
            host.take(2, new)
        except Rejected:
            return "taken_once"
        raise RuntimeError("duplicate delivery")

    try:
        async with asyncio.timeout_at(deadline), asyncio.TaskGroup() as jobs:
            earlier = jobs.create_task(old())
            await arrived.wait()
            try:
                await host.stage(1, rev, a["cap"], deadline, ())
            except Rejected as exc:
                check(str(exc) == "duplicate or out of order")
            else:
                raise RuntimeError("duplicate accepted")
            new = host.install(h2, b["task"], b["rule"])
            active = jobs.create_task(current(new))
            resume.set()
        check(sends == allowed.keys() and not session.usage.unsettled)
        # Independent human review at a separately chosen cap, even on success.
        for n in (3, 4):
            await host.stage(
                n,
                new,
                floor["after"],
                deadline,
                tuple(map(tuple, b["required"])),
                known_ids=KNOWN[name],
            )
            if n == 3:
                human = host.take(n, new)
                check(sha256(human.stdin).hexdigest() == floor["stdin"])
        host.revoke()
        try:
            host.take(4, new)
        except Rejected:
            revoked = True
        else:
            raise RuntimeError("approval revocation arrived before delivery")
        return dict(
            earlier=earlier.result(),
            current=active.result(),
            revoked=revoked,
            duplicate_rejected=True,
            archived_replies=len(sends),
            human=floor,
            requests_sent=0,
        )
    finally:
        host.revoke()


async def exercise(raw, archive):
    cases = list(v40.plans(raw))
    prior = json.loads((DATA / "jev-v40-analysis.json").read_bytes())["rows"]
    async with asyncio.TaskGroup() as group:
        jobs = {
            cases[i][0]["work"]: group.create_task(
                run_case(cases[i], cases[i + 1], prior[i + 1], archive)
            )
            for i in range(0, 8, 2)
        }
    check(len(jobs) == 4)
    return {k: j.result() for k, j in jobs.items()}


def run():
    raw = collect()
    requests = v40.prepare(raw)[1]
    replies = responses(requests, measurement(40))
    return asyncio.run(exercise(raw, replies))


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False, separators=(",", ":")))
