"""Offline v3. Profile changing objectives under excerpt pressure, one process per cell."""

import asyncio
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from .measure import fingerprint, percentile
from .provenance import PLAN, ROOT, digest, reference, source_files

REVISION = "c7e731151c63ea5b65795bd10757da83d3465e4b"
CAP = 512
MODES = ("prepared-recent", "prepared-query", "stateless-query")
SIZES = (4, 16, 64)
VERSIONS = ("v2", "v3")


def order():
    pairs = [(v, m, n) for n in SIZES for m in MODES for v in VERSIONS]
    for repetition, sequence in enumerate((pairs, reversed(pairs))):
        for row in sequence:
            yield (*row, repetition)


def identity(out):
    audit = hashlib.sha256(json.dumps([asdict(d) for d in out.audit], sort_keys=True).encode())
    return dict(
        source=out.source_sha256,
        stdin=out.stdin_sha256,
        audit=audit.hexdigest(),
        before=out.before,
        after=out.after,
    )


async def worker(mode, n):
    import jev_compactor as jc
    from jev_compactor.fixtures import cases

    if Path(jc.__file__).parent.parent != Path.cwd():
        raise RuntimeError("wrong source tree")
    now = time.perf_counter_ns
    case = next(c for c in cases() if c.name == "log-center")
    a, b = case.history[:2]
    tasks = (case.task, "Which scheduler ticks completed?")
    options = dict(excerpts="query", scorer=jc.word_overlap) if mode.endswith("query") else {}
    start = now()
    jc.count_tokens("cold")
    cold = now() - start
    source = [
        (jc.Block.call(f"c{i}", a.name, a.text), jc.Block.result(f"r{i}", f"c{i}", b.text))
        for i in range(n)
    ]
    start = now()
    history = jc.Transcript() if mode.startswith("prepared") else []
    for batch in source:
        history.extend(batch)
    prep = now() - start
    select, verify = [], []
    previous = {}
    for step in range(53):
        task = tasks[step % 2]
        start = now()
        chosen = await jc.compact(history, task, CAP, **options)
        middle = now()
        chosen.verify(history, task)
        end = now()
        if previous.setdefault(task, chosen) != chosen:
            raise ValueError("selection drift")
        if step == 0:
            initial = [middle - start, end - middle]
        if step >= 3:
            select.append(middle - start)
            verify.append(end - middle)
    decisions = [identity(previous[t]) for t in tasks]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        cold_ns=cold,
        prep_ns=prep,
        initial_ns=initial,
        select_ns=select,
        verify_ns=verify,
        peak_bytes=rss * (1 if sys.platform == "darwin" else 1024),
        decisions=decisions,
    )


def summarize(runs):
    if [(r["version"], r["mode"], r["groups"], r["repetition"]) for r in runs] != list(order()):
        raise ValueError("missing, duplicated or unordered workers")
    expected = {}
    for r in runs:
        if (
            len(r["initial_ns"]) != 2
            or len(r["select_ns"]) != 50
            or len(r["verify_ns"]) != 50
            or min(
                r["cold_ns"],
                r["prep_ns"],
                r["peak_bytes"],
                *r["initial_ns"],
                *r["select_ns"],
                *r["verify_ns"],
            )
            <= 0
            or len(r["decisions"]) != 2
        ):
            raise ValueError("invalid sample")
        key = (r["groups"], r["mode"].split("-")[1])
        if expected.setdefault(key, r["decisions"]) != r["decisions"]:
            raise ValueError("incomparable source, payload or audit")
        for decision in r["decisions"]:
            if not 0 < decision["after"] <= CAP < decision["before"]:
                raise ValueError("pressure condition unmet")
    summary = []
    for v, m, n, i in order():
        if i:
            continue
        pair = [r for r in runs if (r["version"], r["mode"], r["groups"]) == (v, m, n)]
        select = [t for r in pair for t in r["select_ns"]]
        verify = [t for r in pair for t in r["verify_ns"]]
        summary.append(
            dict(
                version=v,
                mode=m,
                groups=n,
                prepare_ms=[round(r["prep_ns"] / 1e6, 3) for r in pair],
                first_ms=[round(sum(r["initial_ns"]) / 1e6, 3) for r in pair],
                select_ms=[round(percentile(select, p) / 1e6, 3) for p in (50, 95)],
                verify_ms=[round(percentile(verify, p) / 1e6, 3) for p in (50, 95)],
                decisions_per_second=round(1e11 / (sum(select) + sum(verify)), 2),
                peak_mib=round(max(r["peak_bytes"] for r in pair) / 2**20, 2),
            )
        )
    return summary


def collect(directory):
    directory.mkdir(exist_ok=False)
    files = {"v2": reference(), "v3": source_files(REVISION)}
    if digest(files["v3"]) != fingerprint():
        raise ValueError("use measured checkout to run a fresh profile")
    runs = []
    deadline = time.monotonic() + 1800
    with tempfile.TemporaryDirectory() as root:
        for version, sources in files.items():
            dest = Path(root) / version / "jev_compactor"
            dest.mkdir(parents=True)
            for name, content in sources.items():
                (dest / name).write_bytes(content)
        for v, m, n, i in order():
            cwd = Path(root) / v
            env = {
                "PATH": "/usr/bin:/bin",
                "HOME": root,
                "PYTHONHASHSEED": "0",
                "PYTHONPATH": os.pathsep.join(map(str, (ROOT / "tests/guard", cwd, ROOT))),
            }
            result = subprocess.run(
                [sys.executable, "-m", "research.pressure", "--worker", m, str(n)],
                cwd=cwd,
                env=env,
                capture_output=True,
                check=True,
                timeout=min(180, deadline - time.monotonic()),
            )
            if result.stderr != b"offline guard active\n":
                raise RuntimeError("unexpected worker stderr or missing guard")
            runs.append(
                dict(version=v, mode=m, groups=n, repetition=i, **json.loads(result.stdout))
            )
            (directory / f"worker-{len(runs):02}.json").write_text(json.dumps(runs[-1]))
    data = dict(
        study=PLAN["study"],
        cap=CAP,
        revisions={"v2": PLAN["base"], "v3": REVISION},
        libraries={v: digest(f) for v, f in files.items()},
        runs=runs,
        summary=summarize(runs),
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        host=dict(
            system=platform.system(),
            release=platform.release(),
            machine=platform.machine(),
            python=platform.python_version(),
            cpus=os.cpu_count(),
        ),
    )
    (directory / "pressure.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        print(json.dumps(asyncio.run(worker(sys.argv[2], int(sys.argv[3])))))
    elif len(sys.argv) == 2:
        collect(Path(sys.argv[1]))
    else:
        raise SystemExit("usage: python -m research.pressure NEW_OUTPUT_DIRECTORY")
