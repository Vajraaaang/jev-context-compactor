"""Fresh offline V33.1 timings from two exact Git revisions. Never replace the recorded profile."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ..provenance import DATA, digest, source_files
from .call_floor import compare
from .journal import check, sha
from .proof import archive

PROTOCOL = DATA / "jev-v33.1-plan.json"
BASE = json.loads(PROTOCOL.read_bytes())["base"]
CANDIDATE = json.loads(PROTOCOL.read_bytes())["candidate"]


def prepare(root, rev):
    files = archive(
        rev,
        [
            "src",
            "research",
            "evidence",
            "pilot/replay.py",
            "pilot/fixture_plan.py",
            "tests/guard",
            "uv.lock",
        ],
    )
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


def guarded(root, *args):
    worker = subprocess.run(
        [sys.executable, "-P", *args],
        cwd=root,
        timeout=180,
        capture_output=True,
        env=dict(
            HOME=str(root.parent),
            PATH="/usr/bin:/bin",
            PYTHONNOUSERSITE="1",
            PYTHONPATH=os.pathsep.join(map(str, (root / "tests/guard", root / "src", root))),
        ),
    )
    if worker.returncode:
        raise RuntimeError(worker.stderr.decode(errors="replace")[-1200:])
    check(worker.stderr == b"offline guard active\n")
    return worker.stdout


def main(dest):
    dest.mkdir(mode=0o700, exist_ok=False)
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        versions = {k: prepare(home / k, k) for k in (BASE, CANDIDATE)}
        check(versions[BASE]["driver"] == versions[CANDIDATE]["driver"])
        for revision in versions:
            check(
                not guarded(
                    home / revision,
                    "-c",
                    "from research.execution.host_cost import inputs, v29; inputs(); v29.prepare()",
                )
            )
        for pair in range(6):
            for revision in list(versions)[:: 1 if pair % 2 == 0 else -1]:
                root = home / revision
                print("pair", pair + 1, revision, flush=True)
                raw = guarded(root, "-m", "research.execution.host_cost", str(pair % 3))
                sample = json.loads(raw)
                check(
                    sample["library"] == versions[revision]["library"]
                    and sample["script"] == versions[revision]["driver"]
                )
                (dest / f"{len(runs):02d}.json").write_bytes(raw)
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
