"""Compare verified whole-state and split Jev decisions without making new requests."""

import json
from collections import defaultdict
from dataclasses import asdict

from ..provenance import DATA
from .actions import contrast
from .analysis import accounting, latency, responses
from .journal import check
from .v16 import outcome
from .v24 import resolve
from .v28 import CONTROLS, TAILS, comparisons, prepare, series


def summary(rows):
    result = {}
    for method in ("joint", "split", *CONTROLS):
        group = [r["arms"][method] for r in rows if r["arms"][method]["correct"] is not None]
        result[method] = dict(
            assigned=len(rows),
            observed=len(group),
            complete=sum(v["correct"] for v in group),
            packed=sum(v["after"] for v in group),
            stale=sum(v["stale"] for v in group),
            unsigned=sum(v["unsigned"] for v in group),
            cold_input=sum(v.get("cold_input", 0) for v in group),
            incremental_input=sum(v.get("incremental_input", 0) for v in group),
        )
    return result


def grade(observed, case):
    updated = case.variant == "updated"
    return dict(
        **observed,
        correct=observed["outcome"] == "hit",
        stale=updated and observed["risk"][0],
        unsigned=any(observed["risk"][int(updated) :]),
    )


def analyze(record):
    spec, reqs, _ = prepare()
    check(record["definition"] == asdict(spec))
    entries = record["attempts"]
    replies = responses(reqs, record)
    results = {r["digest"]: r["result"] for r in entries if "result" in r}
    manifest = json.loads((DATA / "jev-v28-manifest.json").read_bytes())
    times = {r[0]: r[1:] for r in record.get("timings", [])}
    check(len(times) == len(record.get("timings", [])))
    if record["complete"]:
        check(set(times) == set(range(576)))
    timings = defaultdict(list)
    families = list(series())
    current = []
    initial = []
    assignments = defaultdict(list)
    by_index = {r["index"]: r for r in entries}
    for i, u in enumerate(families):
        previous = None
        for j, (size, arm, c, p) in enumerate(comparisons(u)):
            key = 9 * i + j
            fixed = manifest["trials"][i][str(size)]
            if size != previous:
                row = dict(
                    domain=c.domain,
                    objective=u.objective,
                    kind=c.variant,
                    append=size,
                    arms={},
                    cap=c.cap,
                    before=p.before,
                    source=fixed["source"],
                )
                for k, v in fixed["baseline"].items():
                    row["arms"][k] = grade(v, c)
                (current if size else initial).append(row)
                previous = size
            if key in by_index:
                assignments[arm].append(by_index[key])
            if key in times:
                prep, decision, verify, hits = times[key]
                check(prep >= 0 and min(decision, verify) > 0 and hits == int(arm == "split"))
                timings[arm].append((prep, decision, verify, hits))
            out = resolve(p, replies, c)
            if out is None:
                row["arms"][arm] = dict(correct=None)
                continue
            check(
                out.source_sha256 == fixed["source"]
                and len(out.ids) == 3
                and out.coverage.scored == 8 + size
            )
            measured = grade(outcome(c, out), c)
            row["arms"][arm] = dict(
                **measured,
                cold_input=sum(results[r.digest]["input_tokens"] for r in p.requests),
                incremental_input=results[p.requests[-1].digest]["input_tokens"],
                scores=[x for r in out.receipts for x in r.scores],
            )
    check(len(current) == 256 and len(initial) == 64)
    strata = {}
    for name in ("updated", "unchanged", "all"):
        group = [r for r in current if name in ("all", r["kind"])]
        strata[name] = dict(
            summary=summary(group),
            change=contrast(group, "split", primary="joint", comparisons=1),
            controls={k: contrast(group, k, primary="joint", comparisons=5) for k in CONTROLS},
            sizes={s: summary([r for r in group if r["append"] == s]) for s in TAILS},
        )
    costs = {}
    for arm in ("initial", "split", "joint"):
        costs[arm] = dict(
            usage=accounting(assignments[arm]),
            hits=sum(row[3] for row in timings[arm]),
            **{
                name: latency([t[n] for t in timings[arm]])
                for n, name in enumerate(("prep_ns", "compact_ns", "verify_ns"))
            },
        )
    check(not record["complete"] or costs["split"]["hits"] == 256)
    gate = False
    if record["complete"]:
        primary = strata["updated"]["change"]
        other = strata["unchanged"]["change"]
        gate = (
            primary["bounds_pp"][0] >= 10
            and primary["marginal95_pp"][0] > 0
            and min(v[0] for v in primary["leave_out_pp"].values()) >= 0
            and all(
                cell["joint"]["complete"] >= cell["split"]["complete"]
                for cell in strata["updated"]["sizes"].values()
            )
            and other["bounds_pp"][0] >= -5
            and costs["joint"]["usage"]["cost_nano"] <= 5 * costs["split"]["usage"]["cost_nano"]
            and costs["joint"]["compact_ns"]["median"] <= 2 * costs["split"]["compact_ns"]["median"]
        )
    return dict(
        complete=record["complete"],
        recommend_joint=gate,
        arms=costs,
        strata=strata,
        initial=initial,
        rows=current,
        usage=accounting(entries),
        elapsed_ns=record.get("elapsed_ns"),
        peak_bytes=record.get("peak_bytes"),
        attempt_ns=latency([s["attempt_ns"] for s in results.values()]),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            analyze(json.loads((DATA / "jev-v28-measured.json").read_bytes())),
            separators=(",", ":"),
            sort_keys=True,
            allow_nan=False,
        )
    )
