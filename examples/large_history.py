"""Offline integration example for one measured, large Jev scoring plan."""

import asyncio
import json

from jev_compactor import JevLimitError, JevSession
from research.legacy import compact, plan


async def handoff(history, task, required, send, *, max_requests):
    """The host has already frozen this source and approved this exact manifest."""
    prefix = history.snapshot()
    deadline = asyncio.get_running_loop().time() + 120
    manifest = plan(prefix, task, 24576, required_ranges=required, max_requests=max_requests)
    session = JevSession(send, request_limit=max_requests, cache_size=max_requests, concurrency=4)
    try:

        async def choose():
            out = await compact(
                prefix,
                task,
                24576,
                jev=session,
                deadline=deadline,
                required_ranges=required,
                max_requests=max_requests,
            )
            manifest.verify(out)
            out.verify(prefix, task, required_ranges=required)
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError("handoff expired")
            return out

        chosen = await choose()
        repeat = await choose()
        if (
            chosen.stdin != repeat.stdin
            or chosen.schema != repeat.schema
            or session.usage.unsettled
        ):
            raise RuntimeError("unstable selection or unresolved attempt")
        return chosen, session.usage
    finally:
        session.close()


def run():
    # Only this offline driver needs the measured research records.
    from research.execution import v44
    from research.execution.analysis import responses
    from research.execution.audit import measurement

    history = v44.primary()
    task = v44.scale.TASKS[0]
    try:
        plan(history, task, v44.CAP)
    except JevLimitError as error:
        if "requests" not in str(error):
            raise
    else:
        raise RuntimeError("default limit changed")
    _, frozen, _ = v44.prepare()
    allowed = {q.digest: q for q in frozen}
    answers = responses(frozen, measurement(44))
    consumed = set()

    async def replay(request):
        if allowed.get(request.digest) != request or request.digest in consumed:
            raise ValueError("duplicate or unrecognized request")
        consumed.add(request.digest)
        return answers[request.digest]

    required = v44.targets(history, 0)
    out, usage = asyncio.run(handoff(history, task, required, replay, max_requests=192))
    return dict(
        before=out.before,
        after=out.after,
        required=len(required),
        kept=out.ids,
        input_digest=out.stdin_sha256,
        recorded_replies=len(consumed),
        cache_hits=usage.cache_hits,
        default="jev_limit",
        requests_sent=0,
    )


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, separators=(",", ":")))
