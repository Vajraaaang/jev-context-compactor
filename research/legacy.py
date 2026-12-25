"""Frozen v0.4 page geometry for archived offline fixtures only (d5220a4)."""

from collections.abc import Iterable, Mapping
from hashlib import sha256
from typing import Literal

from jev_compactor.engine import JevPlan
from jev_compactor.jev import (
    DEFAULT_REQUESTS,
    MAX_BYTES,
    MAX_PENDING,
    MAX_QUESTIONS,
    JevLimitError,
    JevRequest,
    Receipt,
    batches,
    build,
)
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS, Block, dumps
from jev_compactor.selection import (
    Coverage,
    Measure,
    Requirement,
    Selection,
    _Context,
    _count,
    _finish,
    _prepare,
    _protection,
    _validated,
    _wire,
)
from jev_compactor.tokens import count_tokens
from jev_compactor.views import _WIDTHS, EvidenceError, Group, pages


class HistoricalPlan(JevPlan):
    def __post_init__(self) -> None:
        if self._required and self.before > self._ctx.budget:
            _preflight(self._ctx, self._options, self._required)

    def _pack(self, receipts: tuple[Receipt, ...]) -> Selection:
        if self._options and not self.requests:
            out = _finish(
                self._ctx,
                list(self._options),
                {},
                {},
                "admissible",
                Coverage(len(self._options), 0, 0, 0),
            )
            if any(d.reason == "budget" for d in out.audit):
                raise ValueError("non-monotone measure changed the admissible set")
            return out
        scores = {}
        weights: dict[int, float] = {}
        best: dict[int, Group] = {}
        values = (s for receipt in receipts for s in receipt.scores)
        for group, score in zip(self._options, values, strict=True):
            # One alternative per exchange. Earliest page breaks a within-group tie.
            if group.index not in weights or score > weights[group.index]:
                weights[group.index] = score
                best[group.index] = _packing_unit(self._ctx, group)
        for i, g in best.items():
            for v in g.views:
                scores[v.block.id] = weights[i]
        n = len(self._options)
        policy = "jev" if n else "full" if self.before <= self._ctx.budget else "mandatory"
        return _finish(
            self._ctx,
            list(best.values()),
            weights,
            scores,
            policy,
            Coverage(n, n, n, n),
            receipts=receipts,
        )


def _packing_unit(ctx: _Context, group: Group) -> Group:
    # A scorer-only split keeps the original as the packing unit.
    original = ctx.groups[group.index]
    if group is not original and ctx.adding(ctx.minimum, original) <= ctx.budget:
        return original
    return group


def _preflight(
    ctx: _Context, options: tuple[Group, ...], required: tuple[Requirement, ...]
) -> None:
    """Check joint feasibility without changing the scoring problem or packing order."""
    # Each product view has a single contiguous interval per block. Containing
    # the outer endpoints is equivalent to containing every required span.
    bounds: dict[str, tuple[int, int]] = {}
    for key, start, end in required:
        a, b = bounds.get(key, (start, end))
        bounds[key] = min(a, start), max(b, end)
    needed = {
        g.index
        for g in ctx.groups
        if not g.protection and any(v.block.id in bounds for v in g.views)
    }
    costs: dict[int, int] = {}
    for option in options:
        if option.index not in needed:
            continue
        unit = _packing_unit(ctx, option)
        for view in unit.views:
            if view.block.id in bounds:
                a, b = bounds[view.block.id]
                ((i, j),) = view.ranges
                if not i <= a < b <= j:
                    break
        else:
            # A custom measure need not be additive. Check visibility only.
            cost = unit.tokens if ctx.measure is count_tokens else 0
            costs[unit.index] = min(cost, costs.get(unit.index, cost))
    if costs.keys() != needed:
        raise EvidenceError("no selectable view contains all required ranges of an exchange")
    if ctx.minimum + sum(costs.values()) > ctx.budget:
        raise EvidenceError("required exchanges cannot fit together within the budget")


def _alternatives(
    ctx: _Context, group: Group, remaining: int, *, wire_limit: int | None = None
) -> list[Group]:
    whole = ctx.adding(ctx.minimum, group) <= ctx.budget
    if whole and wire_limit is None:
        return [group]
    if group.views[0].block.role != "call":
        return []
    # The default tokenizer cannot merge across our JSONL row boundaries.
    # A valid page needs every call and at least one nonempty result row.
    if not whole and ctx.measure is count_tokens and group.call_tokens >= ctx.budget - ctx.minimum:
        return []
    for width in _WIDTHS:
        key = ("pages", width)
        if (
            not whole
            and ctx.measure is count_tokens
            and group.rejected_cost.get(key, 0) > ctx.budget - ctx.minimum
        ):
            continue
        options: list[Group] = []
        reuse = not whole and ctx.measure is count_tokens
        counts = group.page_counts.get(width, ()) if reuse else ()
        for page in pages(group, width, counts=counts):
            if wire_limit is not None and not _fits_wire(page, wire_limit):
                break
            if not whole and ctx.adding(ctx.minimum, page) > ctx.budget:
                if ctx.measure is count_tokens:
                    group.rejected_cost[key] = page.tokens
                break
            if len(options) >= remaining:
                raise JevLimitError("too many Jev pages for one decision")
            options.append(page)
        else:
            if options:
                if reuse and not counts:
                    group.page_counts.clear()
                    group.page_counts[width] = tuple(page.tokens for page in options)
                return options
    return []


def _fits_wire(group: Group, limit: int) -> bool:
    # Rendered JSONL contains no raw control chars except newlines. Escaping
    # each code point inside outer JSON costs at most four UTF-8 bytes.
    return 4 * len(group.lines) <= limit or group.escaped_bytes <= limit


def _score_views(
    ctx: _Context, options: list[Group], task: str, limit_views: int = MAX_QUESTIONS
) -> list[Group]:
    if len(task.encode()) > MAX_BYTES:
        raise JevLimitError("task exceeds the Jev request byte ceiling")
    limit = MAX_BYTES - len(build(task, [("", b"")], b"").body)
    views: list[Group] = []
    split: set[int] = set()
    for option in options:
        if not _fits_wire(option, limit):
            split.add(option.index)
    for option in options:
        if option.index not in split:
            views.append(option)
        elif not views or views[-1].index != option.index:
            # Regenerate the entire group on overflow, never drop a page.
            parts = _alternatives(
                ctx, ctx.groups[option.index], limit_views - len(views), wire_limit=limit
            )
            if not parts:
                raise JevLimitError("one exchange exceeds the Jev request byte ceiling")
            views.extend(parts)
        if len(views) > limit_views:
            raise JevLimitError("too many Jev questions for one decision")
    return views


def plan(
    history: Iterable[Block],
    task: str,
    input_budget: int,
    *,
    required_ranges: Iterable[Requirement] = (),
    batch_size: int | Literal["joint"] = 8,
    max_requests: int = DEFAULT_REQUESTS,
    max_plan_bytes: int | None = None,
    measure: Measure = count_tokens,
    instructions: str = DEFAULT_INSTRUCTIONS,
    tools: Mapping[str, object] | None = None,
) -> JevPlan:
    """Build the manifest before transport. Joint requires one shared state or fails."""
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
    ctx = _prepare(history, task, input_budget, measure, instructions, tools)
    required = _validated(ctx.groups, required_ranges)
    options: list[Group] = []
    if ctx.before > input_budget:
        for group in ctx.groups:
            if not group.protection:
                options.extend(_alternatives(ctx, group, view_limit - len(options)))

    if not options:
        return HistoricalPlan((), ctx, (), required)
    if all(o is ctx.groups[o.index] for o in options):
        total = (
            ctx.minimum + sum(o.tokens for o in options)
            if measure is count_tokens
            else _count(measure, _wire(ctx.head, ctx.tail, [*ctx.protected, *options]))
            + ctx.schema_cost
        )
        if total <= input_budget:
            return HistoricalPlan((), ctx, tuple(options), required)
    if len(options) > view_limit:
        raise JevLimitError("too many Jev questions for one decision")
    options = _score_views(ctx, options, task, view_limit)
    # Bind reuse to all transmitted candidate bytes and all local mandatory context.
    # The digest is local. Never send protected records or trusted instructions.
    context = _wire(ctx.head, ctx.tail, ctx.protected).encode()
    scope = sha256(
        context + dumps([input_budget, batch_size, _protection(ctx.protected)]).encode()
    ).digest()
    items = [(o.lines, ctx.groups[o.index].parent_digest) for o in options]
    if batch_size == "joint":
        if len(items) > 16:
            raise JevLimitError("joint judgment requires at most 16 views")
        shared = build(task, items, scope)
        if len(shared.body) > MAX_BYTES:
            raise JevLimitError("joint judgment exceeds the Jev request byte ceiling")
        requests: tuple[JevRequest, ...] = (shared,)
    else:
        requests = batches(task, items, scope, batch_size, max_requests)
    if max_plan_bytes is not None and sum(len(req.body) for req in requests) > max_plan_bytes:
        raise JevLimitError("Jev plan exceeds the aggregate request byte budget")
    return HistoricalPlan(requests, ctx, tuple(options), required)


async def compact(
    history, task, input_budget, *, jev=None, deadline=None, mandatory_only=False, **options
):
    """Resolve an archival plan only on the original views, with the usual validator."""
    import asyncio
    from dataclasses import replace

    if deadline is not None and asyncio.get_running_loop().time() >= deadline:
        raise TimeoutError("deadline expired")
    if options.pop("manifest", False) or options.pop("resources", None):
        raise ValueError("recovery metadata is outside the legacy contract")
    prepared = plan(history, task, input_budget, **options)
    if mandatory_only and prepared.requests:
        raise ValueError("archived obligation-only packet would require scoring")
    if not prepared.requests or jev is None:
        return prepared.resolve()
    requests = tuple(replace(q, transport_key=q.digest) for q in prepared.requests)
    return prepared._select(await jev._resolve(requests, deadline))


def adapter_digest(path, original_digest):
    """Prove that only the planner import changed. Return the *new* driver digest."""
    from pathlib import Path

    source = Path(path).read_bytes()
    line = b"from research.legacy import plan\n"
    if source.count(line) != 1:
        raise ValueError("unknown replay adapter")
    prior = source.replace(line, b"")
    if Path(path).name == "batch_cost.py":
        prior = prior.replace(b"plan(history,", b"jc.plan(history,")
    else:
        prior = prior.replace(b"count_tokens\n", b"count_tokens, plan\n", 1)
    if sha256(prior).hexdigest() != original_digest:
        raise ValueError("archived driver changed beyond the planner import")
    return sha256(source).hexdigest()


def last_launch(history, change, suite, runs):
    """V64 scored only the last launch in one named suite. Never an action permission."""
    from examples.validation import Audit, bind

    selected = tuple(r for r in runs if r.revision != change.revision or r.suite == suite)
    audit = bind(history, change, suite, selected)
    latest = next(r for r in selected if r.revision == change.revision and r.number == audit.number)
    return Audit((change.exchange[0].id, latest.exchange[0].id), latest.number, latest.passed)
