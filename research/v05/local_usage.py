"""Check a closed RULER reader run and reduce its private timing records offline."""

import argparse
import ast
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

from research.v05.fit import lines
from research.v05.public import SCHEMA, digest, ensure, file_digest, ordered
from research.v05.resources import summarize
from research.v05.ruler import FAMILIES, assignments
from research.v05.statistics import distribution

WORKER = "68ae0ec6dd2e3091ee816075fc30d6def91370d3fee0faf853823885866c99e6"
PACKETS = "09bb2209558d1eeda8213fcad2dc1c313643a3563235aadf378ab93985a2a1ce"
COUNTER = "c5d5de089e35a66e9e746f1434cde09f460dcd0a273326b829cb4a3d1cdcf72d"


def settings(path):
    ensure(file_digest(path) == WORKER)
    found = {}
    for node in ast.parse(path.read_bytes()).body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("FAMILY", "SYSTEM"):
                ensure(name not in found)
                found[name] = ast.literal_eval(node.value)
    ensure(len(found["FAMILY"]) == len(FAMILIES) and isinstance(found["SYSTEM"], str))
    return found["SYSTEM"], found["FAMILY"]


def periods(timing):
    """Do not drop unsuccessful loads, in-session interruptions or between-process gaps."""
    ensure(timing and all(a["ns"] <= b["ns"] for a, b in pairwise(timing)))
    state = None
    intervals = []
    for row in timing:
        event = row["event"]
        if event == "start":
            ensure(state is None)
            state = dict(start=row["ns"], ready=None)
        elif event == "ready":
            ensure(state is not None and state["ready"] is None)
            state["ready"] = row["ns"]
        else:
            ensure(event == "end" and state is not None and row["ns"] > state["start"])
            ready = state["ready"]
            if row["closed"]:
                ensure(ready is not None)
            intervals.append(
                dict(
                    wall_ns=row["ns"] - state["start"],
                    load_ns=(ready or row["ns"]) - state["start"],
                    ready=ready is not None,
                    closed=row["closed"],
                    cpu_ns=row["cpu_ns"],
                    peak_rss=row["peak_rss"],
                )
            )
            state = None
    ensure(state is None and intervals[-1]["closed"] and sum(r["closed"] for r in intervals) == 1)
    wall = sum(r["wall_ns"] for r in intervals)
    return dict(
        runs=intervals,
        wall_ns=wall,
        gaps_ns=timing[-1]["ns"] - timing[0]["ns"] - wall,
        setup_ns=sum(r["load_ns"] for r in intervals),
        cpu_ns=sum(r["cpu_ns"] for r in intervals),
        peak_rss=max(r["peak_rss"] for r in intervals),
    )


def bindings(packets, records, starts, native, settings, expected):
    system, limits = settings
    pending = iter(starts)
    used = {}
    seen = set()
    durations = []
    assignments_by_status = Counter()
    last = 0
    for row, result, case in zip(packets, records, expected, strict=True):
        i, a, d, _length = case
        ensure((row["i"], row["arm"], row["d"], row["l"]) == case)
        ensure((i, a) == (result["i"], result["arm"]) and (i, a) not in seen)
        seen.add((i, a))
        status = result["status"]
        assignments_by_status[status] += 1
        if row["status"] != "packed":
            ensure(status == row["status"] and "input_sha" not in result)
            continue
        ensure(row["after"] <= 4096 and digest(row["stdin"].encode()) == row["packet"])
        ensure(row["schema"] == SCHEMA.decode())
        limit = limits[d]
        question = row["stdin"] + "\nInput schema:\n" + row["schema"]
        h = digest(json.dumps([system, question, limit], separators=(",", ":")).encode())
        ensure(result["input_sha"] == h and status in ("ok", "interrupted", "context_overflow"))
        if h in used:
            ensure(result == {**used[h], "i": i, "arm": a, "reuse": True})
            continue
        mark = next(pending, None)
        ensure(mark is not None and not result["reuse"])
        ensure((mark["i"], mark["arm"], mark["input_sha"]) == (i, a, h))
        ensure(mark["started_ns"] >= last)
        used[h] = result
        last = mark["started_ns"]
        metering = native[h]
        ensure(metering["limit"] == limit)
        if status == "interrupted":
            continue
        ensure(
            result["prompt"] == metering["prompt"] and result["identity"] == metering["identity"]
        )
        ensure(result["started_ns"] == last < result["ended_ns"])
        last = result["ended_ns"]
        if status == "context_overflow":
            ensure(result["prompt"] + limit > 8192)
            continue
        ensure(0 < result["output"] <= limit and 0 < result["prompt"] <= 8192 - limit)
        duration = last - mark["started_ns"]
        ensure(0 < result["ns"] <= duration)
        durations.append(duration)
    ensure(next(pending, None) is None and used.keys() == native.keys())
    ensure(len({r["identity"] for r in native.values()}) == len(native))
    return dict(
        assignments=len(seen),
        states=dict(assignments_by_status),
        unique=len(used),
        executed=distribution(durations),
        distinct_status=dict(Counter(v["status"] for v in used.values())),
        peak_including_allowance=max(r["prompt"] + r["limit"] for r in native.values()),
        planned_input=sum(r["prompt"] for r in native.values()),
    )


def measure(root, tag, series, n):
    folder = root / (tag + "-reader")
    packet = root / (tag + "-packets.jsonl")
    counter = root / (tag + "-counts.json")
    if series == "main":
        ensure(file_digest(packet) == PACKETS and file_digest(counter) == COUNTER)
    opts = settings(root / "run_local_metered.py")
    schedule = [
        (i, a, FAMILIES.index(f), length)
        for i, length, f, _ in assignments(series, n)
        for a in ordered(i)
    ]
    native = json.loads(counter.read_bytes())
    prior = {r["input_sha"] for r in lines(root / "rcal-reader/started.jsonl")}
    ensure(prior.isdisjoint(native))
    checked = bindings(
        lines(packet),
        lines(folder / "outputs.jsonl"),
        lines(folder / "started.jsonl"),
        native,
        opts,
        schedule,
    )
    times = periods(lines(folder / "times.jsonl"))
    stats = summarize(root, [tag])
    job = stats["jobs"][tag]
    inference = job["inference"]
    ensure(inference["statuses"] == checked["states"])
    ensure(inference["calls"] == checked["distinct_status"]["ok"])
    overhead = times["wall_ns"] - times["setup_ns"] - checked["executed"]["total"]
    ensure(overhead >= 0)
    job.update(
        checks=checked,
        clock=times,
        other_ns=overhead,
        counter=file_digest(counter),
        controller=WORKER,
        profile=file_digest(root / "health.py"),
    )
    return stats


def verify(record, study, tag):
    job = record["jobs"][tag]
    checked = job["checks"]
    times = job["clock"]
    inference = job["inference"]
    ensure(checked["assignments"] == study["assigned"] * 5 == inference["total"])
    ensure(checked["states"] == inference["statuses"])
    ensure(sum(checked["distinct_status"].values()) == checked["unique"])
    ensure(times["wall_ns"] == times["setup_ns"] + checked["executed"]["total"] + job["other_ns"])
    ensure(times["gaps_ns"] >= 0 and job["other_ns"] >= 0)
    ensure(inference["calls"] == study["local"]["calls"])
    for k in ("prompt", "output", "ns", "cpu"):
        ensure(inference[k]["total"] == study["local"][k])
    for k in ("peak", "rss"):
        ensure(inference[k]["peak"] == study["local"][k])
    cells = [cell for r in study["items"] for cell in r["arms"].values()]
    ensure(sum(c.get("local_reuse", 0) for c in cells) == inference["exact_reuse"])
    ensure(
        sum(c["reader_input"] for c in cells if not c.get("local_reuse"))
        == study["local"]["prompt"]
    )
    if tag == "rmain":
        ensure(job["inputs"] == PACKETS and job["counter"] == COUNTER)
        ensure(checked["unique"] == 1126 and checked["assignments"] == 1300)
        ensure(checked["states"]["score_unavailable"] == 23 and checked["planned_input"] == 4545126)
    return job


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scratch", type=Path)
    cli.add_argument("directory", type=Path)
    cli.add_argument("tag")
    cli.add_argument("series")
    cli.add_argument("n", type=int)
    a = cli.parse_args()
    report = measure(a.scratch, a.tag, a.series, a.n)
    study = json.loads((a.directory / f"v05-ruler-{a.series}.json").read_bytes())
    verify(report, study, a.tag)
    with (a.directory / f"v05-mlx-{a.series}.json").open("x") as dest:
        dest.write(json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n")
