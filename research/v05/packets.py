"""Offline preparation and numeric receipt replay. No HTTP client or inference entry point."""

import json
import os
import resource
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

from research.v05.public import (
    ARMS,
    CHOICE_LIMIT,
    PRIMARY,
    SCORE_LIMITS,
    baseline,
    bounded_measure,
    calibration,
    choice,
    context,
    control,
    digest,
    ensure,
    file_digest,
    identity,
    jc,
    longbench,
    numeric_score,
    ordered,
    split,
    transcript,
    verify,
    wire_line,
)


def resident():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )


def fixed_order(root, first):
    selection = calibration(longbench(root / "longbench.json"))
    return selection if first else [i for i in range(503) if i not in selection]


def by_number(root, indices):
    # Defeat accidental exclusions. Keep the predeclared order while retaining at most one item in memory.
    from research.v05.public import DIFFICULTY, DOMAINS, LB_HASH, LENGTH, Item, question

    path = root / "longbench.json"
    ensure(file_digest(path) == LB_HASH)
    with path.open("rb") as f:
        starts = []
        while line := f.readline():
            if line.strip() == b"{":
                starts.append(f.tell() - len(line))
        ensure(len(starts) == 503 and len(set(indices)) == len(indices))
        for i in indices:
            ensure(0 <= i < 503)
            f.seek(starts[i])
            raw = []
            while (line := f.readline()) and line.strip() not in (b"}", b"},"):
                raw.append(line)
            r = json.loads(b"".join(raw) + b"}")
            yield Item(
                i,
                DOMAINS.index(r["domain"]),
                LENGTH.index(r["length"]),
                DIFFICULTY.index(r["difficulty"]),
                r["context"],
                question(r),
            )


class Bundle:
    """A one-way file for a separately authorized operator. No test uses it to send data."""

    def __init__(self, folder, name, seen, prior):
        self.folder, self.name = folder, name
        self.prior = prior
        self.seen = seen.copy()
        self.new = {}
        self.rows = []
        self.counts = Counter()
        self.path = folder / (name + ".jsonl")
        self.handle = self.path.open("xb")
        self.path.chmod(0o600)

    def append(self, reqs, bindings):
        keys = [digest(q.body) for q in reqs]
        ensure(
            len(keys) == len(set(keys)) == len(bindings), "repeated physical request in decision"
        )
        if any(
            k in self.seen and self.seen[k] != binding
            for k, binding in zip(keys, bindings, strict=True)
        ):
            return None
        for q, k, binding in zip(reqs, keys, bindings, strict=True):
            if k in self.seen:
                continue
            ensure(k not in self.prior and len(q.body) <= 24000 and 0 < q.count <= 8)
            self.seen[k] = self.new[k] = binding
            self.handle.write(wire_line(q))
        return keys

    def finish(self):
        self.handle.flush()
        os.fsync(self.handle.fileno())
        self.handle.close()
        task = dict(
            name=self.name,
            sha=file_digest(self.path),
            bytes=self.path.stat().st_size,
            assignments=len(self.rows),
            unique=len(self.new),
            failures=dict(self.counts),
        )
        with (self.folder / (self.name + ".map")).open("x") as f:
            json.dump(dict(job=task, rows=self.rows, bindings=self.new), f, separators=(",", ":"))
        print(json.dumps(task), flush=True)
        return task


def libraries(root):
    return {"v05": jc, "v04": baseline(root / "v04")}


def materialize(item, libs):
    parts = tuple(split(item.context))
    ensure("".join(parts) == item.context)
    return {k: transcript(v, parts) for k, v in libs.items()}


def stats(item, arm, cap):
    return dict(
        i=item.number,
        d=item.domain,
        l=item.length,
        h=item.difficulty,
        arm=arm,
        cap=cap,
        source_bytes=len(item.context.encode()),
        scores=[],
        reader=None,
        status="planned",
    )


def score_rows(item, libs, histories, bundle, cap, arms=ARMS):
    for arm in ordered(item.number, arms):
        if arm not in libs:
            continue
        lib = libs[arm]
        row = stats(item, arm, cap)
        wall, cpu = time.perf_counter_ns(), time.process_time_ns()
        try:
            p = lib.plan(histories[arm], item.task, cap, **SCORE_LIMITS)
            row.update(before=p.before, minimum=p.minimum, trigger=p.before > cap)
            ensure(p.before > cap or not p.requests)
            offset = 0
            bindings = []
            for q in p.requests:
                bindings.append(identity(p, q, offset))
                offset += q.count
            ids = bundle.append(p.requests, bindings)
            if ids is None:
                row["status"] = "parent_collision"
            else:
                row.update(scores=ids, questions=offset)
        except lib.BudgetError:
            row["status"] = "fixed_over_cap"
        except lib.JevLimitError as exc:
            row["status"] = "plan_limit"
            row["detail"] = str(exc)
        if row["status"] != "planned":
            row["before"] = lib.plan(histories[arm], item.task, 10**10).before
            row["trigger"] = row["before"] > cap
            bundle.counts[row["status"]] += 1
        row.update(
            plan_cpu=time.process_time_ns() - cpu,
            plan_wall=time.perf_counter_ns() - wall,
            rss=resident(),
        )
        bundle.rows.append(row)


def plan_inputs(root, items, bundle, cap=PRIMARY):
    libs = libraries(root)
    for j, item in enumerate(items):
        ensure(shutil.disk_usage(root).free > 12 * 2**30)
        histories = materialize(item, libs)
        score_rows(item, libs, histories, bundle, cap)
        if j % 10 == 9:
            print(j + 1, len(bundle.new), resident(), flush=True)
    return bundle.finish()


def replay_scores(row, lib, history, task, prior, **kwargs):
    p = lib.plan(history, task, row["cap"], **SCORE_LIMITS, **kwargs)
    ensure([digest(q.body) for q in p.requests] == row["scores"])
    if any(k not in prior or prior[k]["status"] != "ok" for k in row["scores"]):
        row["status"] = "score_unavailable"
        return None
    replies = [
        numeric_score(lib, q, prior[k]) for q, k in zip(p.requests, row["scores"], strict=True)
    ]
    try:
        out = p.resolve(replies)
    except lib.JevError:
        row["status"] = "score_rejected"
        return None
    p.verify(out)
    return out


def packets(item, libs, histories, prepared, prior, cap, arms=ARMS, full=True, bounded=True):
    """Every failure yields a row. Verification faults propagate and halt the run."""
    src = histories["v05"]
    for arm in [*ordered(item.number, arms), *(["full"] if full else [])]:
        wall, cpu = time.perf_counter_ns(), time.process_time_ns()
        row = stats(item, arm, cap)
        h = histories.get(arm, src)
        out = None
        if arm in libs:
            row = prepared[(item.number, arm)].copy()
            if row["status"] == "planned":
                out = replay_scores(row, libs[arm], h, item.task, prior)
        elif arm == "full":
            p = jc.plan(h, item.task, 10**10)
            row.update(before=p.before, trigger=False, cap=None)
            if len(item.context.encode()) > 24000:
                row["status"] = "full_overflow"
            else:
                out = p.resolve()
        else:
            try:
                ctx = context(h, item.task, cap)
                row.update(before=ctx.before, minimum=ctx.minimum, trigger=ctx.before > cap)
                out = control(ctx, item.task, arm)
            except jc.BudgetError:
                row.update(
                    status="fixed_over_cap",
                    trigger=True,
                    before=jc.plan(h, item.task, 10**10).before,
                )
        if out is not None:
            verify(out, h, item.task, cap if arm != "full" else 10**10)
            if bounded and arm != "full":
                # Apply the same two constraints to all arms. A newly packed input
                # must have the identical Jev questions and ordered parent bytes.
                size = len(choice(out.stdin, limit=10**9).body)
                if size > CHOICE_LIMIT:
                    row["pre_wire"] = size
                    if arm in libs:
                        measure = bounded_measure(cap)
                        out = replay_scores(row, libs[arm], h, item.task, prior, measure=measure)
                        ensure(out is not None)
                        verify(out, h, item.task, cap, measure=measure)
                    else:
                        out = control(ctx, item.task, arm, wire_limit=CHOICE_LIMIT)
                        verify(out, h, item.task, cap)
                    ensure(len(choice(out.stdin).body) <= CHOICE_LIMIT)
            row.update(
                packet=out.stdin_sha256,
                source=out.source_sha256,
                after=out.after,
                omitted=len(out.omitted_ids),
                partial=sum(bool(d.retained and d.gaps) for d in out.audit),
            )
        row.update(
            pack_cpu=time.process_time_ns() - cpu,
            pack_wall=time.perf_counter_ns() - wall,
            rss=resident(),
        )
        yield row, out


def readers(root, items, source, bundle, cap=PRIMARY):
    libs = libraries(root)
    prepared = {(r["i"], r["arm"]): r for r in source["rows"]}
    for item in items:
        histories = materialize(item, libs)
        for row, out in packets(item, libs, histories, prepared, bundle.prior, cap):
            if out is not None:
                full = row["arm"] == "full"
                try:
                    req = choice(out.stdin, out.schema, limit=24000 if full else CHOICE_LIMIT)
                except OverflowError:
                    if not full:
                        raise
                    row["status"] = "full_overflow"
                else:
                    ids = bundle.append([req], [digest(req.body)])
                    ensure(ids is not None)
                    row.update(reader=ids[0], wire=len(req.body), status="packed")
            if row["status"] != "packed":
                bundle.counts[row["status"]] += 1
            bundle.rows.append(row)
    return bundle.finish()


def main(root, folder, mode, name, first, cap, start, stop):
    os.umask(0o077)
    root, folder = Path(root), Path(folder)
    prior = json.loads((folder / "receipts.json").read_bytes())
    seen = {}
    for path in sorted(folder.glob("*.map")):
        m = json.loads(path.read_bytes())
        ensure(not set(seen).intersection(m["bindings"]))
        seen.update(m["bindings"])
    ensure(set(prior) <= set(seen))
    bundle = Bundle(folder, name, seen, prior)
    numbers = fixed_order(root, first == "yes")[int(start) : int(stop)]
    items = by_number(root, numbers)
    if mode == "score":
        plan_inputs(root, items, bundle, int(cap))
    elif mode == "reader":
        source = json.loads((folder / (name.removesuffix("_reader") + ".map")).read_bytes())
        readers(root, items, source, bundle, int(cap))
    else:
        raise ValueError("unknown phase")


if __name__ == "__main__":
    ensure("sitecustomize" in sys.modules and hasattr(sys.modules["sitecustomize"], "guard"))
    main(*sys.argv[1:])
