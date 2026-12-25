"""Client-owned history and verified native delivery. No provider calls or implicit state."""

import asyncio
import sys
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from jev_compactor import (
    Block,
    EvidenceError,
    JevSession,
    Provider,
    Selection,
    Transcript,
    compact,
    plan,
)
from jev_compactor.projection import Resources, Tools
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS, _identifier, dumps, exchanges, load_object
from jev_compactor.selection import Requirement


class EvidenceStore:
    """One host-owned, append-only log per authorized conversation."""

    def __init__(self) -> None:
        self._history = Transcript()
        self._raw: dict[str, bytes] = {}
        self._resources: dict[str, tuple[str | None, int]] = {}
        self._revoked = False

    @property
    def history(self) -> tuple[Block, ...]:
        return tuple(self._history)

    @property
    def resources(self) -> Resources:
        return MappingProxyType(self._resources.copy())

    def append(
        self,
        blocks: Iterable[Block],
        *,
        generation: int,
        resources: Mapping[str, str] | None = None,
    ) -> None:
        if self._revoked or type(generation) is not int or generation < 0:
            raise EvidenceError("inactive store or invalid generation")
        batch = tuple(blocks)
        tuple(exchanges(batch))
        labels = dict(resources or {})
        if labels.keys() - {b.id for b in batch}:
            raise EvidenceError("unknown resource ID")
        for tag in labels.values():
            _identifier(tag)
        raw = {b.id: b.text.encode() for b in batch}
        self._history.extend(batch)
        self._raw.update(raw)
        self._resources.update({b.id: (labels.get(b.id), generation) for b in batch})

    def fetch_evidence(
        self, id: str, start: int, end: int, *, generation: int | None = None
    ) -> str:
        """Resolve only immutable bytes in this store. No file, shell or URL interpretation."""
        if self._revoked or type(id) is not str or id not in self._raw:
            raise EvidenceError("unavailable evidence ID")
        if generation is not None and (
            type(generation) is not int or self._resources[id][1] != generation
        ):
            raise EvidenceError("wrong evidence generation")
        data = self._raw[id]
        if (
            type(start) is not int
            or type(end) is not int
            or not 0 <= start < end <= len(data)
            or end - start > 16384
        ):
            raise EvidenceError("invalid or oversized fetch")
        try:
            return data[start:end].decode()
        except UnicodeDecodeError:
            raise EvidenceError("fetch splits a UTF-8 code point") from None

    def revoke(self) -> None:
        self._revoked = True


@dataclass(frozen=True, slots=True)
class Window:
    """Freeze instructions, declarations, host tags and the complete native input."""

    history: tuple[Block, ...] = field(repr=False)
    task: str
    budget: int
    instructions: str = DEFAULT_INSTRUCTIONS
    required: tuple[Requirement, ...] = ()
    provider: Provider = "responses"
    tools: Tools | None = field(default=None, repr=False)
    resources: Resources | None = None
    manifest: bool = True
    _config: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if (
            type(self.history) is not tuple
            or type(self.required) is not tuple
            or any(type(span) is not tuple or len(span) != 3 for span in self.required)
            or self.provider not in ("responses", "chat", "anthropic")
        ):
            raise ValueError("freeze native history and obligations first")
        tuple(exchanges(self.history))
        object.__setattr__(self, "_config", self._identity())

    def _identity(self) -> str:
        return dumps([self.tools, dict(self.resources or {})])

    def _check(self) -> None:
        if self._config != self._identity():
            raise EvidenceError("window configuration changed")

    def items(self) -> list[dict[str, Any]]:
        self._check()
        full = plan(
            self.history,
            self.task,
            sys.maxsize,
            instructions=self.instructions,
            provider=self.provider,
            tools=self.tools,
            manifest=self.manifest,
            resources=self.resources,
        ).resolve()
        return list(full.blocks)

    def payload(self, selection: Selection) -> dict[str, Any]:
        self._check()
        if selection.provider != self.provider or selection.budget != self.budget:
            raise EvidenceError("provider or budget changed")
        selection.verify(
            self.history,
            self.task,
            instructions=self.instructions,
            required_ranges=self.required,
            provider=self.provider,
            tools=self.tools,
            manifest=self.manifest,
            resources=self.resources,
        )
        return load_object(selection.stdin.decode())

    def project(self, selection: Selection) -> list[dict[str, Any]]:
        """The exact counted native array. Use payload() for instructions and declarations too."""
        payload = self.payload(selection)
        return list(payload["input" if self.provider == "responses" else "messages"])

    async def select(
        self,
        inputs: list[dict[str, Any]],
        instructions: str,
        session: JevSession | None,
        *,
        deadline: float | None = None,
        mandatory_only: bool = False,
    ) -> tuple[list[dict[str, Any]], Selection]:
        frozen = dumps(inputs)
        if frozen != dumps(self.items()) or instructions != self.instructions:
            raise EvidenceError("unexpected hidden, edited or unbound input")
        out = await compact(
            self.history,
            self.task,
            self.budget,
            jev=session,
            deadline=deadline,
            required_ranges=self.required,
            instructions=self.instructions,
            tools=self.tools,
            provider=self.provider,
            resources=self.resources,
            manifest=self.manifest,
            mandatory_only=mandatory_only,
        )
        if dumps(inputs) != frozen:
            raise EvidenceError("input changed while awaiting relevance")
        projected = self.project(out)
        if deadline is not None and asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("expired before delivery")
        return projected, out


class CheckpointEpoch:
    """Compact at high pressure and append completed observations without repacking."""

    def __init__(self, *, high: int, low: int) -> None:
        if type(high) is not int or type(low) is not int or not 0 < low < high:
            raise ValueError("require 0 < low < high")
        self.high, self.low = high, low
        self.checkpoints = 0
        self._number = 0
        self._previous: tuple[tuple[Block, ...], str, Selection] | None = None

    def invalidate(self) -> None:
        self._number += 1
        self._previous = None

    async def select(
        self,
        history: Iterable[Block],
        task: str,
        session: JevSession | None,
        *,
        instructions: str = DEFAULT_INSTRUCTIONS,
        required_ranges: Iterable[Requirement] = (),
        resources: Resources | None = None,
        tools: Tools | None = None,
        deadline: float | None = None,
        provider: Provider = "jsonl",
    ) -> Selection:
        from jev_compactor.checkpoint import append_checkpoint

        self._number += 1
        n = self._number
        current = tuple(history)
        spans = tuple((k, i, j) for k, i, j in required_ranges)
        scope = dumps([task, instructions, tools, provider])
        previous = self._previous
        packet = None
        triggered = False
        if previous and previous[1] == scope:
            packet = append_checkpoint(
                previous[2],
                previous[0],
                current,
                task,
                self.high,
                instructions=instructions,
                tools=tools,
                resources=resources,
                provider=provider,
            )
        if packet is None:
            before = plan(
                current,
                task,
                sys.maxsize,
                instructions=instructions,
                tools=tools,
                provider=provider,
                manifest=True,
                resources=resources,
            ).before
            triggered = before > self.high
            packet = await compact(
                current,
                task,
                self.low if triggered else self.high,
                jev=session,
                deadline=deadline,
                instructions=instructions,
                tools=tools,
                provider=provider,
                required_ranges=spans,
                manifest=True,
                resources=resources,
                max_requests=512,
                max_plan_bytes=8 * 2**20,
            )
        packet.verify(
            current,
            task,
            instructions=instructions,
            tools=tools,
            manifest=True,
            resources=resources,
            provider=provider,
            required_ranges=spans,
        )
        if (
            n != self._number
            or (isinstance(history, (Collection, Transcript)) and current != tuple(history))
            or scope != dumps([task, instructions, tools, provider])
        ):
            raise EvidenceError("superseded checkpoint")
        if deadline is not None and asyncio.get_running_loop().time() >= deadline:
            raise TimeoutError("expired before transfer")
        self.checkpoints += int(triggered)
        self._previous = (current, scope, packet)
        return packet
