"""Numeric summaries of local, isolated reader resource observations."""

import itertools
import json
import math
from collections import Counter

from research.v05.public import ensure, file_digest
from research.v05.statistics import distribution

REV = "b935172e4bb5dcd0543774a34748fb92422e3027"
SHARDS = (
    "6cc1508e96fb5d0865dfd5753a79f4ec60651bf3e2a82844a7e8ae9c60528c0d",
    "83f2a20ca8058f486a3634a27faf99587f4cd3c156a83dee34fb99e6ac178670",
    "31b8c91ef899f79efaaa69e3d2c096f6e2ebeb2ff20e29222abbd9ebc79e560a",
)
RAM = 36 * 2**30


def sessions(observations):
    """A monitor restart resets relative swap growth. Preserve failed starts too."""
    runs = []
    for row in observations:
        ensure(row["physical"] == RAM and row["pressure"] in (1, 2, 4))
        ensure(row["disk"] >= 10 * 2**30 and row["swap"] >= 0)
        if not runs or row["at"] - runs[-1][-1]["at"] > 10**10:
            runs.append([])
        if runs[-1]:
            ensure(row["at"] >= runs[-1][-1]["at"])
        runs[-1].append(row)
    summaries = []
    for records in runs:
        head, tail = records[0], records[-1]
        summaries.append(
            dict(
                checks=len(records),
                duration_ns=tail["at"] - head["at"],
                peak_pressure=max(x["pressure"] for x in records),
                critical=sum(x["pressure"] == 4 for x in records),
                warned=sum(x["pressure"] == 2 for x in records),
                min_disk=min(x["disk"] for x in records),
                min_unused=min(x["free"] for x in records),
                max_wired=max(x["wired"] for x in records),
                max_compressed=max(x["compressor"] for x in records),
                max_docker_rss=max(x["docker"] for x in records),
                max_vm_rss=max(x["vm"] for x in records),
                start_swap=head["swap"],
                end_swap=tail["swap"],
                max_swap_growth=max(x["swap_growth"] for x in records),
                new_swapout=tail["swapout"] - head["swapout"],
                max_interval=max(
                    (b["at"] - a["at"] for a, b in itertools.pairwise(records)),
                    default=0,
                ),
            )
        )
    return summaries


def monitor(path):
    with path.open("rb") as f:
        return sessions([json.loads(line) for line in f])


def measured(path):
    """Read only metering fields and statuses. No predicted text enters the report."""
    calls = []
    status = Counter()
    with path.open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            status[row["status"]] += 1
            if row["status"] != "ok" or row["reuse"]:
                continue
            ensure(0 < row["prompt"] + row["output"] <= 8192 and row["ns"] > 0)
            calls.append({k: row[k] for k in ("prompt", "output", "ns", "peak", "rss", "cpu")})
    ensure(calls)
    return dict(
        total=sum(status.values()),
        calls=len(calls),
        statuses=dict(sorted(status.items())),
        exact_reuse=status["ok"] - len(calls),
        **{k: distribution([x[k] for x in calls]) for k in calls[0]},
    )


def summarize(root, names):
    records = {}
    for job in names:
        folder = root / (job + "-reader")
        records[job] = dict(
            inputs=file_digest(root / (job + "-packets.jsonl")),
            observations=file_digest(folder / "memory.jsonl"),
            runs=monitor(folder / "memory.jsonl"),
            inference=measured(folder / "outputs.jsonl"),
        )
    return dict(
        model=REV,
        weights=SHARDS,
        physical=RAM,
        context=8192,
        temperature=0,
        concurrency=1,
        jobs=records,
    )


def projected_samples(
    cal, remaining_seconds, *, reserve_seconds, overhead=1.15, prefill_factor=1.0
):
    """Do not choose scaling sample size from accuracy or answer contents."""
    ensure(remaining_seconds > reserve_seconds >= 0 and overhead >= 1)
    fraction = cal["calls"] / cal["total"]
    avg = cal["ns"]["total"] / 1e9 / cal["calls"]
    # A prompt-only timing gain cannot accelerate decoding. Discount it
    # before sizing, and leave a separate execution margin.
    ensure(0 < prefill_factor <= 1)
    per_cell = 13 * 5 * 5 * avg * fraction * overhead * (0.2 + 0.8 * prefill_factor)
    cost = 13 * (16 + 32 + 64 + 128 + 256) / 48 * 52931130 / 24
    attempts = 13 * (16 + 32 + 64 + 128 + 256) / 48 * 473 / 24
    n = min(
        9,
        math.floor((remaining_seconds - reserve_seconds) / per_cell),
        math.floor(2850000000 / cost),
        math.floor(30000 / attempts),
    )
    return dict(
        n=n,
        average_seconds=avg,
        unique_fraction=fraction,
        projected_seconds=per_cell * n,
        projected_nano=round(n * cost),
        projected_attempts=math.ceil(n * attempts),
        remaining_seconds=remaining_seconds,
        reserve_seconds=reserve_seconds,
        safety_factor=overhead,
        prefill_factor=prefill_factor,
    )
