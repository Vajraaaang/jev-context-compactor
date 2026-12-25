"""Build label-blind experiment packets from authenticated numeric receipts.

No paid or local inference. Input sets and order are locked before grading.
The host keeps packet bodies, per-unit trails and raw counts in private scratch only.
"""

import argparse
import json
import os
import resource
import time
from collections import Counter
from pathlib import Path

from jev_compactor import BudgetError, JevLimitError, count_tokens
from jev_compactor.protocol import SCHEMA, dumps
from research.v05.packets import by_number
from research.v05.public import (
    PRIMARY,
    choice,
    digest,
    ensure,
    file_digest,
    jc,
    numeric_score,
    split,
    transcript,
)
from research.v05.ruler import assignments, samples
from research.v06.intact import plan
from research.v06.interventions import Proposal

SOURCES = {
    "intact": ("lbcal", "lbmain"),
    "fine": ("lb2cal", "lb2main"),
    "ruler": ("rmain",),
}
ALL_LB = tuple(range(503))


class Frozen:
    def __init__(self, jobs):
        self.jobs = jobs
        self.receipts = json.loads((jobs / "receipts.json").read_bytes())
        self.bound = {}
        self.sources = {}
        self.periods = {x["job"]: x for x in json.loads((jobs / "periods.json").read_bytes())}
        for names in SOURCES.values():
            for tag in names:
                original = self.read(tag)
                for k, r in original["bindings"].items():
                    ensure(k not in self.bound)
                    self.bound[k] = r
                for row in original["rows"]:
                    key = (row["i"], row["arm"], row["cap"])
                    ensure(key not in self.sources)
                    self.sources[key] = row
        ensure(len(self.sources) == 503 * 4 + 260 * 2)

    def read(self, tag):
        original = json.loads((self.jobs / (tag + ".map")).read_bytes())
        ensure(original["job"]["sha"] == file_digest(self.jobs / (tag + ".jsonl")))
        ensure(original["job"]["sha"] in self.periods or not original["job"]["unique"])
        return original

    def resolve(self, item, mode, *, target=4096, wire=False):
        """No reissue path. Reject missing, wrongly bound or invalid observations."""
        cap = 2048 if mode == "fine" else 4096
        layout = "fine" if mode == "fine" else "intact"
        origin = self.sources[item.number, "v05", cap]
        ensure(
            origin["d"] == item.domain
            and origin["l"] == item.length
            and origin["h"] == item.difficulty
        )
        row = dict(
            i=item.number,
            d=item.domain,
            l=item.length,
            h=item.difficulty,
            arm=mode,
            cap=target,
            before=origin["before"],
            trigger=origin["before"] > target,
            reader=None,
            scores=[],
        )
        t, c = time.perf_counter_ns(), time.process_time_ns()
        parts = tuple(split(item.context))
        ensure("".join(parts) == item.context)
        records = tuple(transcript(jc, parts))
        row["adapter_ns"] = time.perf_counter_ns() - t
        t = time.perf_counter_ns()

        def finish(reason, proposal=None):
            row.update(
                status=reason,
                cpu_ns=time.process_time_ns() - c,
                elapsed_ns=time.perf_counter_ns() - t,
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
            return row, proposal

        if origin["status"] == "fixed_over_cap":
            # This source had no measured score cache. Never speculate a new response.
            ensure(not origin["scores"] and mode == "fine")
            return finish("fixed_over_cap")
        try:
            p = plan(records, item.task, target, layout=layout, choice_wire=wire)
        except JevLimitError as exc:
            ensure(
                origin["status"] == "plan_limit"
                and not origin["scores"]
                and str(exc) == origin["detail"]
            )
            row["limit"] = origin["detail"]
            return finish("plan_limit")
        except BudgetError:
            ensure(target < cap)
            return finish("fixed_over_cap")
        ensure(p.before == origin["before"] and origin["status"] == "planned")
        bodies = [digest(q.body) for q in p.requests]
        ensure(origin["scores"] == bodies, "wrong source score plan")
        ensure(
            all(q.transport_key == self.bound[k] for q, k in zip(p.requests, bodies, strict=True)),
            "source parent binding differs",
        )
        ensure(all(k in self.receipts for k in bodies), "unsettled score")
        row["scores"] = bodies
        row["minimum"] = p.minimum
        if any(self.receipts[k]["status"] != "ok" for k in bodies):
            return finish("score_unavailable")
        replies = [
            numeric_score(jc, q, self.receipts[k]) for q, k in zip(p.requests, bodies, strict=True)
        ]
        selection = p.resolve(replies)
        packet = selection.packet
        row.update(
            source=packet.source,
            packet=digest(packet.stdin),
            after=packet.after,
            audit=selection.seal(),
            units=len(packet.units),
            decisions=dict(Counter(u.decision for u in packet.units)),
            skipped_top=bool(packet.units and packet.units[0].decision != "selected"),
        )
        if not packet.ready:
            return finish(packet.status)
        ensure(
            count_tokens(packet.stdin.decode()) + count_tokens(packet.schema.decode())
            == packet.after
            <= target
        )
        if wire:
            req = choice(packet.stdin, schema=packet.schema)
            row.update(wire=len(req.body), reader=digest(req.body))
        return finish("packed", Proposal(p, selection, selection))


def describe(proposal, *, trace=True):
    packet = proposal.selected.packet
    result = dict(
        stdin=packet.stdin.decode(),
        schema=packet.schema.decode(),
        retained={x.id: x.retained for x in packet.entries if x.retained},
    )
    if trace:
        result["blocks"] = [[x.id, x.source, x.size, x.reason, x.units] for x in packet.entries]
        result["trace"] = [
            [
                x.index,
                x.group,
                x.batch,
                x.slot,
                x.rank,
                x.decision,
                x.pieces,
                x.body_sha256,
                x.transport_key,
                x.question_digest,
                x.parent_sha256,
            ]
            for x in packet.units
        ]
    return result


def assigned(root, mode):
    if mode == "ruler":
        for x, entry in zip(samples(root, "main", 4), assignments("main", 4), strict=True):
            ensure(x.number == entry[0])
            if entry[-1] in (2, 3):
                yield x
    else:
        # First inspect the predeclared regression. Release ordinals are unchanged.
        yield from by_number(root, (466, *(x for x in ALL_LB if x != 466)))


def project(root, jobs, folder, mode):
    os.umask(0o077)
    ensure(mode in (*SOURCES, "stable"))
    frozen = Frozen(jobs)
    path = folder / (mode + ".jsonl")
    counts = Counter()
    with path.open("x") as f:
        for item in assigned(root, mode):
            row, selection = frozen.resolve(
                item, mode, target=2048 if mode == "stable" else PRIMARY, wire=mode != "ruler"
            )
            if selection:
                row.update(describe(selection, trace=mode != "stable"))
            f.write(dumps(row) + "\n")
            counts[row["status"]] += 1
            if sum(counts.values()) % 50 == 0:
                print(mode, sum(counts.values()), flush=True)
        ensure(sum(counts.values()) == (130 if mode == "ruler" else 503))
        f.flush()
        os.fsync(f.fileno())
    print(mode, dict(counts), file_digest(path), flush=True)


def packets(folder, mode):
    with (folder / (mode + ".jsonl")).open("rb") as stream:
        for raw in stream:
            r = json.loads(raw)
            if r["status"] == "packed":
                ensure(
                    digest(r["stdin"].encode()) == r["packet"] and r["schema"] == SCHEMA.decode()
                )
            yield r


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("jobs", type=Path)
    cli.add_argument("folder", type=Path)
    cli.add_argument("mode", choices=(*SOURCES, "stable"))
    args = cli.parse_args()
    project(args.root, args.jobs, args.folder, args.mode)
