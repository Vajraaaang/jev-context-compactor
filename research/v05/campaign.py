"""Stage 0A dummy-only parent. No credentials, sockets, HTTP client or live entry point."""

import json
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from functools import cache
from hashlib import sha256
from threading import get_ident

from jev_compactor.jev import MAX_BYTES, MODEL, JevRequest, build, validate
from jev_compactor.protocol import dumps, load_object

from . import storage
from .storage import Stop, require

HOLD = 2_752_512
V8_BODY = "346f6955bad7e0abea353cc74e06a1d7ec32e959cd9acc37fc9b0d503947c6d9"
REGISTRY = "f49ebd1151df4ef5e0d36e8d2b66a10487c5f9194323d47ebe52100c882a3bd2"


def _hash(value):
    return sha256(dumps(value).encode()).hexdigest()


def _hex(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _int(value, minimum=1):
    return type(value) is int and minimum <= value < 2**63


@cache
def consumed():
    """Import only public, sanitized numeric records and check the full physical registry."""
    from research.execution import agent, audit, reconcile
    from research.provenance import DATA

    totals = reconcile.summary()
    require(totals == json.loads((DATA / "agent-usage.json").read_bytes()))
    prior = [audit.measurement(v) for v in audit.CAMPAIGNS + audit.FOLLOW_UP]
    later = [json.loads(agent.read(v, "measured")) for v in reconcile.VERSIONS]
    keys = [a["body"] for study in [*prior, *later] for a in study["attempts"]]
    require(len(keys) == len(set(keys)) == totals["totals"]["sent"] == 6067)
    require(totals["totals"]["settled"] == 6066 and totals["totals"]["held_nano"] == HOLD)
    require(V8_BODY in keys and _hash(sorted(keys)) == REGISTRY)
    return frozenset(keys)


@dataclass(frozen=True, slots=True)
class Quote:
    endpoint: str
    model: str
    input_rate: int
    output_rate: int
    max_input: int
    max_output: int
    quantum: int
    prepaid: bool
    exclusive: bool
    auto_topup: bool
    overage: bool
    hold_already_deducted: bool

    def __post_init__(self):
        if not (
            type(self.endpoint) is str
            and re.fullmatch(r"dummy://[a-z0-9-]{1,48}", self.endpoint)
            and type(self.model) is str
            and self.model == MODEL
            and _int(self.input_rate)
            and _int(self.output_rate, 0)
            and _int(self.max_input)
            and self.max_input <= 65536
            and _int(self.max_output, 0)
            and _int(self.quantum)
            and self.prepaid is True
            and self.exclusive is True
            and self.auto_topup is False
            and self.overage is False
            and type(self.hold_already_deducted) is bool
        ):
            raise ValueError("invalid or unsupported offline quote")

    def charge(self, inputs, outputs):
        require(
            _int(inputs)
            and inputs <= self.max_input
            and _int(outputs, 0)
            and outputs <= self.max_output,
            "usage outside verified bounds",
        )
        total = inputs * self.input_rate + outputs * self.output_rate
        return ((total + self.quantum - 1) // self.quantum) * self.quantum

    @property
    def reserve(self):
        return self.charge(self.max_input, self.max_output)


@dataclass(frozen=True, slots=True)
class Stage:
    number: int
    cap: int
    attempts: int
    plan: str

    def __post_init__(self):
        if not (
            _int(self.number)
            and self.number <= 4
            and _int(self.cap)
            and _int(self.attempts)
            and _hex(self.plan)
        ):
            raise ValueError("invalid stage")


@dataclass(frozen=True, slots=True)
class Policy:
    quote: Quote
    balance: int
    approved: int
    margin: int
    deadline: int
    parallel: int
    attempts: int
    stages: tuple[Stage, ...]
    floor: int = 1_880_000_000
    zero_floor_approved: bool = False

    @property
    def free(self):
        unpaid = 0 if self.quote.hold_already_deducted else HOLD
        return min(self.approved, self.balance - self.floor - self.margin - unpaid)

    def __post_init__(self):
        if not (
            type(self.quote) is Quote
            and _int(self.balance)
            and _int(self.approved)
            and _int(self.floor, 0)
            and _int(self.margin, 0)
            and type(self.zero_floor_approved) is bool
            and (self.floor >= 1_880_000_000 or (self.floor == 0 and self.zero_floor_approved))
            and _int(self.deadline)
            and _int(self.parallel)
            and self.parallel <= 4
            and _int(self.attempts)
            and type(self.stages) is tuple
            and self.stages
            and all(type(s) is Stage for s in self.stages)
            and len({s.plan for s in self.stages}) == len(self.stages)
            and all(
                s.number == i and s.cap >= self.parallel * self.quote.reserve
                for i, s in enumerate(self.stages, 1)
            )
            and sum(s.cap for s in self.stages) <= self.free
        ):
            raise ValueError("unfunded or ambiguous campaign policy")


@dataclass(frozen=True, slots=True)
class View:
    stage: int
    attempts: int
    settled: int
    charged: int
    held: int
    remaining: int
    stage_attempts: int
    stage_charged: int
    stage_remaining: int
    halted: bool
    reason: str | None


def binding(req):
    require(
        type(req) is JevRequest
        and _hex(req.digest)
        and type(req.body) is bytes
        and 0 < len(req.body) <= MAX_BYTES
        and _int(req.count)
        and req.count <= 16,
        "invalid score request",
    )
    try:
        doc = load_object(req.body.decode())
        task = doc["state"]["task"]
        values = doc["state"]["evidence"]
        require(
            isinstance(task, str)
            and task.strip()
            and isinstance(values, dict)
            and len(values) == req.count
            and all(isinstance(t, str) and t for t in values.values())
        )
        require(build(task, [(t, b"") for t in values.values()], b"").body == req.body)
    except (TypeError, ValueError, KeyError, RecursionError, OverflowError):
        raise Stop("invalid canonical body") from None
    return [sha256(req.body).hexdigest(), req.digest, req.count]


class _State:
    def __init__(self, policy):
        self.policy = policy
        self.open = False
        self.stage = self.attempts = self.settled = self.charged = 0
        self.stage_attempts = self.stage_charged = 0
        self.pending = {}
        self.reason = None
        self.time = 0
        self.seen = set(consumed())

    @property
    def view(self):
        held = len(self.pending) * self.policy.quote.reserve
        remaining = self.policy.free - self.charged - held
        stage_remaining = (
            self.policy.stages[self.stage - 1].cap - self.stage_charged - held if self.stage else 0
        )
        return View(
            self.stage,
            self.attempts,
            self.settled,
            self.charged,
            held,
            remaining,
            self.stage_attempts,
            self.stage_charged,
            stage_remaining,
            self.reason is not None,
            self.reason,
        )

    def apply(self, event):
        """Check the same state transitions and integer ceilings on write and read."""
        require(type(event) is list and len(event) == 3)
        at, op, args = event
        require(_int(at, 0) and at >= self.time and type(args) is list and type(op) is str)
        p = self.policy
        if op == "open":
            require(
                not self.open
                and args == ["offline-v2", REGISTRY, _hash(asdict(p))]
                and at < p.deadline
            )
            self.open = True
        elif op == "stop":
            require(
                self.open
                and len(args) == 1
                and args[0]
                in (
                    "ambiguity",
                    "interrupted",
                    "policy",
                    "expired",
                    "capacity",
                    "usage",
                    "http",
                    "timeout",
                    "invalid",
                )
            )
            if not self.reason:
                self.reason = args[0]
        else:
            require(self.open)
            if op not in ("settle", "hold"):
                require(not self.reason and at < p.deadline, "closed or expired campaign")
            if op == "stage":
                require(
                    not self.pending
                    and (self.stage == 0 or self.stage_attempts > 0)
                    and self.stage < len(p.stages)
                    and len(args) == 2
                    and _int(args[0])
                    and args == [self.stage + 1, p.stages[self.stage].plan]
                )
                self.stage += 1
                self.stage_attempts = self.stage_charged = 0
            else:
                require(self.stage and len(args) >= 3)
                body, digest, count = args[:3]
                require(_hex(body) and _hex(digest) and _int(count) and count <= 16)
                stage = p.stages[self.stage - 1]
                if op == "reserve":
                    require(len(args) == 3 and body not in self.seen, "duplicate or closed body")
                    queued = sum(phase == "reserved" for _, _, phase in self.pending.values())
                    require(
                        self.attempts + queued < p.attempts
                        and self.stage_attempts + queued < stage.attempts,
                        "physical attempt ceiling",
                    )
                    require(len(self.pending) < p.parallel, "concurrency limit")
                    cover = p.parallel * p.quote.reserve
                    require(
                        self.charged + cover <= p.free and self.stage_charged + cover <= stage.cap,
                        "insufficient reserve cover",
                    )
                    self.seen.add(body)
                    self.pending[body] = (digest, count, "reserved")
                elif op == "dispatch":
                    require(
                        len(args) == 3 and self.pending.get(body) == (digest, count, "reserved")
                    )
                    require(
                        self.charged + p.parallel * p.quote.reserve <= p.free
                        and self.stage_charged + p.parallel * p.quote.reserve <= stage.cap
                    )
                    self.pending[body] = (digest, count, "sent")
                    self.attempts += 1
                    self.stage_attempts += 1
                else:
                    require(
                        self.pending.get(body) == (digest, count, "sent"),
                        "unknown or retired attempt",
                    )
                    if op == "hold":
                        require(
                            len(args) == 4
                            and args[3]
                            in ("http", "usage", "timeout", "interrupted", "policy", "ambiguity")
                        )
                        self.pending[body] = (digest, count, "held")
                        self.reason = self.reason or args[3]
                    elif op == "settle":
                        require(len(args) == 5)
                        charge = p.quote.charge(args[3], args[4])
                        self.stage_charged += charge
                        self.charged += charge
                        self.settled += 1
                        del self.pending[body]
                    else:
                        raise Stop("unknown event")
        self.time = at
        require(self.view.remaining >= 0 and self.view.stage_remaining >= 0)


class DummyCampaign:
    """Single-owner state machine, with no callback capable of sending a request."""

    def __init__(self, chains, policy, clock):
        self._chains = chains
        self._state = _State(policy)
        self._clock = clock
        self._owner = get_ident()
        self._record("open", ["offline-v2", REGISTRY, _hash(asdict(policy))], self._now())

    @property
    def view(self):
        from dataclasses import replace

        result = self._state.view
        if self._chains.poisoned:
            return replace(result, halted=True, reason="storage")
        return result

    @property
    def anchor(self):
        self._chains.check()
        return self._chains.anchor

    def available(self, body):
        return _hex(body) and not self.view.halted and body not in self._state.seen

    def _now(self):
        require(self._owner == get_ident(), "wrong campaign owner")
        self._chains.check()
        try:
            now = self._clock()
            require(_int(now, 0) and now >= self._state.time, "unreliable clock")
        except BaseException:
            if self._state.open and not self._state.reason:
                self._record("stop", ["ambiguity"], self._state.time)
            raise
        return now

    def _record(self, op, args, at):
        from copy import copy

        require(self._owner == get_ident(), "wrong campaign owner")
        self._chains.check()
        event = [at, op, args]
        next_state = copy(self._state)
        next_state.pending = self._state.pending.copy()
        next_state.apply(event)
        self._chains.append(event)
        self._state = next_state

    def _stop(self, reason):
        if not self._state.reason:
            self._record("stop", [reason], self._state.time)
        raise Stop(reason)

    def _admit(self, op, args, quote):
        at = self._now()
        require(not self.view.halted, "campaign halted")
        if quote != self._state.policy.quote or type(quote) is not Quote:
            self._stop("policy")
        if at >= self._state.policy.deadline:
            self._stop("expired")
        try:
            self._record(op, args, at)
        except Stop:
            if not self._chains.poisoned:
                self._stop("invalid")
            raise
        if self._now() >= self._state.policy.deadline:
            self._stop("expired")

    def _binding(self, req):
        try:
            return binding(req)
        except Stop:
            self._stop("invalid")

    def begin(self, stage, plan):
        self._admit("stage", [stage, plan], self._state.policy.quote)

    def reserve(self, req, quote):
        """Mark the exact physical body consumed before simulating any dispatch."""
        self._admit("reserve", self._binding(req), quote)

    def dispatch(self, req, quote):
        """Persist the start marker and recheck custody and time. Never perform I/O to a model."""
        self._admit("dispatch", self._binding(req), quote)

    def fail(self, req, reason):
        if reason not in ("http", "usage", "timeout", "interrupted", "policy", "ambiguity"):
            reason = "ambiguity"
        try:
            self._record("hold", [*self._binding(req), reason], self._now())
        except Stop:
            if not self._chains.poisoned:
                self._stop("ambiguity")
            raise
        raise Stop(reason)

    def settle(self, req, reply, quote):
        """A halted sibling can still account for a validated reply, never retry a held one."""
        from jev_compactor import JevError, JevReply

        at = self._now()
        key = self._binding(req)
        if type(quote) is not Quote or quote != self._state.policy.quote:
            self.fail(req, "policy")
        if type(reply) is not JevReply or type(reply.status) is not int or reply.status != 200:
            self.fail(req, "http")
        try:
            result = validate(req, reply)
            quote.charge(result.input_tokens, result.output_tokens)
        except (JevError, Stop):
            self.fail(req, "usage")
        try:
            self._record("settle", [*key, result.input_tokens, result.output_tokens], at)
        except Stop:
            if not self._chains.poisoned:
                self._stop("ambiguity")
            raise
        if self._now() >= self._state.policy.deadline:
            self._stop("expired")
        return result


@contextmanager
def create(path, policy, *, clock):
    require(type(policy) is Policy and callable(clock))
    consumed()
    with storage.opened(path, create=True) as chains:
        yield DummyCampaign(chains, policy, clock)


def inspect(path, policy, *, anchor):
    """Audit only. A surviving aligned prefix cannot substitute for the owner's durable head."""
    require(type(policy) is Policy)
    state = _State(policy)
    with storage.opened(path, create=False) as chains:
        for event in chains.read(
            anchor, 3 * policy.attempts + policy.parallel + len(policy.stages) + 2
        ):
            state.apply(event)
    require(state.open)
    return state.view
