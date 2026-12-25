"""Exhaustive local V9 range check against independently decoded Jev manifests."""

import hashlib
import json
from collections import defaultdict
from itertools import product
from pathlib import Path

from jev_compactor import Block, EvidenceError, Transcript, count_tokens
from research.legacy import plan

from .measure import fingerprint
from .provenance import DATA, ROOT

PROTOCOL = DATA / "jev-preflight-v9-plan.json"
CAPS = (512, 896, 1600)
TASKS = ("Check service status.", "Review the earlier diagnostic.")
FAMILIES = {
    "same": ("left", "left"),
    "parallel": ("left", "right"),
    "separate": ("left", "status"),
    "protected": ("rule", "right"),
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(separator):
    def records(tag, n):
        return "".join(f"{tag}:{i:03d} ok=1".ljust(15) + separator for i in range(n))

    return Transcript(
        [
            Block(
                "rule",
                "Read only. Escalate all changes before taking any action. " * 2,
                pinned=True,
            ),
            Block.call("a", "inspect", '{"service":"A"}'),
            Block.call("b", "inspect", '{"service":"B"}'),
            Block.result("right", "b", records("B", 256)),
            Block.result("left", "a", records("A", 256)),
            Block.call("c", "check", "{}"),
            Block.result("status", "c", records("C", 16)),
            Block("note", records("D", 10)),
        ]
    )


def parse(manifest, history):
    """Read public wire bytes only. No access to internal views or cost estimates."""
    original = {block.id: block.text.encode() for block in history if not block.pinned}
    seen = {key: bytearray(len(raw)) for key, raw in original.items()}
    options = defaultdict(list)
    for req in manifest.requests:
        for wire in json.loads(req.body)["state"]["evidence"].values():
            rows = [json.loads(line) for line in wire.splitlines()]
            ids = tuple(r["id"] for r in rows)
            if ids not in (("a", "b", "right", "left"), ("c", "status"), ("note",)):
                raise ValueError("unexpected group")
            ranges = {}
            for row in rows:
                key = row["id"]
                if "excerpts" in row:
                    (part,) = row["excerpts"]
                    a, b, text = part["start"], part["end"], part["text"]
                else:
                    a, b, text = 0, len(original[key]), row["text"]
                if not 0 <= a < b <= len(original[key]) or text.encode() != original[key][a:b]:
                    raise ValueError("range inconsistent with source")
                seen[key][a:b] = b"x" * (b - a)
                ranges[key] = (a, b)
            options[ids[0]].append((wire, ranges))
    if not all(all(bits) for bits in seen.values()):
        raise ValueError("incomplete candidate coverage")
    return options


def oracle(full, options, obligations):
    header, rule, *_, tail = full.stdin.decode().splitlines(keepends=True)
    wanted = [span for span in obligations if span[0] != "rule"]

    def contains(ranges, span):
        key, start, end = span
        return key in ranges and ranges[key][0] <= start < end <= ranges[key][1]

    marginal = all(
        any(contains(ranges, s) for group in options.values() for _, ranges in group)
        for s in wanted
    )
    alternatives = []
    for key in ("a", "c", "note"):
        variants = options[key]
        local = [s for s in wanted if s[0] in variants[0][1]]
        if local:
            alternatives.append(
                [wire for wire, ranges in variants if all(contains(ranges, s) for s in local)]
            )
    costs = (
        count_tokens(header + rule + "".join(combo) + tail) + count_tokens(full.schema.decode())
        for combo in product(*alternatives)
    )
    return marginal, min(costs, default=None)


def spans(keys, positions, sizes):
    return [
        (key, start, start + 8)
        for key, pos in zip(keys, positions, strict=True)
        for start in [(16, sizes[key] // 2, sizes[key] - 24)[pos]]
    ]


def summary(cases):
    # Positive indicates feasibility. "both" and "neither" keep the two kinds of ties.
    result = dict(
        both=0,
        marginal_only=0,
        joint_only=0,
        neither=0,
        false_refusal=0,
        missed_infeasible=0,
        cold_bodies=0,
        avoided=0,
    )
    for case in cases:
        for row in case["rows"]:
            m, j = row["marginal"], row["accepted"]
            oracle_ok = row["minimum"] is not None and row["minimum"] <= case["cap"]
            result[
                "both" if m and j else "marginal_only" if m else "joint_only" if j else "neither"
            ] += 1
            result["false_refusal"] += oracle_ok and not j
            result["missed_infeasible"] += j and not oracle_ok
            result["cold_bodies"] += case["requests"]
            if not j:
                result["avoided"] += case["requests"]
    return result


def main():
    cases = []
    for sep, task, cap in product(("\n", "|"), TASKS, CAPS):
        history = source(sep)
        sizes = {b.id: len(b.text.encode()) for b in history}
        full = plan(history, task, 100000).resolve()
        full.verify(history, task)
        base = plan(history, task, cap)
        options = parse(base, history)
        rows = []
        for family, x, y in product(FAMILIES, range(3), range(3)):
            required = spans(FAMILIES[family], (x, y), sizes)
            visible, cost = oracle(full, options, required)
            try:
                checked = plan(history, task, cap, required_ranges=required)
            except EvidenceError:
                accepted = False
            else:
                if checked.requests != base.requests:
                    raise ValueError("manifest changed with required ranges")
                accepted = True
            rows.append(
                dict(
                    family=family,
                    positions=[x, y],
                    required=required,
                    marginal=visible,
                    minimum=cost,
                    accepted=accepted,
                )
            )
        cases.append(
            dict(
                layout="lines" if sep == "\n" else "single",
                task=task,
                cap=cap,
                source=full.source_sha256,
                before=full.before,
                requests=len(base.requests),
                manifest=[r.digest for r in base.requests],
                rows=rows,
            )
        )
    totals = summary(cases)
    if sum(len(c["rows"]) for c in cases) != 432:
        raise ValueError("incomplete grid")
    return dict(
        study=json.loads(PROTOCOL.read_bytes())["id"],
        protocol=sha(PROTOCOL.read_bytes()),
        script=sha(Path(__file__).read_bytes()),
        library=fingerprint(),
        lock=sha((ROOT / "uv.lock").read_bytes()),
        cases=cases,
        summary=totals,
        requests_sent=0,
    )


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":"), sort_keys=True, allow_nan=False))
