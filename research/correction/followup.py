"""Independently pinned actor, grader and sensitivity workers. No inference interface."""

import json
import os
import subprocess
import sys
from pathlib import Path
from time import monotonic_ns

from ..qualification import preflight as gate
from .driver import DATA, DEPS, ROOT, confirm_sources, encode, exclusive
from .report import check

WORKER = "research/correction/followup_worker.py"
CONTRACTS = {
    65: "ddf50d98d71276e4f3205881a3d9680b80115ada8bd9a98eff99ded34fbe2bae",
    66: "3617f6d0f20867798b858f1c7425b27a0d355616f93fc3ae3d7f86bfe4653ed2",
    67: "f596202b78b2415b1506076e4a64ba6339a354d4094d3a5e13b034a43ecb5213",
}


def policy(version):
    if type(version) is not int or version not in CONTRACTS:
        raise gate.Rejected("unknown study")
    raw = (DATA / f"jev-v{version}-contract.json").read_bytes()
    if gate.digest(raw) != CONTRACTS[version]:
        raise gate.Rejected("wrong contract")
    return json.loads(raw)


def released(version):
    return any((DATA / f"jev-v{version}-{k}.json").exists() for k in ("analysis", "record", "stop"))


def jobs(version, contract):
    if version == 67:
        from . import fill

        return fill.jobs(contract)
    return ["act", "grade"] if version == 65 else ["positions", *map(str, contract["sizes"])]


def binding(version, revision, seal):
    contract = policy(version)
    if released(version):
        raise gate.Rejected("closed study")
    raw = (DATA / f"jev-v{version}-plan.json").read_bytes()
    args = dict(
        raw=raw,
        study=contract["id"],
        revision=revision,
        worker=WORKER,
        dependencies=DEPS,
        seal=seal,
    )
    gate.admit(**args)
    pins = json.loads(raw)
    if pins["contract"] != CONTRACTS[version] or pins["version"] != version:
        raise gate.Rejected("mismatched pins")
    return args


def summary(version, record, plan):
    check(record["seal"] == gate.digest(plan))
    check(
        json.loads(plan)["implementation"] == record["implementation"]
        and record["version"] == version
    )
    contract = policy(version)
    check(record["provider_requests"] == record["spend_nano"] == 0)
    check(record["elapsed_ns"] < contract["limits"]["wall_seconds"] * 10**9)
    check([r["job"] for r in record["jobs"]] == jobs(version, contract))
    check(all(0 < r["peak"] < contract["limits"]["rss_bytes"] for r in record["jobs"]))
    data = {r["job"]: r["payload"] for r in record["jobs"]}
    if version == 65:
        from ..continuation.boundary import aggregate

        check("submissions" not in data["act"])
        return aggregate(contract, data["act"]["rows"], data["grade"])
    if version == 67:
        from . import fill

        summary = fill.aggregate(contract, data)
        peak = {
            arm: max(r["peak"] for r in record["jobs"] if r["job"].endswith("-" + arm))
            for arm in contract["arms"]
        }
        summary["peak"] = peak
        summary["ratios"]["rss"] = peak["fill"] / peak["native"]
        summary["passed"] = (
            summary["through_time"]
            and summary["ratios"]["rss"] <= contract["gates"]["max_peak_rss_ratio"]
        )
        return summary
    from .volume import aggregate

    return aggregate(contract, data)


def run(version, revision, seal, folder):
    args = binding(version, revision, seal)
    confirm_sources(revision)
    contract = policy(version)
    limits = contract["limits"]
    if not folder.is_absolute() or folder.resolve() != folder or folder.is_relative_to(ROOT):
        raise gate.Rejected("invalid private destination")
    started = monotonic_ns()
    folder.mkdir(mode=0o700)
    exclusive(folder / "started", seal.encode())
    records = []
    handoff = b""
    for name in jobs(version, contract):
        binding(version, revision, seal)
        print(f"V{version} offline phase {name}", flush=True)
        time_left = limits["wall_seconds"] - (monotonic_ns() - started) / 1e9
        check(time_left > 0)
        # The script and the grader never share a directory, interpreter or transcript.
        scratch = folder / name
        scratch.mkdir(mode=0o700)
        env = {
            "HOME": str(scratch),
            "TMPDIR": str(scratch),
            "PATH": "/usr/bin:/bin",
            "PYTHONPATH": os.pathsep.join(
                str(x) for x in (ROOT / "tests/guard", ROOT / "src", ROOT)
            ),
            "PYTHONNOUSERSITE": "1",
            "PYTHONHASHSEED": "0",
            "LC_ALL": "en_US.UTF-8",
        }
        child = subprocess.run(
            [
                sys.executable,
                "-B",
                "-P",
                "-m",
                "research.correction.followup",
                "child",
                str(version),
                revision,
                seal,
                gate.digest(handoff),
                name,
            ],
            input=handoff,
            cwd=scratch,
            env=env,
            timeout=time_left,
            capture_output=True,
        )
        handoff = b""
        if child.returncode or child.stderr != b"offline guard active\n":
            exclusive(folder / "stop.json", encode(dict(stage=name, exit=child.returncode)))
            raise gate.Rejected(f"stopped at {name}, code {child.returncode}")
        item = json.loads(child.stdout)
        del child
        check(item["job"] == name and item["peak"] < limits["rss_bytes"])
        if name == "act":
            handoff = encode(item["payload"].pop("submissions"))
            check(0 < len(handoff) <= 65536)
            # Only the commitment enters the record. The complete batch precedes grading.
            item["sealed"] = gate.digest(handoff)
        exclusive(folder / f"{name}.json", encode(item))
        check(
            sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
            < limits["scratch_bytes"] // 3
        )
        records.append(item)
    record = dict(
        version=version,
        implementation=revision,
        seal=seal,
        jobs=records,
        provider_requests=0,
        spend_nano=0,
        elapsed_ns=monotonic_ns() - started,
    )
    exclusive(folder / "record.json", encode(record))
    exclusive(folder / "analysis.json", encode(summary(version, record, args["raw"])))


def verify(version):
    def load(kind):
        return (DATA / f"jev-v{version}-{kind}.json").read_bytes()

    check(
        json.loads(load("analysis")) == summary(version, json.loads(load("record")), load("plan"))
    )
    print(f"V{version} numeric record verified")


if __name__ == "__main__":
    mode, num, *params = sys.argv[1:]
    version = int(num)
    contract = policy(version)
    if mode == "verify" and not params:
        verify(version)
    elif mode == "seal" and len(params) == 1 and not released(version):
        confirm_sources(params[0])
        print(
            json.dumps(
                dict(
                    id=contract["id"],
                    scope="offline-project",
                    version=version,
                    implementation=params[0],
                    worker=WORKER,
                    contract=CONTRACTS[version],
                    environment=gate.environment(WORKER, DEPS),
                ),
                indent=2,
            )
        )
    elif mode == "run" and len(params) == 3:
        run(version, params[0], params[1], Path(params[2]))
    elif mode == "child" and len(params) == 4:
        out = gate.launch(**binding(version, params[0], params[1]))
        sys.stdout.buffer.write(encode(out))
    else:
        raise gate.Rejected("unexpected arguments")
