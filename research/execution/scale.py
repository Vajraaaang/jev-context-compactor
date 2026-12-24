"""V42 offline pressure profile on an incrementally prepared synthetic event stream."""

import json
import platform
import resource
import sys
import time
import tracemalloc
from pathlib import Path
from statistics import median

from jev_compactor import Block, JevLimitError, Transcript, count_tokens, plan
from jev_compactor.protocol import dumps

from ..measure import fingerprint
from ..provenance import DATA
from .analysis import latency
from .journal import check, sha
from .profile_costs import measure

PROTOCOL = DATA / "jev-v42-plan.json"
SIZES = (8, 32, 64, 128, 192, 257)
CAPS = (16384, 24576)
TASKS = (
    "For the amber rollout, identify the permission change and the conflicting verification. Preserve both source reports.",
    "Locate the amber queue stall and report the waiting duration. Keep the original observation.",
)
EVENTS = {
    (21, 113): "amber rollout: owner WITHDREW clearance after signing. Wait for review.",
    (161, 137): "amber rollout: verifier passed under earlier approval. Approval now disputed.",
    (5, 95): "amber queue stalled. Waited 772 seconds for a local worker.",
}
clock = time.perf_counter_ns


def initial():
    return Transcript(
        [
            Block(
                "review",
                "Do not deploy. A human must review the underlying evidence.",
                unresolved=True,
            )
        ]
    )


def shard(i):
    def event(j):
        hour, offset = divmod(224 * i + j, 3600)
        minute, sec = divmod(offset, 60)
        key = (i * 1543 + j * 17) % 100000
        status = EVENTS.get(
            (i, j), f"probe={key:05d} replica={j % 7} state=ok wait_ms={key % 73:02d}"
        )
        return f"2026-07-01T{hour:02d}:{minute:02d}:{sec:02d}Z shard={i:03d} {status}\n"

    log = "".join(event(j) for j in range(224))
    return [
        Block.call(f"c{i}", "telemetry", dumps(dict(shard=i))),
        Block.result(f"r{i}", f"c{i}", log),
    ]


def rss():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


def describe(p):
    requests = p.requests
    controls = [line for r in requests for line in json.loads(r.body)["state"]["evidence"].values()]
    check(controls == [g.lines for g in p._options])
    check(len(controls) == len(p._ctx.groups) - 1 and all(len(q.body) <= 24000 for q in requests))
    return dict(
        requests=len(requests),
        questions=len(controls),
        body_bytes=sum(len(r.body) for r in requests),
        digest=sha(dumps([[r.digest, sha(r.body)] for r in requests]).encode()),
    )


def trial(history, cap, task):
    t = clock()
    try:
        p = plan(history, task, cap)
    except JevLimitError as error:
        return dict(reason=str(error), ns=clock() - t)
    elapsed = clock() - t
    return dict(ns=elapsed, **describe(p))


def full(history):
    t = clock()
    out = plan(history, TASKS[0], 8_000_000).resolve()
    after = clock()
    out.verify(history, TASKS[0])
    end = clock()
    check(out.policy == "full" and not out.receipts and out.after == out.before)
    check(count_tokens(out.stdin.decode()) + count_tokens(out.schema.decode()) == out.before)
    return dict(
        source=out.source_sha256,
        tokens=out.before,
        stdin_bytes=out.stdin_bytes,
        full_ns=after - t,
        verify_ns=end - after,
    )


def worker(rep):
    start = clock()
    count_tokens("bootstrap")
    cold = clock() - start
    t = initial()
    appends = []
    rows = []
    for i in range(SIZES[-1]):
        a = clock()
        pair = shard(i)
        b = clock()
        t.extend(pair)
        appends.append([b - a, clock() - b])
        if i + 1 not in SIZES:
            continue
        costs = full(t)
        samples = [[trial(t, cap, TASKS[j]) for j in (0, 1, 0)] for cap in CAPS]
        for f in samples:
            check(f[0] == {**f[2], "ns": f[0]["ns"]})
        rows.append(dict(size=i + 1, **costs, plans=samples))
        if i + 1 == 64:
            prefix = t.snapshot()
    warm = [trial(prefix, CAPS[0], TASKS[i % 2]) for i in range(24)]
    check(all(x.get("questions") == 64 for x in warm))
    profile = measure(lambda: plan(prefix, TASKS[0], CAPS[0]))
    peak = rss()
    tracemalloc.start()
    try:
        held = plan(prefix, TASKS[0], CAPS[0])
        traced = tracemalloc.get_traced_memory()[1]
        check(len(held.requests) == warm[0]["requests"])
    finally:
        tracemalloc.stop()
    check(rss() < 2**31 and clock() - start < 240 * 10**9)
    return dict(
        rep=rep,
        cold_ns=cold,
        appends=appends,
        steps=rows,
        warm=[r["ns"] for r in warm],
        profile=profile,
        peak_bytes=peak,
        traced_bytes=traced,
        requests_sent=0,
        library=fingerprint(),
        script=sha(Path(__file__).read_bytes()),
        python=platform.python_version(),
        machine=platform.machine(),
        system=platform.system(),
    )


def summary(runs):
    check([r["rep"] for r in runs] == list(range(3)))
    for item in runs:
        check(
            item["requests_sent"] == 0 and len(item["appends"]) == 257 and len(item["warm"]) == 24
        )
        check([s["size"] for s in item["steps"]] == list(SIZES))
        for a, b in zip(item["steps"], runs[0]["steps"], strict=True):
            check(a["source"] == b["source"] and a["tokens"] == b["tokens"])
            for x, y in zip(a["plans"], b["plans"], strict=True):
                check(all(j == {**k, "ns": j["ns"]} for j, k in zip(x, y, strict=True)))
    ratios = [
        sum(
            x["cumulative_ns"]
            for k, x in r["profile"]["buckets"].items()
            if k.endswith(":build") and k.startswith("jev.py:")
        )
        / r["profile"]["elapsed_ns"]
        for r in runs
    ]
    return dict(
        warm=latency([t for r in runs for t in r["warm"]]),
        cold_ns=[r["cold_ns"] for r in runs],
        append=latency([t for r in runs for _, t in r["appends"]]),
        generate=latency([t for r in runs for t, _ in r["appends"]]),
        serialization_fraction=ratios,
        investigate_serialization=median(ratios) >= 0.25,
        steps=[
            dict(
                size=n,
                median_full_ns=median(r["steps"][i]["full_ns"] for r in runs),
                median_verify_ns=median(r["steps"][i]["verify_ns"] for r in runs),
                median_pressure_ns=[
                    median(r["steps"][i]["plans"][j][0]["ns"] for r in runs) for j in range(2)
                ],
                cumulative_append_ns=median(sum(x[1] for x in r["appends"][:n]) for r in runs),
            )
            for i, n in enumerate(SIZES)
        ],
    )


if __name__ == "__main__":
    if not any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path):
        raise SystemExit("run under the offline guard")
    if len(sys.argv) == 2:
        result = worker(int(sys.argv[1]))
    elif len(sys.argv) == 4:
        runs = [json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]
        result = dict(
            study="jev-source-scale-v42",
            runs=runs,
            summary=summary(runs),
            protocol=sha(PROTOCOL.read_bytes()),
        )
    else:
        raise SystemExit("pass one replicate index or all three records")
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False))
