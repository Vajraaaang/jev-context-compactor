"""Fresh offline V33.1 and V34 timings. Never replace the recorded profiles."""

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

BOUND = "96b28113085fad31cdddff491e4dbd13f750fbd9"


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


def comparison(runs, version):
    result = compare(runs)
    if version == "33.1":
        return result
    check(version == "34")
    gains = sum(r["cold"] < 1 for r in result["paired"])
    scores = result["median"]
    return dict(
        paired=result["paired"],
        median=scores,
        improved=gains,
        retain=gains >= 5
        and scores["cold"] <= 0.97
        and all(
            scores[k] <= 1.05
            for k in ("pinned", "repeat", "warm", "growth", "joint", "split", "rss")
        ),
    )


def main(dest, version):
    check(version in ("33.1", "34"))
    protocol = DATA / f"jev-v{version}-plan.json"
    definition = json.loads(protocol.read_bytes())
    base = definition["base"]
    candidate = definition["candidate"] if version == "33.1" else BOUND
    dest.mkdir(mode=0o700, exist_ok=False)
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        versions = {k: prepare(home / k, k) for k in (base, candidate)}
        check(versions[base]["driver"] == versions[candidate]["driver"])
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
        comparison=comparison(runs, version),
        versions=versions,
        protocol=sha(protocol.read_bytes()),
        driver=sha(Path(__file__).read_bytes()),
    )
    (dest / "profile.json").write_text(
        json.dumps(record, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("pass 33.1 or 34, then a new directory outside the checkout")
    main(Path(sys.argv[2]), sys.argv[1])
