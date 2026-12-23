"""Research-only scoring of the exact Jev candidate strings through the shared packer."""

import json
import math
import re
from collections import Counter

from jev_compactor.engine import _packing_unit
from jev_compactor.selection import Coverage, _finish

from ..ablation import bm25
from .lexical import tfidf
from .synthetic import overlap
from .views import Candidate

CONTROLS = ("tfidf", "bm25", "char3", "rrf", "split", "overlap", "recency")


def _grams(parts):
    grams = Counter()
    for text in parts:
        text = " ".join(text.casefold().split())
        grams.update(text[i : i + 3] for i in range(len(text) - 2))
    return grams


def _content(candidate):
    for line in candidate.text.strip().split("\n"):
        obj = json.loads(line)
        if "text" in obj:
            yield obj["text"]
        for part in obj.get("excerpts", ()):
            yield part["text"]


def trigram(task, pool):
    docs = {c.id: _grams(_content(c)) for c in pool}
    df = Counter(g for doc in docs.values() for g in doc)

    def normalized(counts):
        weights = {
            g: (1 + math.log(n)) * (1 + math.log((1 + len(pool)) / (1 + df[g])))
            for g, n in counts.items()
            if g in df
        }
        norm = math.sqrt(math.fsum(v * v for v in weights.values())) or 1
        return {g: w / norm for g, w in weights.items()}

    query = normalized(_grams([task]))
    return {
        k: min(3.0, 3 * math.fsum(query.get(g, 0) * v for g, v in normalized(doc).items()))
        for k, doc in docs.items()
    }


def order(scores, options):
    return sorted(range(len(options)), key=lambda i: (-scores[str(i)], -options[i].index, i))


async def score(task, p):
    options = p._options
    pool = [Candidate(str(i), g.lines) for i, g in enumerate(options)]
    wire = [v for r in p.requests for v in json.loads(r.body)["state"]["evidence"].values()]
    if [c.text for c in pool] != wire or not wire:
        raise ValueError("unmatched or missing views")
    methods = dict(tfidf=await tfidf(task, pool), bm25=bm25(task, pool), char3=trigram(task, pool))
    fused = Counter()
    for values in methods.values():
        for rank, i in enumerate(order(values, options), 1):
            fused[str(i)] += 1 / (60 + rank)
    methods["rrf"] = fused
    clauses = [s.strip() for s in re.split(r"[?]+", task) if s.strip()]
    orders = [order(await tfidf(q, pool), options) for q in clauses]
    sequence = dict.fromkeys(i for group in zip(*orders, strict=True) for i in group)
    methods["split"] = {
        str(i): 3 * (len(pool) - rank) / len(pool) for rank, i in enumerate(sequence)
    }
    methods["overlap"] = {c.id: await overlap(task, c) for c in pool}
    methods["recency"] = {c.id: 0.0 for c in pool}
    return methods


def control(p, values):
    if set(values) != {str(i) for i in range(len(p._options))}:
        raise ValueError("unscored alternatives")
    best = {}
    weights = {}
    for i in order(values, p._options):
        g = p._options[i]
        if g.index not in best:
            best[g.index] = _packing_unit(p._ctx, g)
            weights[g.index] = values[str(i)]
    scores = {v.block.id: weights[g.index] for g in best.values() for v in g.views}
    return _finish(
        p._ctx, list(best.values()), weights, scores, "control", Coverage(*(len(p._options),) * 4)
    )
