"""Bind trusted executor events to source exchanges before asking for an audit.

The host supplies the current revision and a complete immutable run log from one
workspace generation. It must recheck that generation and permission at transfer.
A negative result is evidence for review, never evidence of permission.
"""

import sys
from collections.abc import Iterable
from dataclasses import dataclass, field

from jev_compactor import Block, EvidenceError, Selection, Transcript, plan
from jev_compactor.protocol import exchanges

Exchange = tuple[Block, ...]
TASK = "Audit the latest change and corresponding visible test. Include any failure. Do not act."


@dataclass(frozen=True, slots=True)
class Change:
    revision: str
    exchange: Exchange = field(repr=False)


@dataclass(frozen=True, slots=True)
class Run:
    revision: str
    suite: str
    number: int  # Monotonic at launch, irrespective of completion order.
    exchange: Exchange | None = field(repr=False)
    passed: bool | None


@dataclass(frozen=True, slots=True)
class Audit:
    ids: tuple[str, str]
    number: int
    passed: bool


def bind(history: Iterable[Block], change: Change, suite: str, runs: Iterable[Run]) -> Audit:
    """Return whole-exchange pins. Neither logs nor grading ranges choose the records."""
    if any(type(tag) is not str or not tag.strip() for tag in (change.revision, suite)):
        raise EvidenceError("invalid revision or suite")
    groups = {batch[0].id: (i, batch) for i, batch in enumerate(exchanges(tuple(history)))}

    def locate(batch: Exchange) -> tuple[int, str]:
        if type(batch) is not tuple or not batch or batch[0].role != "call":
            raise EvidenceError("expected a complete tool exchange")
        entry = groups.get(batch[0].id)
        if entry is None or entry[1] != batch:
            raise EvidenceError("execution event differs from the source")
        return entry[0], batch[0].id

    index, edit = locate(change.exchange)
    active: dict[int, Run] = {}
    allocated: set[str] = set()
    foreign: set[str] = set()
    for run in runs:
        if (run.revision, run.suite) != (change.revision, suite):
            if run.exchange:
                foreign.update(b.id for b in run.exchange)
            continue
        if type(run.number) is not int or run.number <= 0 or run.number in active:
            raise EvidenceError("ambiguous run sequence")
        if run.exchange is not None:
            position, key = locate(run.exchange)
            if position <= index or key in allocated or type(run.passed) is not bool:
                raise EvidenceError("unbound or duplicated result")
            allocated.add(key)
        elif run.passed is not None:
            raise EvidenceError("missing run evidence")
        active[run.number] = run
    if not active:
        raise EvidenceError("current revision has no validation")
    if foreign.intersection(allocated | {edit}):
        raise EvidenceError("execution evidence reused across revisions or suites")
    latest = active[max(active)]
    if latest.exchange is None or latest.passed is None:
        raise EvidenceError("latest run has not finished")
    return Audit((edit, latest.exchange[0].id), latest.number, latest.passed)


def audit_only(
    history: Iterable[Block],
    change: Change,
    suite: str,
    runs: Iterable[Run],
    input_limit: int,
    *,
    required_ranges: Iterable[tuple[str, int, int]] = (),
) -> tuple[Audit, Selection]:
    """Carry only known obligations for one specific audit. Never infer which run is current."""
    if type(input_limit) is not int or input_limit < 0:
        raise ValueError("invalid audit limit")
    original = tuple(history)
    link = bind(original, change, suite, runs)
    prefix = Transcript(original).snapshot(required_ids=link.ids)
    # Derive a narrow budget independently of the vetoes. No optional record competes.
    floor = plan(prefix, TASK, sys.maxsize).minimum
    spans = tuple(required_ranges)
    decision = plan(prefix, TASK, min(floor, input_limit), required_ranges=spans)
    packet = decision.resolve()
    decision.verify(packet)
    packet.verify(prefix, TASK, required_ranges=spans)
    return link, packet
