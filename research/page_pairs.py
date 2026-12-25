"""V12 bounds on legal handoffs, independent of hypothetical Jev rankings."""

import json
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace

from jev_compactor import count_tokens
from jev_compactor.jev import MAX_QUESTIONS, batches
from jev_compactor.protocol import dumps
from jev_compactor.views import Group, pages, snapshot, view
from research.legacy import plan

from .measure import fingerprint
from .preflight import CAPS, FAMILIES, oracle, parse, sha, source
from .provenance import DATA, ROOT

DESIGN = DATA / "jev-pages-v12-plan.json"
ORIGINAL = DATA / "jev-preflight-v9.json"


def join(left, right):
    """Coalesce overlapping intervals per result. Never join different exchanges."""
    if left.index != right.index:
        raise ValueError("different exchanges")
    parts = []
    for first, second in zip(left.views, right.views, strict=True):
        if first.block != second.block:
            raise ValueError("source changed")
        ((a, b), (c, d)) = sorted(first.ranges + second.ranges)
        spans = ((a, max(b, d)),) if c <= b else ((a, b), (c, d))
        parts.append(view(first.block, ranges=spans))
    return Group(left.index, tuple(parts))


def check(unit, original):
    if unit.index != original.index:
        raise ValueError("group changed")
    for rendered, base in zip(unit.views, original.views, strict=True):
        if rendered.block != base.block:
            raise ValueError("block changed")
        row = json.loads(rendered.line)
        if "text" in row:
            if rendered != base:
                raise ValueError("incomplete block")
            continue
        raw = base.block.text.encode()
        if row["source_bytes"] != len(raw) or base.block.role != "result":
            raise ValueError("unexpected partial view")
        for x, (a, b) in zip(row["excerpts"], rendered.ranges, strict=True):
            if not 0 <= a < b <= len(raw) or (x["start"], x["end"], x["text"].encode()) != (
                a,
                b,
                raw[a:b],
            ):
                raise ValueError("corrupt range")


def measure_variants(groups, full, variants, obligations, *, pairs):
    """The sole paged exchange is required in each V9 row. The status tool is whole."""
    rule, original, status, _ = groups
    header, *_, tail = full.stdin.decode().splitlines(keepends=True)
    schema = count_tokens(full.schema.decode())
    minima = [None] * len(obligations)
    considered = 0

    def consider(unit):
        nonlocal considered
        considered += 1
        check(unit, original)
        costs = {}
        for i, row in enumerate(obligations):
            with_status = any(s[0] == "status" for s in row["required"])
            chosen = [rule, unit] + ([status] if with_status else [])
            ranges = {v.block.id: v.ranges for g in chosen for v in g.views}
            if not all(
                any(a <= start < end <= b for a, b in ranges[key])
                for key, start, end in row["required"]
            ):
                continue
            if with_status not in costs:
                wire = header + "".join(g.lines for g in chosen) + tail
                costs[with_status] = count_tokens(wire) + schema
            cost = costs[with_status]
            if minima[i] is None or cost < minima[i]:
                minima[i] = cost

    for group in variants:
        consider(group)
    if pairs:
        for left, right in combinations(variants, 2):
            consider(join(left, right))
    return dict(considered=considered, minimum=minima)


def traffic(requests):
    questions = sum(r.count for r in requests)
    if questions > MAX_QUESTIONS:
        raise ValueError("too many questions")
    return dict(
        questions=questions,
        requests=len(requests),
        body_bytes=sum(len(r.body) for r in requests),
        body_tokens=sum(count_tokens(r.body.decode()) for r in requests),
        trace=sha(dumps([sha(r.body) for r in requests]).encode()),
    )


def study(case):
    history = source("\n" if case["layout"] == "lines" else "|")
    groups = snapshot(history)
    task, cap = case["task"], case["cap"]
    baseline = plan(history, task, cap)
    full = plan(history, task, case["before"]).resolve()
    full.verify(history, task)
    if (
        full.source_sha256 != case["source"]
        or [r.digest for r in baseline.requests] != case["manifest"]
    ):
        raise ValueError("earlier plan changed")
    wire = parse(baseline, history)
    for row in case["rows"]:
        if oracle(full, wire, row["required"]) != (row["marginal"], row["minimum"]):
            raise ValueError("earlier oracle changed")
    variants = [g for g in baseline._options if g.index == 1]
    if baseline._options[len(variants) :] != tuple(groups[2:]) or len(variants) < 2:
        raise ValueError("different eligibility")
    width = variants[0].views[-1].ranges[0][1]
    if list(pages(groups[1], width)) != variants or width < 16:
        raise ValueError("unknown initial layout")
    narrow = list(pages(groups[1], width // 2))
    # No scores or reusable product keys. Only exact body bytes enter the comparison.
    scope = sha256(DESIGN.read_bytes()).digest()
    reqs = batches(
        task,
        [
            (g.lines, sha256(groups[g.index].lines.encode()).digest())
            for g in [*narrow, *groups[2:]]
        ],
        scope,
        8,
    )
    parse(SimpleNamespace(requests=reqs), history)
    result = dict(width=width, cap=cap)
    for name, options, requests in (
        ("single", variants, baseline.requests),
        ("pair", variants, baseline.requests),
        ("narrow", narrow, reqs),
    ):
        result[name] = {
            **traffic(requests),
            **measure_variants(groups, full, options, case["rows"], pairs=name != "single"),
        }
    if result["single"]["minimum"] != [r["minimum"] for r in case["rows"]]:
        raise ValueError("baseline minimum mismatch")
    return result


def summarize(cases, reference):
    def cost(name):
        return {
            k: sum(c[name][k] for c in cases)
            for k in ("body_bytes", "body_tokens", "questions", "requests", "considered")
        }

    original = cost("single")
    summary = {"single": original}
    for name in ("pair", "narrow"):
        cells = {k: [0, 0, 0, 0] for k in ["all", *FAMILIES, *(str(cap) for cap in CAPS)]}
        for case, prev in zip(cases, reference, strict=True):
            cap = case["cap"]
            if cap != prev["cap"] or case["pair"]["trace"] != case["single"]["trace"]:
                raise ValueError("reference drift")
            for new, old, row in zip(
                case[name]["minimum"], case["single"]["minimum"], prev["rows"], strict=True
            ):
                a = new is not None and new <= cap
                b = old is not None and old <= cap
                if b != row["accepted"] or old != row["minimum"]:
                    raise ValueError("original eligibility mismatch")
                for label in ("all", row["family"], str(cap)):
                    cells[label][0 if a and not b else 1 if b and not a else 2 if b else 3] += 1
        stats = {}
        for cell, counts in cells.items():
            wins, losses, both, _ = counts
            stats[cell] = dict(
                counts=counts,
                delta_pp=round(100 * (wins - losses) / sum(counts), 2),
                relative_pct=round(100 * (wins - losses) / (both + losses), 2),
            )
        exposure = cost(name)
        matches = all(4 * exposure[k] <= 5 * original[k] for k in ("requests", "body_bytes"))
        gain = all(stats[str(k)]["delta_pp"] >= 10 for k in CAPS)
        summary[name] = dict(
            **exposure, stats=stats, advance=matches and gain and not cells["all"][1]
        )
    return summary


def main():
    previous = json.loads(ORIGINAL.read_bytes())["cases"]
    if len(previous) != 12 or any(len(c["rows"]) != 36 for c in previous):
        raise ValueError("incomplete grid")
    cases = [study(c) for c in previous]
    return dict(
        study=json.loads(DESIGN.read_bytes())["id"],
        previous=sha(ORIGINAL.read_bytes()),
        library=fingerprint(),
        script=sha(Path(__file__).read_bytes()),
        lock=sha((ROOT / "uv.lock").read_bytes()),
        protocol=sha(DESIGN.read_bytes()),
        requests_sent=0,
        cases=cases,
        summary=summarize(cases, previous),
    )


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":"), sort_keys=True, allow_nan=False))
