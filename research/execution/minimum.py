"""V35 retrospective coverage floors on the exact published candidate sets. Offline only."""

import json
import math
import time
from collections import defaultdict
from itertools import product
from pathlib import Path

from jev_compactor import count_tokens
from jev_compactor.protocol import SCHEMA
from jev_compactor.selection import _wire
from research.legacy import plan

from ..provenance import DATA
from . import v18, v20, v29
from .journal import check, sha

PROTOCOL = DATA / "jev-v35-plan.json"


def spans(packet):
    return {v.block.id: v.ranges for g in packet for v in g.views}


def include(retained, requirement):
    key, a, b = requirement
    return any(x <= a < b <= y for x, y in retained.get(key, ()))


def overlap(retained, requirement):
    key, a, b = requirement
    return any(max(x, a) < min(b, y) for x, y in retained.get(key, ()))


def recount(ctx, packet, cost):
    raw = _wire(ctx.head, ctx.tail, packet)
    check(count_tokens(raw) + count_tokens(SCHEMA.decode()) == cost <= ctx.budget)
    return sha(raw.encode())


def floor(c, p):
    """Enumerate positive-cost row choices, then verify with an independent separable bound."""
    ctx = p._ctx
    pool = defaultdict(list)
    check(ctx.measure is count_tokens and ctx.budget == c.cap and p.requests)
    for g in p._options:
        check(
            g.tokens > 0
            and not g.protection
            and (g is ctx.groups[g.index] or ctx.groups[g.index].tokens + ctx.minimum > c.cap)
        )
        pool[g.index].append(g)
    choices = [[None, *v] for v in pool.values()]
    possible = math.prod(map(len, choices))
    check(0 < possible <= 4096)
    # Match a historical packet by all its source intervals. Never call the selector with labels.
    recorded = {}
    supported = []
    for option in product(*choices):
        selected = tuple(g for g in option if g is not None)
        cost = ctx.minimum + sum(g.tokens for g in selected)
        if cost > c.cap:
            continue
        packet = tuple(ctx.protected) + selected
        ranges = spans(packet)
        key = tuple(sorted(ranges.items()))
        check(key not in recorded)
        hit = all(include(ranges, t) for t in c.required)
        risk = [include(ranges, t) for t in c.risk]
        recorded[key] = (cost, packet, hit, risk)
        if hit:
            supported.append((cost, packet, any(risk), any(overlap(ranges, t) for t in c.risk)))
    check(supported)
    best = min(x[0] for x in supported)
    winners = [x[1] for x in supported if x[0] == best]
    minimum_hashes = [recount(ctx, g, best) for g in winners]
    required_ids = {v[0] for v in c.required}
    lower = ctx.minimum
    for g in ctx.groups:
        need = {v.block.id for v in g.views} & required_ids
        if not need or g.protection:
            continue
        lower += min(
            o.tokens
            for o in pool[g.index]
            if all(include(spans([o]), r) for r in c.required if r[0] in need)
        )
    check(best == lower and len(minimum_hashes) == len(set(minimum_hashes)))

    def avoiding(index):
        costs = [entry[0] for entry in supported if not entry[index]]
        minimum = min(costs, default=None)
        for entry in supported:
            if not entry[index] and entry[0] == minimum:
                recount(ctx, entry[1], minimum)
        return dict(packets=len(costs), minimum=minimum)

    return dict(
        possible=possible,
        legal=len(recorded),
        feasible=len(supported),
        minimum=best,
        hashes=minimum_hashes,
        without_complete_risk=avoiding(2),
        without_overlap=avoiding(3),
    ), recorded


def assess(c, p, source, arms, reader=None):
    check(p._ctx.source_hash == source)
    facts, packets = floor(c, p)
    methods = {}
    for name, cell in arms.items():
        if name == "full":
            check(cell["stdin"] == source and cell["after"] == p.before > c.cap)
            continue
        key = tuple(sorted((k, tuple(map(tuple, v))) for k, v in cell["retained"].items()))
        cost, packet, hit, risks = packets[key]
        check(cost == cell["after"] and recount(p._ctx, packet, cost) == cell["stdin"])
        check(hit == (cell["outcome"] == "hit") == all(cell["hits"]) and risks == cell["risk"])
        correct = None
        if reader is not None:
            dec = reader["arms"][name]
            check(
                dec["supported"] == hit
                and dec["tokens"] == cost
                and dec["correct"] == (dec["choice"] == reader["truth"])
            )
            correct = dec["correct"]
        methods[name] = dict(
            hit=hit,
            risk=any(risks),
            excess=cost - facts["minimum"] if hit else None,
            minimal=cell["stdin"] in facts["hashes"],
            correct=correct,
        )
        check(methods[name]["minimal"] == (hit and cost == facts["minimum"]))
    return dict(
        domain=c.domain, variant=c.variant, source=source, cap=c.cap, methods=methods, **facts
    )


def study(data):
    def rows(v):
        return data[f"jev-v{v}-analysis.json"]["rows"]

    logs, forms, releases = [], [], []
    design = data["jev-v18-manifest.json"]["rows"]
    check(len(rows(18)) == 240)
    for i, (t, d) in enumerate(zip(v18.traces(), design, strict=True)):
        for j, c in enumerate([t.grown, t.changed]):
            original = rows(18)[5 * i + j + 2]
            p = v18.views(c, t.width)
            f = d["cases"][j + 1]
            check(
                original["index"] == i
                and original["objective"] == c.variant
                and original["width"] == d["width"] == t.width
            )
            check(
                original["source"] == f["source"] and [r.digest for r in p.requests] == f["digests"]
            )
            check(original["cap"] == f["cap"] == c.cap and original["domain"] == c.domain)
            logs.append(
                dict(
                    width=t.width, **assess(c, p, f["source"], dict(jev=original, **f["baseline"]))
                )
            )
    for w, r, b in zip(v20.worlds(), rows(20), rows(21), strict=True):
        c = w.case
        check(
            w.action == b["truth"] and c.domain == r["domain"] == b["domain"] and c.cap == r["cap"]
        )
        forms.append(
            assess(c, plan(c.history, c.task, c.cap), r["arms"]["full"]["stdin"], r["arms"], b)
        )
    cases = ((unit.key, w) for unit in v29.releases() for w in unit.changes)
    for (item, w), r, b in zip(cases, rows(29), rows(30), strict=True):
        c = w.case
        check(item == r["key"] == b["key"] and w.action == b["truth"] and c.cap == r["cap"])
        check(c.variant == r["scenario"] == b["scenario"])
        p = plan(c.history, c.task, c.cap, batch_size="joint")
        check(p._options == plan(c.history, c.task, c.cap)._options)
        releases.append(dict(item=item, **assess(c, p, r["source"], r["arms"], b)))
    check(len(logs) == 96 and len(forms) == len(releases) == 128)
    return dict(logs=logs, workflows=forms, releases=releases)


def summarize(rows):
    methods = {}
    for k in rows[0]["methods"]:
        entries = [r["methods"][k] for r in rows]
        hits = [x for x in entries if x["hit"]]
        minimal = [x for x in hits if x["minimal"]]
        methods[k] = dict(
            assigned=len(entries),
            missed=len(entries) - len(hits),
            supported=len(hits),
            minimal=len(minimal),
            excess=sum(x["excess"] for x in hits),
            risk=sum(x["risk"] for x in hits),
            correct=sum(x["correct"] for x in entries)
            if entries[0]["correct"] is not None
            else None,
            correct_minimal=sum(x["correct"] for x in minimal)
            if entries[0]["correct"] is not None
            else None,
        )
    return dict(
        assigned=len(rows),
        legal=sum(r["legal"] for r in rows),
        feasible=sum(r["feasible"] for r in rows),
        unique=sum(len(r["hashes"]) == 1 for r in rows),
        minimum_tokens=sum(r["minimum"] for r in rows),
        avoid_complete=sum(r["without_complete_risk"]["packets"] > 0 for r in rows),
        avoid_overlap=sum(r["without_overlap"]["packets"] > 0 for r in rows),
        methods=methods,
    )


def main():
    start = time.monotonic()
    data = {}
    for k, v in json.loads(PROTOCOL.read_bytes())["inputs"].items():
        raw = (DATA / k).read_bytes()
        check(sha(raw) == v)
        data[k] = json.loads(raw)
    records = study(data)
    breakdown = {
        f"{w}-{k}": summarize([r for r in records["logs"] if r["width"] == w and r["variant"] == k])
        for w, k in product((512, 1024), ("A", "B"))
    }
    report = dict(
        study="jev-minimum-v35",
        requests_sent=0,
        protocol=sha(PROTOCOL.read_bytes()),
        script=sha(Path(__file__).read_bytes()),
        rows=records,
        strata=breakdown,
        summary={k: summarize(rows) for k, rows in records.items()},
    )
    check(time.monotonic() - start < 180)
    return report


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, separators=(",", ":"), allow_nan=False))
