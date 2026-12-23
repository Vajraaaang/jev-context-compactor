"""Candidate layout and excerpt variants solely for historical comparison."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from jev_compactor.views import _WIDTHS, Group, Ranges
from jev_compactor.views import view as render


def view(block, width, focus=None):
    raw = block.text.encode()
    ranges = _windows(raw, width, focus) if block.role == "result" else None
    return render(block, ranges=ranges, raw=raw)


def _windows(raw: bytes, width: int, focus: int | None) -> Ranges:
    """Shrink windows inward at code point boundaries, never replace invalid bytes."""
    n = len(raw)
    if n <= 3 * width:
        return ((0, n),)
    parts = []
    starts = [0, (n - width) // 2, n - width]
    if focus is not None:
        extra = focus - width // 2
        if all(abs(extra - other) >= width for other in starts):
            starts.append(extra)
            starts.sort()
    for start in starts:
        end = start + width
        while raw[start] & 0xC0 == 0x80:
            start += 1
        while end < n and raw[end] & 0xC0 == 0x80:
            end -= 1
        parts.append((start, end))
    return tuple(parts)


@dataclass(frozen=True, slots=True)
class Candidate:
    """Exactly one record or a call and its matching observation, as rendered."""

    id: str
    text: str = field(repr=False)


def candidates(self) -> tuple[Candidate, ...]:
    calls = {v.block.id: v.line for v in self.views if v.block.role == "call"}
    return tuple(
        Candidate(v.block.id, (calls[v.block.call_id] if v.block.call_id else "") + v.line)
        for v in self.views
        if v.block.role != "call"
    )


def choices(
    self, points: dict[str, int | None] | None = None, *, limit: int | None = None
) -> Iterator["Group"]:
    """Keep the full exchange if possible. Only optional tool results may shrink."""
    yield self
    if self.views[0].block.role == "call" and not self.protection:
        points = points or {}
        for width in _WIDTHS:
            if all(v.block.role != "result" or v.ranges[0][1] <= 3 * width for v in self.views):
                continue
            # A fourth range inserts bytes immediately before a decimal start
            # offset, ending with another '"start":'. Both cuts are o200k
            # pre-token boundaries, so the three-anchor cost is a lower bound.
            if limit is not None and self.rejected_cost.get(("anchors", width), 0) > limit:
                continue
            option = tuple(
                view(v.block, width, points.get(v.block.id)) if v.block.role == "result" else v
                for v in self.views
            )
            choice = Group(self.index, option)
            yield choice
            extra = any(len(v.ranges) == 4 for v in option)
            if limit is not None and not extra:
                self.rejected_cost["anchors", width] = choice.tokens
            # A fourth range cannot make an otherwise admissible exchange impossible.
            if width == 8 and extra:
                yield Group(self.index, tuple(view(v.block, width) for v in self.views))
