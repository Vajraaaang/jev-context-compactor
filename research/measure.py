"""Time the local selector in isolated workers on repetitions of the existing synthetic log."""

import asyncio
import hashlib
import json
import math
import os
import platform
import resource
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / "evidence/offline-v2-plan.json").read_bytes())
LOAD = PLAN["systems"]
TIMING = LOAD["timing"]
MODES = ("reference", "stateless", "prepared")


def guard(event, args):
    if event == "socket.__new__" and args[1] == socket.AF_UNIX:
        return
    if event.startswith("socket.") or event in (
        "subprocess.Popen",
        "os.system",
        "os.fork",
        "os.exec",
        "os.posix_spawn",
    ):
        raise RuntimeError("local worker only")


async def measure(mode, n):
    import jev_compactor as jc
    from jev_compactor.fixtures import cases

    case = next(c for c in cases() if c.name == "log-center")
    call, result = case.history[:2]
    now = time.perf_counter_ns
    t = now()
    jc.count_tokens("warm")
    cold = now() - t
    blocks = tuple(
        x
        for i in range(n)
        for x in (
            jc.Block.call(f"c{i}", call.name, call.text),
            jc.Block.result(f"r{i}", f"c{i}", result.text),
        )
    )
    t = now()
    history = jc.Transcript(blocks) if mode == "prepared" else blocks
    setup = now() - t
    select = []
    verify = []
    for i in range(TIMING["warmups"] + TIMING["samples_per_process"]):
        t = now()
        out = await jc.compact(history, case.task, LOAD["cap"])
        mid = now()
        out.verify(history, case.task)
        end = now()
        if i >= TIMING["warmups"]:
            select.append(mid - t)
            verify.append(end - mid)
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    return dict(
        mode=mode,
        groups=n,
        before=out.before,
        after=out.after,
        payload_sha256=out.stdin_sha256,
        source_sha256=out.source_sha256,
        peak_rss_bytes=peak,
        tokenizer_ns=cold,
        prepare_ns=setup,
        select_ns=select,
        verify_ns=verify,
    )


def percentile(values, p):
    return sorted(values)[math.ceil(len(values) * p / 100) - 1]


def summarize(data):
    summary = []
    for n in LOAD["groups"]:
        rows = [r for r in data["runs"] if r["groups"] == n]
        if (
            len({(r["before"], r["after"], r["source_sha256"], r["payload_sha256"]) for r in rows})
            != 1
        ):
            raise ValueError("mismatched payload")
        for mode in MODES:
            subset = [r for r in rows if r["mode"] == mode]
            if len(subset) != TIMING["processes_per_point"] or any(
                len(r[k]) != TIMING["samples_per_process"]
                for k in ("select_ns", "verify_ns")
                for r in subset
            ):
                raise ValueError("incomplete samples")
            pack = [t for r in subset for t in r["select_ns"]]
            checks = [t for r in subset for t in r["verify_ns"]]
            times = {f"p{p}_ms": round(percentile(pack, p) / 1e6, 3) for p in TIMING["percentiles"]}
            summary.append(
                dict(
                    groups=n,
                    mode=mode,
                    before=rows[0]["before"],
                    after=rows[0]["after"],
                    samples=len(pack),
                    **times,
                    verify_p50_ms=round(percentile(checks, 50) / 1e6, 3),
                    preparation_ms=round(
                        percentile([r["prepare_ns"] for r in subset], 50) / 1e6, 3
                    ),
                    peak_mib=round(max(r["peak_rss_bytes"] for r in subset) / 2**20, 1),
                )
            )
    return summary


def fingerprint():
    digest = hashlib.sha256()
    for file in sorted((ROOT / "src/jev_compactor").glob("*.py")):
        digest.update(file.name.encode() + b"\0" + file.read_bytes())
    return digest.hexdigest()


def runner():
    reference = PLAN["reference"]
    env = {
        "PATH": "/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "HOME": "/nonexistent",
        "GIT_NO_LAZY_FETCH": "1",
    }

    def git(*args):
        return subprocess.check_output(["git", *args], env=env, cwd=ROOT, timeout=15)

    host = dict(
        os=platform.platform(),
        cpu=platform.machine(),
        logical_cpus=os.cpu_count(),
        python=platform.python_version(),
        implementation=platform.python_implementation(),
    )
    if sys.platform == "darwin":
        host["cpu"] = subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
        host["ram_bytes"] = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"]))
    data = dict(
        reference=reference,
        library_sha256=fingerprint(),
        host=host,
        protocol="offline-v2",
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runs=[],
    )
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp)
        # Only our own published code, taken from the local Git object store.
        for name in (
            git("ls-tree", "-r", "--name-only", reference, "src/jev_compactor")
            .decode()
            .splitlines()
        ):
            if Path(name).parent != Path("src/jev_compactor") or not name.endswith(".py"):
                continue
            out = old / Path(name).relative_to("src")
            out.parent.mkdir(exist_ok=True)
            out.write_bytes(git("show", f"{reference}:{name}"))
        for i in range(TIMING["processes_per_point"]):
            for n in LOAD["groups"]:
                for mode in MODES[i:] + MODES[:i]:
                    src = old if mode == "reference" else ROOT / "src"
                    args = [
                        sys.executable,
                        "-I",
                        "-B",
                        str(Path(__file__).resolve()),
                        "--worker",
                        mode,
                        str(n),
                        str(src),
                    ]
                    row = json.loads(subprocess.check_output(args, env=env, cwd=tmp, timeout=300))
                    print(
                        i + 1,
                        n,
                        mode,
                        f"{percentile(row['select_ns'], 50) / 1e6:.3f} ms",
                        flush=True,
                        file=sys.stderr,
                    )
                    data["runs"].append(row)
    if data["library_sha256"] != fingerprint():
        raise ValueError("library changed while measuring")
    data["summary"] = summarize(data)
    print(json.dumps(data, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        runner()
    elif len(sys.argv) == 5 and sys.argv[1] == "--worker":
        sys.path.insert(0, sys.argv[4])
        sys.addaudithook(guard)
        import jev_compactor

        if (
            Path(jev_compactor.__file__).resolve().parent
            != (Path(sys.argv[4]) / "jev_compactor").resolve()
        ):
            raise ValueError("unexpected library import")
        print(json.dumps(asyncio.run(measure(sys.argv[2], int(sys.argv[3])))))
    else:
        raise SystemExit("Usage: python research/measure.py")
