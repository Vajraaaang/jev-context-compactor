"""Offline-only historical controls. These are never installed with the library."""

import asyncio
import math
import re
from collections.abc import Awaitable, Callable, Iterable, Mapping
from itertools import islice
from typing import Literal

from jev_compactor import Block, Selection, count_tokens
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS
from jev_compactor.selection import Coverage, Measure, _finish, _prepare
from jev_compactor.views import _WIDTHS, Group

from .lexical import tfidf
from .synthetic import overlap as word_overlap
from .views import Candidate, choices
from .views import candidates as pair_candidates

__all__ = ["Candidate", "Scorer", "ScoringUnavailable", "compact", "word_overlap"]
Excerpts = Literal["anchors", "query"]
Scorer = Callable[[str, Candidate], Awaitable[float]]
_WORDS = re.compile(r"\w+")


class ScoringUnavailable(Exception):
    """Raise only for a recoverable, fully accounted failure. Other errors propagate."""


class _InvalidScore(ValueError):
    """Multiple invalid values in one batch still constitute a single contract error."""


def _focus(text: str, terms: set[str]) -> int | None:
    """Byte midpoint of the first line with the most distinct query terms."""
    best = 0
    winner = None
    for line in re.finditer(r"[^\r\n]+", text):
        value = line[0]
        # On short ASCII lines folding cannot change word boundaries. Keep
        # other lines streaming so a huge single-line log needs no word list.
        if len(value) <= _WIDTHS[0] and value.isascii():
            matches = len(terms.intersection(_WORDS.findall(value.casefold())))
        else:
            matches = len(terms.intersection(m[0].casefold() for m in _WORDS.finditer(value)))
        if matches > best:
            best = matches
            winner = line
            if best == len(terms):
                break
    if winner is None:
        return None
    # No window can contain a whole oversized line. Anchor on a real match,
    # using original offsets even when case folding expands a character.
    center = (winner.start() + winner.end()) // 2
    if len(winner[0].encode()) > _WIDTHS[0]:
        word = next(m for m in re.finditer(r"\w+", winner[0]) if m[0].casefold() in terms)
        center = winner.start() + (word.start() + word.end()) // 2
    return len(text[:center].encode())


def _choices(self, task, mode, limit=None):
    query = task if mode == "query" else None
    terms = {m[0].casefold() for m in re.finditer(r"\w+", query)} if query else set()
    points = {
        v.block.id: _focus(v.block.text, terms)
        for v in self.views
        if terms and v.block.role == "result" and v.ranges[0][1] > 24
    }
    return choices(self, points, limit=limit)


class ControlSelection(Selection):
    _layouts = ("anchors", "query")

    @property
    def fallback_reason(self):
        return "scorer_unavailable" if self.policy == "fallback" else None

    def _alternatives(self, group, task):
        return _choices(group, task, self.excerpts)


async def _rank(
    task: str, candidates: Iterable[Candidate], scorer: Scorer
) -> tuple[dict[str, float], int]:
    """At most four in flight. Stop at the first incomplete batch. No retries."""
    scores: dict[str, float] = {}

    async def one(candidate: Candidate) -> None:
        try:
            score = await scorer(task, candidate)
        except ScoringUnavailable:
            return
        if type(score) not in (int, float) or not 0 <= score <= 3 or not math.isfinite(score):
            raise _InvalidScore("score must be a finite number from 0 to 3")
        scores[candidate.id] = float(score)

    pending = iter(candidates)
    attempted = 0
    while chunk := tuple(islice(pending, 4)):
        batch = [asyncio.create_task(one(c)) for c in chunk]
        attempted += len(batch)
        try:
            await asyncio.gather(*batch)
        except BaseException as primary:
            for job in batch:
                job.cancel()
            settled = await asyncio.gather(*batch, return_exceptions=True)
            other = [
                e
                for e in settled
                if isinstance(e, BaseException)
                and e is not primary
                and not isinstance(e, asyncio.CancelledError)
            ]
            if (
                other
                and isinstance(primary, _InvalidScore)
                and all(isinstance(e, _InvalidScore) for e in other)
            ):
                primary.add_note(f"{1 + len(other)} invalid scores in the batch")
            elif other:
                raise BaseExceptionGroup("concurrent scoring failures", [primary, *other]) from None
            raise
        if len(scores) != attempted:
            break
    return scores, attempted


async def compact(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    *,
    measure: Measure = count_tokens,
    scorer: Scorer | Literal["tfidf"] | None = None,
    excerpts: Excerpts = "anchors",
    instructions: str = DEFAULT_INSTRUCTIONS,
    tools: Mapping[str, object] | None = None,
) -> Selection:
    """Fit history, trusted controls, task and response schema in one input budget.

    Use a Transcript to amortize rendering. Default to newest-first selection.
    Use scorer="tfidf" for corpus-aware ranking, word_overlap or an async callback.
    For oversized tool text, excerpts="query" allows a fourth matching-line window.
    """
    if scorer is not None and not callable(scorer) and scorer != "tfidf":
        raise ValueError("scorer must be an async callback, 'tfidf' or None")
    if excerpts not in ("anchors", "query"):
        raise ValueError("excerpts must be anchors or query")
    if type(input_budget) is not int or input_budget < 0:
        raise ValueError("input_budget must be a nonnegative integer")

    ctx = _prepare(history, task, input_budget, measure, instructions, tools)
    before, minimum, groups = ctx.before, ctx.minimum, ctx.groups
    adding = ctx.adding
    policy = "full"
    scores: dict[str, float] = {}
    weights: dict[int, float] = {}
    eligible: list[Group] = []
    candidate_count = requested = attempted = 0
    if before > input_budget:
        policy = "recency"
        limit = input_budget - minimum if measure is count_tokens else None
        for original in groups:
            if original.protection:
                continue
            for group in _choices(original, task, excerpts, limit):
                total = adding(minimum, group)
                if total <= input_budget:
                    eligible.append(group)
                    candidate_count += max(1, len(group.views) // 2)
                    break

        if scorer is not None and eligible:
            candidates = (c for group in eligible for c in pair_candidates(group))
            requested = candidate_count
            if isinstance(scorer, str):
                scores = await tfidf(task, candidates)
                attempted = requested
            else:
                scores, attempted = await _rank(task, candidates, scorer)
            if len(scores) == requested:
                policy = "ranked"
                weights = {
                    g.index: max(scores[v.block.id] for v in g.views if v.block.role != "call")
                    for g in eligible
                }
            else:
                policy = "fallback"

    if not weights:
        eligible.reverse()  # Historical recency and unavailable-scorer controls only.
    return _finish(
        ctx,
        eligible,
        weights,
        scores,
        policy,
        Coverage(candidate_count, requested, attempted, len(scores)),
        excerpts=excerpts,
        kind=ControlSelection,
    )
