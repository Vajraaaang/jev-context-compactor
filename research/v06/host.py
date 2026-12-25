"""Small caller-owned protocol for optional checks. The default Intact path needs none."""

from dataclasses import dataclass, field

from jev_compactor.protocol import load_object
from research.v05.public import ensure
from research.v06.checks import Pick, Report, assess, checklist, requirements
from research.v06.interventions import Grant, Proposal, Retrieved, lookup_offer, recover


@dataclass(frozen=True, slots=True)
class Review:
    task_choice: Pick
    verdicts: tuple[Pick, ...]
    report: Report

    def verify(self, task, packet):
        expected = review(task, packet, self.task_choice, self.verdicts)
        ensure(self == expected, "semantic decisions no longer match the reader input")


def checks(task, packet, task_choice):
    category = task_choice.answer(requirements(task)) or "unknown"
    return checklist(packet, category)


def review(task, packet, task_choice, answers):
    category = task_choice.answer(requirements(task)) or "unknown"
    picks = tuple(answers)
    by_key = {a.key: a for a in picks}
    ensure(len(by_key) == len(picks), "duplicate support decision")
    report = assess(packet, category, by_key)
    report.verify(packet)
    return Review(task_choice, picks, report)


@dataclass(frozen=True, slots=True)
class Checked:
    proposal: Proposal
    initial: Review
    revised: Retrieved | None = None
    final: Review | None = None
    grant: Grant | None = None
    pick: Pick | None = None

    def verify(self, *, required_ranges=()):
        self.proposal.verify(required_ranges=() if self.revised else required_ranges)
        task = self.proposal.plan.spec.task
        self.initial.verify(task, self.proposal.panel)
        if self.revised is not None:
            ensure(self.pick and self.grant and self.final, "recovery requires a fresh check")
            self.revised.verify(
                self.proposal,
                self.initial.report,
                self.grant,
                self.pick,
                required_ranges=required_ranges,
            )
            ensure(self.final.task_choice == self.initial.task_choice)
            self.final.verify(task, self.revised.panel)
        else:
            ensure(self.pick is self.grant is self.final is None)

    def deliver(self, *, required_ranges=()):
        self.verify(required_ranges=required_ranges)
        decision = self.final or self.initial
        ensure(decision.report.state == "estimated_supported", "incomplete or unknown evidence")
        packet = self.revised.panel if self.revised else self.proposal.panel
        return packet.stdin, packet.schema


@dataclass(slots=True)
class Lookup:
    """One armed lookup per review. A failed, declined or interrupted attempt also consumes it."""

    proposal: Proposal
    initial: Review
    grant: Grant
    _used: bool = field(init=False, default=False)

    def menu(self):
        ensure(not self._used, "lookup consumed")
        self.initial.verify(self.proposal.plan.spec.task, self.proposal.panel)
        return lookup_offer(self.proposal, self.initial.report, self.grant)

    def take(self, answer, store, *, required_ranges=()):
        ensure(self.menu() is not None, "no recoverable gap")
        self._used = True
        return recover(
            self.proposal,
            self.initial.report,
            self.grant,
            answer,
            store,
            required_ranges=required_ranges,
        )


def exact_totals(proposal, record_ids):
    """Optional local arithmetic on a caller's *declared* complete JSON table collection.

    record_ids belong to the host. They never enter a Jev request or alter the selection.
    A row is an integer vector. This proves the sums for the specified records only.
    """
    proposal.verify()
    packet = proposal.selected.packet
    wanted = tuple(record_ids)
    ensure(wanted and len(set(wanted)) == len(wanted))
    entries = {x.id: x for x in packet.entries}
    source = {b.id: b for b in proposal.plan.spec.history}
    sums = []
    for name in wanted:
        ensure(
            name in entries
            and entries[name].role == "result"
            and entries[name].retained
            and not entries[name].omitted,
            "missing complete record",
        )
        value = load_object(source[name].text)
        ensure(
            set(value) == {"count", "rows"}
            and type(value["count"]) is int
            and type(value["rows"]) is list
            and value["count"] == len(value["rows"]) > 0
        )
        for vector in value["rows"]:
            ensure(type(vector) is list and vector and all(type(x) is int for x in vector))
            if not sums:
                sums = [0] * len(vector)
            ensure(len(vector) == len(sums))
            sums = [a + b for a, b in zip(sums, vector, strict=True)]
    return tuple(sums)
