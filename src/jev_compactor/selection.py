"""Task-local ranking and deterministic whole-group packing."""

import asyncio
import json
import math
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any

from .protocol import DEFAULT_INSTRUCTIONS, SCHEMA, Block, envelope, exchanges
from .tokens import MODE, count_tokens
from .views import Candidate, Group, Ranges, gaps, view

Measure = Callable[[str], int]
Scorer = Callable[[str, Candidate], Awaitable[float]]


class BudgetError(ValueError):
    def __init__(self, required: int, budget: int):
        self.required, self.budget = required, budget
        super().__init__(f"protected input needs {required} units, budget is {budget}")


class ScoringUnavailable(Exception):
    """Raise only for a recoverable, fully accounted failure. Other errors propagate."""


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
    ) -> None:
        """Rebuild selected bytes from the originals and verify both payloads before use."""
        head, tail = envelope(instructions, tools, task)
        original = tuple(history)
        if tuple(d.id for d in self.audit) != tuple(b.id for b in original):
            raise ValueError("history or audit order changed")
        decisions = {d.id: d for d in self.audit}
        full: list[Group] = []
        selected = []
        for i, batch in enumerate(exchanges(original)):
            group = Group(i, tuple(map(view, batch)))
            full.append(group)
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
                for excerpt in group.choices():
                    if desired == tuple(v.ranges for v in excerpt.views):
                        selected.append(excerpt)
                        break
                else:
                    raise ValueError("invalid excerpt or partial tool exchange")
        source = _wire(head, tail, full)
        schema_cost = _count(measure, SCHEMA.decode())
        if (
            self.schema != SCHEMA
            or self.stdin != _wire(head, tail, selected).encode()
            or self.stdin_bytes != len(self.stdin)
            or self.schema_bytes != len(SCHEMA)
            or sha256(self.stdin).hexdigest() != self.stdin_sha256
            or sha256(SCHEMA).hexdigest() != self.schema_sha256
            or sha256(source.encode()).hexdigest() != self.source_sha256
            or self.before != _count(measure, source) + schema_cost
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


def _count(measure: Measure, text: str) -> int:
    n = measure(text)
    if type(n) is not int or n < 0:
        raise ValueError("measure must return a nonnegative integer")
    return n


def _wire(head: str, tail: str, groups: Iterable[Group]) -> str:
    return head + "".join(g.lines for g in sorted(groups, key=lambda g: g.index)) + tail


async def _rank(
    task: str, candidates: list[Candidate], scorer: Scorer
) -> tuple[dict[str, float], int]:
    """At most four in flight. Stop at the first incomplete batch. No retries."""
    scores: dict[str, float] = {}

    async def one(candidate: Candidate) -> None:
        try:
            score = await scorer(task, candidate)
        except ScoringUnavailable:
            return
        if type(score) not in (int, float) or not 0 <= score <= 3 or not math.isfinite(score):
            raise ValueError("score must be a finite number from 0 to 3")
        scores[candidate.id] = float(score)

    for start in range(0, len(candidates), 4):
        batch = [asyncio.create_task(one(c)) for c in candidates[start : start + 4]]
        try:
            await asyncio.gather(*batch)
        finally:
            for pending in batch:
                pending.cancel()
            await asyncio.gather(*batch, return_exceptions=True)
        if len(scores) != start + len(batch):
            return scores, start + len(batch)
    return scores, len(candidates)


async def compact(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    *,
    measure: Measure = count_tokens,
    scorer: Scorer | None = None,
    instructions: str = DEFAULT_INSTRUCTIONS,
    tools: Mapping[str, object] | None = None,
) -> Selection:
    """Fit an immutable history into a complete input budget. Default to offline recency."""
    if type(input_budget) is not int or input_budget < 0:
        raise ValueError("input_budget must be a nonnegative integer")
    head, tail = envelope(instructions, tools, task)
    groups = [
        Group(i, tuple(map(view, batch))) for i, batch in enumerate(exchanges(tuple(history)))
    ]
    schema_cost = _count(measure, SCHEMA.decode())

    def cost(rows: Iterable[Group]) -> int:
        return _count(measure, _wire(head, tail, rows)) + schema_cost

    source = _wire(head, tail, groups)
    before = _count(measure, source) + schema_cost
    source_hash = sha256(source.encode()).hexdigest()
    del source
    chosen = [g for g in groups if g.protection]
    minimum = cost(chosen)
    if minimum > input_budget:
        raise BudgetError(minimum, input_budget)

    # o200k cannot merge over the boundary between our closing '}\n' and opening '{'.
    # Arbitrary caller measures have no such guarantee. Always recount the final wire.
    fixed_costs: dict[int, int] = {}

    def adding(current: int, g: Group) -> int:
        if measure is not count_tokens:
            return cost([*chosen, g])
        if g.index not in fixed_costs:
            return current + count_tokens(g.lines)
        return current + fixed_costs[g.index]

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
        for original in groups:
            if original.protection:
                continue
            for group in original.choices():
                total = adding(minimum, group)
                if total <= input_budget:
                    fixed_costs[group.index] = total - minimum
                    eligible.append(group)
                    groups[group.index] = group
                    candidate_count += max(1, len(group.views) // 2)
                    break
            else:
                reasons[original.index] = "too_large"

        if scorer is not None and eligible:
            candidates = [c for group in eligible for c in group.candidates()]
            requested = len(candidates)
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
    )
