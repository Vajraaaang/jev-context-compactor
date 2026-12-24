"""One candidate view for every selection policy."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from functools import cached_property
from hashlib import sha256

from .protocol import Block, dumps, exchanges
from .tokens import count_tokens

Ranges = tuple[tuple[int, int], ...]
_WIDTHS = (2048, 1024, 512, 256, 128, 64, 32, 16, 8)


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


@dataclass(frozen=True, slots=True)
class View:
    block: Block
    ranges: Ranges
    line: str = field(repr=False)


def view(block: Block, *, ranges: Ranges | None = None, raw: bytes | None = None) -> View:
    raw = raw if raw is not None else block.text.encode()
    if ranges is None:
        ranges = ((0, len(raw)),)
    row: dict[str, object] = {"id": block.id, "role": block.role}
    if block.name is not None:
        row["name"] = block.name
    if block.call_id is not None:
        row["call_id"] = block.call_id
    if ranges == ((0, len(raw)),):
        row["text"] = block.text
    else:
        row["source_bytes"] = len(raw)
        row["excerpts"] = [{"start": i, "end": j, "text": raw[i:j].decode()} for i, j in ranges]
    return View(block, ranges, dumps(row) + "\n")


@dataclass(frozen=True)
class Group:
    index: int
    views: tuple[View, ...]
    _page_tokens: int | None = field(default=None, repr=False, compare=False)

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
    def parent_digest(self) -> bytes:
        """Bind score reuse to the original bytes and position, independent of task."""
        return sha256(dumps(self.index).encode() + b"\0" + self.lines.encode()).digest()

    @cached_property
    def escaped_bytes(self) -> int:
        """The cost inside a JSON string, with its two outer quotes removed."""
        return len(dumps(self.lines).encode()) - 2

    @cached_property
    def tokens(self) -> int:
        return count_tokens(self.lines) if self._page_tokens is None else self._page_tokens

    @cached_property
    def call_tokens(self) -> int:
        """Every page starts with the same complete JSONL call rows."""
        return count_tokens("".join(v.line for v in self.views if v.block.role == "call"))

    @cached_property
    def page_counts(self) -> dict[int, tuple[int, ...]]:
        # Only the last complete layout. No page text, tasks or scores.
        return {}

    @cached_property
    def rejected_cost(self) -> dict[tuple[str, int], int]:
        # At most one rejected token count per layout and width. Never cache queries, matches or candidates.
        return {}


def pages(group: Group, width: int, *, counts: tuple[int, ...] = ()) -> Iterator[Group]:
    """Expose all result bytes without making a partial call. Advance siblings together."""
    if group.protection or group.views[0].block.role != "call":
        return
    buffers = {
        v.block.id: v.block.text.encode()
        for v in group.views
        if v.block.role == "result" and v.ranges[0][1] > width
    }
    if not buffers:
        return
    cursors = dict.fromkeys(buffers, 0)
    index = 0
    while True:
        parts = []
        more = False
        for v in group.views:
            key = v.block.id
            if key not in buffers:
                parts.append(v)
                continue
            raw = buffers[key]
            start = cursors[key]
            end = min(start + width, len(raw))
            while end < len(raw) and raw[end] & 0xC0 == 0x80:
                end -= 1
            parts.append(view(v.block, ranges=((start, end),), raw=raw))
            if end < len(raw):
                more = True
                # Overlap page edges without splitting a code point or losing progress.
                new = max(start + 1, end - width // 8)
                while raw[new] & 0xC0 == 0x80:
                    new += 1
                cursors[key] = new
        yield Group(group.index, tuple(parts), counts[index] if counts else None)
        index += 1
        if not more:
            return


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
