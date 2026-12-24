"""Fresh offline V33 timings from two exact Git revisions. Never replace the recorded profile."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ..provenance import digest, source_files
from .call_floor import PROTOCOL, compare
from .journal import check, sha
from .proof import archive

BASE = json.loads(PROTOCOL.read_bytes())["base"]
CANDIDATE = "b5c6294fd4c78e3e8e57cd5ccaca8b8a7878db40"


def prepare(root, rev):
    files = archive(rev, ["src", "research", "evidence", "tests/guard", "uv.lock"])
    for name, raw in files.items():
        path = root / name
        check(path.resolve().is_relative_to(root.resolve()))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    return dict(
        revision=rev,
        library=digest(source_files(rev)),
        driver=sha(files["research/execution/host_cost.py"]),
    )


def main(dest):
    dest.mkdir(mode=0o700, exist_ok=False)
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        versions = {k: prepare(home / k, k) for k in (BASE, CANDIDATE)}
        check(versions[BASE]["driver"] == versions[CANDIDATE]["driver"])
        for pair in range(6):
            for revision in list(versions)[:: 1 if pair % 2 == 0 else -1]:
                root = home / revision
                print("pair", pair + 1, revision, flush=True)
                worker = subprocess.run(
                    [sys.executable, "-P", "-m", "research.execution.host_cost", str(pair % 3)],
                    cwd=root,
                    timeout=180,
                    capture_output=True,
                    check=True,
                    env=dict(
                        HOME=tmp,
                        PATH="/usr/bin:/bin",
                        PYTHONNOUSERSITE="1",
                        PYTHONPATH=os.pathsep.join(
                            map(str, (root / "tests/guard", root / "src", root))
                        ),
                    ),
                )
                check(worker.stderr == b"offline guard active\n")
                sample = json.loads(worker.stdout)
                check(
                    sample["library"] == versions[revision]["library"]
                    and sample["script"] == versions[revision]["driver"]
                )
                (dest / f"{len(runs):02d}.json").write_bytes(worker.stdout)
                runs.append(sample)
    record = dict(
        runs=runs,
        comparison=compare(runs),
        versions=versions,
        protocol=sha(PROTOCOL.read_bytes()),
        driver=sha(Path(__file__).read_bytes()),
    )
    (dest / "profile.json").write_text(
        json.dumps(record, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("pass a new output directory outside the checkout")
    main(Path(sys.argv[1]))
