"""Offline protocol checks for the pinned LOCA pilot. No process launcher or host tools."""

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from jsonschema import Draft202012Validator
from referencing import Registry

from jev_compactor import Block, Selection
from jev_compactor.protocol import SCHEMA, load_object
from research.controls import Scorer, compact

SCHEMA_CHECK = Draft202012Validator(json.loads(SCHEMA), registry=Registry())
USAGE = {
    "input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
}
EVENTS = ("thread.started", "turn.started", "item.completed", "turn.completed")


class Stop(RuntimeError):
    """Infrastructure or safety interruption. Preserve missingness."""


class Limit(ValueError):
    """Agent budget exhausted. Count a nonpass."""


async def prepare(
    arm: str,
    history: tuple[Block, ...],
    task: str,
    tools: dict,
    cap: int,
    ceiling: int,
    *,
    scorer: Scorer | None = None,
) -> tuple[Selection, Selection | None]:
    """Only B receives a scorer. Return a same-history C shadow for every B trigger."""
    if arm not in ("A", "B", "C") or not 0 < cap <= ceiling:
        raise ValueError("invalid arm or cap")
    out = await compact(
        history,
        task,
        2**63 - 1 if arm == "A" else cap,
        tools=tools,
        scorer=scorer if arm == "B" else None,
    )
    if arm == "A" and (out.before > ceiling or out.policy != "full"):
        raise Limit("full history overflow")
    out.verify(history, task, tools=tools)
    shadow = None
    if arm == "B" and out.before > cap:
        if scorer is None:
            raise Stop("B requires an approved scorer")
        shadow = await compact(history, task, cap, tools=tools)
        shadow.verify(history, task, tools=tools)
    return out, shadow


def parse_events(stdout: bytes, status: int = 0, stderr: bytes = b"") -> tuple[dict, dict | None]:
    """Only one complete, clean turn. The final totals count once, subsets included."""
    if status or stderr or not stdout.endswith(b"\n"):
        raise Stop("failed, unexpected output or truncated stream")
    try:
        events = [load_object(line.decode("utf-8")) for line in stdout.splitlines()]
    except (ValueError, RecursionError) as exc:
        raise Stop("invalid CLI stream") from exc
    if tuple(e.get("type") for e in events) != EVENTS:
        raise Stop("unexpected CLI activity")
    thread, turn, complete, end = events
    item = complete.get("item")
    if (
        thread.keys() != {"type", "thread_id"}
        or turn.keys() != {"type"}
        or complete.keys() != {"type", "item"}
        or not isinstance(item, dict)
        or item.keys() != {"id", "type", "text"}
        or item["type"] != "agent_message"
        or any(
            not isinstance(s, str) or not re.fullmatch("[A-Za-z0-9_-]{1,128}", s)
            for s in (thread["thread_id"], item["id"])
        )
        or end.keys() - {"type", "usage"}
        or not isinstance(item["text"], str)
    ):
        raise Stop("invalid or unrecognized turn metadata")
    usage = end.get("usage")
    if usage is not None and (
        not isinstance(usage, dict)
        or usage.keys() - USAGE
        or any(type(v) is not int or v < 0 for v in usage.values())
    ):
        raise Stop("invalid usage")
    message = load_object(item["text"])
    if not SCHEMA_CHECK.is_valid(message):
        raise ValueError("invalid action envelope")
    return message, usage if usage and any(usage.values()) else None


@dataclass(frozen=True)
class Outcome:
    terminated: bool
    truncated: bool
    reward: float
    success: bool
    error: bool = False

    @property
    def passed(self) -> bool:
        return (
            self.terminated is True
            and self.truncated is False
            and not self.error
            and self.success is True
            and type(self.reward) in (float, int)
            and self.reward == 1
        )


@dataclass
class Arm:
    """One ephemeral arm. No retry or second grade, including after an exception."""

    schemas: dict[str, dict]
    readonly: frozenset[str] = frozenset()
    claims: frozenset[str] = frozenset({"claim_done"})
    deadline: float = field(default_factory=lambda: time.monotonic() + 480)
    decisions: int = 0
    calls: int = 0
    pending: bool = False
    stopped: bool = False
    history: tuple[Block, ...] = ()
    usage: list[dict | None] = field(default_factory=list)
    mutations: set[tuple[str, str]] = field(default_factory=set)

    def check_time(self) -> None:
        if time.monotonic() >= self.deadline:
            self.stopped = True
            raise Limit("arm deadline")

    def begin(self) -> None:
        if self.stopped or self.pending:
            raise Stop("cannot replay an interrupted or terminal decision")
        self.check_time()
        if self.decisions >= 40 or self.calls >= 80:
            self.stopped = True
            raise Limit("arm limit")
        self.decisions += 1
        self.pending = True

    def _step(self, step: Callable[[dict], Outcome], action: dict) -> Outcome:
        self.check_time()
        outcome = step(action)
        self.check_time()
        self.stopped = outcome.terminated or outcome.truncated or outcome.error
        return outcome

    def finish(
        self,
        stdout: bytes,
        execute: Callable[[str, dict, str], tuple[str, bool]],
        step: Callable[[dict], Outcome],
        *,
        status: int = 0,
        stderr: bytes = b"",
    ) -> Outcome | None:
        if not self.pending or self.stopped:
            raise Stop("no outstanding decision")
        self.pending = False
        self.stopped = True
        self.check_time()
        message, totals = parse_events(stdout, status, stderr)
        self.usage.append(totals)
        actions, final = message["actions"], message["final"]
        if message["kind"] == "final":
            if actions or not isinstance(final, str) or not final.strip():
                raise ValueError("malformed final")
            return self._step(step, {"type": "normal", "data": [final]})
        if final is not None or not actions:
            raise ValueError("malformed action batch")
        if self.calls + len(actions) > 80:
            raise Limit("would exceed 80 tool calls")

        # Validate the entire batch before a single mutation. No tool search or retry loop.
        batch: list[tuple[str, dict, str]] = []
        mapped = []
        calls = []
        for i, action in enumerate(actions):
            name = action["name"]
            call_id = f"d{self.decisions}c{i}"
            args: dict = {}
            calls.append(
                Block(call_id, action["arguments_json"], "call", name=name, _decode_into=args)
            )
            if name not in self.schemas or not Draft202012Validator(
                self.schemas[name], registry=Registry()
            ).is_valid(args):
                raise ValueError("unknown tool or invalid arguments")
            key = (name, json.dumps(args, sort_keys=True))
            if name not in self.readonly | self.claims:
                if key in self.mutations:
                    raise Stop("duplicate mutation")
                self.mutations.add(key)
            batch.append((name, args, call_id))
            mapped.append(
                {
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name, "arguments": action["arguments_json"]},
                }
            )
        results = []
        claimed = False
        for name, args, call_id in batch:
            self.check_time()
            self.calls += 1
            text, ok = execute(name, args, call_id)
            if type(ok) is not bool or not isinstance(text, str):
                raise Stop("invalid broker observation")
            claimed |= name in self.claims and ok
            results.append(Block.result("r" + call_id, call_id, text))
        self.history += (*calls, *results)
        self.check_time()
        if claimed:
            return self._step(step, {"type": "tool", "data": mapped})
        self.stopped = False
        return None
