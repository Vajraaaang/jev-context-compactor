"""Study lifetime. Only an independently authorized, isolated parent can supply the account."""

import asyncio
import resource
import sys
import time

from .journal import MAX_CHARGE, V8, check
from .transport import Sender, transport


async def collect(owner, spec, requests, execute, credential):
    """Execute a frozen study once and close the entire transport before finalization."""
    if spec.name == V8:
        check(not owner.studies, "V8 must be first and fresh")
    else:
        check(
            owner.studies.get(V8, {}).get("complete")
            or owner.studies.get(V8, {}).get("withheld") == MAX_CHARGE,
            "V8 unresolved without a sealed loss bound",
        )
    start = time.perf_counter_ns()
    async with asyncio.timeout(spec.duration), transport(spec.parallel, True) as pool:
        send = Sender(owner, pool, credential, width=spec.parallel)
        owner.start(spec, requests)
        try:
            await execute(send)
            check(send.peak <= spec.parallel, "fan-out exceeded")
        except BaseException:
            owner.halt()
            raise
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    owner.finish(time.perf_counter_ns() - start, peak * (1 if sys.platform == "darwin" else 1024))


def sanitized(owner, name):
    """Keep measurement fields, without account, grant, headers or raw exchanges."""
    study = owner.studies[name]
    return {
        k: study[k]
        for k in ("definition", "attempts", "complete", "elapsed_ns", "peak_bytes", "timings")
        if k in study
    }
