"""Outer, offline V64 launcher. No credential, authorization or public-input interface."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..qualification import preflight as gate
from .contract import job_names

ROOT = gate.ROOT
WORKER = "research/correction/worker.py"
STUDY = "v64-architecture"
DEPS = ("httpcore2", "httpx2", "certifi")
CONTRACT = "9ef29004dd72b34700409562d221f22a598f6b39e4ab9f239eb2c53e3286e3b9"
CRITERIA = "88aa07605b7cb44678ddea4697c67164f2005439584a332ac3892918ba9c5606"
DATA = ROOT / "evidence"


def verify_plan(raw, revision, seal):
    gate.admit(raw, seal=seal, study=STUDY, revision=revision, worker=WORKER, dependencies=DEPS)
    pins = json.loads(raw)
    contract = (DATA / "jev-v64-contract.json").read_bytes()
    if (
        pins.get("contract") != CONTRACT
        or pins.get("criteria") != CRITERIA
        or gate.digest(contract) != CONTRACT
        or gate.digest((ROOT / "research/ACCEPTANCE.md").read_bytes()) != CRITERIA
    ):
        raise gate.Rejected("incorrect preregistration")
    policy = json.loads(contract)
    if pins["environment"]["library"] != policy["runtime_sha256"]:
        raise gate.Rejected("changed runtime")
    return policy


def confirm_sources(revision):
    """A plan cannot attest its own implementation. Match actual files to Git objects."""
    paths = ["uv.lock", "pyproject.toml", "tests/guard/sitecustomize.py", "research/offline.sb"]
    for folder in ("research", "examples", "src/jev_compactor"):
        paths.extend(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob("*.py"))
    env = {
        "HOME": "/nonexistent",
        "PATH": "/usr/bin:/bin",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
    }
    raw = subprocess.check_output(
        ["git", "ls-tree", "-r", revision, "--", "research", "src", "examples", *paths[:4]],
        env=env,
        cwd=ROOT,
        timeout=20,
    )
    tree = {}
    for line in raw.decode().splitlines():
        meta, path = line.split("\t", 1)
        if path in paths[:4] or path.endswith(".py"):
            tree[path] = meta.split()[-1]
    if set(tree) != set(paths):
        raise gate.Rejected("missing or extra implementation files")
    import hashlib

    for name, expected in tree.items():
        blob = gate._file(ROOT / name)
        actual = hashlib.sha1(
            f"blob {len(blob)}\0".encode() + blob, usedforsecurity=False
        ).hexdigest()
        if actual != expected:
            raise gate.Rejected("source differs from implementation revision")


def exclusive(path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def run(raw, revision, seal, dest):
    # Both checks must return before any durable attempt or worker exists.
    contract = verify_plan(raw, revision, seal)
    confirm_sources(revision)
    if any((DATA / f"jev-v64-{k}.json").exists() for k in ("record", "analysis", "stop")):
        raise gate.Rejected("closed study")
    if not dest.is_absolute() or dest.resolve() != dest or dest.is_relative_to(ROOT):
        raise gate.Rejected("use a fresh, private directory outside the source")
    started = time.perf_counter_ns()
    limits = contract["limits"]
    dest.mkdir(mode=0o700)
    exclusive(dest / "started", seal.encode())
    jobs = []
    env = {
        "HOME": str(dest),
        "TMPDIR": str(dest),
        "PATH": "/usr/bin:/bin",
        "PYTHONPATH": os.pathsep.join(str(p) for p in (ROOT / "tests/guard", ROOT / "src", ROOT)),
        "PYTHONNOUSERSITE": "1",
        "PYTHONHASHSEED": "0",
        "LC_ALL": "en_US.UTF-8",
    }
    for i, name in enumerate(job_names(contract)):
        print(f"Offline job {i + 1}, {name}", flush=True)
        verify_plan(raw, revision, seal)
        budget = limits["seconds"] - (time.perf_counter_ns() - started) / 1e9
        if budget <= 0:
            raise gate.Rejected("time bound")
        start = time.perf_counter_ns()
        child = subprocess.run(
            [
                sys.executable,
                "-B",
                "-P",
                "-m",
                "research.correction.driver",
                "child",
                revision,
                seal,
                name,
            ],
            cwd=ROOT,
            input=raw,
            env=env,
            capture_output=True,
            timeout=budget,
            check=False,
        )
        if child.returncode or child.stderr != b"offline guard active\n":
            exclusive(dest / "stopped", json.dumps(dict(index=i, code=child.returncode)).encode())
            raise gate.Rejected(f"offline child {i} stopped, exit {child.returncode}")
        payload = json.loads(child.stdout)
        if payload["job"] != name or payload["rss"] >= limits["peak_rss"]:
            raise gate.Rejected("invalid worker response")
        exclusive(dest / f"job-{i:02d}.json", child.stdout)
        jobs.append(dict(**payload, child_ns=time.perf_counter_ns() - start))
        if (
            sum(p.stat().st_size for p in dest.rglob("*") if p.is_file())
            >= limits["scratch_bytes"] // 3
        ):
            raise gate.Rejected("scratch safety margin exceeded")
    record = dict(
        seal=seal,
        revision=revision,
        provider_requests=0,
        spend_nano=0,
        jobs=jobs,
        elapsed_ns=time.perf_counter_ns() - started,
    )
    exclusive(dest / "record.json", encode(record))
    from .report import summarize

    exclusive(dest / "analysis.json", encode(summarize(contract, record)))


def encode(data):
    return (json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n").encode()


def main():
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "seal":
        confirm_sources(args[1])
        print(
            json.dumps(
                dict(
                    id=STUDY,
                    scope="offline-project",
                    worker=WORKER,
                    implementation=args[1],
                    environment=gate.environment(WORKER, DEPS),
                    contract=CONTRACT,
                    criteria=CRITERIA,
                ),
                indent=2,
            )
        )
    elif len(args) == 4 and args[0] == "run":
        run((DATA / "jev-v64-plan.json").read_bytes(), args[1], args[2], Path(args[3]))
    elif len(args) == 4 and args[0] == "child":
        raw = sys.stdin.buffer.read(1048577)
        policy = verify_plan(raw, args[1], args[2])
        if args[-1] not in job_names(policy):
            raise gate.Rejected("unknown job")
        outcome = gate.launch(
            raw, seal=args[2], study=STUDY, revision=args[1], worker=WORKER, dependencies=DEPS
        )
        sys.stdout.buffer.write(encode(outcome))
    else:
        raise gate.Rejected("expected pinned V64 launcher arguments")


if __name__ == "__main__":
    main()
