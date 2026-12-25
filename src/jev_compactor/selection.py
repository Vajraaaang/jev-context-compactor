"""Task-local ranking and deterministic whole-group packing."""

import json
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Any, ClassVar

from .jev import JevError, Receipt
from .projection import Omission, Projection, Provider, Resources, Tools, projection
from .protocol import DEFAULT_INSTRUCTIONS, SCHEMA, Block, dumps
from .tokens import MODE, count_tokens
from .views import _WIDTHS, EvidenceError, Group, Ranges, gaps, pages, snapshot, view

Measure = Callable[[str], int]
Requirement = tuple[str, int, int]


class BudgetError(ValueError):
    def __init__(self, required: int, budget: int):
        self.required, self.budget = required, budget
        super().__init__(f"protected input needs {required} units, budget is {budget}")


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


def _audit_hash(
    policy: str,
    coverage: Coverage,
    rows: Iterable[Decision],
    receipts: tuple[Receipt, ...],
) -> str:
    data = [
        policy,
        [coverage.eligible, coverage.requested, coverage.attempted, coverage.scored],
        [
            [
                d.id,
                d.group,
                d.reason,
                d.source_bytes,
                d.retained,
                d.gaps,
                d.unexamined,
                d.score,
                d.group_score,
            ]
            for d in rows
        ],
        [
            [
                r.digest,
                r.origin,
                r.scores,
                r.confidence,
                r.probabilities,
                r.input_tokens,
                r.output_tokens,
            ]
            for r in receipts
        ],
    ]
    return sha256(dumps(data).encode()).hexdigest()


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
    _layouts: ClassVar[tuple[str, ...]] = ("pages", "tiles")
    excerpts: str = "pages"
    protection_sha256: str = ""
    receipts: tuple[Receipt, ...] = ()
    provider: Provider = "jsonl"
    manifest: tuple[Omission, ...] = ()
    recoverable: bool = False
    binding_sha256: str = ""
    audit_sha256: str = ""

    def _alternatives(self, group: Group, task: str) -> Iterator[Group]:
        for width in _WIDTHS:
            yield from pages(group, width)

    @property
    def blocks(self) -> tuple[dict[str, Any], ...]:
        """Decode a fresh copy, so caller edits cannot mutate the selected payload."""
        if self.provider != "jsonl":
            payload = json.loads(self.stdin)
            return tuple(payload["input" if self.provider == "responses" else "messages"])
        return tuple(
            r for r in map(json.loads, self.stdin.splitlines()[1:-1]) if "omitted" not in r
        )

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(d.id for d in self.audit if d.retained)

    @property
    def omitted_ids(self) -> tuple[str, ...]:
        return tuple(d.id for d in self.audit if not d.retained)

    def _wire_types(self) -> bool:
        # Python equality alone accepts mutable bytearrays as bytes, and
        # booleans or integral floats as integer lengths and offsets.
        if (
            type(self.stdin) is not bytes
            or type(self.schema) is not bytes
            or type(self.audit) is not tuple
            or type(self.receipts) is not tuple
            or not all(type(r) is Receipt for r in self.receipts)
            or type(self.manifest) is not tuple
            or type(self.recoverable) is not bool
            or any(
                type(o) is not Omission
                or type(o.source_bytes) is not int
                or (o.generation is not None and type(o.generation) is not int)
                for o in self.manifest
            )
            or type(self.coverage) is not Coverage
        ):
            return False
        c = self.coverage
        counts = (
            self.budget,
            self.before,
            self.after,
            self.stdin_bytes,
            self.schema_bytes,
            c.eligible,
            c.requested,
            c.attempted,
            c.scored,
        )
        if any(type(n) is not int or n < 0 for n in counts):
            return False
        for row in self.audit:
            if type(row) is not Decision or type(row.source_bytes) is not int:
                return False
            for ranges in (row.retained, row.gaps, row.unexamined):
                if type(ranges) is not tuple:
                    return False
                for span in ranges:
                    if (
                        type(span) is not tuple
                        or len(span) != 2
                        or type(span[0]) is not int
                        or type(span[1]) is not int
                    ):
                        return False
        return True

    def verify(
        self,
        history: Iterable[Block],
        task: str,
        *,
        instructions: str = DEFAULT_INSTRUCTIONS,
        tools: Tools | None = None,
        provider: Provider = "jsonl",
        manifest: bool = False,
        resources: Resources | None = None,
        measure: Measure = count_tokens,
        required_ranges: Iterable[tuple[str, int, int]] = (),
    ) -> None:
        """Rebuild selected bytes from the originals and verify both payloads before use."""
        if not self._wire_types():
            raise ValueError("invalid payload or audit type")
        if self.excerpts not in self._layouts:
            raise ValueError("unknown excerpt policy")
        ctx = _prepare(
            history,
            task,
            self.budget,
            measure,
            instructions,
            tools,
            provider=provider,
            manifest=manifest,
            resources=resources,
        )
        full = ctx.groups
        if tuple(d.id for d in self.audit) != tuple(v.block.id for g in full for v in g.views):
            raise ValueError("history or audit order changed")
        decisions = {d.id: d for d in self.audit}
        _require(decisions, _validated(full, required_ranges))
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
            elif any(desired) and self.excerpts == "tiles":
                if not all(desired):
                    raise ValueError("partial tool exchange")
                for block, ranges in zip(batch, desired, strict=True):
                    if any(
                        a >= b or (k and ranges[k - 1][1] >= a) for k, (a, b) in enumerate(ranges)
                    ) and (block.text or ranges != ((0, 0),)):
                        raise ValueError("noncanonical excerpt")
                selected.append(
                    Group(
                        group.index,
                        tuple(view(b, ranges=r) for b, r in zip(batch, desired, strict=True)),
                    )
                )
            elif any(desired):
                for excerpt in self._alternatives(group, task):
                    if desired == tuple(v.ranges for v in excerpt.views):
                        selected.append(excerpt)
                        break
                else:
                    raise ValueError("invalid excerpt or partial tool exchange")
        if self.excerpts == "tiles" and self.audit_sha256 != _audit_hash(
            self.policy, self.coverage, self.audit, self.receipts
        ):
            raise ValueError("changed audit or receipts")
        if (
            (self.before <= self.budget and len(selected) != len(full))
            or _protection(full) != self.protection_sha256
            or self.provider != provider
            or self.recoverable != manifest
            or self.binding_sha256 != ctx.binding
            or self.manifest != ctx.layout.omissions(selected)
            or self.schema != SCHEMA
            or self.stdin != ctx.render(selected).encode()
            or self.stdin_bytes != len(self.stdin)
            or self.schema_bytes != len(SCHEMA)
            or sha256(self.stdin).hexdigest() != self.stdin_sha256
            or sha256(SCHEMA).hexdigest() != self.schema_sha256
            or ctx.source_hash != self.source_sha256
            or self.before != ctx.before
            or self.after != _count(measure, self.stdin.decode()) + ctx.schema_cost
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


def _validated(groups: list[Group], required: Iterable[Requirement]) -> tuple[Requirement, ...]:
    """Copy mutable caller input and check offsets against the original UTF-8 bytes."""
    by_id: dict[str, list[tuple[int, int]]] = {}
    for key, start, end in required:
        if not isinstance(key, str) or type(start) is not int or type(end) is not int:
            raise ValueError("expected a source ID and integer offsets")
        by_id.setdefault(key, []).append((start, end))
    if not by_id:
        return ()
    checked = []
    for group in groups:
        for v in group.views:
            key = v.block.id
            if key not in by_id:
                continue
            data = v.block.text.encode()
            for start, end in by_id.pop(key):
                if not 0 <= start < end <= len(data):
                    raise ValueError("invalid required range")
                if data[start] & 0xC0 == 0x80 or (end < len(data) and data[end] & 0xC0 == 0x80):
                    raise ValueError("required range splits a UTF-8 code point")
                checked.append((key, start, end))
    if by_id:
        raise EvidenceError("required record absent from source")
    return tuple(checked)


def _require(decisions: dict[str, Decision], required: Iterable[Requirement]) -> None:
    for key, start, end in required:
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


@dataclass(frozen=True, slots=True)
class _Context:
    head: str
    tail: str
    groups: list[Group]
    measure: Measure
    schema_cost: int
    minimum: int
    before: int
    budget: int
    source_hash: str
    protected: list[Group]
    layout: Projection
    binding: str

    @property
    def plain(self) -> bool:
        return self.layout.plain

    def render(self, chosen: Iterable[Group]) -> str:
        if self.plain:
            return _wire(self.head, self.tail, chosen)
        return self.layout.render(chosen)

    def cost(self, chosen: Iterable[Group]) -> int:
        return _count(self.measure, self.render(chosen)) + self.schema_cost

    def adding(self, current: int, g: Group) -> int:
        if self.plain and self.measure is count_tokens:
            return current + g.tokens
        return self.cost([*self.protected, g])


def _prepare(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    measure: Measure,
    instructions: str,
    tools: Tools | None,
    *,
    provider: Provider = "jsonl",
    manifest: bool = False,
    resources: Resources | None = None,
) -> _Context:
    if type(input_budget) is not int or input_budget < 0:
        raise ValueError("input_budget must be a nonnegative integer")
    groups = snapshot(history)
    layout = projection(groups, task, instructions, tools, provider, manifest, resources)
    head, tail = layout.head, layout.tail
    schema_cost = _count(measure, SCHEMA.decode())
    chosen = [g for g in groups if g.protection]
    if layout.plain:
        source_hash, source_count = _source(head, tail, groups, measure)
        before = source_count + schema_cost
        minimum = (
            _count(measure, _wire(head, tail, chosen)) + schema_cost
            if measure is not count_tokens
            else before - sum(g.tokens for g in groups if not g.protection)
        )
    else:
        payload = layout.render(groups)
        source_hash = sha256(payload.encode()).hexdigest()
        before = _count(measure, payload) + schema_cost
        minimum = _count(measure, layout.render(chosen)) + schema_cost
    binding = ""
    if not layout.plain or resources:
        controls = dumps(
            [provider, manifest, [row.row() for batch in layout.records for row in batch]]
        )
        binding = sha256(
            controls.encode() + head.encode() + b"".join(g.parent_digest for g in groups)
        ).hexdigest()
    if minimum > input_budget and before > input_budget:
        raise BudgetError(minimum, input_budget)

    return _Context(
        head,
        tail,
        groups,
        measure,
        schema_cost,
        minimum,
        before,
        input_budget,
        source_hash,
        chosen,
        layout,
        binding,
    )


def _finish(
    ctx: _Context,
    eligible: list[Group],
    weights: dict[int, float],
    scores: dict[str, float],
    policy: str,
    coverage: Coverage,
    *,
    excerpts: str = "pages",
    kind: type[Selection] = Selection,
    receipts: tuple[Receipt, ...] = (),
    packed: list[Group] | None = None,
) -> Selection:
    head, tail, measure = ctx.head, ctx.tail, ctx.measure
    before, source_hash, input_budget = ctx.before, ctx.source_hash, ctx.budget
    groups = ctx.groups.copy()
    reasons = {
        g.index: g.protection or ("full" if before <= input_budget else "too_large") for g in groups
    }
    if before <= input_budget:
        chosen = groups
        used = before
    elif packed is not None:
        chosen = packed
        used = ctx.cost(chosen)
        for i in weights:
            reasons[i] = "budget"
        for g in chosen:
            groups[g.index] = g
            reasons[g.index] = g.protection or policy
    else:
        chosen = ctx.protected.copy()
        for g in eligible:
            groups[g.index] = g
        used = ctx.minimum
        if policy == "jev" or weights:
            if weights.keys() != {g.index for g in eligible}:
                raise JevError("missing or unexpected group scores")
            eligible = sorted(eligible, key=lambda g: (-weights[g.index], -g.index))
        for g in eligible:
            new_cost = (
                used + g.tokens
                if measure is count_tokens
                else _count(measure, _wire(head, tail, [*chosen, g])) + ctx.schema_cost
            )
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
                    ()
                    if score is not None and excerpts in ("pages", "tiles")
                    else gaps(size, v.ranges if score is not None else ()),
                    score,
                    weights.get(g.index),
                )
            )

    stdin = ctx.render(chosen).encode()
    after = _count(measure, stdin.decode()) + _count(measure, SCHEMA.decode())
    if after != used or after > input_budget:
        raise ValueError("final input count changed")
    return kind(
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
        coverage,
        tuple(audit),
        excerpts,
        _protection(groups),
        receipts,
        ctx.layout.provider,
        ctx.layout.omissions(chosen),
        ctx.layout.manifest,
        ctx.binding,
        _audit_hash(policy, coverage, audit, receipts) if excerpts == "tiles" else "",
    )
