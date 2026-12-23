"""Task-local ranking and deterministic whole-group packing."""

import asyncio
import json
import math
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from itertools import islice
from typing import Any, Literal

from .lexical import tfidf
from .protocol import DEFAULT_INSTRUCTIONS, SCHEMA, Block, envelope
from .tokens import MODE, count_tokens
from .views import Candidate, EvidenceError, Group, Ranges, gaps, snapshot

Excerpts = Literal["anchors", "query"]
Measure = Callable[[str], int]
Scorer = Callable[[str, Candidate], Awaitable[float]]


class BudgetError(ValueError):
    def __init__(self, required: int, budget: int):
        self.required, self.budget = required, budget
        super().__init__(f"protected input needs {required} units, budget is {budget}")


class ScoringUnavailable(Exception):
    """Raise only for a recoverable, fully accounted failure. Other errors propagate."""


class _InvalidScore(ValueError):
    """Multiple invalid values in one batch still constitute a single contract error."""


@dataclass(frozen=True, slots=True)
class Coverage:
    eligible: int
    requested: int
    attempted: int
    scored: int


@dataclass(frozen=True, slots=True)
class Decision:
    id: str
    group: str
    reason: str
    source_bytes: int
    retained: Ranges
    gaps: Ranges
    unexamined: Ranges
    score: float | None
    group_score: float | None


@dataclass(frozen=True, slots=True)
class Selection:
    """Send stdin and schema only. All other fields are local audit information."""

    stdin: bytes = field(repr=False)
    schema: bytes = field(repr=False)
    source_sha256: str
    stdin_bytes: int
    schema_bytes: int
    stdin_sha256: str
    schema_sha256: str
    before: int
    after: int
    budget: int
    counting_mode: str
    policy: str
    coverage: Coverage
    audit: tuple[Decision, ...]
    fallback_reason: str | None
    excerpts: Excerpts = "anchors"
    protection_sha256: str = ""

    @property
    def blocks(self) -> tuple[dict[str, Any], ...]:
        """Decode a fresh copy, so caller edits cannot mutate the selected payload."""
        return tuple(map(json.loads, self.stdin.splitlines()[1:-1]))

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(d.id for d in self.audit if d.retained)

    @property
    def omitted_ids(self) -> tuple[str, ...]:
        return tuple(d.id for d in self.audit if not d.retained)

    def verify(
        self,
        history: Iterable[Block],
        task: str,
        *,
        instructions: str = DEFAULT_INSTRUCTIONS,
        tools: Mapping[str, object] | None = None,
        measure: Measure = count_tokens,
        required_ranges: Iterable[tuple[str, int, int]] = (),
    ) -> None:
        """Rebuild selected bytes from the originals and verify both payloads before use."""
        if self.excerpts not in ("anchors", "query"):
            raise ValueError("unknown excerpt policy")
        head, tail = envelope(instructions, tools, task)
        full = snapshot(history)
        if tuple(d.id for d in self.audit) != tuple(v.block.id for g in full for v in g.views):
            raise ValueError("history or audit order changed")
        decisions = {d.id: d for d in self.audit}
        _require(full, decisions, required_ranges)
        selected = []
        for group in full:
            batch = tuple(v.block for v in group.views)
            desired = tuple(decisions[b.id].retained for b in batch)
            for b, kept in zip(batch, desired, strict=True):
                d = decisions[b.id]
                size = len(b.text.encode())
                if d.source_bytes != size or d.group != group.id or gaps(size, kept) != d.gaps:
                    raise ValueError("invalid audit provenance")
            if desired == tuple(v.ranges for v in group.views):
                selected.append(group)
            elif group.protection or self.policy == "full":
                raise ValueError("lost protected input")
            elif any(desired):
                for excerpt in group.choices(task if self.excerpts == "query" else None):
                    if desired == tuple(v.ranges for v in excerpt.views):
                        selected.append(excerpt)
                        break
                else:
                    raise ValueError("invalid excerpt or partial tool exchange")
        source_hash, source_count = _source(head, tail, full, measure)
        schema_cost = _count(measure, SCHEMA.decode())
        if (
            type(self.budget) is not int
            or _protection(full) != self.protection_sha256
            or self.schema != SCHEMA
            or self.stdin != _wire(head, tail, selected).encode()
            or self.stdin_bytes != len(self.stdin)
            or self.schema_bytes != len(SCHEMA)
            or sha256(self.stdin).hexdigest() != self.stdin_sha256
            or sha256(SCHEMA).hexdigest() != self.schema_sha256
            or source_hash != self.source_sha256
            or self.before != source_count + schema_cost
            or self.after != _count(measure, self.stdin.decode()) + schema_cost
            or self.counting_mode != (MODE if measure is count_tokens else "custom")
            or self.after > self.budget
        ):
            raise ValueError("controlled input verification failed")

    def to_dict(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "stdin": self.stdin.decode(),
            "schema": self.schema.decode(),
            "ids": self.ids,
            "omitted_ids": self.omitted_ids,
        }


def _protection(groups: list[Group]) -> str:
    # Bind flags by position without exposing them to the scorer or reader.
    flags = bytes(v.block.pinned + 2 * v.block.unresolved for g in groups for v in g.views)
    return sha256(flags).hexdigest()


def _require(
    groups: list[Group],
    decisions: dict[str, Decision],
    required: Iterable[tuple[str, int, int]],
) -> None:
    by_id: dict[str, list[tuple[int, int]]] = {}
    for key, start, end in required:
        if not isinstance(key, str) or type(start) is not int or type(end) is not int:
            raise ValueError("expected a source ID and integer offsets")
        if key not in decisions:
            raise EvidenceError("required record absent from source")
        by_id.setdefault(key, []).append((start, end))
    if by_id:
        for g in groups:
            for v in g.views:
                key = v.block.id
                if key not in by_id:
                    continue
                data = v.block.text.encode()
                for start, end in by_id[key]:
                    if not 0 <= start < end <= len(data):
                        raise ValueError("invalid required range")
                    if data[start] & 0xC0 == 0x80 or (end < len(data) and data[end] & 0xC0 == 0x80):
                        raise ValueError("required range splits a UTF-8 code point")
                    if not any(i <= start and end <= j for i, j in decisions[key].retained):
                        raise EvidenceError("required range absent from selected input")


def _count(measure: Measure, text: str) -> int:
    n = measure(text)
    if type(n) is not int or n < 0:
        raise ValueError("measure must return a nonnegative integer")
    return n


def _wire(head: str, tail: str, groups: Iterable[Group]) -> str:
    return head + "".join(g.lines for g in sorted(groups, key=lambda g: g.index)) + tail


def _source(head: str, tail: str, groups: list[Group], measure: Measure) -> tuple[str, int]:
    # o200k cannot merge across our closing brace + newline + opening brace.
    # Stream exact source bytes into the hash and avoid a transcript-sized token list.
    if measure is not count_tokens:
        text = _wire(head, tail, groups)
        return sha256(text.encode()).hexdigest(), _count(measure, text)
    digest = sha256(head.encode())
    units = count_tokens(head) + count_tokens(tail)
    for group in groups:
        units += group.tokens
        for v in group.views:
            digest.update(v.line.encode())
    digest.update(tail.encode())
    return digest.hexdigest(), units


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
    head, tail = envelope(instructions, tools, task)
    groups = snapshot(history)
    schema_cost = _count(measure, SCHEMA.decode())
    chosen = [g for g in groups if g.protection]
    source_hash, source_count = _source(head, tail, groups, measure)
    before = source_count + schema_cost
    minimum = (
        _count(measure, _wire(head, tail, chosen)) + schema_cost
        if measure is not count_tokens
        else before - sum(g.tokens for g in groups if not g.protection)
    )
    if minimum > input_budget:
        raise BudgetError(minimum, input_budget)

    def adding(current: int, g: Group) -> int:
        if measure is count_tokens:
            return current + g.tokens
        return _count(measure, _wire(head, tail, [*chosen, g])) + schema_cost

    policy = "full"
    scores: dict[str, float] = {}
    weights: dict[int, float] = {}
    reasons = {g.index: g.protection or "full" for g in groups}
    eligible: list[Group] = []
    candidate_count = requested = attempted = 0
    if before <= input_budget:
        chosen = groups
        used = before
    else:
        policy = "recency"
        limit = input_budget - minimum if measure is count_tokens else None
        for original in groups:
            if original.protection:
                continue
            for group in original.choices(task if excerpts == "query" else None, limit=limit):
                total = adding(minimum, group)
                if total <= input_budget:
                    eligible.append(group)
                    groups[group.index] = group
                    candidate_count += max(1, len(group.views) // 2)
                    break
            else:
                reasons[original.index] = "too_large"

        if scorer is not None and eligible:
            candidates = (c for group in eligible for c in group.candidates())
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

        used = minimum
        for g in sorted(eligible, key=lambda g: (-weights.get(g.index, 0), -g.index, g.id)):
            new_cost = adding(used, g)
            if new_cost <= input_budget:
                chosen.append(g)
                used = new_cost
                reasons[g.index] = policy
            else:
                reasons[g.index] = "budget"

    selected = {g.index for g in chosen}
    audit = []
    for g in groups:
        result_ids = {v.block.call_id: v.block.id for v in g.views if v.block.call_id}
        for v in g.views:
            b = v.block
            size = len(b.text.encode())
            kept = v.ranges if g.index in selected else ()
            score = scores.get(result_ids.get(b.id, b.id))
            audit.append(
                Decision(
                    b.id,
                    g.id,
                    reasons[g.index],
                    size,
                    kept,
                    gaps(size, kept),
                    gaps(size, v.ranges if score is not None else ()),
                    score,
                    weights.get(g.index),
                )
            )

    stdin = _wire(head, tail, chosen).encode()
    after = _count(measure, stdin.decode()) + _count(measure, SCHEMA.decode())
    if after != used or after > input_budget:
        raise ValueError("final input count changed")
    return Selection(
        stdin,
        SCHEMA,
        source_hash,
        len(stdin),
        len(SCHEMA),
        sha256(stdin).hexdigest(),
        sha256(SCHEMA).hexdigest(),
        before,
        after,
        input_budget,
        MODE if measure is count_tokens else "custom",
        policy,
        Coverage(candidate_count, requested, attempted, len(scores)),
        tuple(audit),
        "scorer_unavailable" if policy == "fallback" else None,
        excerpts,
        _protection(groups),
    )
