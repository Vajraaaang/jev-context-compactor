"""V10.2 local CPU study. Compare pinned request plans without ever resolving Jev scores."""

import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from collections import OrderedDict
from dataclasses import asdict
from itertools import product
from pathlib import Path
from statistics import median

from .measure import percentile
from .provenance import DATA, ROOT, digest, git, source_files

PROTOCOL = DATA / "jev-planning-v10.2-plan.json"
SPEC = json.loads(PROTOCOL.read_bytes())
VERSIONS = {**SPEC["versions"], "candidate": "8aa853bc9d5bbe970986868c2e2198c384381424"}
SIZES = (8, 32, 96)
MODES = ("plain", "prepared")
CAPS = (1440, 4096)
TASKS = ("Review the fleet status.", "Identify delayed workers.")
now = time.perf_counter_ns


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(data):
    return sha(json.dumps(data, sort_keys=True, separators=(",", ":")).encode())


def order():
    fixed = list(product(SIZES, CAPS, MODES, VERSIONS))
    grow = list(product([96], [None], MODES, VERSIONS))
    for cells in [fixed, grow]:
        pivot = len(cells) // 2
        for rep, sequence in enumerate([cells, cells[::-1], cells[pivot:] + cells[:pivot]]):
            for n, cap, mode, v in sequence:
                yield n, cap, mode, v, rep


def batch(jc, i):
    raw = "".join(f"t={t:03} slot={i:03} state=ok n=7\n" for t in range(128))
    return jc.Block.call(f"c{i}", "read", json.dumps({"slot": i})), jc.Block.result(
        f"r{i}", f"c{i}", raw
    )


def manifest(p):
    return dict(
        before=p.before,
        minimum=p.minimum,
        requests=len(p.requests),
        questions=sum(r.count for r in p.requests),
        size=sum(len(r.body) for r in p.requests),
        trace=fingerprint([(r.digest, sha(r.body), r.count) for r in p.requests]),
    )


def fixed(jc, mode, source, cap):
    start = now()
    history = [] if mode == "plain" else jc.Transcript()
    for pair in source:
        history.extend(pair)
    prep = now() - start
    expected = {}
    times = []
    for step in range(103):
        task = TASKS[(step // 4) % 2]
        start = now()
        p = jc.plan(history, task, cap)
        elapsed = now() - start
        current = manifest(p)
        if (
            not p.requests
            or expected.setdefault(task, current) != current
            or current["questions"] != len(source) * (2 if cap == 1440 else 1)
        ):
            raise ValueError("request drift or wrong pressure condition")
        times.append(elapsed)
    return dict(prep=prep, warmup=times[:3], samples=times[3:], decisions=expected)


def growth(jc, mode, source):
    from jev_compactor.tokens import _encoding

    encode = _encoding().encode_ordinary
    history = [] if mode == "plain" else jc.Transcript()
    lru = OrderedDict()
    previous = []
    rows, times = [], []
    for i, pair in enumerate(source):
        task = TASKS[(i // 16) % 2]
        t0 = now()
        history.extend(pair)
        t1 = now()
        p = jc.plan(history, task, 1440)
        t2 = now()
        full = jc.plan(history, task, 1000000).resolve()
        t3 = now()
        full.verify(history, task)
        t4 = now()
        if full.policy != "full" or p.before != full.after or len(full.ids) != 2 * (i + 1):
            raise ValueError("full decision changed")
        current = encode(full.stdin.decode())
        prefix = 0
        while prefix < min(len(previous), len(current)) and previous[prefix] == current[prefix]:
            prefix += 1
        previous = current
        misses = 0
        for r in p.requests:
            if r.digest in lru:
                lru.move_to_end(r.digest)
            else:
                misses += 1
                lru[r.digest] = None
                if len(lru) > 64:
                    lru.popitem(last=False)
        times.append([t1 - t0, t2 - t1, t3 - t2, t4 - t3])
        rows.append(
            dict(
                **manifest(p),
                stdin=full.stdin_sha256,
                audit=fingerprint([asdict(d) for d in full.audit]),
                misses=misses,
                prefix=prefix,
            )
        )
    return dict(timings=times, steps=rows)


def worker(n, cap, mode):
    import jev_compactor as jc

    if not Path(jc.__file__).parent.parent.samefile(Path.cwd()):
        raise ValueError("wrong checkout")
    start = now()
    jc.count_tokens("cold")
    cold = now() - start
    source = [batch(jc, i) for i in range(n)]
    result = fixed(jc, mode, source, cap) if cap else growth(jc, mode, source)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(**result, cold=cold, rss=peak * (1 if sys.platform == "darwin" else 1024))


def stats(values):
    return [round(percentile(values, p) / 1e6, 4) for p in (50, 95, 99)]


def summarize(runs, steps):
    if [tuple(r["key"]) for r in runs] != list(order()):
        raise ValueError("unexpected worker order or missing worker")
    if len(steps) != 96 or any(
        not 0 <= s["misses"] <= s["requests"] <= 64 or not 0 <= s["prefix"] < s["before"]
        for s in steps
    ):
        raise ValueError("invalid growth trace")
    expected = {}
    cells = {}
    for r in runs:
        n, cap, mode, v, _ = r["key"]
        cells.setdefault((n, cap, mode, v), []).append(r)
        if min(r["cold"], r["rss"]) <= 0:
            raise ValueError("invalid process statistics")
        if cap is None:
            if (
                r["trace"] != fingerprint(steps)
                or len(r["timings"]) != 96
                or any(len(t) != 4 or t[0] < 0 or min(t[1:]) <= 0 for t in r["timings"])
                or sum(t[0] for t in r["timings"]) <= 0
            ):
                raise ValueError("growth drift")
        else:
            decisions = r["decisions"]
            if (
                len(r["samples"]) != 100
                or len(r["warmup"]) != 3
                or min(r["prep"], *r["warmup"], *r["samples"]) <= 0
                or set(decisions) != set(TASKS)
                or expected.setdefault((n, cap), decisions) != decisions
            ):
                raise ValueError("incomplete or mismatched fixed cell")
            for d in decisions.values():
                if (
                    not d["minimum"] < cap < d["before"]
                    or not 1 <= d["requests"] <= 64
                    or d["questions"] != (2 * n if cap == 1440 else n)
                    or not 0 < d["size"] <= 24000 * d["requests"]
                ):
                    raise ValueError("unexpected request shape")
    rows = []
    for key, group in cells.items():
        row = dict(
            key=list(key),
            rss_mib=round(max(r["rss"] for r in group) / 2**20, 2),
            cold_ms=round(median(r["cold"] for r in group) / 1e6, 4),
        )
        if key[1] is None:
            row["subtick_appends"] = [sum(t[0] == 0 for t in r["timings"]) for r in group]
            row["totals_ms"] = [
                [round(sum(col) / 1e6, 4) for col in zip(*r["timings"], strict=True)] for r in group
            ]
        else:
            times = [t for r in group for t in r["samples"]]
            row.update(
                prep_ms=round(median(r["prep"] for r in group) / 1e6, 4),
                first_ms=round(median(r["warmup"][0] for r in group) / 1e6, 4),
                percentile_ms=stats(times),
                worker_p50_ms=[stats(r["samples"])[0] for r in group],
                plans_per_second=round(len(times) * 1e9 / sum(times), 2),
            )
        rows.append(row)
    gates = []
    for n in SIZES[1:]:

        def values(v, cap, size=n):
            return cells[size, cap, "prepared", v]

        def ratios(cap, metric, get=values):
            return [
                metric(new) / metric(old)
                for old, new in zip(get("base", cap), get("candidate", cap), strict=True)
            ]

        def pooled(cap, get=values):
            base, new = [
                percentile([t for r in get(v, cap) for t in r["samples"]], 50)
                for v in ("base", "candidate")
            ]
            return new / base

        ratios50 = ratios(1440, lambda r: percentile(r["samples"], 50))
        totals = ratios(1440, lambda r: r["prep"] + r["warmup"][0] + sum(r["samples"]))
        gates.append(
            dict(
                groups=n,
                median_ratio=pooled(1440),
                wide_ratio=pooled(4096),
                paired=ratios50,
                amortized=totals,
                passed=pooled(1440) <= 0.8 and pooled(4096) <= 1.15 and max(*ratios50, *totals) < 1,
            )
        )
    return dict(
        rows=rows,
        gates=gates,
        cold_ms=stats([r["cold"] for r in runs]),
        growth={
            k: sum(row[k] for row in steps) for k in ["requests", "misses", "prefix", "before"]
        },
    )


def collect(directory):
    directory.mkdir(exist_ok=False)
    deadline = time.monotonic() + 1800
    revision = git("rev-parse", "HEAD").decode().strip()
    for path in [PROTOCOL, Path(__file__), ROOT / "uv.lock", ROOT / "tests/guard/sitecustomize.py"]:
        if git("show", f"{revision}:{path.relative_to(ROOT)}") != path.read_bytes():
            raise ValueError("commit protocol and measurement driver before running")
    runs, steps = [], []
    fixed_checks = {}
    libraries = {}
    with tempfile.TemporaryDirectory() as tmp:
        for v, ref in VERSIONS.items():
            files = source_files(ref)
            libraries[v] = digest(files)
            dest = Path(tmp) / v / "jev_compactor"
            dest.mkdir(parents=True)
            for name, raw in files.items():
                (dest / name).write_bytes(raw)
        for key in order():
            n, cap, mode, v, _rep = key
            cwd = Path(tmp) / v
            env = {
                "HOME": tmp,
                "PATH": "/usr/bin:/bin",
                "PYTHONHASHSEED": "0",
                "PYTHONNOUSERSITE": "1",
                "PYTHONPATH": os.pathsep.join(map(str, (ROOT / "tests/guard", cwd, ROOT))),
            }
            child = subprocess.run(
                [
                    sys.executable,
                    "-P",
                    "-m",
                    "research.planning",
                    "--worker",
                    str(n),
                    str(cap or 0),
                    mode,
                ],
                cwd=cwd,
                env=env,
                capture_output=True,
                timeout=min(180, deadline - time.monotonic()),
                check=False,
            )
            if child.returncode:
                (directory / "failure.txt").write_bytes(child.stderr)
                child.check_returncode()
            if child.stderr != b"offline guard active\n":
                raise RuntimeError("guard missing or unexpected worker stderr")
            record = dict(key=list(key), **json.loads(child.stdout))
            (directory / f"worker-{len(runs):03}.json").write_text(json.dumps(record))
            if (
                cap is not None
                and fixed_checks.setdefault((n, cap), record["decisions"]) != record["decisions"]
            ):
                raise ValueError("incomparable fixed manifests")
            if cap is None:
                observed = record.pop("steps")
                if not steps:
                    steps = observed
                if steps != observed:
                    raise ValueError("growth mismatch")
                record["trace"] = fingerprint(observed)
            runs.append(record)
    data = dict(
        study=SPEC["id"],
        driver=revision,
        versions=VERSIONS,
        libraries=libraries,
        script=sha(Path(__file__).read_bytes()),
        protocol=sha(PROTOCOL.read_bytes()),
        lock=sha((ROOT / "uv.lock").read_bytes()),
        requests_sent=0,
        system=dict(
            os=platform.system(),
            release=platform.release(),
            arch=platform.machine(),
            python=platform.python_version(),
            cpus=os.cpu_count(),
        ),
        runs=runs,
        steps=steps,
        summary=summarize(runs, steps),
    )
    (directory / "planning.json").write_text(
        json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        print(json.dumps(worker(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])))
    elif len(sys.argv) == 2:
        collect(Path(sys.argv[1]))
    else:
        raise SystemExit("usage: python -m research.planning NEW_OUTPUT_DIRECTORY")
