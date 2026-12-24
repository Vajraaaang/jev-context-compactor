"""V43. Cross-version comparisons on original task and archived pressure inputs."""

import json
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now

import jev_compactor as jc
from jev_compactor.jev import build

from .. import planning
from ..measure import fingerprint
from ..provenance import DATA
from . import scale, v29
from .compare_host import guarded, prepare
from .journal import check, sha

PROTOCOL = DATA / "jev-v43-plan.json"
BASE = json.loads(PROTOCOL.read_bytes())["base"]
CANDIDATE = "8ce7ec12296ac65b76e77d35b7aca9815c1b8e81"


def measure(history, task, cap, **kwargs):
    start = now()
    p = jc.plan(history, task, cap, **kwargs)
    return now() - start, p


def sample(extended):
    start = now()
    baseline = json.loads((DATA / "jev-v42-profile.json").read_bytes())["runs"][0]["steps"]
    medium = json.loads((DATA / "jev-planning-v10.2.json").read_bytes())
    prior = next(
        r["decisions"] for r in medium["runs"] if r["key"] == [96, 1440, "prepared", "candidate", 0]
    )
    jc.count_tokens("warm")
    h = scale.initial()
    decisions = []
    for i in range(257):
        h.extend(scale.shard(i))
        if i + 1 not in scale.SIZES:
            continue
        old = baseline[len(decisions)]
        check(old["size"] == i + 1)
        for a, cap in enumerate(scale.CAPS):
            for b, task in enumerate(scale.TASKS):
                observed = scale.trial(h, cap, task)
                expected = old["plans"][a][b]
                check(observed == {**expected, "ns": observed["ns"]})
        decisions.append(old["source"])
        if i + 1 == 64:
            hot = h.snapshot()
        if i + 1 == 192:
            million = h.snapshot()
    times = {"shards": [], "paged": [], "short": []}
    for i in range(24):
        task = scale.TASKS[i % 2]
        elapsed, p = measure(hot, task, 16384)
        check(scale.describe(p)["digest"] == baseline[2]["plans"][0][i % 2]["digest"])
        times["shards"].append(elapsed)
    other = jc.Transcript()
    for i in range(96):
        other.extend(planning.batch(jc, i))
    for i in range(24):
        task = planning.TASKS[i % 2]
        elapsed, p = measure(other, task, 1440)
        check(planning.manifest(p) == prior[task])
        times["paged"].append(elapsed)
    labels = json.loads((DATA / "jev-v29-analysis.json").read_bytes())["rows"]
    for w in (w for unit in v29.releases() for w in unit.changes):
        c = w.case
        elapsed, p = measure(c.history, c.task, c.cap, batch_size="joint")
        check(len(p.requests) == 1 and p._ctx.source_hash == labels[len(times["short"])]["source"])
        times["short"].append(elapsed)
    rss = scale.rss()
    wide = []
    if extended:
        for cap in scale.CAPS:
            elapsed, p = measure(million, scale.TASKS[0], cap, max_requests=192)
            check(
                p.before == baseline[4]["tokens"] >= 1_000_000
                and p._ctx.source_hash == baseline[4]["source"]
            )
            check(len(p.requests) == len(p._options) == 192)
            for q, g in zip(p.requests, p._options, strict=True):
                check(q.body == build(scale.TASKS[0], [(g.lines, b"")], b"").body)
            wide.append(dict(cap=cap, ns=elapsed, **scale.describe(p)))
        try:
            jc.plan(h, scale.TASKS[0], 24576, max_requests=256)
        except jc.JevLimitError as error:
            check("questions" in str(error))
        else:
            raise ValueError("lost independent question limit")
    check(now() - start < 180 * 10**9 and scale.rss() < 2**31)
    return dict(
        library=fingerprint(), rss=rss, times=times, wide=wide, after=scale.rss(), requests_sent=0
    )


def compare(runs):
    check(len(runs) == 12)
    relative = []
    for i in range(6):
        original, wide = runs[2 * i : 2 * i + 2][:: 1 if i % 2 == 0 else -1]
        check(not original["wide"] and len(wide["wide"]) == 2)
        ratios = {"rss": wide["rss"] / original["rss"]}
        for name in ("shards", "paged", "short"):
            a, b = original["times"][name], wide["times"][name]
            check(len(a) == len(b) == (128 if name == "short" else 24) and min(a + b) > 0)
            ratios[name] = median(b) / median(a)
        relative.append(ratios)
    averages = {k: median(r[k] for r in relative) for k in relative[0]}
    faster = sum(r["shards"] <= 0.75 for r in relative)
    ok = (
        faster >= 5
        and max(averages[k] for k in ("paged", "short")) <= 1.10
        and averages["rss"] <= 1.20
    )
    return dict(paired=relative, median=averages, qualifying_pairs=faster, retain_serialization=ok)


def collect(directory):
    directory.mkdir(mode=0o700, exist_ok=False)
    program = Path(__file__).read_bytes()
    results = []
    with tempfile.TemporaryDirectory() as temp:
        roots = []
        for rev in (BASE, CANDIDATE):
            root = Path(temp) / rev
            meta = prepare(root, rev)
            (root / "research/execution/scale_compare.py").write_bytes(program)
            (root / "evidence" / PROTOCOL.name).write_bytes(PROTOCOL.read_bytes())
            roots.append((root, meta["library"]))
        for i in range(6):
            for index in (i % 2, 1 - i % 2):
                source, expected = roots[index]
                print("pair", i + 1, source.name, flush=True)
                raw = guarded(
                    source, "-m", "research.execution.scale_compare", "--worker", str(index)
                )
                result = json.loads(raw)
                check(result["library"] == expected and not result["requests_sent"])
                (directory / f"{len(results):02d}.json").write_bytes(raw)
                results.append(result)
    out = dict(
        study="jev-scale-bounds-v43",
        base=BASE,
        candidate=CANDIDATE,
        runs=results,
        summary=compare(results),
        script=sha(program),
        protocol=sha(PROTOCOL.read_bytes()),
    )
    (directory / "profile.json").write_text(
        json.dumps(out, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        collect(Path(sys.argv[1]))
    elif (
        len(sys.argv) == 3
        and sys.argv[1] == "--worker"
        and any(Path(p).resolve() == DATA.parent / "tests/guard" for p in sys.path)
    ):
        print(json.dumps(sample(bool(int(sys.argv[2])))))
    else:
        raise SystemExit("supply a new local output directory")
