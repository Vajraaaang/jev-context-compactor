"""Check historical source digests against Git objects, without imports or network."""

import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence"
PLAN = json.loads((DATA / "offline-v3-plan.json").read_bytes())


def git(*args):
    return subprocess.check_output(
        ["git", *args],
        cwd=ROOT,
        env={"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "GIT_NO_LAZY_FETCH": "1"},
        timeout=15,
    )


def source_files(revision):
    directory = "src/jev_compactor"
    files = git("ls-tree", "--name-only", f"{revision}:{directory}").decode().splitlines()
    return {
        name: git("show", f"{revision}:{directory}/{name}")
        for name in sorted(files)
        if name.endswith(".py") and Path(name).name == name
    }


def digest(files):
    return hashlib.sha256(b"".join(k.encode() + b"\0" + v for k, v in files.items())).hexdigest()


def reference():
    files = source_files(PLAN["base"])
    observed = digest(files)
    for record in ("local-systems-v2", "local-growth-v2"):
        data = json.loads((DATA / f"{record}.json").read_bytes())
        if observed != data["library_sha256"] or observed != PLAN["base_library_sha256"]:
            raise ValueError("v2 measurements do not match their source revision")
    return files


if __name__ == "__main__":
    print("v2", PLAN["base"], digest(reference()))
