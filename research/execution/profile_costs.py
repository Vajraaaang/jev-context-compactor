"""V19a wall-clock attribution on measured responses, with no network or real account."""

import cProfile
import json
import platform
import pstats
import resource
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jev_compactor import Transcript, count_tokens, plan

from ..measure import fingerprint
from ..provenance import DATA
from . import journal as j
from . import v16, v17
from .analysis import latency, responses

PROTOCOL = DATA / "jev-v19-profile-plan.json"
now = time.perf_counter_ns


def measure(operation):
    profiler = cProfile.Profile(timer=time.perf_counter)
    start = now()
    profiler.runcall(operation)
    elapsed = now() - start
    bucket = {}
    for (path, line, name), (_cc, n, self_time, cumulative, _) in pstats.Stats(
        profiler
    ).stats.items():
        source = Path(path).name
        if source not in {
            "tokens.py",
            "views.py",
            "engine.py",
            "selection.py",
            "protocol.py",
            "jev.py",
            "journal.py",
            "records.py",
        }:
            continue
        key = f"{source}:{line}:{name}"
        bucket[key] = dict(
            calls=n, self_ns=round(self_time * 1e9), cumulative_ns=round(cumulative * 1e9)
        )
    return dict(elapsed_ns=elapsed, buckets=bucket)


def replay(one):
    case, replies, digest = one
    t = now()
    prepared = Transcript(case.history)
    a = now()
    p = plan(prepared, case.task, case.cap)
    b = now()
    selection = p.resolve(replies)
    c = now()
    selection.verify(prepared, case.task)
    end = now()
    j.check(selection.stdin_sha256 == digest and selection.policy == "jev")
    return (a - t, b - a, c - b, end - c)


def original_cases():
    record = json.loads((DATA / "jev-v16-measured.json").read_bytes())
    rows = json.loads((DATA / "jev-v16-analysis.json").read_bytes())["rows"]
    _, reqs, _ = v16.prepare()
    answers = responses(reqs, record)
    values = [
        (case, [answers[r.digest] for r in p.requests], rows[i]["stdin"])
        for i, case, arm, p in v16.staged()
        if arm == "grouped" and rows[i]["success"] is not None
    ]
    j.check(len(values) == 179)
    return values


def scratch():
    record = json.loads((DATA / "jev-v17-measured.json").read_bytes())
    items = {e["index"]: e for e in record["attempts"]}
    spec, reqs, _ = v17.prepare()
    pairs = []
    for i, block in enumerate(v17.design()):
        if block.arm == "reuse4":
            for k, req in enumerate(block.requests):
                event = items[4 * i + k]
                j.check(j.binding(req) == (event["body"], event["digest"], event["count"]))
                pairs.append((req, event["result"]))
    j.check(len(pairs) == 128)
    # Use an artificial grant clock for offline historical reproduction.
    wall = SimpleNamespace(time=lambda: 1798066462, monotonic=time.monotonic)
    grant = j.Grant("0" * 64, 1798152862, j.HARD + j.FLOOR)
    with (
        tempfile.TemporaryDirectory() as temp,
        patch.object(j, "time", wall),
        j.locked(Path(temp).resolve() / "scratch", grant, create=True) as s,
    ):
        s.start(spec, reqs)

        def trace():
            for r, result in pairs:
                s.reserve(r)
                s.dispatch(r)
                s.settle(r, result)

        profile = measure(trace)
        j.check(s.liability == 0 and s.spent == sum(t["input_tokens"] * 21 for _, t in pairs))
    (sync,) = [v for k, v in profile["buckets"].items() if k.endswith(":_sync")]
    j.check(sync["calls"] == 128 * 3 * 2)
    profile["sync_fraction"] = sync["cumulative_ns"] / profile["elapsed_ns"]
    return profile


def main():
    start = now()
    count_tokens("cold")
    cold = now() - start
    samples = original_cases()
    times = [replay(x) for x in samples]
    j.check(min(min(row) for row in times) > 0)
    selection = measure(lambda: [replay(x) for x in samples])
    journal = scratch()
    j.check(0 < now() - start < 300 * 10**9)
    fields = ["prepare", "plan", "resolve", "verify"]
    return dict(
        study="jev-profile-v19a",
        protocol=j.sha(PROTOCOL.read_bytes()),
        library=fingerprint(),
        script=j.sha(Path(__file__).read_bytes()),
        cold_ns=cold,
        fields=fields,
        times_ns=times,
        summary={
            name: latency(col) for name, col in zip(fields, zip(*times, strict=True), strict=True)
        },
        selection=selection,
        journal=journal,
        requests_sent=0,
        platform=platform.system(),
        python=platform.python_version(),
        machine=platform.machine(),
        peak_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        * (1 if sys.platform == "darwin" else 1024),
    )


if __name__ == "__main__":
    if len(sys.argv) != 2 or not any(path.endswith("/tests/guard") for path in sys.path):
        raise SystemExit('run with PYTHONPATH="$PWD/tests/guard" and a new destination directory')
    directory = Path(sys.argv[1])
    directory.mkdir(exist_ok=False)
    result = main()
    with (directory / "profile.json").open("x") as f:
        json.dump(result, f, sort_keys=True, separators=(",", ":"), allow_nan=False)
        f.write("\n")
