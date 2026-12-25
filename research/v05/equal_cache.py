"""V67 counterfactual. Reduce immutable numbers, then test identities in a new dummy session."""

import asyncio
import json
import resource
import sys
import time
from hashlib import sha256

from jev_compactor import JevSession, Transcript, count_tokens
from jev_compactor.protocol import dumps
from research.correction import comparison, fill
from research.correction.exercises import artificial
from research.v05.cases import record

ARMS = ("native", "fill")
METRICS = ("misses", "hits", "questions", "wire", "score_local")
IDENTITY = ("source", "scope", "packet", "requests", "after", "before")
CAPACITY = 512


def require(value):
    if not value:
        raise ValueError("equal-cache counterfactual failed a source or volume check")


def reference():
    frozen = record("jev-v67-record")
    require(frozen["provider_requests"] == frozen["spend_nano"] == 0)
    jobs = {job["job"]: job["payload"] for job in frozen["jobs"]}
    require(len(jobs) == len(frozen["jobs"]) == 72)
    return jobs


def reduce_record(capacity=CAPACITY):
    """All cold requests fit together or the counterfactual is not identifiable here."""
    require(type(capacity) is int and 1 <= capacity <= 4096)
    jobs = reference()
    result = {}
    for arm in ARMS:
        counts = dict.fromkeys(METRICS, 0)
        evictions = saved = maximum = 0
        for i in range(8):
            rows = jobs[f"{i}-0-{arm}"]
            require(len(rows) == 4)
            for r in (1, 2):
                other = jobs[f"{i}-{r}-{arm}"]
                require(
                    all(
                        a[k] == b[k]
                        for a, b in zip(rows, other, strict=True)
                        for k in (*IDENTITY, *METRICS)
                    )
                )
            require(all(rows[1][k] == rows[3][k] for k in IDENTITY))
            require(all(row["requests"] == row["hits"] + row["misses"] for row in rows))
            require(rows[0]["hits"] == rows[2]["hits"] == 0)
            cold = sum(row["misses"] for row in rows[:3])
            require(cold <= capacity and cold <= rows[1]["requests"] + rows[2]["requests"] + 1)
            maximum = max(maximum, cold)
            for k in METRICS:
                counts[k] += sum(row[k] for row in rows[:3])
            counts["hits"] += rows[3]["requests"]
            evictions += rows[3]["misses"]
            saved += rows[3]["score_local"]
        result[arm] = dict(
            **counts,
            return_misses=0,
            original_return_misses=evictions,
            original_return_tokens=saved,
            max_unique_per_timeline=maximum,
        )
    return result


async def replay(arm, i, trace, original):
    """Fresh offline queue and tokenization. No original answers or live traffic."""
    bodies = set()

    async def send(q):
        hashed = sha256(q.body).digest()
        require(hashed not in bodies)
        bodies.add(hashed)
        await asyncio.sleep(0)
        return artificial(q)

    session = JevSession(send, cache_size=CAPACITY, request_limit=512)
    history = Transcript()
    rows = []
    for j, (case, ref) in enumerate(zip(trace, original, strict=True)):
        old = session.usage
        start = time.perf_counter_ns()
        cpu = time.process_time_ns()
        history.extend(case.history[len(history) :])
        p = fill.prepare(case, history) if arm == "fill" else comparison.prepare("A", case, history)
        receipts = await session._resolve(p.requests, None)
        out = p._pack(receipts)
        p.verify(out)
        cpu = time.process_time_ns() - cpu
        wall = time.perf_counter_ns() - start
        comparison.verify_wire(p)
        identity = dict(
            source=out.source,
            packet=sha256(out.stdin).hexdigest(),
            scope=sha256(dumps([q.digest for q in p.requests]).encode()).hexdigest(),
            requests=len(p.requests),
            after=out.after,
            before=p.before,
        )
        require(all(ref[k] == identity[k] for k in IDENTITY))
        sent = [q for q, r in zip(p.requests, receipts, strict=True) if r.origin == "sent"]
        metrics = dict(
            misses=len(sent),
            hits=len(receipts) - len(sent),
            questions=sum(q.count for q in sent),
            wire=sum(len(q.body) for q in sent),
            score_local=sum(count_tokens(q.body.decode()) for q in sent),
        )
        require(all(metrics[k] == ref[k] for k in METRICS) if j < 3 else not sent)
        require(session.usage.requests - old.requests == len(sent))
        require(not session.usage.unsettled and session.usage.requests == len(bodies))
        rows.append(dict(timeline=i, turn=j, cpu_ns=cpu, wall_ns=wall, **metrics, **identity))
    session.close()
    return rows


def worker(arm):
    require(arm in ARMS)
    count_tokens("warm tokenizer")
    result = reduce_record()[arm]
    jobs = reference()
    rows = []
    for i in range(8):
        trace = fill.stream(670100 + i, i >= 4)
        rows.extend(asyncio.run(replay(arm, i, trace, jobs[f"{i}-0-{arm}"])))
    require(all(sum(row[k] for row in rows) == result[k] for k in METRICS))
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        arm=arm,
        capacity=CAPACITY,
        rows=rows,
        totals=result,
        peak_bytes=rss if sys.platform == "darwin" else 1024 * rss,
    )


if __name__ == "__main__":
    if "sitecustomize" not in sys.modules or not hasattr(sys.modules["sitecustomize"], "guard"):
        raise SystemExit("offline guard required")
    print(json.dumps(worker(*sys.argv[1:]), separators=(",", ":")))
