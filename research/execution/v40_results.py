"""Offline reconstruction from original synthetic sources. Never loads a credential."""

import json
from dataclasses import asdict
from statistics import median

from jev_compactor.tokens import _encoding

from ..controls.matched import CONTROLS
from ..workflow_probe import collect
from . import v40
from .analysis import responses
from .audit import measurement
from .journal import check, sha
from .linked_results import stats
from .v16 import contains
from .v18_results import common


def exposure(p, out, required):
    scores = [x for r in out.receipts for x in r.scores]
    order = sorted(range(len(scores)), key=lambda k: (-scores[k], -p._options[k].index, k))
    result = []
    for need in required:
        if any(v.block.id == need[0] for g in p._ctx.protected for v in g.views):
            result.append(0)
            continue
        rank = next(
            (
                i
                for i, k in enumerate(order, 1)
                if contains({v.block.id: v.ranges for v in p._options[k].views}, need)
            ),
            None,
        )
        result.append(rank)
    return result


def analyze(record):
    raw = collect()
    spec, requests, _ = v40.prepare(raw)
    check(asdict(spec) == record["definition"])
    answers = responses(requests, record)
    meta, _ = v40.metadata(raw)
    check(sha(raw) == meta["snapshots"])
    timings = {(s[0], s[1]): s[2:] for s in record.get("timings", [])}
    check(
        len(timings) == len(record.get("timings", []))
        and (not record["complete"] or len(timings) == 12)
    )
    rows = []
    previous = []
    encode = _encoding().encode_ordinary
    for i, (d, h, p, known) in enumerate(v40.plans(raw)):
        if i % 2 == 0:
            previous = []
        baseline = meta["rows"][i]
        check(known == baseline["pinned"])
        row = dict(**baseline, index=i, selected=None)
        if all(q.digest in answers for q in p.requests):
            out = p.resolve(answers[q.digest] for q in p.requests)
            p.verify(out)
            info = v40.facts(d, h, out)
            tokens = encode(out.stdin.decode())
            row["selected"] = dict(
                **info,
                first_rank=exposure(p, out, d["required"]),
                shared_prefix=common(tokens, previous),
                usage=sum(r.input_tokens for r in out.receipts),
            )
            previous = tokens
            for repeat in range(1 if i % 2 else 2):
                if (i, repeat) in timings:
                    timing = timings[i, repeat]
                    check(int(info["complete"]) == timing[-1])
                    row["repeat" if repeat else "first"] = timing[:3]
        rows.append(row)

    def summary(group):
        complete = [r for r in group if r["selected"]]

        def contrast(k):
            diffs = [
                int(r["selected"]["complete"]) - int(r["controls"][k]["complete"]) for r in complete
            ]
            n = sum(r["controls"][k]["complete"] for r in group)
            value = sum(r["selected"]["complete"] for r in complete)
            return dict(
                baseline=n,
                wins=diffs.count(1),
                losses=diffs.count(-1),
                ties=diffs.count(0),
                bounds=[value - n, value - n + len(group) - len(complete)],
            )

        return dict(
            assigned=len(group),
            observed=len(complete),
            hits=sum(r["selected"]["complete"] for r in complete),
            contrasts={k: contrast(k) for k in CONTROLS},
        )

    return dict(
        **stats(record),
        rows=rows,
        summary=summary(rows),
        optional=summary([r for r in rows if not all(r["mandatory"])]),
        median_ns={
            key: median(r[key][1] for r in rows if key in r)
            if any(key in r for r in rows)
            else None
            for key in ("first", "repeat")
        },
    )


if __name__ == "__main__":
    print(
        json.dumps(analyze(measurement(40)), sort_keys=True, separators=(",", ":"), allow_nan=False)
    )
