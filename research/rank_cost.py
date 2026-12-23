"""V6 paired CPU comparison. Only synthetic logs from research.attribution."""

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
from itertools import product
from pathlib import Path

from .measure import fingerprint, percentile
from .pressure import identity
from .provenance import DATA, ROOT, digest, source_files

PLAN = json.loads((DATA / "offline-v6-plan.json").read_bytes())
REVISIONS = {"prior": PLAN["base"], "native": "7842f856fa2e2049254ce16af2e2eca166ae63fc"}
CELLS = list(product((16, 64), ("overlap+query", "tfidf+query", "tfidf"), REVISIONS))


async def select(source, task, mode, version):
    from jev_compactor import compact, word_overlap

    from .challenge import tfidf

    args = (source, task, 768)
    view = "query" if mode.endswith("+query") else "anchors"
    if mode.startswith("overlap"):
        return await compact(*args, excerpts=view, scorer=word_overlap)
    if version == "native":
        return await compact(*args, excerpts=view, scorer="tfidf")
    pool = []

    async def see(task, c):
        pool.append(c)
        return 1.5

    await compact(*args, excerpts=view, scorer=see)
    weights = tfidf(task, pool)

    async def score(task, c):
        return weights[c.id]

    return await compact(*args, excerpts=view, scorer=score)


async def worker(n, mode, version):
    import jev_compactor as jc

    from .attribution import TASKS, history

    if Path(jc.__file__).parent.parent != Path.cwd():
        raise RuntimeError("wrong library")
    now = time.perf_counter_ns
    begin = now()
    jc.count_tokens("warm")
    cold = now() - begin
    groups = list(history())[:n]
    begin = now()
    t = jc.Transcript()
    for batch in groups:
        t.extend(batch)
    prep = now() - begin
    previous = {}
    samples = []
    for i, task in enumerate(TASKS * 9):
        begin = now()
        out = await select(t, task, mode, version)
        mid = now()
        out.verify(t, task)
        end = now()
        if previous.setdefault(task, out) != out:
            raise ValueError("nondeterministic")
        if i >= 3:
            samples.append([mid - begin, end - mid])
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    return dict(
        cold_ns=cold,
        prep_ns=prep,
        samples_ns=samples,
        peak_bytes=peak,
        decisions=[identity(previous[task]) for task in TASKS],
    )


def summarize(runs):
    if [tuple(r["cell"]) for r in runs] != CELLS + CELLS[::-1]:
        raise ValueError("incomplete or unordered")
    results = []
    expected = {}
    for n, mode, version in CELLS:
        chosen = [r for r in runs if tuple(r["cell"]) == (n, mode, version)]
        for r in chosen:
            if (
                len(r["samples_ns"]) != 24
                or len(r["decisions"]) != 3
                or min(r["cold_ns"], r["prep_ns"], r["peak_bytes"]) <= 0
                or any(len(pair) != 2 or min(pair) <= 0 for pair in r["samples_ns"])
            ):
                raise ValueError("invalid worker samples")
            if expected.setdefault((n, mode), r["decisions"]) != r["decisions"]:
                raise ValueError("source, payload or audit changed")
        series = [pair for r in chosen for pair in r["samples_ns"]]
        results.append(
            dict(
                groups=n,
                mode=mode,
                version=version,
                prep_ms=[round(r["prep_ns"] / 1e6, 3) for r in chosen],
                peak_mib=round(max(r["peak_bytes"] for r in chosen) / 2**20, 2),
                select_ms=round(percentile([s for s, v in series], 50) / 1e6, 3),
                verify_ms=round(percentile([v for s, v in series], 50) / 1e6, 3),
            )
        )
    return results


def collect(directory):
    directory.mkdir(exist_ok=False)
    start = time.monotonic()
    runs = []
    libraries = {}
    with tempfile.TemporaryDirectory() as tmp:
        for version, rev in REVISIONS.items():
            files = source_files(rev)
            libraries[version] = digest(files)
            dest = Path(tmp) / version / "jev_compactor"
            dest.mkdir(parents=True)
            for name, data in files.items():
                (dest / name).write_bytes(data)
        if fingerprint() != libraries["native"]:
            raise ValueError("use the measured checkout")
        for cell in CELLS + CELLS[::-1]:
            cwd = Path(tmp).resolve() / cell[-1]
            p = subprocess.run(
                [sys.executable, "-P", "-m", "research.rank_cost", "--worker", *map(str, cell)],
                cwd=cwd,
                env={
                    "PATH": "/usr/bin:/bin",
                    "HOME": tmp,
                    "PYTHONHASHSEED": "0",
                    "PYTHONNOUSERSITE": "1",
                    "PYTHONPATH": os.pathsep.join(map(str, (ROOT / "tests/guard", cwd, ROOT))),
                },
                check=False,
                capture_output=True,
                timeout=min(180, start + 1200 - time.monotonic()),
            )
            if p.returncode:
                raise RuntimeError(f"{cell!r} worker failed: {p.stderr.decode()}")
            if p.stderr != b"offline guard active\n":
                raise RuntimeError("worker guard")
            runs.append(dict(cell=cell, **json.loads(p.stdout)))
            (directory / f"{len(runs):02}.json").write_text(json.dumps(runs[-1]))
    data = dict(
        study=json.loads((DATA / "offline-v6.1-plan.json").read_bytes())["study"],
        revisions=REVISIONS,
        libraries=libraries,
        host=[platform.system(), platform.release(), platform.machine(), platform.python_version()],
        script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runs=runs,
        summary=summarize(runs),
    )
    (directory / "rank.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        print(json.dumps(asyncio.run(worker(int(sys.argv[2]), *sys.argv[3:]))))
    elif len(sys.argv) == 2:
        collect(Path(sys.argv[1]))
    else:
        raise SystemExit("usage: python -m research.rank_cost NEW_OUTPUT_DIRECTORY")
