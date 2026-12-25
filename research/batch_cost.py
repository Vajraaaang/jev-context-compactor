"""V13. Incremental request accounting on growing synthetic input. No scores or sends."""

import json
from collections import OrderedDict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import jev_compactor as jc
from jev_compactor.jev import MAX_BYTES, batches
from jev_compactor.protocol import dumps
from jev_compactor.selection import _protection, _wire
from research.legacy import plan

from .measure import fingerprint
from .planning import TASKS, batch, manifest, sha
from .provenance import DATA, ROOT

PROTOCOL = DATA / "jev-batches-v13-plan.json"
SIZES = (1, 4, 8, 16)
SERIES = {280: 34, 1440: 96, 4096: 96}
FIELDS = ("requests", "questions", "bytes", "tokens")


def trace(cap):
    t = jc.Transcript()
    for i in range(SERIES[cap]):
        if cap == 280:
            if i < 32:
                t.append(jc.Block(f"m{i}", f"Message {i} about the build."))
            task = "Inspect tests" if i == 32 else "Inspect build"
        else:
            t.extend(batch(jc, i))
            task = TASKS[(i // 16) % 2]
        yield t.snapshot(), task


def regroup(base, task, size):
    """Research-only serialization test. Rebind the same immutable evidence at a new size."""
    if not base.requests:
        return ()
    ctx = base._ctx
    scope = sha256(
        _wire(ctx.head, ctx.tail, ctx.protected).encode()
        + dumps([ctx.budget, size, _protection(ctx.protected)]).encode()
    ).digest()
    parents = {
        g.index: sha256(dumps(g.index).encode() + b"\0" + g.lines.encode()).digest()
        for g in ctx.groups
        if not g.protection
    }
    return batches(task, [(o.lines, parents[o.index]) for o in base._options], scope, size)


@lru_cache(maxsize=256)
def tokens(body):
    return jc.count_tokens(body.decode())


def volume(reqs):
    return [
        len(reqs),
        sum(r.count for r in reqs),
        sum(len(r.body) for r in reqs),
        sum(tokens(r.body) for r in reqs),
    ]


def account(reqs, lru):
    if len({r.digest for r in reqs}) != len(reqs) or any(len(r.body) > MAX_BYTES for r in reqs):
        raise ValueError("invalid physical manifest")
    missing = []
    for r in reqs:
        if r.digest in lru:
            lru.move_to_end(r.digest)
        else:
            missing.append(r)
    for r in missing:
        lru[r.digest] = None
        if len(lru) > 64:
            lru.popitem(last=False)
    return dict(
        cold=volume(reqs), warm=volume(missing), trace=sha(dumps([r.digest for r in reqs]).encode())
    )


def observe(history, task, cap, base, size, lru):
    try:
        requests = regroup(base, task, size)
    except jc.JevLimitError as error:
        if size >= 8 or str(error) != "too many Jev requests":
            raise
        try:
            plan(history, task, cap, batch_size=size)
        except jc.JevLimitError as second:
            if str(error) == str(second):
                return {"failure": "request_limit"}
            raise
        raise ValueError("public planner did not reject") from error
    if size <= 8 and requests != plan(history, task, cap, batch_size=size).requests:
        raise ValueError("non-equivalent grouping")
    evidence = []
    for req in requests:
        data = json.loads(req.body)
        if data["state"]["task"] != task or req.count > size:
            raise ValueError("task or size mismatch")
        evidence.extend(data["state"]["evidence"].values())
    if evidence != [o.lines for o in base._options]:
        raise ValueError("candidate change")
    return account(requests, lru)


def collect(cap):
    lrus = {s: OrderedDict() for s in SIZES}
    steps = []
    for history, task in trace(cap):
        base = plan(history, task, cap)
        arms = {str(size): observe(history, task, cap, base, size, lrus[size]) for size in SIZES}
        steps.append(dict(before=base.before, source=base._ctx.source_hash, arms=arms))
        if cap == 1440:
            observed = manifest(base)
            if any(GROWTH[len(steps) - 1][k] != value for k, value in observed.items()):
                raise ValueError("V10.2 manifest drift")
    reference = [[s["arms"]["8"]["cold"][0], s["arms"]["8"]["warm"][0]] for s in steps]
    if cap == 280 and reference != SHORT:
        raise ValueError("V7 short trace changed")
    if cap == 1440 and reference != [[s["requests"], s["misses"]] for s in GROWTH]:
        raise ValueError("V10.2 reuse drift")
    return steps


def summarize(steps):
    totals = {}
    for size in SIZES:
        key = str(size)
        failed = []
        first_stop = None
        pairs = []
        attempts = 0
        for i, row in enumerate(steps, 1):
            cell = row["arms"][key]
            if "failure" in cell:
                failed.append(i)
                continue
            if (
                len(cell["trace"]) != 64
                or len(cell["warm"]) != 4
                or len(cell["cold"]) != 4
                or any(not 0 <= a <= b for a, b in zip(cell["warm"], cell["cold"], strict=True))
                or cell["cold"][1] != row["arms"]["8"]["cold"][1]
            ):
                raise ValueError("incomparable request accounting")
            attempts += cell["warm"][0]
            if attempts > 64 and first_stop is None:
                first_stop = i
            pairs.append((cell, row["arms"]["8"]))
        if not pairs:
            raise ValueError("no supported plans")
        record = dict(failed=failed, first_stop=first_stop, paired=len(pairs))
        for mode in ("cold", "warm"):
            candidate = [sum(a[mode][j] for a, _ in pairs) for j in range(4)]
            base = [sum(b[mode][j] for _, b in pairs) for j in range(4)]
            record[mode] = dict(
                total=candidate,
                delta=[x - y for x, y in zip(candidate, base, strict=True)],
                ratio=[
                    round(x / y, 6) if y else None for x, y in zip(candidate, base, strict=True)
                ],
                maximum_nano=candidate[0] * 65536 * 42,
            )
        totals[key] = record
    return totals


SHORT = json.loads((DATA / "jev-only-v7.json").read_bytes())["reuse"]
GROWTH = json.loads((DATA / "jev-planning-v10.2.json").read_bytes())["steps"]


def main():
    traces = {str(k): collect(k) for k in SERIES}
    summary = {k: summarize(v) for k, v in traces.items()}
    advance = all(
        not arm["8"]["failed"]
        and not arm["16"]["failed"]
        and arm["16"]["warm"]["delta"][0] < 0
        and max(arm["16"]["warm"]["delta"][2:]) <= 0
        for arm in summary.values()
    )
    return dict(
        study=json.loads(PROTOCOL.read_bytes())["id"],
        library=fingerprint(),
        script=sha(Path(__file__).read_bytes()),
        protocol=sha(PROTOCOL.read_bytes()),
        lock=sha((ROOT / "uv.lock").read_bytes()),
        fields=FIELDS,
        requests_sent=0,
        traces=traces,
        summary=summary,
        advance=advance,
    )


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, separators=(",", ":"), allow_nan=False))
