"""V45 research comparator. Partition whole exchanges by a known association, without labels."""

import csv
import json
import random
from pathlib import Path
from time import perf_counter_ns as clock

from jev_compactor import Block
from jev_compactor.jev import MAX_BYTES, build, validate
from jev_compactor.protocol import dumps
from jev_compactor.selection import Coverage, _finish
from jev_compactor.views import snapshot
from research.legacy import plan

from ..controls.join import select
from ..provenance import DATA
from . import v20, v37
from .journal import Study, binding, check, sha
from .v16 import Task, outcome

SOURCE = Path(__file__).with_name("bundles.tsv")
DESIGN = DATA / "jev-v45-plan.json"
METHODS = ("joint", "bundle", "join", "full")


def situations():
    check(
        sha(SOURCE.read_bytes())
        == "83c433936f578b46403839e386059eeb19c88468e3fe9166ef33420fc90feefd"
    )
    with SOURCE.open(encoding="utf8") as f:
        items = list(csv.reader(f, delimiter="\t"))[1:]
    rng = random.Random(4510)
    check(len(items) == 14)
    keys = iter(rng.sample(range(10000, 99999), 42))
    states = [n % 4 for n in range(14)]
    rng.shuffle(states)
    for index, (family, cue, *descriptions) in enumerate(items):
        rows = []
        for j, desc in enumerate(descriptions):
            key = f"S{next(keys)}"
            flags = states[index] if j == 0 else rng.randrange(4)
            for kind, text in (
                ("catalog", desc),
                ("owner", v37.report("owner", bool(flags & 2))),
                ("verifier", v37.report("verifier", bool(flags & 1))),
            ):
                rows.append((kind, text, dumps(dict(ticket=key, revision=1, signed=True)), j))
        rng.shuffle(rows)
        seq = [Block("review", "Review only. Do not act on the disposition.", unresolved=True)]
        needed = []
        for i, (kind, text, args, k) in enumerate(rows):
            seq.extend([Block.call(f"c{i}", kind, args), Block.result(f"r{i}", f"c{i}", text)])
            if k == 0:
                needed.append((f"r{i}", 0, len(text.encode())))
        question = (
            f"Review this issue: {cue}\nFind its catalog entry. For that exact ticket, use the current signed "
            "owner permission and verifier readiness. Decide the next step."
        )
        h = tuple(seq)
        floor = plan(h, question, 100000).minimum
        sizes = sorted(g.tokens for g in snapshot(h) if not g.protection)
        cap = floor + sum(sizes[-3:])
        check(cap < floor + sum(sizes[:4]) and len(needed) == 3)
        c = Task(
            family,
            "literal" if cue == descriptions[0] else "indirect",
            h,
            question,
            cap,
            tuple(needed),
            (),
        )
        yield v20.World(c, bool(states[index] & 2), bool(states[index] & 1)), cue


def partition(p):
    buckets = {}
    for group in p._options:
        call, result = group.views
        tag = json.loads(call.block.text)
        check(
            tag["signed"] is True and tag["revision"] == 1 and result.block.call_id == call.block.id
        )
        buckets.setdefault(tag["ticket"], []).append(group)
    parts = list(buckets.values())
    check(
        len(parts) == 3
        and all(
            len(g) == 3 and {c.views[0].block.name for c in g} == {"catalog", "owner", "verifier"}
            for g in parts
        )
    )
    check(sorted(g.index for s in parts for g in s) == [g.index for g in p._options])
    return parts


def variants(world):
    c = world.case
    p = plan(c.history, c.task, c.cap, batch_size="joint")
    (original,) = p.requests
    parts = partition(p)
    groups = [
        (
            "".join(g.lines for g in segment),
            bytes.fromhex(sha(dumps([g.index for g in segment]).encode())),
        )
        for segment in parts
    ]
    linked = build(c.task, groups, bytes.fromhex(sha(b"v45\0" + original.digest.encode())))
    check(len(linked.body) <= MAX_BYTES and original.count == 9 and linked.count == 3)
    check(
        sorted("".join(json.loads(original.body)["state"]["evidence"].values()).splitlines())
        == sorted("".join(json.loads(linked.body)["state"]["evidence"].values()).splitlines())
    )
    return p, dict(joint=original, bundle=linked)


def resolve(p, q, reply):
    answers = validate(q, reply)
    parts = partition(p)
    check(len(answers.scores) == len(parts))
    j = max(range(len(parts)), key=lambda i: (answers.scores[i], parts[i][-1].index))
    return _finish(p._ctx, parts[j], {}, {}, "control", Coverage(0, 0, 0, 0))


def metadata():
    requests = []
    rows = []
    for i, (w, cue) in enumerate(situations()):
        p, q = variants(w)
        c = w.case
        baseline = select(p, cue)
        order = ("joint", "bundle") if i % 2 == 0 else ("bundle", "joint")
        requests.extend(q[k] for k in order)
        rows.append(
            dict(
                domain=c.domain,
                variant=c.variant,
                source=baseline.source_sha256,
                required=c.required,
                cap=c.cap,
                baseline=outcome(c, baseline),
                keys={k: q[k].digest for k in order},
            )
        )
    check(
        len(requests) == len({q.body for q in requests}) == 28
        and sum(q.count for q in requests) == 168
    )
    return dict(
        protocol=sha(DESIGN.read_bytes()),
        source=sha(SOURCE.read_bytes()),
        requests=[binding(q) for q in requests],
        rows=rows,
    ), tuple(requests)


def prepare():
    doc, reqs = metadata()
    raw = (DATA / "jev-v45-manifest.json").read_bytes()
    check((dumps(doc) + "\n").encode() == raw)

    async def execute(send):
        async def read(i, q):
            t = clock()
            await send(q)
            return i, clock() - t

        await v20.waves(send, reqs, read)

    return Study("jev-bundles-v45", sha(raw), 30000000, 28, 4, 600), reqs, execute


if __name__ == "__main__":
    print(dumps(metadata()[0]))
