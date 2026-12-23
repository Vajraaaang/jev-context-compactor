"""One candidate view for every selection policy."""

from collections.abc import Iterator
from dataclasses import dataclass

from .protocol import Block, dumps

Ranges = tuple[tuple[int, int], ...]


def gaps(size: int, kept: Ranges) -> Ranges:
    missing = []
    cursor = 0
    for start, end in kept:
        if not cursor <= start <= end <= size:
            raise ValueError("invalid source range")
        if cursor < start:
            missing.append((cursor, start))
        cursor = end
    if cursor < size:
        missing.append((cursor, size))
    return tuple(missing)


def _windows(raw: bytes, width: int) -> Ranges:
    """Shrink windows inward at code point boundaries, never replace invalid bytes."""
    n = len(raw)
    if n <= 3 * width:
        return ((0, n),)
    parts = []
    for start in (0, (n - width) // 2, n - width):
        end = start + width
        while raw[start] & 0xC0 == 0x80:
            start += 1
        while end < n and raw[end] & 0xC0 == 0x80:
            end -= 1
        parts.append((start, end))
    return tuple(parts)


@dataclass(frozen=True, slots=True)
class View:
    block: Block
    ranges: Ranges
    line: str


def view(block: Block, width: int | None = None) -> View:
    raw = block.text.encode()
    ranges = _windows(raw, width) if width and block.role == "result" else ((0, len(raw)),)
    return render(block, ranges)


def render(block: Block, ranges: Ranges) -> View:
    row: dict[str, object] = {"id": block.id, "role": block.role}
    if block.name is not None:
        row["name"] = block.name
    if block.call_id is not None:
        row["call_id"] = block.call_id
    if len(ranges) == 1:
        row["text"] = block.text
    else:
        raw = block.text.encode()
        row["source_bytes"] = len(raw)
        row["excerpts"] = [{"start": i, "end": j, "text": raw[i:j].decode()} for i, j in ranges]
    return View(block, ranges, dumps(row) + "\n")


@dataclass(frozen=True, slots=True)
class Candidate:
    """Exactly one record or a call and its matching observation, as rendered."""

    id: str
    text: str


@dataclass(frozen=True, slots=True)
class Group:
    index: int
    views: tuple[View, ...]

    @property
    def id(self) -> str:
        return self.views[0].block.id

    @property
    def protection(self) -> str | None:
        if any(v.block.pinned for v in self.views):
            return "pinned"
        if any(v.block.unresolved for v in self.views):
            return "unresolved"
        return None

    @property
    def lines(self) -> str:
        return "".join(v.line for v in self.views)

    def candidates(self) -> tuple[Candidate, ...]:
        calls = {v.block.id: v.line for v in self.views if v.block.role == "call"}
        return tuple(
            Candidate(v.block.id, (calls[v.block.call_id] if v.block.call_id else "") + v.line)
            for v in self.views
            if v.block.role != "call"
        )

    def choices(self) -> Iterator["Group"]:
        """Keep the full exchange if possible. Only optional tool results may shrink."""
        yield self
        if self.views[0].block.role == "call" and not self.protection:
            for width in (2048, 1024, 512, 256, 128, 64, 32, 16, 8):
                yield Group(self.index, tuple(view(v.block, width) for v in self.views))
