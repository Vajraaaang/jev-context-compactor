"""Post hoc v0.6.1 experiment for an explicitly declared single-assignment format.

An integrity veto after packing. It cannot score, choose or retrieve evidence.
No heuristic use on free text. Ambiguity never produces an acceptance.
"""

import json
import re
import time
from collections import Counter
from pathlib import Path

from research.provenance import DATA
from research.v05.public import digest, ensure, file_digest
from research.v05.statistics import distribution
from research.v06.perturb import EDITS, sources

VERSION = "0.6.1-records"
NAME = r"[A-Z]{5}"
EQUATION = re.compile(rf"VAR ({NAME}) = (?:VAR ({NAME})|([0-9]{{1,12}}))")
NOTE = re.compile(r"One of the special magic numbers for [^:\r\n]+ is: [0-9]{1,12}\.")


def consistency(text, target):
    """The host declares the entire input to have this grammar and single-assignment semantics."""
    if not re.fullmatch(NAME, target):
        return "unknown"
    names = {}
    for line in text.splitlines():
        if NOTE.fullmatch(line):
            continue
        m = EQUATION.fullmatch(line)
        if not m:
            return "unknown"
        key, ref, num = m.groups()
        value = (ref, int(num) if num is not None else None)
        if key in names and names[key] != value:
            return "conflict"
        names[key] = value
    visited = set()
    while target is not None:
        if target in visited:
            return "cycle"
        if target not in names:
            return "missing"
        visited.add(target)
        target, _ = names[target]
    return "consistent"


def inspect(packet, target):
    # No omitted, excerpted or untrustedly reordered bytes may be bridged.
    if packet.incomplete or len(packet.references) != 2:
        return "unknown"
    rows = [json.loads(line) for line in packet.stdin.splitlines()[1:-1]]
    if len(rows) != 4 or any(
        x.get("role") != role for x, role in zip(rows, ("call", "result") * 2, strict=True)
    ):
        return "unknown"
    for n in range(2):
        call, reply = rows[2 * n : 2 * n + 2]
        if (call.get("id"), reply.get("id"), reply.get("call_id")) != (
            f"c{n}",
            f"r{n}",
            f"c{n}",
        ) or "text" not in reply:
            return "unknown"
        ref = packet.references[n]
        raw = reply["text"].encode()
        if ref.id != reply["id"] or ref.ranges != ((0, len(raw)),) or digest(raw) != ref.source:
            return "unknown"
    text = rows[1]["text"] + rows[3]["text"]
    return consistency(text, target)


def collect(root):
    prior = DATA / "v06-perturb.json"
    original = json.loads(prior.read_bytes())
    index = {(x["i"], x["edit"]): x for x in original["items"]}
    data = []
    for item in sources(root):
        if item.family != "link":
            continue
        m = re.match(rf"What number is assigned to VAR ({NAME})\?", item.task)
        ensure(m)
        for edit in EDITS:
            p = item.view(edit)
            wall = time.perf_counter_ns()
            cpu = time.process_time_ns()
            result = inspect(p, m[1])
            cpu = time.process_time_ns() - cpu
            elapsed = time.perf_counter_ns() - wall
            r = index[item.ordinal, edit]
            ensure(r["after"] == p.after)
            data.append(
                dict(i=item.ordinal, edit=edit, state=result, cpu_ns=cpu, elapsed_ns=elapsed)
            )
    return dict(version=VERSION, source=file_digest(prior), items=data, additional_nano=0)


def summary(data, folder=DATA):
    path = folder / "v06-perturb.json"
    ensure(
        data["source"] == file_digest(path)
        and data["version"] == VERSION
        and data["additional_nano"] == 0
    )
    source = [x for x in json.loads(path.read_bytes())["items"] if x["required"] == "link"]
    ensure(len(source) == len(data["items"]) == 56)
    results = {}
    for key in ("direct", "semantic", "structured"):
        releases = right = unsupported = withheld = nano = 0
        for x, t in zip(source, data["items"], strict=True):
            ensure((x["i"], x["edit"]) == (t["i"], t["edit"]))
            if key == "semantic":
                nano += x["aux_nano"]
            accept = {
                "direct": True,
                "semantic": x["state"] == "estimated_supported",
                "structured": t["state"] == "consistent",
            }[key]
            if not accept:
                withheld += x["correct"]
                continue
            releases += 1
            right += x["correct"]
            unsupported += not x["answerable"]
            nano += x["reader_nano"]
        results[key] = dict(
            releases=releases,
            correct=right,
            unsupported=unsupported,
            lost_correct=withheld,
            nano=nano,
            per_correct=nano / right / 1e9 if right else None,
        )
    return dict(
        methods=results,
        states=dict(Counter(r["state"] for r in data["items"])),
        cost={k: distribution([r[k] for r in data["items"]]) for k in ("cpu_ns", "elapsed_ns")},
    )


if __name__ == "__main__":
    import sys

    data = collect(Path(sys.argv[1]))
    data["summary"] = summary(data)
    with Path(sys.argv[2]).open("x") as f:
        f.write(json.dumps(data, separators=(",", ":"), sort_keys=True) + "\n")
    print(data["summary"])
