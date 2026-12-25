"""Reconstruct the original V8 requests and grade only verified measured responses."""

import json
from dataclasses import dataclass
from pathlib import Path

from jev_compactor import JevPlan
from research.legacy import adapter_digest, plan

from .. import jev_pilot as gen
from ..provenance import DATA
from .journal import V8, V8_MANIFEST, Study, check, sha

SPEC = Study(V8, V8_MANIFEST, 50_000_000, 128, 1, 1800)
SOURCE = "9bbe77c1df4027df496e194fb442a2caa06ca4d1580e2b15c6ea8e68694d8e3c"
PROTOCOL = "55ce6e55af299e00b8b88f879c473669c4535724e6e8c741cc7c27b1df8e7148"


@dataclass(frozen=True)
class Decision:
    case: int
    arm: str
    history: tuple
    task: str
    prepared: JevPlan

    def selection(self, replies):
        p = self.prepared
        out = p.resolve(replies)
        p.verify(out)
        out.verify(self.history, self.task)
        check(len(out.ids) == 3 and out.ids[0] == "rule" and out.coverage.scored == 8)
        return out


def frozen():
    raw = (DATA / "jev-pilot-v8.json").read_bytes()
    adapter = adapter_digest(gen.__file__, SOURCE)
    check(
        sha(raw) == V8_MANIFEST
        and sha(Path(gen.__file__).read_bytes()) == adapter
        and sha(gen.PROTOCOL.read_bytes()) == PROTOCOL,
        "frozen inputs changed",
    )
    manifest = json.loads(raw)
    fresh = gen.main()
    check(manifest["script"] == SOURCE)
    check(
        fresh == {**manifest, "library": fresh["library"], "script": adapter},
        "V8 manifest or controls changed",
    )
    decisions = []
    for i, row in enumerate(manifest["rows"]):
        history, task, _ = gen.build(*divmod(i, 8))
        for arm in ("grouped", "single"):
            if arm not in row:
                continue
            p = plan(history, task, row["cap"], batch_size=8 if arm == "grouped" else 1)
            check(p.before == row["full"] and gen.metadata(p) == row[arm])
            decisions.append(Decision(i, arm, history, task, p))
    requests = tuple(r for d in decisions for r in d.prepared.requests)
    check(len(decisions) == 72 and len(requests) == 128 and sum(r.count for r in requests) == 576)
    check(
        len({sha(r.body) for r in requests}) == 128 and sum(len(r.body) for r in requests) == 342774
    )
    return manifest, decisions, requests


async def execute(decisions, send):
    """Serial, in manifest order, including the interleaved singleton ablation."""
    for d in decisions:
        replies = [await send(r) for r in d.prepared.requests]
        d.selection(replies)
