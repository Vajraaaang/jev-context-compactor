"""V49. Local cold and warm decision times with the exact V44 terminal source."""

import asyncio
import json
import sys
import tempfile
import tracemalloc
from pathlib import Path
from statistics import median
from time import perf_counter_ns as clock

from jev_compactor import JevSession, Transcript, compact, count_tokens
from jev_compactor.protocol import dumps

from ..measure import fingerprint
from ..provenance import DATA
from . import scale, v44
from .analysis import latency, responses
from .audit import measurement
from .compare_host import guarded, prepare
from .journal import check, sha

PROTOCOL = DATA / "jev-v49-plan.json"
FIELDS = ("cold", "source_check", "plan_check", "serialize", "repeat")


async def trial(h, p, replies, expected):
    calls = 0

    async def read(q):
        nonlocal calls
        calls += 1
        return replies[q.digest]

    async def execute():
        return await compact(h, scale.TASKS[0], v44.CAP, max_requests=192, jev=session)

    session = JevSession(read, cache_size=192, request_limit=192)
    try:
        begin = clock()
        out = await execute()
        t1 = clock()
        out.verify(h, scale.TASKS[0], required_ranges=v44.targets(h, 0))
        t2 = clock()
        p.verify(out)
        t3 = clock()
        raw = dumps(out.to_dict()).encode()
        t4 = clock()
        again = await execute()
        t5 = clock()
        again.verify(h, scale.TASKS[0], required_ranges=v44.targets(h, 0))
        check(
            len(raw) > len(out.stdin)
            and out.stdin_sha256 == again.stdin_sha256 == expected["stdin"]
        )
        check((out.before, out.after) == (1341724, 21181) and out.stdin == again.stdin)
        check(
            calls == session.usage.requests == session.usage.cache_hits == 192
            and not session.usage.unsettled
        )
        return [t1 - begin, t2 - t1, t3 - t2, t4 - t3, t5 - t4]
    finally:
        session.close()


async def profile():
    t = clock()
    count_tokens("initialize")
    a = clock()
    blocks = [*scale.initial()]
    for i in range(192):
        blocks.extend(scale.shard(i))
    b = clock()
    h = Transcript(blocks)
    c = clock()
    p = v44.wide(h, 0)
    d = clock()
    body = scale.describe(p)
    reference = json.loads((DATA / "jev-v44-manifest.json").read_bytes())["steps"][7]
    check(body["digest"] == reference["digest"] and p.before == reference["before"])
    by_digest = {r.digest: r for r in p.requests}
    measured = measurement(44)
    chosen = [r for r in measured["attempts"] if r["digest"] in by_digest]
    check(len(chosen) == 192)
    subset = [dict(r, index=i) for i, r in enumerate(chosen)]
    replay = responses(
        [by_digest[r["digest"]] for r in chosen], dict(attempts=subset, complete=True)
    )
    expected = json.loads((DATA / "jev-v44-analysis.json").read_bytes())["stages"][7]["coverage"]
    times = [await trial(h, p, replay, expected) for _ in range(12)]
    rss = scale.rss()
    tracemalloc.start()
    try:
        await trial(h, p, replay, expected)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    check(clock() - t < 180 * 10**9 and scale.rss() < 2**31)
    return dict(
        times=times,
        cold_tokenizer=a - t,
        generate=b - a,
        prepare=c - b,
        planning=d - c,
        peak_bytes=rss,
        traced=peak,
        requests_sent=0,
        library=fingerprint(),
        stdin=expected["stdin"],
    )


def summary(rows):
    check(len(rows) == 12 and len({r["stdin"] for r in rows}) == 1)
    grouped = {"base": [], "current": []}
    for i, r in enumerate(rows):
        check(
            not r["requests_sent"]
            and len(r["times"]) == 12
            and all(len(x) == len(FIELDS) and min(x) > 0 for x in r["times"])
        )
        grouped[("base", "current")[(i + i // 2) % 2]].append(r)
    by_version = {}
    for version, measurements in grouped.items():
        result = {}
        for i, key in enumerate(FIELDS):
            cells = [[t[i] for t in r["times"]] for r in measurements]
            values = [median(c) for c in cells]
            result[key] = dict(
                raw=latency([x for cell in cells for x in cell]),
                process=values,
                median=median(values),
            )
        for key in ("cold_tokenizer", "generate", "prepare", "planning", "peak_bytes", "traced"):
            values = [r[key] for r in measurements]
            result[key] = dict(process=values, median=median(values))
        by_version[version] = result
    ratio = {
        k: median(
            b / a for a, b in zip(v["process"], by_version["current"][k]["process"], strict=True)
        )
        for k, v in by_version["base"].items()
    }
    inspect = any(ratio[k] > 1.2 for k in ("cold", "repeat", "peak_bytes")) or any(
        ratio[k] > 1.35 for k in ("source_check", "plan_check")
    )
    return dict(by_version=by_version, ratio=ratio, investigate=inspect)


def collect(folder):
    folder.mkdir(mode=0o700, exist_ok=False)
    spec = json.loads(PROTOCOL.read_bytes())
    script = Path(__file__).read_bytes()
    samples = []
    with tempfile.TemporaryDirectory() as d:
        revisions = []
        for which in ("baseline", "candidate"):
            root = Path(d) / spec[which]
            meta = prepare(root, spec[which])
            (root / "research/execution/cold.py").write_bytes(script)
            for name in ("independent-v44-measured.json", "jev-v44-analysis.json"):
                (root / "evidence" / name).write_bytes((DATA / name).read_bytes())
            revisions.append((root, meta["library"]))
        for i in range(6):
            for k in (i % 2, 1 - i % 2):
                root, library = revisions[k]
                print("pair", i, root.name, flush=True)
                raw = guarded(root, "-m", "research.execution.cold", "--worker")
                (folder / f"{len(samples):02d}.json").write_bytes(raw)
                row = json.loads(raw)
                check(row["library"] == library)
                samples.append(row)
    data = dict(
        study=spec["id"],
        fields=FIELDS,
        protocol=sha(PROTOCOL.read_bytes()),
        script=sha(script),
        rows=samples,
        summary=summary(samples),
    )
    (folder / "profile.json").write_text(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("supply a new directory")
    if sys.argv[1] == "--worker":
        check(any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path))
        print(json.dumps(asyncio.run(profile())))
    else:
        collect(Path(sys.argv[1]))
