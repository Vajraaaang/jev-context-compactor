"""One conversation and one event loop. No network or credential management."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field

from examples.validation import Approval, ObligationLedger
from jev_compactor import Block, EvidenceError, JevSession, Transcript, compact

Span = tuple[str, int, int]


class Rejected(RuntimeError):
    """No deliverable packet for this request."""


@dataclass(frozen=True, slots=True)
class Delivery:
    number: int
    revision: int
    deadline: float
    stdin: bytes = field(repr=False)
    schema: bytes = field(repr=False)


class ReviewHost:
    """The application owns revision changes and may take a verified result once."""

    _compact = staticmethod(compact)

    def __init__(self, session: JevSession):
        self._loop = asyncio.get_running_loop()
        self._session = session
        self._latest = self._revision = self._active = 0
        self._ready: Delivery | None = None
        self._state: tuple[Transcript, str, str] | None = None
        self._obligations: tuple[ObligationLedger, Approval] | None = None
        self._completion = False

    def _owner(self) -> None:
        if self._loop is not asyncio.get_running_loop() or self._session.closed:
            raise Rejected("closed or wrong event loop")

    def install(
        self,
        history: Iterable[Block],
        task: str,
        instructions: str,
        *,
        ledger: ObligationLedger | None = None,
    ) -> int:
        """Replace the host's view on any source or objective change."""
        self._owner()
        self._ready = None
        self._state = None
        self._obligations = None
        self._revision += 1
        source = Transcript(history)
        if ledger is not None:
            current = ledger.audit()
            ledger.check(source, current)
            self._obligations = (ledger, current)
        self._state = (source, task, instructions)
        return self._revision

    def _check_obligations(self, completion: bool) -> tuple[str, ...]:
        if self._obligations is None:
            if completion:
                raise EvidenceError("completion requires a workspace ledger")
            return ()
        book, stamp = self._obligations
        if book.audit() != stamp:
            raise Rejected("superseded validation")
        if completion:
            book.authorize(stamp)
        return stamp.ids

    async def stage(
        self,
        number: int,
        revision: int,
        budget: int,
        deadline: float,
        required: tuple[Span, ...],
        *,
        known_ids: tuple[str, ...] = (),
        completion: bool = False,
    ) -> None:
        self._owner()
        if type(number) is not int or not self._latest < number <= 2**63 - 1:
            raise Rejected("duplicate or out of order")
        if self._state is None or type(revision) is not int or revision != self._revision:
            raise Rejected("superseded")
        if self._active >= 4:
            raise Rejected("busy")
        self._latest = number
        self._ready = None
        self._active += 1
        try:
            source, task, instructions = self._state
            if type(completion) is not bool or type(known_ids) is not tuple:
                raise EvidenceError("invalid host controls")
            pins = self._check_obligations(completion)
            prefix = source.snapshot(required_ids=tuple(dict.fromkeys((*known_ids, *pins))))
            spans = tuple((key, start, end) for key, start, end in required)
            out = await self._compact(
                prefix,
                task,
                budget,
                jev=self._session,
                deadline=deadline,
                required_ranges=spans,
                instructions=instructions,
                mandatory_only=bool(known_ids) or completion,
            )
            out.verify(prefix, task, instructions=instructions, required_ranges=spans)
            self._owner()
            if (number, revision) != (self._latest, self._revision):
                raise Rejected("superseded")
            self._check_obligations(completion)
            if self._loop.time() >= deadline:
                raise TimeoutError("expired during verification")
            self._completion = completion
            self._ready = Delivery(number, revision, deadline, out.stdin, out.schema)
        finally:
            self._active -= 1

    def take(self, number: int, revision: int) -> Delivery:
        """Perform the local check and transfer in the same event-loop turn."""
        self._owner()
        entry = self._ready
        if (
            type(number) is not int
            or type(revision) is not int
            or entry is None
            or (number, revision) != (entry.number, entry.revision)
        ):
            raise Rejected("no current packet")
        self._ready = None
        self._check_obligations(self._completion)
        if self._loop.time() >= entry.deadline:
            raise TimeoutError("expired before delivery")
        return entry

    def revoke(self) -> None:
        self._state = None
        self._obligations = None
        self._ready = None
        self._revision += 1
        self._session.close()
