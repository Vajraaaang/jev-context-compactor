"""Immutable scorer tiles, UTF-8 range algebra and whole-exchange delivery."""

from collections.abc import Iterable, Iterator
from itertools import groupby
from typing import TYPE_CHECKING

from .jev import MAX_BYTES, JevLimitError, JevRequest, Receipt, batches, build
from .tokens import count_tokens
from .views import Group, Ranges, View, view

if TYPE_CHECKING:
    from .selection import _Context

_WIDTHS = (16384, 8192, 4096, 2048, 1024, 512, 256, 128, 64, 32, 16, 8, 4)


def merge(ranges: Iterable[tuple[int, int]]) -> Ranges:
    parts: list[tuple[int, int]] = []
    for a, b in sorted(ranges):
        if parts and a <= parts[-1][1]:
            parts[-1] = (parts[-1][0], max(b, parts[-1][1]))
        else:
            parts.append((a, b))
    return tuple(parts)


def _left(raw: bytes, end: int) -> int:
    while end < len(raw) and raw[end] & 192 == 128:
        end -= 1
    return end


def _right(raw: bytes, start: int) -> int:
    while start < len(raw) and raw[start] & 192 == 128:
        start += 1
    return start


def _width(cap: int) -> int:
    return 512 if cap < 1024 else 2048 if cap < 4096 else _WIDTHS[0]


def _whole(g: Group, maximum: int, limit: int) -> bool:
    return (maximum == _WIDTHS[0] or len(g.lines.encode()) <= maximum) and g.escaped_bytes <= limit


def _pieces(g: Group, maximum: int, limit: int) -> Iterator[Group]:
    """Partition each source byte exactly once. Completed siblings carry only identity."""
    if _whole(g, maximum, limit):
        yield g
        return
    buffers = [v.block.text.encode() for v in g.views]
    positions = [0] * len(buffers)
    first = True
    while first or any(i < len(raw) for i, raw in zip(positions, buffers, strict=True)):
        for width in _WIDTHS:
            if width > maximum:
                continue
            # Reserve a code point per active sibling, sharing the rest by water filling.
            remaining = sorted(len(raw) - i for i, raw in zip(positions, buffers, strict=True))
            space = width
            share = width
            for j, n in enumerate(remaining):
                share = max(4, space // (len(remaining) - j))
                if n > share:
                    break
                space -= n
            parts = []
            next_positions = []
            for v, raw, i in zip(g.views, buffers, positions, strict=True):
                end = _left(raw, min(i + share, len(raw)))
                next_positions.append(end)
                spans = ((i, end),) if i < end or (first and not raw) else ()
                parts.append(view(v.block, ranges=spans, raw=raw))
            candidate = Group(g.index, tuple(parts))
            if candidate.escaped_bytes <= limit:
                yield candidate
                positions = next_positions
                first = False
                break
        else:
            raise JevLimitError("exchange metadata exceeds the Jev request byte ceiling")


def partition(groups: list[Group], task: str, cap: int, bound: int) -> tuple[Group, ...]:
    if len(task.encode()) > MAX_BYTES:
        raise JevLimitError("task exceeds the Jev request byte ceiling")
    limit = MAX_BYTES - len(build(task, [("", b"")], b"").body)
    # Small reader windows need finer independent judgments. Never consult the
    # protected floor, remaining space, required ranges or relative position.
    width = _width(cap)
    result: list[Group] = []
    for g in groups:
        if not g.protection:
            for part in _pieces(g, width, limit):
                if len(result) >= bound:
                    raise JevLimitError("too many Jev questions for one decision")
                result.append(part)
    return tuple(result)


def tiled_batches(
    groups: list[Group],
    options: tuple[Group, ...],
    task: str,
    scope: bytes,
    size: int,
    limit: int,
    cap: int,
) -> tuple[JevRequest, ...]:
    """Never fill across an absolute source tile or split a later tile on pin change."""

    # Identify *physical* sub-batches before deleting protected slots. Consulting
    # lengths locally never puts a protected byte in a question or a request.
    room = [0] + [
        MAX_BYTES - len(build(task, [("", b"")] * n, b"").body) for n in range(1, size + 1)
    ]
    slots = []
    width = _width(cap)
    used = count = 0
    for g in groups:
        if g.index % size == 0 or not _whole(g, width, room[1]):
            count = used = 0
        if count and used + g.escaped_bytes > room[count + 1]:
            count = used = 0
        slots.append(g.index - count)
        if _whole(g, width, room[1]):
            count += 1
            used += g.escaped_bytes
        else:
            count = used = 0
    out: list[JevRequest] = []
    for _, rows in groupby(options, key=lambda g: slots[g.index]):
        items = [(p.lines, groups[p.index].parent_digest) for p in rows]
        out.extend(batches(task, items, scope, size, limit - len(out)))
    return tuple(out)


def _edges(ranges: Ranges, limit: int, raw: bytes) -> Ranges:
    """Spend an equal-rank byte allowance on both ends, with the odd byte at the end."""
    if sum(b - a for a, b in ranges) <= limit:
        return ranges
    kept = []
    left, right = limit // 2, (limit + 1) // 2
    for a, b in ranges:
        stop = _left(raw, min(b, a + left))
        if stop > a:
            kept.append((a, stop))
        left -= b - a
        if left <= 0:
            break
    for a, b in reversed(ranges):
        start = _right(raw, max(a, b - right))
        if start < b:
            kept.append((start, b))
        right -= b - a
        if right <= 0:
            break
    return merge(kept)


def _proposal(
    original: Group, prior: Group | None, addition: tuple[Ranges, ...], limit: int
) -> Group | None:
    """Every delivered sibling has an explicit, nonempty witness or the entire group waits."""
    views: list[View] = []
    for k, v in enumerate(original.views):
        raw = v.block.text.encode()
        ranges = addition[k]
        previous = prior.views[k].ranges if prior else ()
        if not ranges and not previous:
            # A short completed companion is structural context for a later result.
            # Keep short siblings intact. Larger companions need only a small
            # structural excerpt until their own scored ranges reach the front.
            ranges = _edges(v.ranges, 8, raw) if len(raw) > 256 else v.ranges
        if len(raw) > 256:
            ranges = _edges(ranges, limit, raw)
        retained = merge((*previous, *ranges))
        if not retained:
            return None
        views.append(v if retained == v.ranges else view(v.block, ranges=retained, raw=raw))
    if all(v is old for v, old in zip(views, original.views, strict=True)):
        return original
    return Group(original.index, tuple(views))


def ranked(
    options: tuple[Group, ...], receipts: tuple[Receipt, ...]
) -> Iterator[tuple[float, int, tuple[Ranges, ...]]]:
    """Only Jev scores and confidence establish rank. Newer groups break exact ties."""
    ratings = ((s, c) for r in receipts for s, c in zip(r.scores, r.confidence, strict=True))
    entries = list(zip(options, ratings, strict=True))
    peak: dict[int, tuple[float, float]] = {}
    for candidate, rating in entries:
        peak[candidate.index] = max(peak.get(candidate.index, rating), rating)
    rows = sorted(
        entries,
        # At tied page priority, finish the stronger exchange before starting a weaker one.
        key=lambda x: (x[1], peak[x[0].index], x[0].index),
        reverse=True,
    )
    for ((score, _), index), chunk in groupby(rows, key=lambda x: (x[1], x[0].index)):
        parts = [g.views for g, _ in chunk]
        yield (
            score,
            index,
            tuple(
                merge(s for v in column for s in v.ranges) for column in zip(*parts, strict=True)
            ),
        )


def pack(
    ctx: "_Context", options: tuple[Group, ...], receipts: tuple[Receipt, ...]
) -> tuple[list[Group], dict[int, float]]:
    """Grow immutable interval unions in strict rank order. Never trade a higher score for volume."""
    selected = {g.index: g for g in ctx.protected}
    weights: dict[int, float] = {}
    used = ctx.minimum
    for score, index, addition in ranked(options, receipts):
        weights.setdefault(index, score)
        old = selected.get(index)
        original = ctx.groups[index]
        if (
            old is None
            and ctx.measure is count_tokens
            and ctx.plain
            and ctx.budget - used < 4 * len(original.views)
        ):
            # Even just the fixed JSONL field names cost more than four tokens per row.
            continue

        def cost(candidate: Group, old: Group | None = old, base: int = used) -> int:
            if ctx.measure is count_tokens and ctx.plain:
                return base + candidate.tokens - (old.tokens if old else 0)
            if ctx.measure is count_tokens and ctx.layout.provider == "jsonl":
                i = candidate.index
                delta = count_tokens(ctx.layout.fragment(i, {i: candidate}))
                return base + delta - count_tokens(ctx.layout.fragment(i, selected))
            return ctx.cost({**selected, candidate.index: candidate}.values())

        size = max(sum(b - a for a, b in s) for s in addition)
        candidate = _proposal(original, old, addition, size)
        if candidate is None:
            continue
        total = cost(candidate)
        if total > ctx.budget and size > 256:
            # BPE length need not be monotone. Search only proposes bytes, every
            # accepted point is measured exactly, and earlier decisions never move.
            lo, hi = 0, size
            while hi - lo > 1:
                mid = (lo + hi) // 2
                trial = _proposal(original, old, addition, mid)
                if trial is None:
                    lo = mid
                elif (n := cost(trial)) <= ctx.budget:
                    lo, candidate, total = mid, trial, n
                else:
                    hi = mid
        if total <= ctx.budget:
            selected[index] = candidate
            used = total
    return list(selected.values()), weights
