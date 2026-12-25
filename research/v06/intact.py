"""A research host for v0.6.0-exp1. Exact Jev unit selection, no transport or other ranker.

The scoring layout and the delivery budget are separate. Only scoring bodies with the
same ordered parent binding may share an observation. All score and inclusion data
stay outside the single JSONL renderer used by the downstream reader.
"""

from dataclasses import dataclass, field, replace
from hashlib import sha256
from itertools import chain

from jev_compactor import Block, count_tokens
from jev_compactor.jev import (
    JevError,
    JevLimitError,
    JevReply,
    JevRequest,
    Receipt,
    valid_scores,
    validate,
)
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS, SCHEMA, dumps, load_object
from jev_compactor.selection import _prepare, _protection, _require, _validated, _wire
from jev_compactor.tiles import merge, partition, tiled_batches
from jev_compactor.views import Group, gaps, view
from research.v05.public import choice, digest, ensure

VERSION = "0.6.0-exp1"
REQUESTS = 512
PLAN_BYTES = 8 * 2**20
LAYOUTS = {"intact": 4096, "fine": 2048}


@dataclass(frozen=True, slots=True)
class Spec:
    history: tuple[Block, ...] = field(repr=False)
    task: str = field(repr=False)
    budget: int
    layout: str
    instructions: str = field(repr=False)
    tools_json: str = field(repr=False)
    choice_wire: bool

    def context(self):
        tools = load_object(self.tools_json)["tools"]
        return _prepare(
            self.history, self.task, self.budget, count_tokens, self.instructions, tools
        )


@dataclass(frozen=True, slots=True)
class Plan:
    spec: Spec
    source: str
    binding: str
    requests: tuple[JevRequest, ...] = field(repr=False)
    tiles: tuple[Group, ...] = field(repr=False)
    before: int
    minimum: int

    def resolve(self, replies=(), *, required_ranges=()):
        indexed = {}
        for r in replies:
            if type(r) is not JevReply or r.digest in indexed or len(indexed) >= len(self.requests):
                raise JevError("unexpected or duplicate Jev reply")
            indexed[r.digest] = r
        if set(indexed) != {q.digest for q in self.requests}:
            raise JevError("missing or changed Jev reply")
        receipts = tuple(validate(q, indexed[q.digest]) for q in self.requests)
        decision = _pack(self, receipts)
        self.verify(decision, required_ranges=required_ranges)
        return decision

    def verify(self, result, *, required_ranges=()):
        """Rebuild from the source snapshot and independently verify bytes and all decisions."""
        canonical = _plan(self.spec)
        ensure(
            canonical == self
            and all(
                x.transport_key == y.transport_key
                for x, y in zip(canonical.requests, self.requests, strict=True)
            ),
            "altered scoring plan",
        )
        verify_bytes(self.spec, result.packet, required_ranges=required_ranges)
        expected = _pack(canonical, result.receipts)
        ensure(
            expected == result and expected.seal() == result.seal(), "altered inclusion decision"
        )

    def deliver(self, result, *, required_ranges=()):
        self.verify(result, required_ranges=required_ranges)
        ensure(result.packet.ready, "no intact evidence fits")
        return result.packet.stdin, result.packet.schema


@dataclass(frozen=True, slots=True)
class Entry:
    id: str
    role: str
    size: int
    source: str
    reason: str
    retained: tuple[tuple[int, int], ...]
    units: tuple[int, ...]

    @property
    def omitted(self):
        return gaps(self.size, self.retained)


@dataclass(frozen=True, slots=True)
class Unit:
    index: int
    group: int
    batch: int
    slot: int
    rank: int
    score: float
    confidence: float
    body_sha256: str
    transport_key: str
    question_digest: str
    parent_sha256: str
    # Identifiers and exact bytes included in the scored view, including call context.
    pieces: tuple[tuple[str, tuple[tuple[int, int], ...]], ...]
    decision: str


@dataclass(frozen=True, slots=True)
class Packet:
    stdin: bytes = field(repr=False)
    schema: bytes = field(repr=False)
    source: str
    binding: str
    before: int
    after: int
    budget: int
    status: str
    entries: tuple[Entry, ...]
    units: tuple[Unit, ...]

    @property
    def fingerprint(self):
        return digest(self.stdin + b"\0" + self.schema)

    @property
    def ready(self):
        return self.status in ("full", "selected")


@dataclass(frozen=True, slots=True)
class Decision:
    packet: Packet
    receipts: tuple[Receipt, ...] = field(repr=False)

    def seal(self):
        return digest(
            repr((self.packet, self.receipts)).encode() + self.packet.stdin + self.packet.schema
        )


def plan(
    history,
    task,
    budget,
    *,
    layout="intact",
    instructions=DEFAULT_INSTRUCTIONS,
    tools=None,
    choice_wire=False,
):
    """Build every required request or fail before spending. A fitting source bypasses Jev."""
    ensure(layout in LAYOUTS and type(choice_wire) is bool)
    return _plan(
        Spec(
            tuple(history), task, budget, layout, instructions, dumps({"tools": tools}), choice_wire
        )
    )


def _plan(spec):
    ctx = spec.context()
    anchor = LAYOUTS[spec.layout]
    binding = digest(
        dumps(
            [
                VERSION,
                ctx.source_hash,
                ctx.budget,
                anchor,
                _protection(ctx.groups),
                spec.choice_wire,
                digest(SCHEMA),
            ]
        ).encode()
    )
    tiles = queries = ()
    if ctx.before > ctx.budget and ctx.minimum < ctx.budget:
        # Use exactly the frozen Jev serializer, stable batch windows and ordered source parents.
        # Layout is fixed independently of the budget. A delivery change never alters a score.
        scope = sha256(
            _wire(ctx.head, ctx.tail, ctx.protected).encode()
            + dumps([anchor, 8, _protection(ctx.protected)]).encode()
        ).digest()
        options = partition(ctx.groups, spec.task, anchor, 8 * REQUESTS)
        tiles, queries = tiled_batches(
            ctx.groups, options, spec.task, scope, 8, REQUESTS, anchor, 8 * REQUESTS
        )
        if sum(len(q.body) for q in queries) > PLAN_BYTES:
            raise JevLimitError("Jev plan exceeds the aggregate request byte budget")
        ensure(len({digest(q.body) for q in queries}) == len(queries), "repeated body in decision")
    return Plan(spec, ctx.source_hash, binding, queries, tiles, ctx.before, ctx.minimum)


def _units(p, ctx, receipts):
    ensure(len(p.requests) == len(receipts), "missing score")
    rows = []
    peaks = {}
    for batch, (q, r) in enumerate(zip(p.requests, receipts, strict=True)):
        ensure(
            type(r) is Receipt
            and r.digest == q.digest
            and valid_scores(r, q.count)
            and type(r.input_tokens) is int
            and 1 <= r.input_tokens <= 65536
            and type(r.output_tokens) is int
            and r.output_tokens >= 0
            and r.origin in ("cache", "supplied", "sent", "shared"),
            "invalid score receipt",
        )
        values = load_object(q.body.decode())["state"]["evidence"]
        parents = []
        for slot in range(q.count):
            n = len(rows)
            tile = p.tiles[n]
            parent = ctx.groups[tile.index]
            ensure(
                not parent.protection and values[f"q{slot}"] == tile.lines, "scored unit differs"
            )
            parents.append(parent.parent_digest)
            score = r.scores[slot]
            conf = r.confidence[slot]
            peaks[tile.index] = max(peaks.get(tile.index, (score, conf)), (score, conf))
            rows.append(
                Unit(
                    n,
                    tile.index,
                    batch,
                    slot,
                    0,
                    score,
                    conf,
                    digest(q.body),
                    q.transport_key,
                    digest(tile.lines.encode()),
                    parent.parent_digest.hex(),
                    tuple((v.block.id, v.ranges) for v in tile.views),
                    "pending",
                )
            )
        ensure(digest(b"".join(parents) + q.body) == q.transport_key, "changed ordered parents")
    ensure(len(rows) == len(p.tiles))
    ordered = sorted(
        rows, key=lambda u: ((u.score, u.confidence), peaks[u.group], u.group), reverse=True
    )
    return tuple(replace(u, rank=i + 1) for i, u in enumerate(ordered))


def _add(original, prior, unit):
    """Combine whole independently rated ranges. Never clip, enlarge or bridge a gap."""
    result = []
    added = False
    for j, (v, (key, new)) in enumerate(zip(original.views, unit.pieces, strict=True)):
        ensure(key == v.block.id)
        # Call syntax is structural, never independently promoted as evidence.
        if v.block.role == "call":
            result.append(v)
            continue
        old = prior.views[j].ranges if prior else ()
        updated = merge((*old, *new))
        if not updated:
            return None, "missing_sibling"
        if updated != old:
            added = True
        result.append(v if updated == v.ranges else view(v.block, ranges=updated))
    if not added:
        return None, "no_new_evidence"
    return Group(original.index, tuple(result)), "selected"


def _wire_ok(spec, ctx, chosen):
    if not spec.choice_wire:
        return True
    try:
        choice(ctx.render(chosen).encode())
    except OverflowError:
        return False
    return True


def _entries(ctx, selected, units, full):
    ids = {}
    for u in units:
        if u.decision == "selected":
            for key, ranges in u.pieces:
                if ranges:
                    ids.setdefault(key, []).append(u.index)
    result = []
    for g in ctx.groups:
        for j, v in enumerate(g.views):
            b = v.block
            raw = b.text.encode()
            keep = selected[g.index].views[j].ranges if g.index in selected else ()
            reason = "omitted"
            if keep:
                reason = g.protection or (
                    "structural" if b.role == "call" else "full" if full else "scored"
                )
            result.append(
                Entry(
                    b.id,
                    b.role,
                    len(raw),
                    digest(raw),
                    reason,
                    keep,
                    tuple(ids.get(b.id, ())) if reason == "scored" else (),
                )
            )
    return tuple(result)


def _pack(p, receipts, *, promote=(), exclude=()):
    ctx = p.spec.context()
    full = ctx.before <= ctx.budget
    units = _units(p, ctx, receipts)
    eligible = {u.index: u for u in units}
    ensure(set(promote) <= eligible.keys() and not set(promote) & set(exclude))
    preferred = [eligible[i] for i in promote]
    order = chain(preferred, (u for u in units if u.index not in promote))
    selected = {g.index: g for g in (ctx.groups if full else ctx.protected)}
    used = ctx.before if full else ctx.minimum
    reasons = {}
    for u in order:
        old = selected.get(u.group)
        if u.index in exclude:
            reasons[u.index] = "displaced"
            continue
        trial, reason = _add(ctx.groups[u.group], old, u)
        if trial:
            amount = used + trial.tokens - (old.tokens if old else 0)
            if amount > ctx.budget:
                reason = "budget"
            elif not _wire_ok(p.spec, ctx, {**selected, u.group: trial}.values()):
                reason = "wire"
            else:
                selected[u.group] = trial
                used = amount
        reasons[u.index] = reason
    accepted = tuple(replace(u, decision=reasons[u.index]) for u in units)
    entries = _entries(ctx, selected, accepted, full)
    stdin = ctx.render(selected.values()).encode()
    ensure(used == count_tokens(stdin.decode()) + count_tokens(SCHEMA.decode()) <= ctx.budget)
    status = "full" if full else "selected" if "selected" in reasons.values() else "no_fit"
    if not _wire_ok(p.spec, ctx, selected.values()):
        status = "wire_limit"
    return Decision(
        Packet(
            stdin,
            SCHEMA,
            p.source,
            p.binding,
            p.before,
            used,
            ctx.budget,
            status,
            entries,
            accepted,
        ),
        tuple(receipts),
    )


def verify_bytes(spec, packet, *, required_ranges=()):
    """Reconstruct the reader wire from source ranges, without invoking the selector."""
    ctx = spec.context()
    ensure(
        type(packet) is Packet
        and type(packet.stdin) is bytes
        and type(packet.schema) is bytes
        and packet.schema == SCHEMA
        and ctx.source_hash == packet.source,
        "source or schema mismatch",
    )
    ensure(all(type(v) is int for v in (packet.before, packet.after, packet.budget)))
    ensure(packet.budget == spec.budget and packet.before == ctx.before)
    ensure(type(packet.entries) is tuple and type(packet.units) is tuple)
    entries = {r.id: r for r in packet.entries}
    ensure(
        tuple(entries) == tuple(b.id for b in spec.history) and len(packet.entries) == len(entries)
    )
    full = ctx.before <= ctx.budget
    covered = {}
    owners = {}
    for u in packet.units:
        ensure(
            type(u) is Unit
            and type(u.index) is int
            and type(u.group) is int
            and 0 <= u.group < len(ctx.groups)
        )
        g = ctx.groups[u.group]
        ensure(g.parent_digest.hex() == u.parent_sha256 and not g.protection)
        lines = []
        for v, (key, ranges) in zip(g.views, u.pieces, strict=True):
            ensure(v.block.id == key)
            for a, b in ranges:
                ensure(
                    type(a) is int and type(b) is int and 0 <= a <= b <= len(v.block.text.encode())
                )
            lines.append(view(v.block, ranges=ranges).line)
            if u.decision == "selected" and ranges and v.block.role != "call":
                covered.setdefault(key, []).extend(ranges)
                owners.setdefault(key, []).append(u.index)
        ensure(digest("".join(lines).encode()) == u.question_digest, "changed question context")
    expected_status = "full" if full else "selected" if covered else "no_fit"
    rebuilt = []
    for g in ctx.groups:
        active = any(entries[v.block.id].retained for v in g.views)
        ensure(active or not (g.protection or full), "mandatory evidence omitted")
        for v in g.views:
            block = v.block
            raw = block.text.encode()
            d = entries[block.id]
            ensure(
                type(d) is Entry
                and d.role == block.role
                and d.source == digest(raw)
                and d.size == len(raw)
                and type(d.size) is int
            )
            ensure(type(d.retained) is tuple and bool(d.retained) == active, "broken exchange")
            for a, b in d.retained:
                ensure(type(a) is int and type(b) is int and 0 <= a <= b <= len(raw))
                raw[a:b].decode()
            expected = "omitted"
            if active:
                expected = g.protection or (
                    "structural" if block.role == "call" else "full" if full else "scored"
                )
            ensure(d.reason == expected and d.units == tuple(owners.get(block.id, ())))
            if expected == "scored":
                ensure(
                    d.units and d.retained == merge(covered[block.id]),
                    "delivery differs from rated bytes",
                )
            else:
                ensure(not d.units and d.retained == (v.ranges if active else ()))
            if active:
                rebuilt.append(view(block, ranges=d.retained).line)
    actual = (ctx.head + "".join(rebuilt) + ctx.tail).encode()
    ensure(actual == packet.stdin, "changed handoff")
    ensure(
        count_tokens(actual.decode()) + count_tokens(packet.schema.decode())
        == packet.after
        <= packet.budget
    )
    if spec.choice_wire:
        try:
            choice(actual)
        except OverflowError:
            expected_status = "wire_limit"
    ensure(packet.status == expected_status, "wrong availability")
    _require(entries, _validated(ctx.groups, required_ranges))


def evidence_ranges(packet):
    """Short public interface for an offline host that needs exact retained evidence."""
    return {r.id: r.retained for r in packet.entries if r.role != "call" and r.retained}
