"""One candidate view for every selection policy."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property

from .protocol import Block, dumps, exchanges
from .tokens import count_tokens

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


def _focus(text: str, terms: set[str]) -> int | None:
    """Byte midpoint of the first line with the most distinct query terms."""
    best = 0
    center = None
    for line in re.finditer(r"[^\r\n]+", text):
        matches = len(terms.intersection(m[0] for m in re.finditer(r"\w+", line[0].casefold())))
        if matches > best:
            best = matches
            center = (line.start() + line.end()) // 2
            if best == len(terms):
                break
    return None if center is None else len(text[:center].encode())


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
class View:
    block: Block
    ranges: Ranges
    line: str


def view(block: Block, width: int | None = None, focus: int | None = None) -> View:
    raw = block.text.encode()
    ranges = _windows(raw, width, focus) if width and block.role == "result" else ((0, len(raw)),)
    row: dict[str, object] = {"id": block.id, "role": block.role}
    if block.name is not None:
        row["name"] = block.name
    if block.call_id is not None:
        row["call_id"] = block.call_id
    if len(ranges) == 1:
        row["text"] = block.text
    else:
        row["source_bytes"] = len(raw)
        row["excerpts"] = [{"start": i, "end": j, "text": raw[i:j].decode()} for i, j in ranges]
    return View(block, ranges, dumps(row) + "\n")


@dataclass(frozen=True, slots=True)
class Candidate:
    """Exactly one record or a call and its matching observation, as rendered."""

    id: str
    text: str


@dataclass(frozen=True)
class Group:
    index: int
    views: tuple[View, ...]

    @property
    def id(self) -> str:
        return self.views[0].block.id

    @cached_property
    def protection(self) -> str | None:
        if any(v.block.pinned for v in self.views):
            return "pinned"
        if any(v.block.unresolved for v in self.views):
            return "unresolved"
        return None

    @property
    def lines(self) -> str:
        return "".join(v.line for v in self.views)

    @cached_property
    def tokens(self) -> int:
        return count_tokens(self.lines)

    def candidates(self) -> tuple[Candidate, ...]:
        calls = {v.block.id: v.line for v in self.views if v.block.role == "call"}
        return tuple(
            Candidate(v.block.id, (calls[v.block.call_id] if v.block.call_id else "") + v.line)
            for v in self.views
            if v.block.role != "call"
        )

    def choices(self, query: str | None = None) -> Iterator["Group"]:
        """Keep the full exchange if possible. Only optional tool results may shrink."""
        yield self
        if self.views[0].block.role == "call" and not self.protection:
            terms = set(re.findall(r"\w+", query.casefold())) if query else set()
            points = {
                v.block.id: _focus(v.block.text, terms)
                for v in self.views
                if terms and v.block.role == "result" and v.ranges[0][1] > 24
            }
            for width in (2048, 1024, 512, 256, 128, 64, 32, 16, 8):
                if all(v.block.role != "result" or v.ranges[0][1] <= 3 * width for v in self.views):
                    continue
                option = tuple(
                    view(v.block, width, points.get(v.block.id)) if v.block.role == "result" else v
                    for v in self.views
                )
                yield Group(self.index, option)
                # A fourth range cannot make an otherwise admissible exchange impossible.
                if width == 8 and any(len(v.ranges) == 4 for v in option):
                    yield Group(self.index, tuple(view(v.block, width) for v in self.views))


def _groups(blocks: tuple[Block, ...], offset: int = 0) -> list[Group]:
    return [Group(i, tuple(map(view, batch))) for i, batch in enumerate(exchanges(blocks), offset)]


class Transcript:
    """Append completed exchanges and reuse their rendering and counts across decisions.

    Own one per conversation. No task, score or selection survives between calls.
    For a one-off input, a plain iterable of Blocks is sufficient.
    """

    __slots__ = ("_groups", "_ids")

    def __init__(self, blocks: Iterable[Block] = ()):
        self._groups: list[Group] = []
        self._ids: set[str] = set()
        self.extend(blocks)

    def __len__(self) -> int:
        return len(self._ids)

    def __iter__(self) -> Iterator[Block]:
        return (v.block for g in tuple(self._groups) for v in g.views)

    def append(self, block: Block) -> None:
        """Append a single message. Use extend for a complete tool batch."""
        self.extend((block,))

    def extend(self, blocks: Iterable[Block]) -> None:
        """Commit all records together after validation and tokenization succeed."""
        items = tuple(blocks)
        prepared = _groups(items, len(self._groups))
        if any(b.id in self._ids for b in items):
            raise ValueError("duplicate block ID")
        for group in prepared:
            _ = group.tokens
        self._groups.extend(prepared)
        self._ids.update(b.id for b in items)


def snapshot(history: Iterable[Block]) -> list[Group]:
    if isinstance(history, Transcript):
        return history._groups.copy()
    return _groups(tuple(history))
