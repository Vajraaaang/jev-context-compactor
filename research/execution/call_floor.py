"""V33 local cost attribution and paired decision to retain or discard an early bound."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median

from jev_compactor import Transcript, count_tokens, plan

from ..provenance import DATA
from . import v29
from .host_cost import inputs
from .journal import check, sha
from .profile_costs import measure
from .veto import registry

PROTOCOL = DATA / "jev-v33-plan.json"


def profile():
    count_tokens("cold")
    rows = inputs()["jev-v29-analysis.json"]["rows"]
    trials = [(r.key, w.case) for r in v29.releases() for w in r.changes]
    room = Counter()

    def first():
        for (key, c), row in zip(trials, rows, strict=True):
            ids = [v[0] for v in registry(c.history, key)]
            snapshot = Transcript(c.history).snapshot(required_ids=ids)
            p = plan(snapshot, c.task, c.cap)
            room[c.cap - p.minimum] += 1
            out = p.resolve()
            check(not p.requests and out.stdin_sha256 == row["arms"]["joint"]["stdin"])
            out.verify(snapshot, c.task, required_ranges=c.required)

    cost = measure(first)

    def bucket(name):
        (item,) = [
            v
            for k, v in cost["buckets"].items()
            if k.startswith("engine.py:") and k.endswith(f":{name}")
        ]
        return item["cumulative_ns"]

    ratio = bucket("_alternatives") / bucket("plan")
    return dict(
        requests_sent=0,
        script=sha(Path(__file__).read_bytes()),
        protocol=sha(PROTOCOL.read_bytes()),
        wall=cost,
        slack=dict(room),
        fraction=ratio,
        advance=ratio >= 0.20,
    )


def measures(data):
    def times(arm, col):
        return median(row[col] for row in data["handoffs"][arm])

    return dict(
        pinned=times("pinned", 1),
        repeat=times("pinned", 4),
        split=times("split", 1),
        joint=times("joint", 1),
        cold=data["fixed"]["warmup"][0],
        warm=median(data["fixed"]["samples"]),
        growth=median(r[1] for r in data["growth"]),
        rss=data["peak_bytes"],
        traced=data["pressure"]["traced_peak_bytes"],
    )


def compare(runs):
    check([r["rep"] for r in runs] == [i % 3 for i in range(6) for _ in range(2)])
    check(len({r["library"] for r in runs}) == 2)
    check(
        all(r["script"] == sha(Path(__file__).with_name("host_cost.py").read_bytes()) for r in runs)
    )
    check(
        all(
            not r["requests_sent"] and len(r["growth"]) == 96 and len(r["fixed"]["samples"]) == 100
            for r in runs
        )
    )
    ratios = []
    for i in range(6):
        base, candidate = runs[2 * i : 2 * i + 2][:: 1 if i % 2 == 0 else -1]
        check(base["library"] == runs[0]["library"] and candidate["library"] == runs[1]["library"])
        a, b = measures(base), measures(candidate)
        ratios.append({key: b[key] / a[key] for key in a})
    summary = {k: median(row[k] for row in ratios) for k in ratios[0]}
    gain = sum(r["pinned"] <= 0.8 for r in ratios)
    return dict(
        paired=ratios,
        median=summary,
        improved=gain,
        retain=gain >= 5
        and all(summary[k] <= 1.10 for k in ("cold", "warm", "growth", "split", "joint", "rss")),
    )


if __name__ == "__main__":
    if not any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path):
        raise SystemExit("run under tests/guard")
    if len(sys.argv) == 1:
        output = profile()
    elif len(sys.argv) == 13:
        runs = [json.loads(Path(p).read_bytes()) for p in sys.argv[1:]]
        output = dict(runs=runs, comparison=compare(runs), protocol=sha(PROTOCOL.read_bytes()))
    else:
        raise SystemExit("supply no argument to profile or 12 local timing records to compare")
    print(json.dumps(output, allow_nan=False, sort_keys=True, separators=(",", ":")))
