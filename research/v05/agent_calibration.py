"""Offline reduction of the frozen agent calibration. No container, model or grader execution."""

import argparse
import json
from collections import Counter
from pathlib import Path

from research.v05.public import ensure, file_digest
from research.v05.resources import REV, SHARDS, monitor
from research.v05.statistics import distribution

ORDER = "fefacbb913474d796b19d8c7edf0de13f1f0637178160e6d4914ea05cae86966"
IMAGES = "e6515595893fc5754180710a9dd5ebc2abdfb8fb196d3e7a3dfb9a8878ebb536"
CONTROLLER = "eba3d93de8e811ac2dc17ca7a557824ff5a8f751e1edb000cbb6ceba80faefc1"
SWE = (0, 1, 2, 3, 4, 6, 13, 14, 18, 20)
TERMINAL = (0, 1, 7, 9, 10)
EXPECTED = [("swe", i) for i in SWE] + [("tb", i) for i in TERMINAL]
MISSING = {
    "disk",
    "image",
    "memory",
    "timeout",
    "initial_state",
    "grader",
    "environment",
    "container",
    "format",
    "interrupted",
    "runtime",
    "safety",
}
CLOSED = {"submitted", "deadline", "step_limit", "context_overflow"}


def events(path):
    if not path.is_file():
        return []
    raw = path.read_bytes()
    ensure(not raw or raw.endswith(b"\n"))
    return list(map(json.loads, raw.splitlines()))


def usage(work, metrics):
    starts = events(work / "decisions.jsonl")
    observed = events(work / "answers.jsonl")
    turns = events(work / "turns.jsonl")
    ensure(len({x["input_sha"] for x in starts}) == len(starts) <= 18)
    ensure(len(turns) <= len(observed) <= len(starts))
    for start, result in zip(starts[: len(observed)], observed, strict=True):
        ensure(start["at"] == result["start"] < result["end"])
        ensure(result["status"] in ("context_overflow", "ok"))
        if result["status"] == "ok":
            ensure(0 < result["prompt"] <= 8192 - 1536 and 0 < result["output"] <= 1536)
    for i, (turn, r) in enumerate(zip(turns, observed[: len(turns)], strict=True)):
        ensure(turn["n"] == i and turn["policy"] == "suffix" and turn["after"] <= 4096)
        ensure(
            turn["request"] == r["identity"]
            and turn["prompt"] == r["prompt"]
            and turn["tokens"] == r["output"]
        )
    valid = [r for r in observed if r["status"] == "ok"]
    measures = events(metrics / "events.jsonl")
    ensure(len(measures) % 2 == 0)
    timing = {}
    for a, b in zip(measures[::2], measures[1::2], strict=True):
        ensure((a["event"], b["event"]) == ("start", "end"))
        ensure(a["act"] == b["act"] and a["at"] <= b["at"])
        ensure(min(a["disk"], b["disk"]) >= 10 * 2**30)
        if a["act"] == "release":
            continue
        row = timing.setdefault(a["act"], dict(attempts=0, elapsed_ns=0, cpu_ns=0, peak_rss=0))
        row["attempts"] += 1
        row["elapsed_ns"] += b["at"] - a["at"]
        row["cpu_ns"] += b["cpu_ns"]
        row["peak_rss"] = max(row["peak_rss"], b["peak"])
    logs = metrics / "memory.jsonl"
    actions = events(work / "history.jsonl")
    steps = [r for r in turns if r["action"] != "finish"]
    ensure(len(actions) <= len(steps))
    run_text = [
        x["tool"]
        for x, t in zip(actions, steps[: len(actions)], strict=True)
        if t["action"] == "run"
    ]
    blocked = [x for x in actions if x["result"].startswith("Exit status 1\nCommand unavailable.")]
    # A literal exclusion can match the frozen path guard. Count this separately from access.
    commands = [json.loads(x["tool"])["input"] for x in blocked]
    excluded = sum(
        any(pattern in cmd for pattern in ('grep -v "/tests/"', "grep -v '/tests/'"))
        for cmd in commands
    )
    return dict(
        starts=len(starts),
        responses=len(observed),
        generations=len(valid),
        turns=len(turns),
        trigger=sum(x["before"] > 4096 for x in turns),
        fetches=sum(t["action"] == "fetch" for t in turns),
        actions=dict(sorted(Counter(t["action"] for t in turns).items())),
        command_repetitions=len(run_text) - len(set(run_text)),
        denied_or_invalid=len(blocked),
        filtered_git_history=sum("git log" in x["tool"] for x in blocked),
        filtered_test_exclusion=excluded,
        prompt=sum(r["prompt"] for r in valid),
        output=sum(r["output"] for r in valid),
        model_ns=sum(r["ns"] for r in valid),
        model_cpu_ns=sum(r["cpu"] for r in valid),
        peak=max((r["peak"] for r in valid), default=0),
        rss=max((r["rss"] for r in valid), default=0),
        timing=timing,
        elapsed_ns=sum(m["elapsed_ns"] for m in timing.values()),
        process_cpu_ns=sum(m["cpu_ns"] for m in timing.values()),
        memory=monitor(logs) if logs.exists() else [],
        tool_ns=sum(t.get("tool_ns", 0) for t in turns),
        observed_bytes=sum(t.get("bytes", 0) for t in turns),
    )


def record(root, index, assignment):
    work = root / "cal-agent" / str(index)
    metrics = root / "cal-metrics" / str(index)
    suite, ordinal = EXPECTED[index]
    ensure((assignment["i"], assignment["suite"], assignment["ordinal"]) == (index, suite, ordinal))
    used = usage(work, metrics)
    start = events(work / "start.jsonl")
    ensure(len(start) <= 1 and (not used["starts"] or start))
    if start:
        ensure(
            start[0]["issue"] == assignment["task"]
            and start[0]["ordinal"] == ordinal
            and start[0]["policy"] == "suffix"
        )
    row = dict(i=index, suite=suite, ordinal=ordinal, seconds_limit=assignment["deadline"], **used)
    missed = work / "missing.json"
    score = work / "score.json"
    ensure(missed.is_file() != score.is_file())
    if missed.is_file():
        fault = json.loads(missed.read_bytes())
        label = fault["reason"]
        ensure(label in MISSING)
        row.update(missing=1, status=label, accepted=0, failed_phase=fault["phase"])
        if not (work / "closed.json").is_file():
            return row
    closed = json.loads((work / "closed.json").read_bytes())
    ensure((closed["suite"], closed["ordinal"]) == (suite, ordinal))
    ensure(
        start
        and closed["sha256"] == file_digest(work / "submission")
        and closed["bytes"] == (work / "submission").stat().st_size
    )
    ensure(closed["status"] in CLOSED and used["starts"] == used["responses"])
    ensure(used["turns"] == used["generations"] == closed["turns"])
    for dest, origin in (
        ("trigger", "trigger"),
        ("prompt", "prompt"),
        ("output", "generation"),
        ("fetches", "fetches"),
        ("model_ns", "model_ns"),
        ("model_cpu_ns", "cpu_ns"),
    ):
        ensure(used[dest] == closed[origin])
    row.update(
        stop=closed["status"],
        commands=closed["commands"],
        failed_commands=closed["failed_commands"],
        format_errors=closed["format_errors"],
        changed=closed["changed_files"],
        submission_bytes=closed["bytes"],
        agent_ns=round(closed["wall_seconds"] * 1e9),
    )
    if missed.is_file():
        return row
    result = json.loads(score.read_bytes())
    ensure((result["suite"], result["ordinal"]) == (suite, ordinal))
    ensure(type(result["accepted"]) is bool and type(result["official"]) is bool)
    if suite == "swe":
        detail = {
            k: result[k]
            for k in (
                "patch_applied",
                "expected_failures",
                "fail_observed",
                "pass_observed",
                "accepted_f2p",
                "accepted_p2p",
            )
        }
        ensure(result["expected_failures"] > 0)
        if result["accepted"]:
            ensure(
                result["patch_applied"] and result["accepted_f2p"] == result["expected_failures"]
            )
    else:
        detail = {k: result[k] for k in ("tests", "passed", "failed")}
        ensure(
            result["tests"] > 0
            and (not result["accepted"] or (result["passed"] and not result["failed"]))
        )
    return dict(
        row,
        missing=0,
        status=closed["status"],
        verifier_ns=round(result["seconds"] * 1e9),
        grading=detail,
        official=int(result["official"]),
        accepted=int(
            result["accepted"]
            and result["official"]
            and closed["changed_files"] > 0
            and used["generations"] > 0
        ),
    )


def decision(rows):
    ensure([(r["suite"], r["ordinal"]) for r in rows] == EXPECTED)
    for i, r in enumerate(rows):
        ensure(r["i"] == i and r["accepted"] in (0, 1) and r["missing"] in (0, 1))
        if r["missing"]:
            ensure(not r["accepted"] and r["status"] in MISSING)
        else:
            ensure(r["status"] in CLOSED)
            if r["accepted"]:
                ensure(r["official"] == 1 and r["changed"] > 0 and r["generations"] > 0)
    out = {}
    for name, threshold in [("swe", 2), ("tb", 1)]:
        group = [x for x in rows if x["suite"] == name]
        successes = sum(x["accepted"] for x in group)
        missing = sum(x["missing"] for x in group)
        n = len(group)
        out[name] = dict(
            assigned=n,
            accepted=successes,
            missing=missing,
            threshold=threshold,
            passed=successes >= threshold,
            bounds=[successes / n, (successes + missing) / n],
            trigger_tasks=sum((x.get("trigger") or 0) > 0 for x in group),
            outcomes=dict(sorted(Counter(x["status"] for x in group).items())),
            metrics={
                k: distribution([r[k] for r in group if k in r])
                for k in (
                    "elapsed_ns",
                    "process_cpu_ns",
                    "command_repetitions",
                    "denied_or_invalid",
                    "filtered_git_history",
                    "filtered_test_exclusion",
                    "turns",
                    "trigger",
                    "fetches",
                    "prompt",
                    "output",
                    "model_ns",
                    "model_cpu_ns",
                    "agent_ns",
                    "verifier_ns",
                    "tool_ns",
                    "peak",
                    "rss",
                    "commands",
                    "failed_commands",
                    "observed_bytes",
                    "format_errors",
                    "changed",
                )
            },
        )
    return dict(suites=out, rollover=not all(s["passed"] for s in out.values()))


def reduce(root):
    order = root / "calibration-order.json"
    ensure(file_digest(order) == ORDER and file_digest(root / "image-pins.json") == IMAGES)
    ensure(file_digest(root / "calibration_control.py") == CONTROLLER)
    data = json.loads(order.read_bytes())
    rows = [record(root, i, r) for i, r in enumerate(data)]
    return dict(
        order=ORDER,
        images=IMAGES,
        operator=CONTROLLER,
        model=REV,
        weights=list(SHARDS),
        policy="suffix",
        cap=4096,
        context=8192,
        temperature=0,
        external_nano=0,
        items=rows,
        **decision(rows),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scratch", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    measured = reduce(args.scratch)
    with args.destination.open("x") as f:
        f.write(json.dumps(measured, allow_nan=False, indent=2, sort_keys=True) + "\n")
    print({name: row["accepted"] for name, row in measured["suites"].items()})
