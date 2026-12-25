"""Offline economics of the disjoint LongBench full-context MLX panels.

No inference entry point. Read the frozen roster, source bindings, private metering,
and local outputs. Only derived numbers and public study fingerprints may leave scratch.
"""

import argparse
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

from research.provenance import DATA
from research.v05.grading import PARSER, functions, longbench_labels, union_ns
from research.v05.packets import by_number
from research.v05.public import (
    BOOTSTRAP,
    SCHEMA,
    context,
    digest,
    ensure,
    file_digest,
    jc,
    split,
    transcript,
)
from research.v05.resources import RAM, REV, SHARDS, sessions
from research.v05.statistics import (
    RESAMPLES,
    break_even,
    clustered,
    counts,
    distribution,
    interval,
    pairs,
)

SEED = 50591
ARMS = ("full", "bm25", "v05")
COUNTS = "724a3b0099e8d62aaad517ad27fc0961928a3de8611f0983b34e306fd4c03019"
FIRST = "8aa4f6ca11a961388629a071047c55a42ad0507a7bb2631df2b699d8aa46b4e3"
SECOND = "21f20b491285dda039e05e6599ad52cfbe44d3c3262e9d53df9de7598a79cb43"
PANELS = {16384: (8192, 15), 32768: (16384, 88)}
ROSTERS = {16384: FIRST, 32768: SECOND}


def lines(path):
    blob = path.read_bytes()
    ensure(blob.endswith(b"\n") or not blob)
    return list(map(json.loads, blob.splitlines()))


def eligibility(path):
    ensure(file_digest(path) == COUNTS)
    rows = json.loads(path.read_bytes())
    ensure([r["i"] for r in rows] == list(range(503)))
    ensure(all(r["full"] >= 50000 for r in rows if r["partial"]))
    exact = [r["full"] for r in rows if not r["partial"]]
    ensure(min(exact) > 8191)
    for r in rows:
        if r["full"] + 1 <= 32768:
            ensure(not r["partial"] and set(r["tokens"]) == set(ARMS))
            ensure(r["full"] == r["tokens"]["full"] == max(r["tokens"].values()))
    return rows


def assign(rows, window):
    lo, n = PANELS[window]
    selected = [r for r in rows if lo < r["full"] + 1 <= window]
    ensure(len(selected) == n)
    for r in selected:
        order = list(ARMS)
        random.Random(SEED + r["i"]).shuffle(order)
        for a in order:
            yield r["i"], a


def roster(root, window, folder):
    p = root / "qwen-fit"
    rows = eligibility(p / "counts.json")
    bindings = {}
    for t in ("lbcal_reader", "lbmain_reader"):
        # The public numeric record also independently binds selection volumes.
        m = json.loads((folder / (t + ".map")).read_bytes())
        ensure(file_digest(folder / (t + ".jsonl")) == m["job"]["sha"])
        for r in m["rows"]:
            k = r["i"], r["arm"]
            ensure(k not in bindings)
            bindings[k] = r
    schedule = list(assign(rows, window))
    identities = set()
    prompts = {}
    result = []
    for i, a in schedule:
        f = p / f"{i}-{a}.json"
        q = json.loads(f.read_bytes())
        ensure((i, a) == (q["i"], q["arm"]) and q["tokens"] == rows[i]["tokens"][a])
        ensure(0 < q["tokens"] < window and q["sha"] not in identities)
        identities.add(q["sha"])
        stdin, schema = q["user"].rsplit("\nInput schema:\n", 1)
        ensure(schema == SCHEMA.decode() and digest(stdin.encode()) == q["source"])
        b = bindings[i, a]
        ensure(rows[i]["before"] == b["before"] and b["cap"] == (None if a == "full" else 4096))
        if a != "full":
            ensure(b["status"] == "packed" and b["packet"] == q["source"] and b["after"] <= 4096)
        prompts[i, a] = q
        result.append([i, a, file_digest(f)])
    ensure(len({(q["system"], q["prefix"]) for q in prompts.values()}) == 1)
    ids = sorted({i for i, _ in schedule})
    for x in by_number(root, ids):
        i = x.number
        h = transcript(jc, tuple(split(x.context)))
        c = context(h, x.task, 10**10)
        full = c.render(c.groups)
        ensure(c.before == rows[i]["before"])
        ensure(digest(full.encode()) == prompts[i, "full"]["source"])
        for a in ("bm25", "v05"):
            ensure(bindings[i, a]["source"] == prompts[i, "full"]["source"])
            ensure(prompts[i, a]["user"].rsplit("\nInput schema:\n", 1)[0].endswith(c.tail))
    if window == 32768:
        other = roster_file(p, 16384)
        ensure(not {i for i, a, _ in other}.intersection(ids))
        old = {json.loads((p / f"{i}-{a}.json").read_bytes())["sha"] for i, a, _ in other}
        ensure(identities.isdisjoint(old))
    return result, rows, prompts, bindings


def roster_file(folder, window):
    path = folder / f"{window // 1024}k.json"
    ensure(file_digest(path) == ROSTERS[window])
    return json.loads(path.read_bytes())


def read_outputs(folder, queue, prompts):
    new = lines(folder / "begin.jsonl")
    done = lines(folder / "outputs.jsonl")
    expected = [(i, a) for i, a, _ in queue]
    ensure([(m["i"], m["arm"]) for m in new] == expected)
    ensure(len(set(expected)) == len(expected))
    observed = {}
    previous = 0
    fingerprints = set()
    for mark, r in zip(new, done, strict=True):
        key = r["i"], r["arm"]
        ensure((mark["i"], mark["arm"]) == key and key not in observed)
        ensure(r["status"] == "ok" and r["text"] in tuple("ABCD") and r["output"] == 1)
        ensure(previous <= mark["time"] == r["start"] < r["end"])
        ensure(r["end"] - r["start"] >= r["ns"] > 0)
        ensure(r["prompt"] == prompts[key]["tokens"] and r["template"] == prompts[key]["sha"])
        ensure(r["identity"] not in fingerprints)
        fingerprints.add(r["identity"])
        observed[key] = r
        previous = r["end"]
    return observed


def resources(folder, observed):
    samples = lines(folder / "memory.jsonl")
    loads = lines(folder / "loads.jsonl")
    ensure("released" in loads[-1] and all("ready" in x for x in loads[:-1]))
    # Session boundaries are distinct attempts separated by >10 seconds without a monitor.
    runs = sessions(samples)
    boot = sum(r["ready"] - r["start"] for r in loads[:-1])
    measured = sum(r["duration_ns"] for r in runs)
    span = samples[-1]["at"] - samples[0]["at"]
    host = sum(r["end"] - r["start"] for r in observed.values())
    active = sum(r["ns"] for r in observed.values())
    ensure(span >= measured >= boot + host and host >= active)
    return dict(
        runs=runs,
        ready_loads=len(loads) - 1,
        starts=[x["previous"] for x in loads[:-1]],
        monitor_ns=measured,
        span_ns=span,
        gap_ns=span - measured,
        setup_ready_ns=boot,
        host_ns=host,
        engine_ns=active,
        remaining_ns=measured - boot - host,
        observation_sha256=file_digest(folder / "memory.jsonl"),
    )


def extract(root, window, jobs):
    p = root / "qwen-fit"
    name = f"{window // 1024}k"
    folder = p / name
    queue, rows, prompts, bindings = roster(root, window, jobs)
    ensure(roster_file(p, window) == queue)
    durations = read_outputs(folder, queue, prompts)
    resource = resources(folder, durations)
    labels = longbench_labels(root / "longbench.json")
    (parse,) = functions(root / "longbench/pred.py", PARSER, "extract_answer")
    base = json.loads((DATA / "v05-lb4096.json").read_bytes())["items"]
    records = json.loads((jobs / "receipts.json").read_bytes())
    items = []
    for i in sorted({i for i, _, _ in queue}):
        gold, d, length, h = labels[i]
        row = rows[i]
        ensure((row["d"], row["l"], row["h"]) == (d, length, h))
        item = dict(i=i, d=d, l=length, h=h, arms={})
        for a in ARMS:
            r = durations[i, a]
            orig = base[i]["arms"][a]
            source = bindings[i, a]
            scores = [records[k] for k in source["scores"]]
            ensure(all(s["status"] == "ok" and s["kind"] == "score" for s in scores))
            ensure(sum(s["cost"] for s in scores) == orig["score_nano"])
            ensure(len(scores) == orig["score_requests"])
            ensure(sum(s["input"] for s in scores) == orig["score_input"])
            network = union_ns(scores)
            elapsed = max((s["end_ns"] for s in scores), default=0) - min(
                (s["end_ns"] - s["ns"] for s in scores), default=0
            )
            ensure(elapsed >= network)
            pack = source.get("plan_wall", 0) + source.get("pack_wall", 0)
            answer = parse(f"The correct answer is ({r['text']})")
            ensure(answer == r["text"])
            host = r["end"] - r["start"]
            item["arms"][a] = dict(
                earned=int(answer == gold),
                possible=1,
                status="graded",
                score_requests=orig["score_requests"],
                score_nano=orig["score_nano"],
                score_input=orig["score_input"],
                score_output=orig["score_output"],
                local_score=orig["local_score"],
                held_nano=0,
                reader_nano=0,
                reader_input=r["prompt"],
                reader_local_out=r["output"],
                reader_wall_ns=host,
                engine_ns=r["ns"],
                reader_cpu_ns=r["cpu"],
                cpu_ns=r["cpu"] + orig["cpu_ns"],
                rss=r["rss"],
                mlx_peak=r["peak"],
                pack_ns=pack,
                active_ns=network,
                network_span_ns=elapsed,
                wall_ns=host + pack + elapsed,
                before=orig["before"],
                after=orig["before"] if a == "full" else orig["after"],
            )
        items.append(item)
    return dict(
        window=window,
        seed=SEED,
        model=REV,
        weights=list(SHARDS),
        bytes=RAM,
        counts_sha256=COUNTS,
        schedule_sha256=file_digest(p / (name + ".json")),
        exact=sum(not r["partial"] for r in rows),
        min_prompt=min(r["full"] for r in rows),
        fits_8192=sum(r["full"] < 8192 for r in rows),
        fit_counts={str(c): sum(r["full"] < c for r in rows) for c in (16384, 24576, 32768)},
        concurrency=1,
        temperature=0,
        output_limit=1,
        reuse=0,
        fetches=0,
        extra_api_nano=0,
        resources=resource,
        items=items,
    )


def crossover(a, b, ns_a, ns_b):
    """Hypothetical dollars per occupied host-hour. Keep hardware and behavior fixed."""
    x = a["accepted"]
    y = b["accepted"]
    if not x or not y:
        return dict(direction="undefined", price=None)
    fixed = y * a["total_nano"] - x * b["total_nano"]
    saved = x * ns_b - y * ns_a
    if not saved:
        return dict(direction="all" if fixed <= 0 else "none", price=None)
    threshold = fixed * 3600 / saved
    if threshold < 0:
        return dict(direction="all" if saved > 0 else "none", price=None)
    return dict(direction="minimum" if saved > 0 else "maximum", price=threshold)


def time_sensitivity(items, left, right, field, overhead, n):
    """Paired host-time savings only. A draw without an acceptance is undefined."""
    groups = defaultdict(list)
    for item in items:
        a, b = (item["arms"][k] for k in (left, right))
        groups[item[field]].append(
            (
                a["wall_ns"] + overhead,
                b["wall_ns"] + overhead,
                a["earned"],
                b["earned"],
            )
        )

    def totals(rows):
        # Shared load time introduces fractional nanoseconds. Use the same
        # compensated summation on Python 3.11 and later for both reductions.
        x, y, a, b = zip(*rows, strict=True)
        return math.fsum(x), math.fsum(y), sum(a), sum(b)

    buckets = [totals(groups[k]) for k in sorted(groups)]
    randomizer = random.Random(BOOTSTRAP)
    elapsed = []
    successful = []
    for _ in range(n):
        sample = randomizer.choices(buckets, k=len(buckets))
        x, y, a, b = totals(sample)
        elapsed.append(1 - x / y)
        if a and b:
            successful.append(1 - x * b / (y * a))
    return dict(
        groups=len(buckets),
        repetitions=n,
        time_ci=interval(elapsed, 3),
        no_ratio=n - len(successful),
        conditional_per_success_ci=interval(successful, 3),
    )


def summary(data, *, n=RESAMPLES):
    window = data["window"]
    lo, size = PANELS[window]
    ensure(data["model"] == REV and tuple(data["weights"]) == SHARDS and data["bytes"] == RAM)
    ensure(data["extra_api_nano"] == data["temperature"] == data["fetches"] == data["reuse"] == 0)
    ensure(data["output_limit"] == data["concurrency"] == 1 and data["seed"] == SEED)
    ensure(
        data["counts_sha256"] == COUNTS and data["fits_8192"] == 0 and data["min_prompt"] == 11033
    )
    ensure(data["schedule_sha256"] == ROSTERS[window])
    items = data["items"]
    ensure(len(items) == size and len({r["i"] for r in items}) == size)
    for item in items:
        cells = item["arms"]
        ensure(set(cells) == set(ARMS))
        full = cells["full"]
        ensure(lo < full["reader_input"] + 1 <= window)
        ensure(len({x["before"] for x in cells.values()}) == 1)
        for arm, x in cells.items():
            ensure(x["status"] == "graded" and x["earned"] in (0, 1) and x["possible"] == 1)
            ensure(0 < x["reader_input"] < window and x["reader_local_out"] == 1)
            ensure(x["after"] == x["before"] if arm == "full" else 0 < x["after"] <= 4096)
            ensure(x["score_nano"] == 21 * x["score_input"])
            ensure((arm == "v05") == bool(x["score_requests"]) == bool(x["score_nano"]))
            ensure(x["reader_nano"] == x["held_nano"] == 0)
            ensure(x["network_span_ns"] >= x["active_ns"] >= 0)
            ensure(x["wall_ns"] == x["reader_wall_ns"] + x["pack_ns"] + x["network_span_ns"])
            ensure(x["reader_wall_ns"] >= x["engine_ns"] > 0)
    resources = data["resources"]
    ensure(resources["monitor_ns"] == sum(x["duration_ns"] for x in resources["runs"]))
    ensure(resources["monitor_ns"] + resources["gap_ns"] == resources["span_ns"])
    ensure(
        resources["setup_ready_ns"] + resources["host_ns"] + resources["remaining_ns"]
        == resources["monitor_ns"]
    )
    ensure(all(r["min_disk"] >= 10 * 2**30 for r in resources["runs"]))
    ensure(resources["starts"][0] == 0 and len(resources["starts"]) == resources["ready_loads"])
    # Each arm has the same assignment count. Split shared preparation equally.
    setup = (resources["monitor_ns"] - resources["host_ns"]) / len(ARMS)
    arms = counts(items, ARMS)
    for a, arm in arms.items():
        cells = [item["arms"][a] for item in items]
        for k in ("engine_ns", "pack_ns", "network_span_ns", "reader_cpu_ns", "mlx_peak"):
            arm[k] = distribution([x[k] for x in cells])
        direct = arm["reader_wall_ns"]["total"]
        cold = arm["wall_ns"]["total"]
        arm["scenarios"] = dict(
            reader=direct,
            ready=cold,
            metered=cold + setup,
            block=cold + setup + resources["gap_ns"] / len(ARMS),
        )
    ensure(sum(v["engine_ns"]["total"] for v in arms.values()) == resources["engine_ns"])
    ensure(sum(v["reader_wall_ns"]["total"] for v in arms.values()) == resources["host_ns"])
    results = {}
    for left, right in (("v05", "full"), ("bm25", "full"), ("v05", "bm25")):
        a, b = arms[left], arms[right]
        p = pairs(items, left, right)
        p["domain"] = clustered(items, left, right, "d", 3, n)
        p["item"] = clustered(items, left, right, "i", 3, n)
        p["metered_sensitivity"] = {
            name: time_sensitivity(items, left, right, field, setup / size, n)
            for name, field in (("domain", "d"), ("item", "i"))
        }
        p["per_million"] = break_even(a, b)
        p["hourly"] = {}
        for k, x in a["scenarios"].items():
            y = b["scenarios"][k]
            p["hourly"][k] = dict(
                **crossover(a, b, x, y),
                saved_fraction=1 - x / y,
                per_success_saved=1 - x * b["accepted"] / (y * a["accepted"])
                if a["accepted"] and b["accepted"]
                else None,
            )
        p["saved_tokens"] = b["reader_input"]["total"] - a["reader_input"]["total"]
        p["saved_fraction"] = p["saved_tokens"] / b["reader_input"]["total"]
        results[left + "_" + right] = p
    return dict(
        arms=arms,
        comparisons=results,
        domains=dict(sorted(Counter(str(x["d"]) for x in items).items())),
    )


def verify(folder, window):
    tag = f"v05-qwen-{window // 1024}k"
    path = folder / f"{tag}.json"
    raw = json.loads(path.read_bytes())
    analysis = json.loads((folder / f"{tag}-analysis.json").read_bytes())
    ensure(raw["window"] == window and analysis.pop("source") == file_digest(path))
    ensure(analysis == summary(raw))
    return analysis


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("window", type=int, choices=PANELS)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--observations", type=Path)
    args = cli.parse_args()
    if args.scratch:
        ensure(args.observations is not None)
        study = extract(args.scratch, args.window, args.observations)
        result = summary(study)
        label = f"v05-qwen-{args.window // 1024}k"
        raw = json.dumps(study, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
        with (args.folder / f"{label}.json").open("x") as f:
            f.write(raw)
        with (args.folder / f"{label}-analysis.json").open("x") as f:
            f.write(
                json.dumps(
                    dict(source=digest(raw.encode()), **result),
                    separators=(",", ":"),
                    allow_nan=False,
                    sort_keys=True,
                )
                + "\n"
            )
    checked = verify(args.folder, args.window)
    print(args.window, [(k, r["accepted"], r["assigned"]) for k, r in checked["arms"].items()])
