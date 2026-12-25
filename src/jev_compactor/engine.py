"""A single deterministic decision plan shared by the async API and JSONL worker."""

import asyncio
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Literal

from .jev import (
    DEFAULT_REQUESTS,
    MAX_BYTES,
    MAX_PENDING,
    MAX_QUESTIONS,
    JevError,
    JevLimitError,
    JevReply,
    JevRequest,
    JevRequired,
    JevSession,
    Receipt,
    build,
    valid_scores,
    validate,
)
from .projection import Provider, Resources, Tools
from .protocol import DEFAULT_INSTRUCTIONS, Block, dumps
from .selection import (
    Coverage,
    Measure,
    Requirement,
    Selection,
    _Context,
    _finish,
    _prepare,
    _protection,
    _require,
    _validated,
    _wire,
)
from .tiles import pack, partition, tiled_batches
from .tokens import count_tokens
from .views import EvidenceError, Group


@dataclass(frozen=True, slots=True)
class JevPlan:
    """Opaque snapshot and bounded requests. Resolve only with trusted matching responses."""

    requests: tuple[JevRequest, ...]
    _ctx: _Context = field(repr=False)
    _options: tuple[Group, ...] = field(repr=False)
    _required: tuple[Requirement, ...] = field(repr=False)

    def __post_init__(self) -> None:
        if self._required and self.before > self._ctx.budget:
            _preflight(self._ctx, self._options, self._required)

    @property
    def before(self) -> int:
        return self._ctx.before

    @property
    def minimum(self) -> int:
        return self._ctx.minimum

    def resolve(self, replies: Iterable[JevReply] = ()) -> Selection:
        """Verify an exact set of responses supplied by the caller, in any order."""
        indexed: dict[str, JevReply] = {}
        for reply in replies:
            if (
                not isinstance(reply, JevReply)
                or not isinstance(reply.digest, str)
                or reply.digest in indexed
                or len(indexed) >= len(self.requests)
            ):
                raise JevError("invalid or duplicate Jev reply")
            indexed[reply.digest] = reply
        if self.requests and not indexed:
            raise JevRequired("Jev scoring required before selection")
        if indexed.keys() != {r.digest for r in self.requests}:
            raise JevError("Jev replies do not match this decision")
        return self._select(tuple(validate(r, indexed[r.digest]) for r in self.requests))

    def verify(self, selection: Selection) -> None:
        """Recompute the packing and audit from local receipts without another request."""
        if type(selection) is not Selection or not selection._wire_types():
            raise JevError("invalid payload or audit type")
        for row in selection.audit:
            if any(s is not None and type(s) is not float for s in (row.score, row.group_score)):
                raise JevError("invalid audit score")
        if len(selection.receipts) != len(self.requests):
            raise JevError("missing batch receipts")
        for req, receipt in zip(self.requests, selection.receipts, strict=True):
            if (
                not isinstance(receipt, Receipt)
                or req.digest != receipt.digest
                or receipt.origin not in ("supplied", "sent", "shared", "cache")
                or type(receipt.input_tokens) is not int
                or not 1 <= receipt.input_tokens <= 65_536
                or type(receipt.output_tokens) is not int
                or receipt.output_tokens < 0
                or not valid_scores(receipt, req.count)
            ):
                raise JevError("invalid batch receipt")
        if selection != self._select(selection.receipts):
            raise JevError("decision does not match Jev plan and receipts")

    def _select(self, receipts: tuple[Receipt, ...]) -> Selection:
        result = self._pack(receipts)
        if self._required:
            _require({d.id: d for d in result.audit}, self._required)
        return result

    def _pack(self, receipts: tuple[Receipt, ...]) -> Selection:
        ctx = self._ctx
        if self._options and not self.requests:
            return _finish(
                ctx,
                [],
                {},
                {},
                "admissible",
                Coverage(len(self._options), 0, 0, 0),
                excerpts="tiles",
                packed=[*ctx.protected, *self._options],
            )
        chosen, weights = pack(ctx, self._options, receipts)
        scores = {
            v.block.id: weights[g.index] for g in ctx.groups if g.index in weights for v in g.views
        }
        n = len(self._options)
        policy = "jev" if n else "full" if self.before <= ctx.budget else "mandatory"
        return _finish(
            ctx,
            [],
            weights,
            scores,
            policy,
            Coverage(n, n, n, n),
            receipts=receipts,
            excerpts="tiles",
            packed=chosen,
        )


def _preflight(
    ctx: _Context, options: tuple[Group, ...], required: tuple[Requirement, ...]
) -> None:
    """Reject impossible obligations without changing any candidate or its ranking."""
    available = {g.index for g in options}
    spans = {key: (a, b) for key, a, b in required}
    floor = ctx.minimum
    for g in ctx.groups:
        if g.protection or not any(v.block.id in spans for v in g.views):
            continue
        if g.index not in available:
            raise EvidenceError("no selectable view contains the required ranges")
        # Short atomic records and required whole groups have exact JSONL floors.
        # Unknown/custom costs and arbitrary partial unions get a final byte veto.
        if (
            ctx.plain
            and ctx.measure is count_tokens
            and all(
                len(v.block.text.encode()) <= 256 or spans.get(v.block.id) == v.ranges[0]
                for v in g.views
            )
        ):
            floor += g.tokens
    if floor > ctx.budget:
        raise EvidenceError("required exchanges cannot fit together within the budget")


def plan(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    *,
    required_ranges: Iterable[Requirement] = (),
    mandatory_only: bool = False,
    batch_size: int | Literal["joint"] = 8,
    max_requests: int = DEFAULT_REQUESTS,
    max_plan_bytes: int | None = None,
    measure: Measure = count_tokens,
    instructions: str = DEFAULT_INSTRUCTIONS,
    tools: Tools | None = None,
    provider: Provider = "jsonl",
    manifest: bool = False,
    resources: Resources | None = None,
) -> JevPlan:
    """Build the manifest before transport. Joint requires one shared state or fails."""
    if type(mandatory_only) is not bool:
        raise ValueError("mandatory_only must be a boolean")
    if max_plan_bytes is not None and (
        type(max_plan_bytes) is not int or not 1 <= max_plan_bytes <= 8 * 1024 * 1024
    ):
        raise ValueError("max_plan_bytes must be an integer from 1 through 8388608")
    # Without a byte budget preserve the original exposure limits. An explicit
    # byte budget permits at most two waves of concurrent request ownership.
    request_bound = MAX_PENDING if max_plan_bytes is None else 2 * MAX_PENDING
    if type(max_requests) is not int or not 1 <= max_requests <= request_bound:
        raise ValueError(f"max_requests must be an integer from 1 through {request_bound}")
    if batch_size != "joint" and (type(batch_size) is not int or not 1 <= batch_size <= 8):
        raise ValueError("batch_size must be 1 through 8 or 'joint'")
    view_limit = MAX_QUESTIONS
    if max_plan_bytes is not None:
        view_limit = 16 if batch_size == "joint" else batch_size * max_requests
    ctx = _prepare(
        history,
        task,
        input_budget,
        measure,
        instructions,
        tools,
        provider=provider,
        manifest=manifest,
        resources=resources,
    )
    required = _validated(ctx.groups, required_ranges)
    if ctx.before <= input_budget or ctx.minimum == input_budget or mandatory_only:
        return JevPlan((), ctx, (), required)
    if ctx.plain and all(
        g.protection or all(v.ranges[0][1] <= 256 for v in g.views) for g in ctx.groups
    ):
        # Only indivisible records and no ranking choice. Oversized prose and
        # potentially excerptable calls must never take this short path.
        atomic = tuple(
            g for g in ctx.groups if not g.protection and ctx.adding(ctx.minimum, g) <= input_budget
        )
        if ctx.cost([*ctx.protected, *atomic]) <= input_budget:
            return JevPlan((), ctx, atomic, required)
    if (
        ctx.plain
        and measure is count_tokens
        and all(
            g.protection
            or (
                all(len(v.block.text.encode()) <= 256 for v in g.views if v.block.role == "call")
                and g.call_tokens >= input_budget - ctx.minimum
            )
            for g in ctx.groups
        )
    ):
        # With no room beyond immutable short calls even one result is impossible.
        return JevPlan((), ctx, (), required)
    options = partition(ctx.groups, task, input_budget, view_limit)
    context = _wire(ctx.head, ctx.tail, ctx.protected).encode()
    local = dumps([input_budget, batch_size, _protection(ctx.protected)]).encode()
    if ctx.binding:
        local += dumps([ctx.layout.native_tools, ctx.binding]).encode()
    scope = sha256(context + local).digest()
    if batch_size == "joint":
        items = [(o.lines, ctx.groups[o.index].parent_digest) for o in options]
        if len(items) > 16:
            raise JevLimitError("joint judgment requires at most 16 views")
        shared = build(task, items, scope)
        if len(shared.body) > MAX_BYTES:
            raise JevLimitError("joint judgment exceeds the Jev request byte ceiling")
        requests: tuple[JevRequest, ...] = (shared,)
    else:
        options, requests = tiled_batches(
            ctx.groups, options, task, scope, batch_size, max_requests, input_budget, view_limit
        )
    if max_plan_bytes is not None and sum(len(req.body) for req in requests) > max_plan_bytes:
        raise JevLimitError("Jev plan exceeds the aggregate request byte budget")
    return JevPlan(requests, ctx, tuple(options), required)


async def compact(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    *,
    jev: JevSession | None = None,
    deadline: float | None = None,
    required_ranges: Iterable[Requirement] = (),
    mandatory_only: bool = False,
    batch_size: int | Literal["joint"] = 8,
    max_requests: int = DEFAULT_REQUESTS,
    max_plan_bytes: int | None = None,
    measure: Measure = count_tokens,
    instructions: str = DEFAULT_INSTRUCTIONS,
    tools: Tools | None = None,
    provider: Provider = "jsonl",
    manifest: bool = False,
    resources: Resources | None = None,
) -> Selection:
    """Use only Jev for relevance. An optional deadline uses the event loop's clock."""
    if deadline is not None:
        if (
            type(deadline) not in (int, float)
            or not -sys.float_info.max <= deadline <= sys.float_info.max
        ):
            raise ValueError("expected a finite event-loop deadline")
        if asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("decision deadline expired")
    if jev is not None and not isinstance(jev, JevSession):
        raise TypeError("jev must be a JevSession")
    prepared = plan(
        history,
        task,
        input_budget,
        required_ranges=required_ranges,
        mandatory_only=mandatory_only,
        batch_size=batch_size,
        max_requests=max_requests,
        max_plan_bytes=max_plan_bytes,
        measure=measure,
        instructions=instructions,
        tools=tools,
        provider=provider,
        manifest=manifest,
        resources=resources,
    )
    if deadline is not None and asyncio.get_running_loop().time() >= deadline:
        raise TimeoutError("decision deadline expired during planning")
    if not prepared.requests or jev is None:
        out = prepared.resolve()
    else:
        out = prepared._select(await jev._resolve(prepared.requests, deadline))
    if deadline is not None and asyncio.get_running_loop().time() >= deadline:
        raise TimeoutError("decision deadline expired before handoff")
    return out
