"""One candidate view for every selection policy."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property

from .protocol import Block, dumps, exchanges
from .tokens import count_tokens

Ranges = tuple[tuple[int, int], ...]
_WIDTHS = (2048, 1024, 512, 256, 128, 64, 32, 16, 8)
_WORDS = re.compile(r"\w+")


class EvidenceError(ValueError):
    """A source record or byte range required by the caller is unavailable."""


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
    line: str = field(repr=False)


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
    text: str = field(repr=False)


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

    @cached_property
    def _anchor_cost(self) -> dict[int, int]:
        # At most one integer per width. Never cache queries, matches or candidates.
        return {}

    def choices(self, query: str | None = None, *, limit: int | None = None) -> Iterator["Group"]:
        """Keep the full exchange if possible. Only optional tool results may shrink."""
        yield self
        if self.views[0].block.role == "call" and not self.protection:
            terms = {m[0].casefold() for m in re.finditer(r"\w+", query)} if query else set()
            points = {
                v.block.id: _focus(v.block.text, terms)
                for v in self.views
                if terms and v.block.role == "result" and v.ranges[0][1] > 24
            }
            for width in _WIDTHS:
                if all(v.block.role != "result" or v.ranges[0][1] <= 3 * width for v in self.views):
                    continue
                # A fourth range inserts bytes immediately before a decimal start
                # offset, ending with another '"start":'. Both cuts are o200k
                # pre-token boundaries, so the three-anchor cost is a lower bound.
                if limit is not None and self._anchor_cost.get(width, 0) > limit:
                    continue
                option = tuple(
                    view(v.block, width, points.get(v.block.id)) if v.block.role == "result" else v
                    for v in self.views
                )
                choice = Group(self.index, option)
                yield choice
                extra = any(len(v.ranges) == 4 for v in option)
                if limit is not None and not extra:
                    self._anchor_cost[width] = choice.tokens
                # A fourth range cannot make an otherwise admissible exchange impossible.
                if width == 8 and extra:
                    yield Group(self.index, tuple(view(v.block, width) for v in self.views))


def _groups(blocks: tuple[Block, ...], offset: int = 0) -> list[Group]:
    return [Group(i, tuple(map(view, batch))) for i, batch in enumerate(exchanges(blocks), offset)]


@dataclass(frozen=True, slots=True)
class _Snapshot:
    _groups: tuple[Group, ...] = field(repr=False)

    def __iter__(self) -> Iterator[Block]:
        return (v.block for g in self._groups for v in g.views)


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
        return iter(self.snapshot())

    def snapshot(self, *, required_ids: Iterable[str] = ()) -> Iterable[Block]:
        """Freeze this prefix. Temporarily pin named records and their whole exchanges."""
        if isinstance(required_ids, str):
            raise ValueError("pass a collection of IDs")
        ids = tuple(required_ids)
        if not ids:
            return _Snapshot(tuple(self._groups))
        if not all(isinstance(key, str) for key in ids) or len(set(ids)) != len(ids):
            raise ValueError("expected distinct string IDs")
        needed = set(ids)
        if not needed.issubset(self._ids):
            raise EvidenceError("required record absent from transcript")
        groups = self._groups.copy()
        for g in groups:
            if any(v.block.id in needed for v in g.views):
                views = tuple(
                    replace(v, block=replace(v.block, pinned=True)) if v.block.id in needed else v
                    for v in g.views
                )
                groups[g.index] = Group(g.index, views)
        return _Snapshot(tuple(groups))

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
    if isinstance(history, (Transcript, _Snapshot)):
        return list(history._groups)
    return _groups(tuple(history))
