"""V61 held-fixed offline planning and verified replay. Clocks are never reconstructed."""

import json
import platform
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter_ns as now

from jev_compactor import plan
from jev_compactor.protocol import dumps

from ..measure import fingerprint
from ..provenance import DATA
from . import agent, pressure, scale, v56
from .compare_host import guarded, prepare
from .journal import check, sha

NAMES = ("257", "mixed", "small", "chat", "single")


def plans(name):
    t = now()
    rows = list(pressure.source(name))
    a = now()
    h = scale.initial()
    for r in rows:
        h.extend(r)
    start = now()
    cap = 4096 if name == "single" else 2048 if name in ("small", "chat") else 24576
    trials = []
    identities = {}
    for i in range(13):
        n = i % 2
        at = now()
        p = plan(h, scale.TASKS[n], cap, **pressure.WIDE)
        trials.append(now() - at)
        digest = sha(
            dumps(
                [
                    p.before,
                    p.minimum,
                    p._ctx.source_hash,
                    [(q.digest, sha(q.body)) for q in p.requests],
                ]
            ).encode()
        )
        check(identities.setdefault(n, digest) == digest)
    return dict(
        generation=a - t,
        prepare=start - a,
        first=trials[0],
        warm=trials[1:],
        ids=list(identities.values()),
    )


def worker():
    from jev_compactor import count_tokens

    t = now()
    count_tokens("warm")
    cold = now() - t
    rows = {k: plans(k) for k in NAMES}
    answers, _ = agent.scores(56, v56.metadata())
    h = scale.initial()
    for blocks in v56.groups():
        h.extend(blocks)
    recorded = json.loads(agent.read(56, "analysis"))["rows"]
    times = []
    for n in [0, 1] * 6:
        task = v56.TASKS[n]
        a = now()
        p = plan(h, task, v56.CAP, **v56.LIMITS)
        out = p.resolve(answers[q.digest] for q in p.requests)
        p.verify(out)
        out.verify(h, task)
        times.append(now() - a)
        check(out.stdin_sha256 == recorded[n + 3]["stdin"])
    check(scale.rss() < 2**30)
    return dict(
        library=fingerprint(),
        machine=platform.machine(),
        python=platform.python_version(),
        startup=cold,
        rows=rows,
        replay=times,
        peak=scale.rss(),
    )


def metrics(record):
    result = dict(verified=median(record["replay"]), rss=record["peak"])
    for k, cell in record["rows"].items():
        check(len(cell["warm"]) == 12)
        result[k] = median(cell["warm"])
        result[k + "_cold"] = cell["prepare"] + cell["first"]
    return result


def compare(runs):
    check(len(runs) == 6)
    ratios = []
    for pair in runs:
        a, b = pair["base"], pair["candidate"]
        check(all(a["rows"][k]["ids"] == b["rows"][k]["ids"] for k in NAMES))
        before, after = metrics(a), metrics(b)
        ratios.append({k: after[k] / before[k] for k in before})
    scores = {k: median(row[k] for row in ratios) for k in ratios[0]}
    major = all(scores[k] <= 0.9 and sum(r[k] < 1 for r in ratios) >= 5 for k in ("257", "mixed"))
    return dict(medians=scores, pairs=ratios, retain=major and max(scores.values()) <= 1.1)


def collect(revision, dest):
    dest.mkdir(mode=0o700)
    base = json.loads(agent.read(61, "plan"))["base"]
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        versions = {k: prepare(root / k, v) for k, v in [("base", base), ("candidate", revision)]}
        script = Path("research/execution/repeated.py")
        (root / "base" / script).write_bytes((root / "candidate" / script).read_bytes())
        for i in range(6):
            pair = {}
            for k in ("base", "candidate") if i % 2 == 0 else ("candidate", "base"):
                raw = guarded(root / k, "-m", "research.execution.repeated", "worker")
                (dest / f"{i}-{k}.json").write_bytes(raw)
                pair[k] = json.loads(raw)
                check(pair[k]["library"] == versions[k]["library"])
            runs.append(pair)
    return dict(
        versions=versions, script=sha(script.read_bytes()), runs=runs, analysis=compare(runs)
    )


if __name__ == "__main__":
    print(
        dumps(worker() if sys.argv[1:] == ["worker"] else collect(sys.argv[1], Path(sys.argv[2])))
    )
