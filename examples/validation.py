"""Bind trusted executor events to source exchanges before asking for an audit.

The host supplies the current revision and a complete immutable run log from one
workspace generation. It must recheck that generation and permission at transfer.
A negative result is evidence for review, never evidence of permission.
"""

import sys
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from threading import get_ident

from examples.agent_window import EvidenceStore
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
    ids: tuple[str, ...]
    number: int
    passed: bool


def _tags(values: Iterable[str]) -> tuple[str, ...]:
    tags = tuple(values)
    if (
        not tags
        or any(type(tag) is not str or not tag.strip() for tag in tags)
        or len(set(tags)) != len(tags)
    ):
        raise EvidenceError("expected unique nonempty host tags")
    return tags


def _one(batch: Exchange) -> str:
    if type(batch) is not tuple or not batch or not all(type(b) is Block for b in batch):
        raise EvidenceError("expected a complete tool exchange")
    if batch[0].role != "call" or tuple(exchanges(batch)) != (batch,):
        raise EvidenceError("expected a single tool exchange")
    return batch[0].id


def bind(
    history: Iterable[Block],
    change: Change | Iterable[Change],
    suite: str | Iterable[str],
    runs: Iterable[Run],
) -> Audit:
    """Retrospective binding. Include every current suite, even if only one was requested."""
    changes = (change,) if isinstance(change, Change) else tuple(change)
    names = _tags((suite,) if isinstance(suite, str) else suite)
    if not changes or any(c.revision != changes[0].revision for c in changes):
        raise EvidenceError("missing edits or mixed revisions")
    revision = _tags([changes[0].revision])[0]
    groups = {batch[0].id: (i, batch) for i, batch in enumerate(exchanges(tuple(history)))}

    def locate(batch: Exchange) -> tuple[int, str]:
        key = _one(batch)
        entry = groups.get(key)
        if entry is None or entry[1] != batch:
            raise EvidenceError("execution event differs from the source")
        return entry[0], key

    edits = [locate(c.exchange) for c in changes]
    latest_edit = max(i for i, _ in edits)
    keep = {key for _, key in edits}
    allocated = keep.copy()
    current: dict[str, dict[int, Run]] = {k: {} for k in names}
    foreign: set[str] = set()
    for run in runs:
        if run.revision != revision:
            if run.exchange:
                foreign.update(b.id for b in run.exchange)
            continue
        active = current.setdefault(_tags([run.suite])[0], {})
        if type(run.number) is not int or run.number <= 0 or run.number in active:
            raise EvidenceError("ambiguous run sequence")
        if run.exchange is not None:
            position, key = locate(run.exchange)
            if position <= latest_edit or key in allocated or type(run.passed) is not bool:
                raise EvidenceError("unbound or duplicated result")
            allocated.add(key)
            if not run.passed:
                keep.add(key)
        elif run.passed is not None:
            raise EvidenceError("missing run evidence")
        active[run.number] = run
    if foreign.intersection(b.id for k in allocated for b in groups[k][1]):
        raise EvidenceError("execution evidence reused across revisions or suites")
    if any(not active for active in current.values()):
        raise EvidenceError("current revision has no validation")
    for active in current.values():
        if any(r.exchange is None for r in active.values()):
            raise EvidenceError("current run has not finished")
        latest = active[max(active)]
        if latest.exchange is None:
            raise EvidenceError("missing run evidence")
        keep.add(latest.exchange[0].id)
    return Audit(
        tuple(k for k in groups if k in keep),
        max(max(r) for r in current.values()),
        all(r.passed is True for records in current.values() for r in records.values()),
    )


def audit_only(
    history: Iterable[Block],
    change: Change | Iterable[Change],
    suite: str | Iterable[str],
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


@dataclass(frozen=True, slots=True, eq=False)
class Ticket:
    """A launch capability issued by this ledger, never reconstructed from log text."""

    generation: int
    revision: str
    suite: str
    number: int


@dataclass(frozen=True, slots=True)
class Approval:
    generation: int
    revision: str
    sequence: int
    files: tuple[tuple[str, str], ...]
    suites: tuple[str, ...]
    ids: tuple[str, ...]
    missing: tuple[str, ...]
    pending: tuple[int, ...]
    failed: tuple[int, ...]
    _owner: object = field(repr=False)

    @property
    def passed(self) -> bool:
        return bool(
            self.files and self.suites and not (self.missing or self.pending or self.failed)
        )


class ObligationLedger:
    """One event-loop owner. An edit starts a fresh generation for *every* required suite."""

    def __init__(self, suites: Iterable[str]):
        if isinstance(suites, str):
            raise EvidenceError("supply a collection of suites")
        self._suites = _tags(suites)
        self._store = EvidenceStore()
        self._owner = object()
        self._thread = get_ident()
        self._revoked = False
        self._files: dict[str, str] = {}
        self._generation = self._sequence = 0
        self._revision = ""
        self._runs: dict[Ticket, tuple[str, bool] | None] = {}

    def _active(self) -> None:
        if self._thread != get_ident() or self._revoked:
            raise EvidenceError("revoked ledger or foreign thread")

    @property
    def history(self) -> tuple[Block, ...]:
        return self._store.history

    @property
    def resources(self) -> Mapping[str, tuple[str | None, int]]:
        return self._store.resources

    def fetch_evidence(self, id: str, start: int, end: int) -> str:
        self._active()
        return self._store.fetch_evidence(id, start, end)

    def edit(self, revision: str, changes: Mapping[str, Exchange]) -> None:
        """Commit a complete trusted write set atomically. Files untouched by this edit stay bound."""
        self._active()
        _tags([revision])
        if not isinstance(changes, Mapping):
            raise EvidenceError("expected modified file bindings")
        updates = dict(changes)
        _tags(updates)
        edits: dict[str, Exchange] = {}
        files = self._files.copy()
        for name, batch in updates.items():
            key = _one(batch)
            if edits.setdefault(key, batch) != batch:
                raise EvidenceError("conflicting edit bindings")
            files[name] = key
        self._store.append(
            (b for batch in edits.values() for b in batch), generation=self._generation + 1
        )
        self._generation += 1
        self._sequence += 1
        self._revision = revision
        self._files = files

    def launch(self, suite: str) -> Ticket:
        self._active()
        if not self._generation or type(suite) is not str or suite not in self._suites:
            raise EvidenceError("unbound launch or undeclared suite")
        self._sequence += 1
        ticket = Ticket(self._generation, self._revision, suite, self._sequence)
        self._runs[ticket] = None
        return ticket

    def finish(self, ticket: Ticket, exchange: Exchange, passed: bool) -> None:
        self._active()
        if type(ticket) is not Ticket or ticket not in self._runs or self._runs[ticket] is not None:
            raise EvidenceError("foreign or already settled validation")
        if type(passed) is not bool:
            raise EvidenceError("expected an executor verdict")
        key = _one(exchange)
        self._store.append(exchange, generation=ticket.generation)
        self._runs[ticket] = (key, passed)
        self._sequence += 1

    def audit(self) -> Approval:
        self._active()
        needed = set(self._files.values())
        pending = []
        failed = []
        seen = set()
        latest: dict[str, str] = {}
        # Dict order is launch order, independent of when each ticket settles.
        for ticket, result in self._runs.items():
            if ticket.generation != self._generation:
                continue
            seen.add(ticket.suite)
            if result is None:
                pending.append(ticket.number)
            else:
                key, passed = result
                latest[ticket.suite] = key
                if not passed:
                    failed.append(ticket.number)
                    needed.add(key)
        needed.update(latest.values())
        return Approval(
            self._generation,
            self._revision,
            self._sequence,
            tuple(sorted(self._files.items())),
            self._suites,
            tuple(b.id for b in self.history if b.id in needed),
            tuple(k for k in self._suites if k not in seen),
            tuple(pending),
            tuple(failed),
            self._owner,
        )

    def check(self, history: Iterable[Block], stamp: Approval) -> None:
        """Verify recorded executor exchanges against the host source before taking a snapshot."""
        self._active()
        if type(stamp) is not Approval or stamp != self.audit():
            raise EvidenceError("superseded workspace or audit")
        actual = iter(exchanges(tuple(history)))
        for expected in exchanges(self.history):
            if not any(group == expected for group in actual):
                raise EvidenceError("source differs from executor evidence")

    def authorize(self, stamp: Approval) -> None:
        """Check the exact generation at transfer on the owner's thread."""
        self._active()
        if type(stamp) is not Approval or stamp != self.audit() or not stamp.passed:
            raise EvidenceError("missing, pending, failed or superseded validation")

    def revoke(self) -> None:
        self._active()
        self._revoked = True
        self._store.revoke()
