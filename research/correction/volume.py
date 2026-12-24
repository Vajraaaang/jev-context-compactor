"""V66 follow-up. No reader or scoring requests leave this process."""

import asyncio
import itertools
import random
import resource
import sys
import time
from dataclasses import replace
from statistics import median

from jev_compactor import Block, count_tokens
from jev_compactor.protocol import exchanges

from ..controls import matched
from ..controls.views import Candidate
from . import comparison as c
from . import workloads as w
from .contract import LIMIT
from .exercises import _linked_controls, artificial, cost, digest, ensure
from .report import effect
from .rewrite import Unit, render

METHODS = ("native", "segmented", "balanced")


def parts(raw):
    middle = len(raw) // 2
    a = middle - 64
    b = middle + 64
    ensure(a > 0 and b < len(raw))
    while raw[a] & 192 == 128:
        a -= 1
    while raw[b] & 192 == 128:
        b += 1
    return ((0, b), (a, len(raw)))


def halves(group, whole):
    if (
        group is not whole
        or len(group.lines.encode()) <= LIMIT // 2
        or group.views[0].block.role != "call"
    ):
        return (group,)
    buffers = {
        v.block.id: v.block.text.encode()
        for v in group.views
        if v.block.role == "result" and v.ranges[0][1] > 256
    }
    if not buffers:
        return (group,)
    result = []
    for i in range(2):
        rows = []
        for view in group.views:
            b = view.block
            if b.id in buffers:
                raw = buffers[b.id]
                rows.append(render(b, parts(raw)[i], raw))
            else:
                rows.append(view)
        result.append(Unit(group.index, tuple(rows)))
    return tuple(result)


def balanced(case, prepared=None):
    return c.Trial("T+", case, c.Targeted(case, prepared, True, True), balanced=True)


def trace(seed, size, n):
    rng = random.Random(seed)
    h = [Block("root", "Inspect only. Cross-check the source.", pinned=True)]
    for i in range(n):
        rows = [
            f"evt {i:03d}.{j:03d} state=ok worker={rng.randint(1, 99999):05d} mémo=ok\n"
            for j in range(size // 30)
        ]
        rows[97 if i % 2 else 111] = f"record {i}. Connection closed. No retry allowed.\n"
        raw = "".join(rows).encode()[:size]
        text = raw.decode(errors="ignore")
        text += "." * (size - len(text.encode()))
        ensure(len(text.encode()) == size)
        tag = f"poll{i}"
        h.extend([Block.call(tag, "poll", "{}"), Block.result(f"obs{i}", tag, text)])
    return tuple(
        c.Case(tuple(h), s, 16384) for s in ("Check connection history.", "Check retry policy.")
    )


def positions(seed, texts):
    scene = w.graph(seed, "disjoint", texts)
    groups = list(exchanges(scene.case.history))
    slots = [i for i, g in enumerate(groups) if g[0].id in scene.case.links.roots]
    results = []
    for order in itertools.permutations(slots):
        revised = groups.copy()
        for i, j in zip(slots, order, strict=True):
            revised[i] = groups[j]
        h = tuple(b for g in revised for b in g)
        s = replace(scene, case=replace(scene.case, history=h))
        p = c.prepare("A", s.case)
        methods = _linked_controls(s, p)
        roots = [g for g in p.views if g.id in s.case.links.roots]
        pool = [Candidate(str(i), g.views[1].line) for i, g in enumerate(roots)]
        scores = dict(
            bm25=matched.bm25(s.cue, pool),
            tfidf=asyncio.run(matched.tfidf(s.cue, pool)),
            char3=matched.trigram(s.cue, pool),
        )
        pos = next(i for i, u in enumerate(roots) if u.id == s.correct)
        row = {k: values["root"] for k, values in methods.items() if k != "full"}
        row.update(
            position=pos,
            newest=pos == 2,
            complete={k: v["complete"] for k, v in methods.items() if k != "full"},
            tied={k: sum(v == max(m.values()) for v in m.values()) > 1 for k, m in scores.items()},
            rank={k: matched.order(m, roots).index(pos) + 1 for k, m in scores.items()},
        )
        ensure(all((row["rank"][k] == 1) == row[k] for k in scores))
        results.append(row)
    return results


def graphs(raw):
    ensure(digest(raw) == "2f4d3c61e2d08221c9187247bdf9396d35c30fe602454982daeebe2ca0bc426d")
    import json

    from .driver import CONTRACT, DATA

    original = (DATA / "jev-v64-contract.json").read_bytes()
    ensure(digest(original) == CONTRACT)
    seed = json.loads(original)["seeds"]["graphs"]
    return [
        positions(seed * 100 + i, line.split("\t"))
        for i, line in enumerate(raw.decode().splitlines())
    ]


def band(contract, size):
    cases = trace(contract["seed"] * 100000 + size, size, contract["shards"])
    count_tokens("warm")
    rows = []
    current = None
    for i in range(contract["rounds"]):
        order = METHODS[i % 3 :] + METHODS[: i % 3]
        for name in order:
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            packets = []
            plans = []
            for case in cases:
                p = (
                    balanced(case)
                    if name == "balanced"
                    else c.prepare("A" if name == "native" else "T+", case)
                )
                packet = p.resolve(artificial(q) for q in p.requests)
                p.verify(packet)
                packets.append(digest(packet.stdin))
                plans.append(p)
            elapsed = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
            for p in plans:
                c.verify_wire(p)
            if current is None:
                current = packets
            ensure(current == packets, "tie disagreement")
            if i == 0:
                metrics = [cost(p.requests) for p in plans]
                ensure(all(m["requests"] <= 512 for m in metrics))
            else:
                metrics = None
            rows.append(
                dict(
                    round=i,
                    method=name,
                    metrics=metrics,
                    packets=packets,
                    wall_ns=elapsed,
                    cpu_ns=cpu,
                    peak_rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                    * (1 if sys.platform == "darwin" else 1024),
                )
            )
            del plans, packet, p
    return rows


def aggregate(contract, records):
    groups = records["positions"]
    ensure(
        len(groups) == 12
        and all(sorted(x["position"] for x in g) == [0, 0, 1, 1, 2, 2] for g in groups)
    )
    rows = [r for group in groups for r in group]
    lookup = {}
    for k in (*rows[0]["complete"], "newest"):
        lookup[k] = dict(
            hits=sum(r[k] for r in rows),
            complete=sum(r["complete"][k] for r in rows) if k != "newest" else None,
            by_position=[sum(r[k] for r in rows if r["position"] == i) for i in range(3)],
            ties=sum(r["tied"][k] for r in rows) if k in rows[0]["tied"] else None,
            paired=effect([[(r[k], r["newest"]) for r in g] for g in groups]),
        )
    ensure(lookup["newest"]["hits"] == 24)
    counts = {}
    for size in contract["sizes"]:
        rows = records[str(size)]
        ensure(len(rows) == 15 and all(row["packets"] == rows[0]["packets"] for row in rows))
        counts[str(size)] = {}
        for method in METHODS:
            items = [r for r in rows if r["method"] == method]
            ensure([r["round"] for r in items] == list(range(5)))
            metrics = items[0]["metrics"]
            totals = {k: sum(m[k] for m in metrics) for k in metrics[0]}
            counts[str(size)][method] = dict(
                **totals,
                floor_ms=(totals["requests"] - 2) * 160,
                median_ns=median(r["wall_ns"] for r in items),
                peak_rss=max(r["peak_rss"] for r in items),
            )

    def ratios(selected):
        return {
            k: sum(row["balanced"][k] for row in selected)
            / sum(row["native"][k] for row in selected)
            for k in ("requests", "score_local", "wire", "median_ns")
        }

    totals = ratios(list(counts.values()))
    leave = [ratios([r for k, r in counts.items() if k != omit]) for omit in counts]
    gates = contract["gates"]
    passed = (
        totals["requests"] <= gates["max_aggregate_request_ratio"]
        and totals["score_local"] <= gates["max_aggregate_score_token_ratio"]
        and totals["median_ns"] <= gates["max_median_time_ratio"]
        and all(
            ratios([row])["requests"] <= gates["max_single_band_requests_ratio"]
            for row in counts.values()
        )
    )
    return dict(lookup=lookup, counts=counts, aggregate=totals, leave_one_out=leave, passed=passed)
