"""Offline snapshot runner. One guarded process per cell, no account or model interface."""

import io
import json
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
from hashlib import sha256
from pathlib import Path

from research.provenance import ROOT, git
from research.v05.cases import ARMS, BASE, FAMILIES, TREE

DESIGN = "b77d661e1ffe2f1ee5fd95038d6fb30d84caca19"
INITIAL = "7d59e3b8b8a2dc302d943dfdd154c74af24816a4"
CANDIDATE = "a1e57b7b717dca65659fa6198084167dfdf9c118"
EQUAL = "e8be012782326a4152c5d2834fedf963f1fe8b71"
FIXED = (
    "research/V05-PLAN.md",
    "research/v05/cases.py",
    "research/v05/paired.py",
    "tests/test_v05_regressions.py",
)


def check(ok, message="worker or source identity mismatch"):
    if not ok:
        raise ValueError(message)


def sha(data):
    return sha256(data).hexdigest()


def tree(revision):
    return git("rev-parse", revision + "^{tree}").decode().strip()


def materialize(dest, revision):
    check(revision in (BASE, CANDIDATE, EQUAL))
    allowed = [
        "src",
        "research",
        "evidence",
        "examples",
        "pilot",
        "tests/guard",
        "uv.lock",
        "pyproject.toml",
    ]
    raw = git("archive", revision, *allowed)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for member in archive:
            if not member.isfile():
                continue
            path = dest / member.name
            check(path.resolve().is_relative_to(dest) and path.is_absolute())
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.extractfile(member).read())
    for name in FIXED:
        frozen = git("show", f"{DESIGN}:{name}")
        check((ROOT / name).read_bytes() == frozen)
        if name.startswith("research/v05/"):
            path = dest / name
            if revision == BASE:
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(frozen)
            else:
                check(path.read_bytes() == frozen)
    check(
        (dest / "research/offline.sb").read_bytes() == (ROOT / "research/offline.sb").read_bytes()
    )
    check(
        (dest / "tests/guard/sitecustomize.py").read_bytes()
        == (ROOT / "tests/guard/sitecustomize.py").read_bytes()
    )
    return {p.name: sha(p.read_bytes()) for p in sorted((dest / "src/jev_compactor").glob("*.py"))}


def launch(root, scratch, module, *args):
    scratch.mkdir(mode=0o700)
    py = os.pathsep.join(str(path) for path in (root / "tests/guard", root / "src", root))
    proc = subprocess.run(
        [sys.executable, "-B", "-P", "-m", "research.v05." + module, *args],
        cwd=scratch,
        capture_output=True,
        timeout=1200,
        env=dict(
            PATH="/usr/bin:/bin",
            HOME=str(scratch),
            TMPDIR=str(scratch),
            PYTHONPATH=py,
            PYTHONHASHSEED="0",
            PYTHONNOUSERSITE="1",
            UV_OFFLINE="1",
            PIP_NO_INDEX="1",
        ),
    )
    if proc.stderr != b"offline guard active\n" or proc.returncode:
        print(proc.stderr.decode()[-2400:], file=sys.stderr)
        raise RuntimeError(f"offline child stopped: {module} {args}")
    check(len(proc.stdout) < 12 * 1024**2)
    data = json.loads(proc.stdout)
    check(0 < data["peak_bytes"] < 2**31)
    return data


def save(folder, key, data):
    payload = (
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()
    with (folder / f"{key}.json").open("xb") as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    print(key, sha(payload), len(data.get("rows", [])), flush=True)


def collect(folder, mode):
    check(sys.platform == "darwin" and os.environ.get("UV_OFFLINE") == "1")
    check(mode in ("paired", "services") and tree(BASE) == TREE)
    check(folder == folder.resolve() and not folder.is_relative_to(ROOT))
    folder.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        roots = {"v04": home / "v04", "v05": home / "v05"}
        fingerprints = {
            key: materialize(root, BASE if key == "v04" else CANDIDATE)
            for key, root in roots.items()
        }
        save(
            folder,
            "environment",
            dict(
                base=BASE,
                base_tree=TREE,
                candidate=CANDIDATE,
                candidate_tree=tree(CANDIDATE),
                freeze=DESIGN,
                freeze_tree=tree(DESIGN),
                runtime=fingerprints,
                python=sys.version,
                platform=platform.platform(),
                executable=sha(Path(sys.executable).read_bytes()),
                runner=sha(Path(__file__).read_bytes()),
                lock=sha((roots["v05"] / "uv.lock").read_bytes()),
                sandbox=sha((ROOT / "research/offline.sb").read_bytes()),
                guard=sha((ROOT / "tests/guard/sitecustomize.py").read_bytes()),
            ),
        )
        if mode == "paired":
            for i, family in enumerate(FAMILIES):
                for arm in ARMS[i:] + ARMS[:i]:
                    key = family + "-" + arm
                    name = "v04" if arm == "v04" else "v05"
                    cell = launch(roots[name], home / key, "paired", arm, family)
                    check(cell.pop("runtime") == fingerprints[name])
                    check(cell["family"] == family and cell["arm"] == arm)
                    save(folder, key, cell)
        else:
            from research.v05.services import JOBS

            script = (ROOT / "research/v05/services.py").read_bytes()
            for root in roots.values():
                (root / "research/v05/services.py").write_bytes(script)
            for name, job in JOBS:
                key = job + "-" + name
                result = launch(roots[name], home / key, "services", name, job)
                check(result.pop("runtime") == fingerprints[name])
                save(folder, key, result)


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2])
