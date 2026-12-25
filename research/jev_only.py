"""V7 offline checks. Frozen v1 scores and unsent new plans are disjoint."""

import asyncio
import hashlib
import json
import random
from collections import OrderedDict, defaultdict
from pathlib import Path
from statistics import mean

from jev_compactor import Block, JevLimitError, Transcript, count_tokens
from jev_compactor.protocol import dumps
from jev_compactor.views import snapshot
from pilot.fixture_plan import FREEZE, fingerprint, frozen, request_body
from pilot.replay import _ranking, recording, report
from research.legacy import plan

from .ablation import PLAN as FAMILIES
from .ablation import bm25
from .controls import _choices, compact
from .controls.evaluation import _evidence
from .controls.fixtures import cases
from .measure import fingerprint as source_hash
from .pairs import workload
from .provenance import DATA

PROTOCOL = DATA / "jev-only-v7-plan.json"


def paired(rows, control):
    by_family = defaultdict(list)
    counts = [0] * 4
    for r in rows:
        a, b = (r["policies"][m]["hits"] == r["required"] for m in ("jev", control))
        counts[0 if a and not b else 1 if b and not a else 2 if a else 3] += 1
        by_family[r["family"]].append(int(a) - int(b))
    groups = list(by_family.values())
    rng = random.Random(42)

    def effect(items):
        return round(100 * mean(v for g in items for v in g), 2)

    loo = [effect(groups[:i] + groups[i + 1 :]) for i in range(len(groups))]
    draws = sorted(effect(rng.choices(groups, k=len(groups))) for _ in range(10000))
    return dict(
        counts=counts,
        delta_pp=effect(groups),
        omit_pp=[min(loo), max(loo)],
        interval_pp=[draws[249], draws[9749]],
    )


async def original():
    recorded = await report(recording())
    expected = json.loads(FREEZE.read_bytes())["cases"]
    reference = await frozen()
    rows = recorded["cases"]
    names = {name: family for family, keys in FAMILIES["families"].items() for name in keys}
    for case, r, manifest in zip(cases(), rows, expected, strict=True):
        r["family"] = names[case.name]
        pool = []

        async def collect(task, candidate, pool=pool):
            pool.append(candidate)
            return 1.5

        args = (case.history, case.task, case.budget)
        view = await compact(*args, scorer=collect)
        if {c.id: fingerprint(case.task, c) for c in pool} != manifest["candidates"]:
            raise ValueError("changed candidate content")
        bm = bm25(case.task, pool)

        async def score(task, candidate, bm=bm):
            return bm[candidate.id]

        for name, method in (("tfidf", "tfidf"), ("bm25", score)):
            out = await compact(*args, scorer=method)
            out.verify(case.history, case.task)
            if out.before != r["before"] or out.coverage.scored != len(pool):
                raise ValueError("case or coverage changed")
            r["policies"][name] = dict(
                hits=_evidence(case, out),
                after=out.after,
                stdin_sha256=out.stdin_sha256,
                selection={d.id: d.retained for d in out.audit if d.retained},
                ranking=_ranking(case, out, view),
            )
    summary = {}
    for m in rows[0]["policies"]:
        cells = [r["policies"][m] for r in rows]
        ranks = [s["ranking"] for s in cells if s["ranking"] is not None]
        if len(ranks) != recorded["rank_cases"]:
            raise ValueError("mismatched rank eligibility")
        summary[m] = dict(
            complete=sum(s["hits"] == r["required"] for r, s in zip(rows, cells, strict=True)),
            spans=sum(s["hits"] for s in cells),
            packed=sum(s["after"] for s in cells),
            rank=round(mean(ranks), 6),
            paired=paired(rows, m) if m != "jev" else None,
            payload_changes=sum(
                s["stdin_sha256"] != r["policies"]["jev"]["stdin_sha256"]
                for s, r in zip(cells, rows, strict=True)
            ),
        )
    return dict(
        rows=rows,
        summary=summary,
        requests=len(reference),
        rank_n=recorded["rank_cases"],
        measured_input=recorded["input_tokens"],
        local_request_estimate=sum(
            count_tokens(dumps(request_body(t, c))) for t, c in reference.values()
        ),
    )


def fits(labels, lookup, available):
    costs = {}
    for key, a, b in labels:
        if key not in lookup:
            return False
        group, cost, ranges = lookup[key]
        if not any(i <= a and b <= j for i, j in ranges):
            return False
        costs[group] = cost
    return sum(costs.values()) <= available


def ceiling(problem, labels, available):
    lookup = {}
    for group in snapshot(problem.history):
        if group.protection:
            for v in group.views:
                lookup[v.block.id] = (group.id, 0, v.ranges)
            continue
        for g in _choices(group, problem.task, "query"):
            if g.tokens <= available:
                for v in g.views:
                    lookup[v.block.id] = (g.id, g.tokens, v.ranges)
                break
    return fits(labels, lookup, available)


def dry(problem, labels, cap):
    arms = {}
    prior = None
    for size in (1, 8):
        try:
            p = plan(problem.history, problem.task, cap, batch_size=size)
        except JevLimitError as exc:
            arms[str(size)] = {"limit": str(exc)}
            continue
        # Inspect evidence only after plan construction. No label enters the product.
        evidence = [
            value
            for req in p.requests
            for value in json.loads(req.body)["state"]["evidence"].values()
        ]
        if prior is not None and evidence != prior:
            raise ValueError("batching changed the exact evidence")
        prior = evidence
        if len(set(req.body for req in p.requests)) != len(p.requests):
            raise ValueError("duplicate bodies")
        arms[str(size)] = dict(
            questions=len(evidence),
            requests=len(p.requests),
            local_tokens=sum(count_tokens(req.body.decode()) for req in p.requests),
            body_bytes=sum(len(req.body) for req in p.requests),
            manifest=hashlib.sha256(dumps([r.digest for r in p.requests]).encode()).hexdigest(),
        )
    if prior is None:
        return dict(plans=arms, visible=None)
    seen = defaultdict(list)
    for g in p._options:
        for v in g.views:
            item = json.loads(v.line)
            pieces = [item["text"]] if "text" in item else [x["text"] for x in item["excerpts"]]
            for (i, j), piece in zip(v.ranges, pieces, strict=True):
                if v.block.text.encode()[i:j].decode() != piece:
                    raise ValueError("invalid source view")
                seen[v.block.id].append((i, j))
    for b in problem.history:
        cursor = 0
        for a, z in sorted(seen.get(b.id, ())):
            if a > cursor:
                raise ValueError("page gap")
            cursor = max(cursor, z)
        if b.id in seen and cursor != len(b.text.encode()):
            raise ValueError("missing bytes")
    return dict(
        plans=arms, visible=[any(i <= a and b <= j for i, j in seen[k]) for k, a, b in labels]
    )


def grid():
    result = []
    for case in json.loads((DATA / "local-quality-v3.json").read_bytes())["cases"]:
        f, pos, var = (case[k] for k in ("family", "position", "variant"))
        problem, labels, _ = workload(f, pos, var)
        for key, cells in case["results"].items():
            cap = int(key)
            upper = ceiling(problem, labels, cap - case["floor"])
            tfidf = all(cells["tfidf+query"]["hits"])
            if tfidf and not upper:
                raise ValueError("impossible upper bound")
            result.append(
                dict(
                    family=f,
                    position=pos,
                    variant=var,
                    cap=cap,
                    ceiling=upper,
                    tfidf=tfidf,
                    **dry(problem, labels, cap),
                )
            )
    return result


def growth():
    t = Transcript()
    lru = OrderedDict()
    trace = []
    for step in range(34):
        if step < 32:
            t.append(Block(f"m{step}", f"Message {step} about the build."))
        task = "Inspect tests" if step == 32 else "Inspect build"
        requests = plan(t, task, 280).requests
        misses = 0
        for r in requests:
            if r.digest not in lru:
                misses += 1
                lru[r.digest] = None
                if len(lru) > 64:
                    lru.popitem(last=False)
            else:
                lru.move_to_end(r.digest)
        trace.append([len(requests), misses])
    return trace


def main():
    return dict(
        study=json.loads(PROTOCOL.read_bytes())["id"],
        library=source_hash(),
        protocol=hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        original=asyncio.run(original()),
        planning=grid(),
        reuse=growth(),
        new_provider_requests=0,
    )


if __name__ == "__main__":
    print(json.dumps(main(), separators=(",", ":"), sort_keys=True, allow_nan=False))
