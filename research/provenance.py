"""Check source digests and replay historical diagnostics from their own Git trees."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evidence"
PLAN = json.loads((DATA / "offline-v3-plan.json").read_bytes())
V3 = "a8f12d903ef401b5dafad9a392bed4ecc7581c395387b1fd4470c71ab6375dda"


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


def inventory():
    paths = [
        *DATA.glob("*.svg"),
        *DATA.glob("*.json"),
        *(ROOT / "research/fonts").glob("*"),
        ROOT / "uv.lock",
        ROOT / "pyproject.toml",
        *ROOT.glob("*.md"),
    ]
    for folder in ("src/jev_compactor", "research", "examples", "pilot"):
        paths.extend((ROOT / folder).glob("*.py"))
        paths.extend((ROOT / folder).glob("*.md"))
    return {
        p.relative_to(ROOT).as_posix(): "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
        if p.is_file() and p.name != "integrity.json" and not p.name.startswith(".")
    }


def replay():
    """Execute only pinned project code, without SDKs, model calls or network."""
    for revision, module, expected in (
        ("23c515060bd4e92e80b66e31663dd69e2894650c", "challenge", "local-quality-v3.json"),
        ("42909af75d63cc31a49703579ac0585782967588", "boundaries", "local-boundaries-v4.json"),
    ):
        if digest(source_files(revision)) != V3:
            raise ValueError("unexpected historical implementation")
        archive = git(
            "archive",
            revision,
            "src",
            "research",
            "evidence",
            "pilot/replay.py",
            "pilot/fixture_plan.py",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
                for entry in tree:
                    if entry.isfile() and entry.name.endswith((".py", ".json")):
                        path = root / entry.name
                        if not path.resolve().is_relative_to(root.resolve()):
                            raise ValueError("invalid project tree")
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(tree.extractfile(entry).read())
            worker = subprocess.run(
                [sys.executable, "-P", "-m", f"research.{module}"],
                cwd=root,
                timeout=120,
                env={
                    "HOME": tmp,
                    "PYTHONPATH": os.pathsep.join(
                        map(str, (ROOT / "tests/guard", root / "src", root))
                    ),
                    "PYTHONNOUSERSITE": "1",
                    "PATH": "/usr/bin:/bin",
                },
                check=True,
                capture_output=True,
            )
            if (
                worker.stderr != b"offline guard active\n"
                or worker.stdout != (DATA / expected).read_bytes()
            ):
                raise ValueError(f"replay mismatch: {module}")
            print("byte-identical", expected)


def verify():
    data = json.loads((DATA / "integrity.json").read_bytes())
    fresh = inventory()
    if data["sha256"] != fresh:
        raise ValueError("release files changed relative to integrity.json")
    for item in data["studies"]:
        revision = item["implementation"]
        if digest(source_files(revision)) != item["library_sha256"]:
            raise ValueError("recorded library revision differs")
        for name in item["sources"]:
            if (
                "sha256:" + hashlib.sha256(git("show", f"{revision}:{name}")).hexdigest()
                != fresh[name]
            ):
                raise ValueError(f"measured source changed: {name}")
        print(item["id"], revision)


if __name__ == "__main__":
    print("v2", PLAN["base"], digest(reference()))
    verify()
    replay()
