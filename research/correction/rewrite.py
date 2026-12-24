"""Independent additive reference implementation. No import of runtime planning or views.

Only the public immutable records, envelope, tokenizer, reply validator and wire
constants are shared with the package. This is a synchronous research arm.
"""

from dataclasses import dataclass, replace
from functools import cached_property
from hashlib import sha256

from jev_compactor import Block, BudgetError, EvidenceError, JevLimitError, count_tokens
from jev_compactor.protocol import SCHEMA, dumps, envelope

from .contract import LIMIT, Packet


@dataclass(frozen=True)
class Row:
    block: Block
    ranges: tuple
    line: str


def render(block, interval=None, raw=None):
    data = raw if raw is not None else block.text.encode()
    a, b = interval if interval is not None else (0, len(data))
    obj = dict(id=block.id, role=block.role)
    if block.role == "call":
        obj["name"] = block.name
    if block.role == "result":
        obj["call_id"] = block.call_id
    if a == 0 and b == len(data):
        obj["text"] = block.text
    else:
        if block.role != "result" or not 0 <= a < b <= len(data):
            raise ValueError("invalid partial row")
        obj.update(source_bytes=len(data), excerpts=[dict(start=a, end=b, text=data[a:b].decode())])
    return Row(block, ((a, b),), dumps(obj) + "\n")


@dataclass(frozen=True)
class Unit:
    index: int
    views: tuple[Row, ...]

    @property
    def id(self):
        return self.views[0].block.id

    @cached_property
    def lines(self):
        return "".join(row.line for row in self.views)

    @cached_property
    def tokens(self):
        return count_tokens(self.lines)

    @cached_property
    def parent_digest(self):
        return sha256(str(self.index).encode() + b"\0" + self.lines.encode()).digest()

    @cached_property
    def protection(self):
        return any(r.block.pinned or r.block.unresolved for r in self.views)


def read(history, offset=0):
    # Pending calls are matched by their IDs, never by the order of results.
    seen = set()
    pending = set()
    batch = []
    units = []
    for b in history:
        if type(b) is not Block or b.id in seen:
            raise ValueError("invalid or duplicate record")
        seen.add(b.id)
        if b.role == "call" and (not batch or batch[-1].block.role == "call"):
            pending.add(b.id)
        elif b.role == "result" and b.call_id in pending:
            pending.remove(b.call_id)
        elif batch or b.role in ("call", "result"):
            raise ValueError("broken exchange")
        batch.append(render(b))
        if not pending:
            g = Unit(offset + len(units), tuple(batch))
            _ = g.tokens
            units.append(g)
            batch = []
    if pending:
        raise ValueError("unanswered call")
    return tuple(units)


def layout(unit, width):
    rows = unit.views
    buffers = {
        r.block.id: r.block.text.encode()
        for r in rows
        if r.block.role == "result" and r.ranges[0][1] > width
    }
    if not buffers:
        return
    offset = dict.fromkeys(buffers, 0)
    while True:
        more = False
        parts = []
        for r in rows:
            name = r.block.id
            if name not in buffers:
                parts.append(r)
                continue
            data = buffers[name]
            start = offset[name]
            end = min(start + width, len(data))
            while end < len(data) and data[end] & 192 == 128:
                end -= 1
            parts.append(render(r.block, (start, end), data))
            if end < len(data):
                more = True
                offset[name] = max(start + 1, end - width // 8)
                while data[offset[name]] & 192 == 128:
                    offset[name] += 1
        yield Unit(unit.index, tuple(parts))
        if not more:
            return


def options(unit, space, wire=None):
    if unit.tokens <= space and wire is None:
        return [unit]
    if unit.views[0].block.role != "call":
        return []
    for power in range(11, 2, -1):
        batch = []
        for page in layout(unit, 1 << power):
            if unit.tokens > space and page.tokens > space:
                break
            if wire is not None and len(dumps(page.lines).encode()) - 2 > wire:
                break
            if len(batch) >= 4096:
                raise JevLimitError("paging exceeds comparison limit")
            batch.append(page)
        else:
            if batch:
                return batch
    if wire is not None:
        raise JevLimitError("unrepresentable request")
    return []


def check_ranges(case, units, views, space):
    if not case.ranges:
        return
    parents = {r.block.id: g for g in units for r in g.views}
    raw = {b.id: b.text.encode() for b in case.history}
    requirements = {}
    for key, a, b in case.ranges:
        if key not in parents:
            raise EvidenceError("unknown range")
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(raw[key]):
            raise ValueError("bad range")
        raw[key][a:b].decode()
        parent = parents[key]
        if not parent.protection:
            requirements.setdefault(parent.index, []).append((key, a, b))
    minimum = 0
    for index, spans in requirements.items():
        costs = []
        for g in views:
            if g.index != index:
                continue
            unit = units[index] if units[index].tokens <= space else g
            retained = {r.block.id: r.ranges[0] for r in unit.views}
            if all(retained[k][0] <= a and b <= retained[k][1] for k, a, b in spans):
                costs.append(unit.tokens)
        if not costs:
            raise EvidenceError("unrepresentable ranges")
        minimum += min(costs)
    if minimum > space:
        raise EvidenceError("infeasible ranges")


class Independent:
    def __init__(self, case, prepared=None):
        from .wire import legacy_body

        self.case = case
        if type(case.cap) is not int or case.cap < 0:
            raise ValueError("bad budget")
        pins = set(case.pins)
        if len(pins) != len(case.pins) or not pins.issubset(b.id for b in case.history):
            raise EvidenceError("unbound pin")
        if pins:
            prepared = None
        self.history = tuple(replace(b, pinned=True) if b.id in pins else b for b in case.history)
        self.groups = read(self.history) if prepared is None else prepared
        self.head, self.tail = envelope(case.instructions, None, case.task)
        self.fixed = tuple(u for u in self.groups if u.protection)
        base = count_tokens(self.head) + count_tokens(self.tail) + count_tokens(SCHEMA.decode())
        self.before = base + sum(u.tokens for u in self.groups)
        self.minimum = base + sum(u.tokens for u in self.fixed)
        self.space = case.cap - self.minimum
        if self.space < 0:
            raise BudgetError(self.minimum, case.cap)
        stream = sha256(self.head.encode())
        for g in self.groups:
            stream.update(g.lines.encode())
        stream.update(self.tail.encode())
        self.source = stream.hexdigest()
        self.full = self.before <= case.cap
        admitted = [u for u in self.groups if not u.protection]
        self.scored = False
        if not self.full:
            admitted = [v for g in admitted for v in options(g, self.space)]
            self.scored = (
                any(g is not self.groups[g.index] for g in admitted)
                or sum(g.tokens for g in admitted) > self.space
            )
        if self.scored:
            room = LIMIT - len(legacy_body(case.task, [""]))
            oversize = {u.index for u in admitted if len(dumps(u.lines).encode()) - 2 > room}
            if oversize:
                revised = []
                for u in admitted:
                    if u.index not in oversize:
                        revised.append(u)
                    elif not revised or revised[-1].index != u.index:
                        revised.extend(options(self.groups[u.index], self.space, room))
                admitted = revised
        check_ranges(case, self.groups, admitted, self.space)
        self.views = tuple(admitted) if self.scored else ()
        self.allowed = tuple(admitted) if not self.scored else ()
        mandatory = self.head + "".join(g.lines for g in self.fixed) + self.tail
        flags = bytes(v.block.pinned + 2 * v.block.unresolved for g in self.fixed for v in g.views)
        self.scope = sha256(
            mandatory.encode()
            + dumps([case.cap, "joint" if case.joint else 8, sha256(flags).hexdigest()]).encode()
        ).digest()

    def pack(self, weights, receipts):
        if not self.scored:
            chosen = [*self.fixed, *self.allowed]
        else:
            best = {}
            for score, v in zip(weights, self.views, strict=True):
                if v.index not in best or score > best[v.index][0]:
                    whole = self.groups[v.index]
                    best[v.index] = (score, whole if whole.tokens <= self.space else v)
            order = sorted(best.values(), key=lambda pair: (-pair[0], -pair[1].index))
            chosen = list(self.fixed)
            free = self.space
            links = self.case.links
            if links:
                root = next((v.id for _, v in order if v.id in links.roots), None)
                if root is None:
                    raise EvidenceError("no root")
                necessary = links.route(root)
                members = [g for g in self.groups if g.id in necessary and not g.protection]
                if (
                    {g.id for g in members} != necessary
                    or sum(g.tokens for g in members) > free
                    or any(g.index not in best for g in members)
                ):
                    raise EvidenceError("route cannot be retained")
                chosen.extend(members)
            else:
                for _, v in order:
                    if v.tokens <= free:
                        chosen.append(v)
                        free -= v.tokens
        chosen.sort(key=lambda g: g.index)
        text = self.head + "".join(g.lines for g in chosen) + self.tail
        kept = {r.block.id: r.ranges for g in chosen for r in g.views}
        return Packet(
            text.encode(),
            SCHEMA,
            count_tokens(text) + count_tokens(SCHEMA.decode()),
            kept,
            receipts,
            self.source,
        )

    def verify(self, out):
        retained = []
        for g in self.groups:
            count = sum(r.block.id in out.kept for r in g.views)
            if (count and count != len(g.views)) or (
                (self.full or g.protection) and count != len(g.views)
            ):
                raise ValueError("incomplete exchange")
            for r in g.views:
                if r.block.id in out.kept:
                    ((a, b),) = out.kept[r.block.id]
                    if r.ranges != ((a, b),) and (g.protection or self.full):
                        raise ValueError("lost protected bytes")
                    retained.append(render(r.block, (a, b)).line)
        wire = self.head + "".join(retained) + self.tail
        if (
            out.schema != SCHEMA
            or out.stdin != wire.encode()
            or out.source != self.source
            or out.after != count_tokens(wire) + count_tokens(SCHEMA.decode())
            or out.after > self.case.cap
        ):
            raise ValueError("source or budget mismatch")
