"""One comparison interface, outside the distribution. No transport or grading labels."""

import math
from hashlib import sha256

from jev_compactor import Coverage, EvidenceError, JevError, JevReply, Receipt, Transcript
from jev_compactor.jev import validate
from jev_compactor.protocol import dumps, load_object
from jev_compactor.selection import _finish, _protection, _wire
from research.legacy import plan

from .contract import BODIES, LIMIT, PLAN_BYTES, Case, Links, Packet
from .rewrite import Independent
from .wire import construct, inspect_compact

__all__ = ["Case", "Links", "prepare", "verify_wire"]


class Targeted:
    def __init__(self, case, prepared, linked, compact):
        self.case = case
        self.source = (prepared if prepared is not None else Transcript(case.history)).snapshot(
            required_ids=case.pins
        )
        self.plan = plan(
            self.source,
            case.task,
            case.cap,
            instructions=case.instructions,
            required_ranges=case.ranges,
            batch_size="joint" if case.joint else 8,
            max_requests=BODIES,
            max_plan_bytes=PLAN_BYTES,
        )
        self.links = case.links if linked else None
        self.custom = bool(self.plan.requests and (self.links or compact))
        self.ctx = ctx = self.plan._ctx
        self.groups = ctx.groups
        self.before = self.plan.before
        self.minimum = self.plan.minimum
        self.views = self.plan._options if self.plan.requests else ()
        if compact:
            mandatory = _wire(ctx.head, ctx.tail, ctx.protected)
            self.scope = sha256(
                mandatory.encode()
                + dumps(
                    [case.cap, "joint" if case.joint else 8, _protection(ctx.protected)]
                ).encode()
            ).digest()

    def pack(self, weights, receipts):
        if not self.custom:
            selection = self.plan._select(receipts)
        else:
            ctx = self.ctx
            ranks = {}
            groups = {}
            for option, score in zip(self.views, weights, strict=True):
                i = option.index
                if i not in ranks or score > ranks[i]:
                    ranks[i] = score
                    original = ctx.groups[i]
                    groups[i] = original if original.tokens + ctx.minimum <= ctx.budget else option
            if self.links:
                choices = [i for i, g in groups.items() if g.id in self.links.roots]
                if not choices:
                    raise EvidenceError("missing root")
                first = max(choices, key=lambda i: (ranks[i], i))
                path = self.links.route(groups[first].id)
                groups = {i: ctx.groups[i] for i in groups if ctx.groups[i].id in path}
                if (
                    len(groups) != len(path)
                    or sum(g.tokens for g in groups.values()) + ctx.minimum > ctx.budget
                ):
                    raise EvidenceError("incomplete route")
            scores = {v.block.id: ranks[g.index] for g in self.views for v in g.views}
            coverage = Coverage(*(sum(len(r.scores) for r in receipts),) * 4)
            selection = _finish(
                ctx,
                list(groups.values()),
                {i: ranks[i] for i in groups},
                scores,
                "jev",
                coverage,
                receipts=receipts,
            )
        return Packet(
            selection.stdin,
            selection.schema,
            selection.after,
            {d.id: d.retained for d in selection.audit if d.retained},
            receipts,
            selection.source_sha256,
            selection,
        )

    def verify(self, out):
        out.native.verify(
            self.source,
            self.case.task,
            instructions=self.case.instructions,
            required_ranges=self.case.ranges,
        )
        if not self.custom:
            self.plan.verify(out.native)


class Trial:
    def __init__(self, arm, case, impl, *, balanced=False):
        self.case = case
        self.impl = impl
        self.compact = arm.endswith("+")
        self.before = impl.before
        self.minimum = impl.minimum
        self.views = impl.views
        if self.compact or isinstance(impl, Independent):
            self.requests, self.indices = construct(
                case, self.views, impl.groups, impl.scope, self.compact, balanced=balanced
            )
        else:
            self.requests = impl.plan.requests
            self.indices = tuple(range(len(self.views)))

    def _pack(self, receipts):
        if len(receipts) != len(self.requests):
            raise JevError("missing receipts")
        weights = [-1.0] * len(self.views)
        at = 0
        for q, r in zip(self.requests, receipts, strict=True):
            if (
                type(r) is not Receipt
                or r.digest != q.digest
                or type(r.scores) is not tuple
                or len(r.scores) != q.count
                or r.origin not in ("supplied", "cache", "sent", "shared")
                or type(r.input_tokens) is not int
                or not 1 <= r.input_tokens <= 65536
                or type(r.output_tokens) is not int
                or r.output_tokens < 0
            ):
                raise JevError("receipt mismatch")
            for s in r.scores:
                if type(s) is not float or not math.isfinite(s) or not 0 <= s <= 3:
                    raise JevError("invalid score")
                ix = self.indices[at]
                weights[ix] = max(weights[ix], s)
                at += 1
        if at != len(self.indices) or -1.0 in weights:
            raise JevError("missing judgment")
        packet = self.impl.pack(weights, receipts)
        packet.check(self.case)
        return packet

    def resolve(self, replies):
        indexed = {}
        for reply in replies:
            if (
                type(reply) is not JevReply
                or type(reply.digest) is not str
                or reply.digest in indexed
                or len(indexed) >= len(self.requests)
            ):
                raise JevError("bad or duplicate reply")
            indexed[reply.digest] = reply
        if indexed.keys() != {q.digest for q in self.requests}:
            raise JevError("missing or foreign reply")
        return self._pack(tuple(validate(q, indexed[q.digest]) for q in self.requests))

    def verify(self, packet):
        packet.check(self.case)
        self.impl.verify(packet)
        if isinstance(self.impl, Targeted) and not self.impl.custom:
            out = packet.native
            if (
                packet.stdin,
                packet.schema,
                packet.after,
                packet.source,
                packet.receipts,
                packet.kept,
            ) != (
                out.stdin,
                out.schema,
                out.after,
                out.source_sha256,
                out.receipts,
                {d.id: d.retained for d in out.audit if d.retained},
            ):
                raise JevError("modified native packet")
        elif packet != self._pack(packet.receipts):
            raise JevError("modified packet")


def prepare(arm, case, prepared=None):
    if arm not in ("A", "T", "W", "T+", "W+"):
        raise ValueError("unknown arm")
    if prepared is not None:
        frozen = (
            tuple(v.block for g in prepared for v in g.views)
            if arm.startswith("W")
            else tuple(prepared)
        )
        if frozen != case.history:
            raise ValueError("prepared history was superseded")
    impl = (
        Independent(case, prepared)
        if arm.startswith("W")
        else Targeted(case, prepared, arm != "A", arm.endswith("+"))
    )
    return Trial(arm, case, impl)


def verify_wire(p):
    """Separate coverage inspection. Never supplies a response."""
    for request in p.requests:
        body = load_object(request.body.decode())
        keys = tuple(f"q{i}" for i in range(request.count))
        if (
            not 0 < len(request.body) <= LIMIT
            or not 1 <= request.count <= (16 if p.case.joint else 8)
            or tuple(body["questions"]) != keys
            or tuple(body["state"]["evidence"]) != keys
            or set(body["state"]) != {"task", "evidence"}
            or body["state"]["task"] != p.case.task
        ):
            raise ValueError("outbound mismatch")
    if p.compact:
        inspect_compact(p)
    else:
        sent = [
            text
            for q in p.requests
            for text in load_object(q.body.decode())["state"]["evidence"].values()
        ]
        if sent != [g.lines for g in p.views]:
            raise ValueError("changed reader views")
