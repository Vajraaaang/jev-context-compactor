"""Fixed V51 planning comparisons. No send function, replies or simulated quality."""

import json
import platform
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now

import jev_compactor as jc
from jev_compactor.protocol import dumps

from ..measure import fingerprint
from ..provenance import DATA
from . import scale
from .journal import check, sha

WIDE = dict(max_requests=512, max_plan_bytes=8 * 2**20)
CASES = ("64", "192", "257", "small", "chat", "single", "mixed")


def source(name):
    if name.isdecimal():
        for i in range(int(name)):
            yield scale.shard(i)
    elif name == "chat":
        for i in range(2048):
            yield [
                jc.Block(
                    f"m{i}",
                    f"Build {i} tested migration of index {i % 31}.",
                    role="user" if i % 2 == 0 else "assistant",
                )
            ]
    else:
        for i in range({"small": 384, "single": 1, "mixed": 264}[name]):
            if name == "small":
                text = f"Validated item {i} in component {i % 31}. No changes required."
            elif name == "single":
                text = "λ9|" * 187500 + "sparse checkpoint" + "x9|" * 250000
            else:
                text = "".join(
                    f"def parse_{i}_{j}(b): return b[{j % 9}:] # build {i % 73} PASS utf8 {j}\n"
                    for j in range(224)
                )
            yield [
                jc.Block.call(f"c{i}", "inspect", dumps(dict(part=i))),
                jc.Block.result(f"r{i}", f"c{i}", text),
            ]


def sample(name, new):
    rows = list(source(name))
    history = scale.initial()
    start = now()
    append = []
    for row in rows:
        t = now()
        history.extend(row)
        append.append(now() - t)
    prepare_ns = now() - start
    cap = 4096 if name == "single" else 2048 if name in ("small", "chat") else 24576
    params = dict(max_requests=64 if name == "64" else 256)
    if new and name not in ("64", "192"):
        params = WIDE
    elapsed = []
    observed = {}
    for i in range(9):
        task = scale.TASKS[i % 2]
        t = now()
        try:
            p = jc.plan(history, task, cap, **params)
        except jc.JevLimitError as exc:
            check(not new and name not in ("64", "192"))
            return dict(refusal=str(exc), append=append, prepare_ns=prepare_ns, first_ns=now() - t)
        elapsed.append(now() - t)
        manifest = [(q.digest, len(q.body), q.count) for q in p.requests]
        check(p.requests and all(len(q.body) <= 24000 for q in p.requests))
        row = dict(
            before=p.before,
            requests=len(manifest),
            views=sum(q.count for q in p.requests),
            wire=sum(n for _, n, _ in manifest),
            identity=sha(dumps(manifest).encode()),
        )
        check(observed.setdefault(str(i % 2), row) == row)
    return dict(
        append=append,
        prepare_ns=prepare_ns,
        cold_plan_ns=elapsed[0],
        plan_ns=elapsed[1:],
        tasks=observed,
    )


def worker(new):
    t = now()
    jc.count_tokens("startup")
    cold = now() - t
    cases = {name: sample(name, new) for name in CASES}
    return dict(
        library=fingerprint(),
        python=platform.python_version(),
        machine=platform.machine(),
        tokenizer_ns=cold,
        cases=cases,
        peak=scale.rss(),
    )


def compare(pairs):
    check(len(pairs) == 4)
    gains = {}
    for name in CASES[:2]:
        ratios = []
        for pair in pairs:
            a, b = [pair[k]["cases"][name] for k in ("old", "new")]
            check(a["tasks"] == b["tasks"])
            ratios.append(median(b["plan_ns"]) / median(a["plan_ns"]))
        gains[name] = median(ratios)
    for pair in pairs:
        check(all(x["peak"] < 2**30 for x in pair.values()))
        for name in CASES[2:]:
            check("refusal" in pair["old"]["cases"][name])
            for task in pair["new"]["cases"][name]["tasks"].values():
                check(task["wire"] <= WIDE["max_plan_bytes"] and task["views"] > 256)
    return dict(median_ratios=gains, retain=max(gains.values()) <= 1.15)


def collect(candidate, dest):
    from .compare_host import guarded, prepare

    dest.mkdir(parents=True, exist_ok=False)
    base = json.loads((DATA / "jev-v51-plan.json").read_bytes())["base"]
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        pins = {k: prepare(root / k, v) for k, v in (("old", base), ("new", candidate))}
        script = (root / "new/research/execution/pressure.py").read_bytes()
        (root / "old/research/execution/pressure.py").write_bytes(script)
        runs = []
        for i in range(4):
            row = {}
            for k in ("old", "new") if i % 2 == 0 else ("new", "old"):
                raw = guarded(root / k, "-m", "research.execution.pressure", k)
                (dest / f"{i}-{k}.json").write_bytes(raw)
                row[k] = json.loads(raw)
                check(row[k]["library"] == pins[k]["library"])
            runs.append(row)
    return dict(pins=pins, driver=sha(script), runs=runs, decision=compare(runs))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] in ("new", "old"):
        print(dumps(worker(sys.argv[1] == "new")))
    else:
        print(dumps(collect(sys.argv[1], Path(sys.argv[2]))))
