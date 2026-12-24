"""Offline comparison types. Only the host can declare edges and revisions."""

from dataclasses import dataclass, field

from jev_compactor import Block, EvidenceError, Receipt
from jev_compactor.protocol import DEFAULT_INSTRUCTIONS

LIMIT = 24_000
PLAN_BYTES = 8 * 2**20
BODIES = 512


@dataclass(frozen=True)
class Links:
    roots: tuple[str, ...]
    # One declaration per node. Each child is necessary. Explicit () means terminal.
    edges: tuple[tuple[str, tuple[str, ...]], ...]

    def route(self, root):
        if root not in self.roots or len(self.roots) != len(set(self.roots)):
            raise EvidenceError("invalid root")
        table = {}
        for name, children in self.edges:
            table[name] = children if name not in table else None
        visiting = set()
        done = set()
        stack = [(root, False)]
        while stack:
            node, leave = stack.pop()
            if leave:
                visiting.remove(node)
                done.add(node)
                continue
            if node in done:
                continue
            children = table.get(node)
            if node in visiting or children is None or len(set(children)) != len(children):
                raise EvidenceError("unknown, ambiguous or cyclic route")
            visiting.add(node)
            stack.append((node, True))
            stack.extend((k, False) for k in children)
        return frozenset(done)


@dataclass(frozen=True)
class Case:
    history: tuple[Block, ...] = field(repr=False)
    task: str
    cap: int
    instructions: str = DEFAULT_INSTRUCTIONS
    pins: tuple[str, ...] = ()
    ranges: tuple[tuple[str, int, int], ...] = ()
    links: Links | None = None
    joint: bool = False


@dataclass(frozen=True)
class Packet:
    stdin: bytes = field(repr=False)
    schema: bytes = field(repr=False)
    after: int
    kept: dict[str, tuple[tuple[int, int], ...]]
    receipts: tuple[Receipt, ...]
    source: str
    # Native output is available for an independent source and receipt verification.
    native: object = field(default=None, repr=False, compare=False)

    def check(self, case):
        if (
            type(self.stdin) is not bytes
            or type(self.schema) is not bytes
            or type(self.after) is not int
            or type(self.kept) is not dict
            or type(self.receipts) is not tuple
        ):
            raise ValueError("invalid packet representation")
        for intervals in self.kept.values():
            if (
                type(intervals) is not tuple
                or len(intervals) != 1
                or type(intervals[0]) is not tuple
                or any(type(n) is not int for n in intervals[0])
            ):
                raise ValueError("invalid range representation")
        for key, a, b in case.ranges:
            if not any(i <= a < b <= j for i, j in self.kept.get(key, ())):
                raise EvidenceError("missing evidence")


def job_names(contract):
    arms = contract["arms"]
    names = ["quality"]
    for i in range(contract["systems_repeats"]):
        names.extend(f"{i}:{arm}" for arm in arms[i:] + arms[:i])
    return names
