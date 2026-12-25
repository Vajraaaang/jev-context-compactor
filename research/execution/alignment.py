"""V36. Can moving a sibling window remove a conflict without hiding a dependency?"""

import json
import time
from itertools import product
from pathlib import Path

from jev_compactor import Block, count_tokens
from jev_compactor.jev import batches
from jev_compactor.protocol import SCHEMA, dumps
from jev_compactor.selection import _wire
from jev_compactor.views import Group, pages
from research.legacy import plan

from .. import page_pairs
from ..provenance import DATA
from .journal import check, sha
from .minimum import include, overlap, spans

PROTOCOL = DATA / "jev-v36-plan.json"
FORMATS = ("status", "multilingual", "escaped", "opaque")
TASK = "Inspect the recorded sensor event and its supporting observations."
ROWS = range(64)
GOALS = ("require", "exclude")
POLICIES = ("aligned", "shift", "both")


def source(style):
    def line(channel, i):
        tag = f"event={i:03d} zone={channel} seen=1 "
        check(len(tag.encode()) == 24)
        body = {
            "status": f"Minutes since inspection {i}. Waiting for the next inspection.",
            "multilingual": f"Révision {i} · 北京 · حالة · 승인 · Δ",
            "escaped": dumps(dict(note='line "quoted"\\t', path=f"sensor/{i}")),
            "opaque": sha(tag.encode()),
        }[style]
        raw = (tag + body).encode()
        check(len(raw) <= 95)
        return raw.ljust(95) + b"\n"

    return (
        Block("guard", "Read only. Wait for review.", unresolved=True),
        *(Block.call(f"c{i}", "sensor", dumps(dict(zone=i))) for i in (0, 1)),
        *(
            Block.result(f"r{i}", f"c{i}", b"".join(line(i, j) for j in ROWS).decode())
            for i in (0, 1)
        ),
    )


def legal(ctx, groups, cap):
    original = ctx.groups[1]
    lo = ctx.minimum
    for g in groups:
        page_pairs.check(g, original)
        text = _wire(ctx.head, ctx.tail, [*ctx.protected, g])
        check(count_tokens(text) + count_tokens(SCHEMA.decode()) == lo + g.tokens <= cap)
    for view in original.views:
        expected = len(view.block.text.encode())
        cursor = 0
        for a, b in sorted({interval for g in groups for interval in spans([g])[view.block.id]}):
            check(a <= cursor and b <= expected)
            cursor = max(cursor, b)
        check(cursor == expected)
    # Only local linking digests depend on scope. Compare the actual body bytes separately.
    requests = batches(TASK, [(g.lines, b"") for g in groups], b"", 8)
    return [q.body for q in requests]


def geometry(groups):
    options = [spans([g]) for g in groups]

    def label(channel, i):
        return (f"r{channel}", i * 96, i * 96 + 24)

    support = [[v for v in options if include(v, label(0, i))] for i in ROWS]
    check(all(support) and all(any(include(v, label(1, j)) for v in options) for j in ROWS))
    return [
        int(any(include(v, label(1, j)) for v in support[i]))
        + 2 * int(any(not overlap(v, label(1, j)) for v in support[i]))
        for i, j in product(ROWS, repeat=2)
    ]


def transitions(masks, prior):
    check(len(masks) == len(prior) == 4096)
    result = {}
    for group, indices in (
        ("all", range(4096)),
        ("diagonal", range(0, 4096, 65)),
        ("other", [j for j in range(4096) if j % 65]),
    ):
        result[group] = {}
        for name, flag in zip(GOALS, (1, 2), strict=True):
            kept = {i for i in indices if masks[i] & flag}
            before = {i for i in indices if prior[i] & flag}
            result[group][name] = dict(
                assigned=len(indices),
                available=len(kept),
                gained=len(kept - before),
                lost=len(before - kept),
                both=len(before & kept),
                neither=len(indices) - len(before | kept),
            )
    return result


def layout(style, width):
    history = source(style)
    full = plan(history, TASK, 100000)
    aligned = list(pages(full._ctx.groups[1], width))
    n = len(aligned)
    check(n > 1)
    shift = [
        Group(g.index, (*g.views[:-1], aligned[(i + n // 2) % n].views[-1]))
        for i, g in enumerate(aligned)
    ]
    cap = full.minimum + max(g.tokens for g in aligned + shift)
    p = plan(history, TASK, cap)
    check(tuple(aligned) == p._options)
    arms = {}
    prior = geometry(aligned)
    for name, groups in zip(POLICIES, (aligned, shift, aligned + shift), strict=True):
        check(len(groups) == len({g.lines for g in groups}) <= 256)
        bodies = legal(p._ctx, groups, cap)
        if name == "aligned":
            check(bodies == [q.body for q in p.requests])
        masks = geometry(groups)
        arms[name] = dict(
            questions=len(groups),
            bodies=list(map(sha, bodies)),
            size=sum(map(len, bodies)),
            local_tokens=sum(count_tokens(q.decode()) for q in bodies),
            rows=["".join(map(str, masks[i : i + 64])) for i in range(0, 4096, 64)],
            paired=transitions(masks, prior),
        )
    return dict(
        style=style,
        width=width,
        cap=cap,
        original=full.before,
        source=p._ctx.source_hash,
        arms=arms,
    )


def summarize(layouts):
    check([(s["style"], s["width"]) for s in layouts] == list(product(FORMATS, (512, 1024))))
    summary = {}
    for arm in POLICIES:
        cells = [s["arms"][arm] for s in layouts]
        total = {k: sum(r[k] for r in cells) for k in ("questions", "size", "local_tokens")}
        total["requests"] = sum(len(r["bodies"]) for r in cells)
        changes = {
            f"{stratum}_{goal}": {
                key: sum(r["paired"][stratum][goal][key] for r in cells)
                for key in ("assigned", "available", "gained", "lost", "both", "neither")
            }
            for stratum in ("all", "diagonal", "other")
            for goal in GOALS
        }
        ok = all(not changes[f"all_{g}"]["lost"] for g in GOALS) and all(
            r["paired"]["diagonal"]["exclude"]["gained"] >= 32 for r in cells
        )
        if arm != "aligned":
            ok &= all(4 * total[k] <= 5 * summary["aligned"][k] for k in ("size", "requests"))
        summary[arm] = dict(**total, changes=changes, advance=ok)
    return summary


def main():
    start = time.monotonic()
    records = [layout(kind, w) for kind, w in product(FORMATS, (512, 1024))]
    result = dict(
        study="jev-alignment-v36",
        protocol=sha(PROTOCOL.read_bytes()),
        script=sha(Path(__file__).read_bytes()),
        requests_sent=0,
        layouts=records,
        summary=summarize(records),
    )
    check(time.monotonic() - start < 120)
    return result


if __name__ == "__main__":
    print(json.dumps(main(), allow_nan=False, separators=(",", ":"), sort_keys=True))
