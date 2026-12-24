"""Post hoc V50 descriptions of earlier results. No inference and no policy selection."""

import json
import time
from decimal import Decimal
from pathlib import Path

from jev_compactor import count_tokens
from jev_compactor.protocol import SCHEMA
from jev_compactor.selection import _wire

from ..controls.join import normalize
from ..provenance import DATA
from . import v37, v44, v45
from .journal import RATE, check, sha

PROTOCOL = DATA / "jev-v50-plan.json"


def read(n):
    return json.loads((DATA / f"jev-v{n}-analysis.json").read_bytes())


def floor(p, targets):
    # Only applies to this population of whole eligible views. Never score with targets.
    ctx = p._ctx
    check(all(g is ctx.groups[g.index] and g.tokens > 0 for g in p._options))
    chosen = []
    for key, a, b in targets:
        (item,) = [
            g
            for g in p._options
            if any(v.block.id == key and 0 <= a < b <= len(v.block.text.encode()) for v in g.views)
        ]
        chosen.append(item)
    check(len({g.index for g in chosen}) == len(targets))
    minimum = p.minimum + sum(g.tokens for g in chosen)
    wire = _wire(ctx.head, ctx.tail, [*ctx.protected, *chosen])
    check(minimum == count_tokens(wire) + count_tokens(SCHEMA.decode()) <= ctx.budget)
    return dict(minimum=minimum, packet=sha(wire.encode()))


def linked():
    s, a = read(37), read(38)
    metrics = []
    for w, r, d in zip((w for u in v37.series() for w in u), s["rows"], a["rows"], strict=True):
        c = w.world.case
        p = v37.decision(w)
        check(r["source"] == p._ctx.source_hash and r["domain"] == d["domain"] == c.domain)
        t = floor(p, c.required)
        name = c.required[0][0]
        (desc,) = [b.text for b in c.history if b.id == name]
        overlap = len(set(normalize(desc).split()) & set(normalize(w.cue).split()))
        methods = {}
        for k in ("jev", "join"):
            value = r["arms"][k]
            b = d["arms"][k]
            check(b["supported"] == (t["packet"] == value["stdin"]) == all(value["hits"]))
            methods[k] = dict(
                supported=b["supported"], correct=b["correct"], cost_nano=b["total_nano"]
            )
        metrics.append(
            dict(
                index=r["index"],
                domain=r["domain"],
                kind=c.variant,
                intersection=overlap,
                **t,
                **methods,
            )
        )
    summary = {}
    for name, items in (
        ("literal", [r for r in metrics if r["kind"] == "literal"]),
        ("none", [r for r in metrics if r["intersection"] == 0]),
        ("shared", [r for r in metrics if r["kind"] == "indirect" and r["intersection"] > 0]),
    ):
        summary[name] = dict(n=len(items), clusters=len({r["domain"] for r in items}))
        for k in ("jev", "join"):
            summary[name][k] = {
                field: sum(t[k][field] for t in items)
                for field in ("supported", "correct", "cost_nano")
            }
    check(sum(r["n"] for r in summary.values()) == 96)
    return dict(rows=metrics, summary=summary)


def bundled():
    result = []
    for (w, _), r in zip(v45.situations(), read(45)["rows"], strict=True):
        p, _ = v45.variants(w)
        check(p._ctx.source_hash == r["arms"]["full"]["stdin"])
        t = floor(p, w.case.required)
        result.append(
            dict(
                **t,
                domain=r["domain"],
                equal={
                    k: r["arms"][k]["stdin"] == t["packet"] for k in ("joint", "bundle", "join")
                },
            )
        )
    return result


def wide():
    h = v44.primary()
    p = v44.wide(h, 0)
    report = read(44)
    actual = report["stages"][7]["coverage"]
    check(p._ctx.source_hash == actual["source"] and actual["complete"])
    t = floor(p, v44.targets(h, 0))
    scoring = sum(s["billed"] for s in report["stages"] if s["objective"] == 0)
    saved = actual["before"] - actual["after"]
    return dict(
        **t,
        excess=actual["after"] - t["minimum"],
        same=[k for k, v in report["compared"].items() if v["stdin"] == actual["stdin"]],
        billed_A=scoring,
        delta=saved,
        A_nano=scoring * RATE,
        ratio=scoring / saved,
        reader_parity_per_million=scoring * RATE / saved / 1000,
    )


def price(r, method, control):
    table = r["summary"]["all"]
    own, other = table[method], table[control]
    cost = own["logical_nano"] - other["logical_nano"]
    extra = own["correct"] - other["correct"]
    return dict(
        extra_correct=extra,
        extra_nano=cost,
        nano_per_extra=str(Decimal(cost) / extra) if extra > 0 else None,
        usd_per_1000_repetitions=str(Decimal(cost) / 1_000_000),
        ratio_per_correct=own["logical_nano"]
        * other["correct"]
        / (other["logical_nano"] * own["correct"]),
    )


def main():
    t = time.monotonic()
    results = dict(
        id="jev-interpretation-v50",
        protocol=sha(PROTOCOL.read_bytes()),
        script=sha(Path(__file__).read_bytes()),
        linked=linked(),
        bundle=bundled(),
        wide=wide(),
        requests_sent=0,
        comparisons={
            f"v{n}_vs_{k}": price(read(n), m, k)
            for n, m, competitors in (
                (38, "jev", ("join", "full")),
                (46, "bundle", ("joint", "full", "join")),
            )
            for k in competitors
        },
    )
    check(time.monotonic() - t < 120)
    return results


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, separators=(",", ":"), allow_nan=False))
