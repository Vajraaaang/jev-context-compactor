"""Offline v2 diagnostics. Only the original project fixtures are inputs."""

import asyncio
import json
import math
import random
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

from jev_compactor.views import snapshot
from pilot.replay import recording, report
from research.controls import compact
from research.controls.fixtures import LABELS, cases
from research.controls.synthetic import overlap

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "evidence/offline-v2-plan.json").read_bytes())
LEVELS = {"original": None, "1/8": 1, "1/4": 2, "1/2": 4, "3/4": 6, "all": 8}
METHODS = ("suffix", "recency", "overlap", "bm25", "recency+query", "overlap+query", "bm25+query")


def terms(text):
    return re.findall(r"\w+", text.casefold())


def bm25(task, candidates):
    """BM25 over actual candidate content. No source IDs, structural keys, or labels."""
    query = set(terms(task))
    docs = {}
    for candidate in candidates:
        words = Counter()
        for line in candidate.text.rstrip("\n").split("\n"):
            obj = json.loads(line)
            words.update(terms(obj.get("text", "")))
            for excerpt in obj.get("excerpts", []):
                words.update(terms(excerpt["text"]))
        docs[candidate.id] = words
    n = len(docs)
    avg = sum(d.total() for d in docs.values()) / n if n else 0
    df = Counter(t for doc in docs.values() for t in doc if t in query)
    idf = {t: math.log1p((n - freq + 0.5) / (freq + 0.5)) for t, freq in df.items()}
    scores = {}
    for name, doc in docs.items():
        norm = 1.2 * (0.25 + 0.75 * doc.total() / (avg or 1))
        scores[name] = math.fsum(
            idf[t] * doc[t] * 2.2 / (doc[t] + norm) for t in sorted(query.intersection(doc))
        )
    scale = max(scores.values(), default=0) or 1
    return {name: 3 * (value / scale) for name, value in scores.items()}


async def lexical(case, cap, mode):
    pool = []

    async def see(task, candidate):
        pool.append(candidate)
        return 1.5

    args = (case.history, case.task, cap)
    await compact(*args, scorer=see, excerpts=mode)
    scores = bm25(case.task, pool)

    async def score(task, candidate):
        return scores[candidate.id]

    return await compact(*args, scorer=score, excerpts=mode)


async def suffix(case, cap, floor):
    """Most recent contiguous suffix of complete exchanges plus required material."""
    groups = snapshot(case.history)
    take = {g.index for g in groups if g.protection}
    available = cap - floor
    for g in reversed(groups):
        if g.protection:
            continue
        if g.tokens > available:
            break
        take.add(g.index)
        available -= g.tokens
    history = tuple(v.block for g in groups if g.index in take for v in g.views)
    out = await compact(history, case.task, cap)
    out.verify(history, case.task)
    if out.policy != "full":
        raise ValueError("suffix failure")
    return out


def observation(case, out):
    kept = {d.id: d.retained for d in out.audit if d.retained}
    for group in snapshot(case.history):
        count = sum(v.block.id in kept for v in group.views)
        if count not in (0, len(group.views)) or (group.protection and not count):
            raise ValueError("integrity violation")
    source = {b.id: b.text.encode() for b in case.history}
    hits = sum(
        any(text.encode() in source[id][i:j] for i, j in kept.get(id, ()))
        for id, text in LABELS[case.name]
    )
    return [hits, out.after, out.stdin_sha256]


async def evaluate():
    recorded = await report(recording())
    rows = []
    for case, r in zip(cases(), recorded["cases"], strict=True):
        history = case.history
        required = tuple(v.block for g in snapshot(history) if g.protection for v in g.views)
        floor = (await compact(required, case.task, 2**63 - 1)).after
        full = await compact(history, case.task, 2**63 - 1)
        if full.policy != "full" or full.after != r["before"]:
            raise ValueError("uncompressed control failure")
        for level, units in LEVELS.items():
            cap = case.budget if units is None else floor + (full.before - floor) * units // 8
            row = dict(
                case=case.name,
                level=level,
                cap=cap,
                required=r["required"],
                floor=floor,
                full=full.before,
                methods={},
            )
            for name in METHODS:
                mode = "query" if name.endswith("+query") else "anchors"
                if name == "suffix":
                    out = await suffix(case, cap, floor)
                else:
                    if name.startswith("bm25"):
                        out = await lexical(case, cap, mode)
                    else:
                        scorer = overlap if name.startswith("overlap") else None
                        out = await compact(history, case.task, cap, scorer=scorer, excerpts=mode)
                    out.verify(history, case.task)
                row["methods"][name] = observation(case, out)
                if out.after > cap or (level == "all" and out.stdin != full.stdin):
                    raise ValueError("bad cap or full control")
                if (
                    level == "original"
                    and name in ("recency", "overlap")
                    and out.stdin_sha256 != r["policies"][name]["stdin_sha256"]
                ):
                    raise ValueError("v1 drift")
            if level == "original":
                old = r["policies"]["jev"]
                row["methods"]["jev-recorded"] = [old["hits"], old["after"], old["stdin_sha256"]]
            rows.append(row)
    return rows


def points(rows):
    grid = []
    for level in LEVELS:
        cases_at = [row for row in rows if row["level"] == level]
        for m in cases_at[0]["methods"]:
            grid.append(
                dict(
                    level=level,
                    method=m,
                    all=sum(r["methods"][m][0] == r["required"] for r in cases_at),
                    clues=sum(r["methods"][m][0] for r in cases_at),
                    tokens=sum(r["methods"][m][1] for r in cases_at),
                )
            )
    for p in grid:
        if p["method"] == "jev-recorded":
            p["frontier"] = None
        else:
            p["frontier"] = not any(
                q["method"] != "jev-recorded"
                and q["tokens"] <= p["tokens"]
                and q["all"] >= p["all"]
                and (q["tokens"] < p["tokens"] or q["all"] > p["all"])
                for q in grid
            )
    return grid


def contrasts(rows):
    """Fixed case-weighted contrasts, resampling entire related families."""
    original = {r["case"]: r for r in rows if r["level"] == "original"}
    families = list(PLAN["families"].values())
    pairs = [("jev-recorded", m) for m in METHODS] + [
        (m + "+query", m) for m in ("recency", "overlap", "bm25")
    ]
    result = []
    for left, right in pairs:
        diff = {
            c: int(r["methods"][left][0] == r["required"])
            - int(r["methods"][right][0] == r["required"])
            for c, r in original.items()
        }
        rng = random.Random(42)

        def effect(groups, diff=diff):
            items = [diff[c] for group in groups for c in group]
            return sum(items) / len(items) * 100

        loo = [effect(families[:i] + families[i + 1 :]) for i in range(len(families))]
        draws = sorted(effect(rng.choices(families, k=len(families))) for _ in range(10000))
        lo, hi = draws[249], draws[9749]
        result.append(
            dict(
                left=left,
                right=right,
                wins=list(diff.values()).count(1),
                losses=list(diff.values()).count(-1),
                ties=list(diff.values()).count(0),
                delta_pp=effect(families),
                loo_pp=[min(loo), max(loo)],
                bootstrap_pp=[lo, hi] if lo < hi else None,
            )
        )
    return result


def main():
    rows = asyncio.run(evaluate())
    out = {
        "protocol": PLAN["study"],
        "analysis_sha256": sha256(Path(__file__).read_bytes()).hexdigest(),
        "fields": ["retained_clues", "local_tokens", "stdin_sha256"],
        "observations": rows,
        "points": points(rows),
        "paired": contrasts(rows),
    }
    print(json.dumps(out, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
