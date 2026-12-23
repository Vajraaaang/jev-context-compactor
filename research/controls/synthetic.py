"""Toy rankings. No fixture names, labels, history or ground truth."""

import json
import re

from research.controls.views import Candidate


def _terms(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", text.casefold())) - {
        "the",
        "and",
        "what",
        "for",
        "was",
        "how",
        "did",
        "give",
        "are",
        "from",
    }


async def overlap(task: str, candidate: Candidate) -> float:
    """A favorable control when evidence shares the user's exact words."""
    terms = _terms(task)
    words: set[str] = set()
    for row in map(json.loads, candidate.text.split("\n")[:-1]):
        words.update(_terms(row.get("text", "")))
        for part in row.get("excerpts", []):
            words.update(_terms(part["text"]))
    return 3 * len(terms & words) / max(len(terms), 1)


async def tied(task: str, candidate: Candidate) -> float:
    return 1.5


async def reversed_overlap(task: str, candidate: Candidate) -> float:
    """Adverse control that deliberately rewards weaker lexical matches."""
    return 3 - await overlap(task, candidate)
