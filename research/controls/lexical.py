"""Request-local sparse ranking over the exact candidate views exposed to a scorer."""

import asyncio
import json
import math
import re
from collections import Counter
from collections.abc import Iterable

from research.controls.views import Candidate


def _words(text: str) -> Iterable[str]:
    return (m[0] for m in re.finditer(r"\w+", text.casefold()))


async def tfidf(task: str, candidates: Iterable[Candidate]) -> dict[str, float]:
    """Smoothed IDF and log TF, cosine scaled to [0, 3]. No cross-request index."""
    documents: dict[str, Counter[str]] = {}
    frequency: Counter[str] = Counter()
    for index, candidate in enumerate(candidates):
        if index % 64 == 0:
            await asyncio.sleep(0)
        counts: Counter[str] = Counter()
        for line in candidate.text.rstrip("\n").split("\n"):
            row = json.loads(line)
            counts.update(_words(row.get("text", "")))
            for excerpt in row.get("excerpts", ()):
                counts.update(_words(excerpt["text"]))
        documents[candidate.id] = counts
        frequency.update(counts.keys())
    idf = {word: 1 + math.log((1 + len(documents)) / (1 + n)) for word, n in frequency.items()}

    def unit(counts: Counter[str]) -> dict[str, float]:
        weights = {word: (1 + math.log(n)) * idf[word] for word, n in counts.items() if word in idf}
        norm = math.sqrt(math.fsum(x * x for x in weights.values())) or 1
        return {word: x / norm for word, x in weights.items()}

    query = unit(Counter(_words(task)))
    scores = {}
    for index, (key, doc) in enumerate(documents.items()):
        if index % 64 == 0:
            await asyncio.sleep(0)
        similarity = math.fsum(weight * query.get(word, 0.0) for word, weight in unit(doc).items())
        scores[key] = min(3.0, 3 * similarity)
    return scores
