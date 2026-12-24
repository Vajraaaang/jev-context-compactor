"""V41. Utility is only a property of the measured Jev scores. No new live calls."""

import json
import time
from collections import Counter, defaultdict
from itertools import combinations

from jev_compactor.engine import _packing_unit
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS
from jev_compactor.selection import Coverage, _finish

from ..provenance import DATA
from ..workflow_probe import collect
from . import v18, v29, v37, v40
from .analysis import responses
from .audit import measurement
from .journal import check, sha
from .v16 import Task, contains
from .v24 import resolve

PROTOCOL = DATA / "jev-v41-plan.json"
OPTIONS = {"sum": 0, "above_background": 100}


def optimum(items, cap):
    """One item per exchange. Exact 0/1 DP with stable rank priority."""
    check(0 <= cap <= 2048 and len(items) <= 32)
    dp = {0: (0, 0)}
    for i, (amount, value) in enumerate(items):
        check(amount > 0 and 0 <= value <= 300)
        for used, (total, mask) in list(dp.items()):
            n = used + amount
            if n <= cap:
                dp[n] = max(dp.get(n, (-1, 0)), (total + value, mask | 1 << (len(items) - 1 - i)))
    return max((total, -cost, mask) for cost, (total, mask) in dp.items())


def brute(items, cap):
    best = (0, 0, 0)
    for n in range(1, len(items) + 1):
        for ids in combinations(range(len(items)), n):
            used = sum(items[i][0] for i in ids)
            if used <= cap:
                best = max(
                    best,
                    (
                        sum(items[i][1] for i in ids),
                        -used,
                        sum(2 ** (len(items) - i - 1) for i in ids),
                    ),
                )
    return best


def decide(p, original, threshold):
    scores = [s for q in original.receipts for s in q.scores]
    check(all(round(s * 100) / 100 == s for s in scores))
    best = {}
    for g, s in zip(p._options, scores, strict=True):
        if g.index not in best or best[g.index][0] < s:
            best[g.index] = (s, _packing_unit(p._ctx, g))
    order = sorted(best.values(), key=lambda x: (-x[0], -x[1].index))
    capacity = p._ctx.budget - p.minimum
    items = [(g.tokens, max(0, round(100 * s) - threshold)) for s, g in order]
    value, cost, mask = optimum(items, capacity)
    if len(items) <= 12:
        check((value, cost, mask) == brute(items, capacity), "DP disagrees with exhaustive search")
    selected = [g for i, (_, g) in enumerate(order) if mask & (1 << (len(items) - i - 1))]
    out = _finish(p._ctx, selected, {}, {}, "control", Coverage(0, 0, 0, 0))
    check(out.after == p.minimum - cost)
    return out, value


def recorded(v, prepare):
    r = measurement(v)
    check(r["complete"])
    return responses(prepare()[1], r)


def cases():
    def rows(v):
        return json.loads((DATA / f"jev-v{v}-analysis.json").read_bytes())["rows"]

    packets = rows(18)
    refs = recorded(18, v18.prepare)
    for i, t in enumerate(v18.traces()):
        for j, c in enumerate((t.grown, t.changed)):
            p = v18.views(c, t.width)
            yield "logs", c, p, resolve(p, refs, c), DEFAULT_INSTRUCTIONS, packets[i * 5 + 2 + j]
    packets = rows(29)
    refs = recorded(29, v29.prepare)
    for n, unit in enumerate(v29.releases()):
        for i, name, c, p in v29.layouts(unit):
            if i >= 0:
                yield (
                    "release_" + name,
                    c,
                    p,
                    resolve(p, refs, c),
                    DEFAULT_INSTRUCTIONS,
                    packets[n * 4 + i]["arms"][name],
                )
    refs = recorded(37, v37.prepare)
    for w, r in zip((w for unit in v37.series() for w in unit), rows(37), strict=True):
        p = v37.decision(w)
        c = w.world.case
        yield "linked", c, p, resolve(p, refs, c), DEFAULT_INSTRUCTIONS, r["arms"]["jev"]
    frozen = collect()
    refs = recorded(40, lambda: v40.prepare(frozen))
    for (d, h, p, _), r in zip(v40.plans(frozen), rows(40), strict=True):
        c = Task(d["work"], r["index"], h, d["task"], d["cap"], tuple(d["required"]), ())
        out = p.resolve([refs[t.digest] for t in p.requests])
        p.verify(out)
        yield "workflows", c, p, out, d["rule"], r["selected"]


def evaluate(c, p, out, rule):
    out.verify(c.history, c.task, instructions=rule)
    ranges = {d.id: d.retained for d in out.audit if d.retained}
    hits = [contains(ranges, k) for k in c.required]
    risks = [contains(ranges, k) for k in c.risk]
    reason = "complete"
    if not all(hits):
        reasons = []
        for key, a, b in c.required:
            if contains(ranges, (key, a, b)):
                continue
            original = next(g for g in p._ctx.groups if any(v.block.id == key for v in g.views))
            available = [
                (v.ranges, g.tokens)
                for g in p._options
                if g.index == original.index
                for v in _packing_unit(p._ctx, g).views
                if v.block.id == key
            ]
            if not any(contains({key: r}, (key, a, b)) for r, _ in available):
                reasons.append("unavailable")
            elif key in ranges:
                reasons.append("wrong_page")
            else:
                reasons.append("packing")
        reason = "+".join(sorted(set(reasons)))
    return dict(
        hits=hits,
        complete=all(hits),
        risk=risks,
        after=out.after,
        stdin=out.stdin_sha256,
        reason=reason,
    )


def summarize(rows):
    baseline = [r["arms"]["greedy"] for r in rows]
    result = {}
    for mode in ("greedy", *OPTIONS):
        arm = [r["arms"][mode] for r in rows]
        wins = sum(a["complete"] and not b["complete"] for a, b in zip(arm, baseline, strict=True))
        losses = sum(
            b["complete"] and not a["complete"] for a, b in zip(arm, baseline, strict=True)
        )
        result[mode] = dict(
            assigned=len(arm),
            supported=sum(a["complete"] for a in arm),
            after=sum(a["after"] for a in arm),
            wins=wins,
            losses=losses,
            ties=len(arm) - wins - losses,
            failures=dict(Counter(a["reason"] for a in arm)),
            new_adverse=sum(
                any(x and not y for x, y in zip(a["risk"], b["risk"], strict=True))
                for a, b in zip(arm, baseline, strict=True)
            ),
        )
    return result


def main():
    t = time.monotonic()
    for name, expected in json.loads(PROTOCOL.read_bytes())["inputs"].items():
        check(sha((DATA / name).read_bytes()) == expected)
    grouped = defaultdict(list)
    for label, c, p, out, rule, ref in cases():
        check(out.stdin_sha256 == ref["stdin"] and out.after == ref["after"])
        arms = {"greedy": evaluate(c, p, out, rule)}
        check(arms["greedy"]["hits"] == ref.get("found", ref.get("hits")))
        for mode, threshold in OPTIONS.items():
            alt, value = decide(p, out, threshold)
            arms[mode] = dict(**evaluate(c, p, alt, rule), utility=value)
        grouped[label].append(dict(domain=c.domain, variant=c.variant, cap=c.cap, arms=arms))
    check(
        {k: len(v) for k, v in grouped.items()}
        == dict(logs=96, release_joint=128, release_split=128, linked=96, workflows=8)
    )
    summary = {k: summarize(v) for k, v in grouped.items()}
    gates = {
        mode: summary["workflows"][mode]["wins"] == 2
        and all(
            not group[mode]["losses"]
            and not group[mode]["new_adverse"]
            and 100 * group[mode]["after"] <= 105 * group["greedy"]["after"]
            for group in summary.values()
        )
        for mode in OPTIONS
    }
    check(time.monotonic() - t < 120)
    return dict(
        study="jev-packing-v41",
        protocol=sha(PROTOCOL.read_bytes()),
        requests_sent=0,
        summary=summary,
        rows=grouped,
        advance=gates,
    )


if __name__ == "__main__":
    print(json.dumps(main(), allow_nan=False, separators=(",", ":"), sort_keys=True))
