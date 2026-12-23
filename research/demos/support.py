"""Historical controls for the concurrent support handoff."""

import asyncio

from examples.support import RULE, session
from jev_compactor import Block
from research.controls import compact, word_overlap

from .decisions import compare, refuse, show, span


async def handoff(customer, site, change, other):
    t = session(customer, site)
    task = "What did the customer ask us to do, and what did we promise?"
    old = t.snapshot(required_ids=["ask"])
    source = {b.id: b for b in old}
    first = await compare(
        old,
        task,
        390,
        [span(source["ask"], site), span(source["promise"], "Friday")],
        instructions=RULE,
    )
    started = asyncio.Event()
    release = asyncio.Event()

    async def score(query, candidate):
        started.set()
        await release.wait()
        return await word_overlap(query, candidate)

    async with asyncio.timeout(5), asyncio.TaskGroup() as jobs:
        pending = jobs.create_task(compact(old, task, 390, instructions=RULE, scorer=score))
        await started.wait()
        revised = Block("amend", f"{customer} withdraws the original shipping request. {change}")
        t.append(revised)
        approval = Block.result(
            "state", "case", "Manager approval pending. Do not dispatch.", unresolved=True
        )
        t.extend([Block.call("case", "approval", "{}"), approval])
        release.set()
    stale = pending.result()
    stale.verify(old, task, instructions=RULE)
    try:
        stale.verify(t, task, instructions=RULE)
    except ValueError as exc:
        if "order changed" not in str(exc):
            raise
    else:
        raise RuntimeError("an outdated decision was accepted")
    prefix = t.snapshot(required_ids=["ask", "amend"])
    review = "Prepare human handoff with the customer's original and revised instructions, approval and commitment."
    ranges = [
        span(source["ask"], site),
        span(source["promise"], "Friday"),
        span(revised, change),
        span(approval, "approval pending"),
    ]
    second = await compare(prefix, review, 410, ranges, instructions=RULE)
    ready = await compact(
        prefix, review, 410, instructions=RULE, scorer=word_overlap, excerpts="query"
    )
    ready.verify(prefix, review, instructions=RULE, required_ranges=ranges)
    if other.encode() in ready.stdin or customer.encode() not in ready.stdin:
        raise RuntimeError("mixed sessions")
    # An application must also compare its live session version immediately before delivery.
    if len(t) != len(tuple(prefix)):
        raise RuntimeError("conversation advanced")
    refusal = await refuse(prefix, review, 250, RULE)
    return [first, second], refusal


async def run():
    async with asyncio.TaskGroup() as jobs:
        a = jobs.create_task(handoff("case-A", "Depot North", "Hold for pickup.", "case-B"))
        b = jobs.create_task(handoff("case-B", "Depot South", "Cancel the request.", "case-A"))
    left, right = a.result(), b.result()
    if (
        left[0][-1]["policies"]["query"]["stdin_sha256"]
        == right[0][-1]["policies"]["query"]["stdin_sha256"]
    ):
        raise RuntimeError("identical handoffs")
    return dict(
        scenario="support",
        offline=True,
        isolated=True,
        stale_rejected=True,
        disposition="human review",
        decisions=left[0] + right[0],
        refusal=left[1],
        other_refusal=right[1],
    )


if __name__ == "__main__":
    show(run)
