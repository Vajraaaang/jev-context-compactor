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


LEGACY = "65f850fd83060072dee28e33435fd8a0ae01355c"
V6 = "31885f91a87f4176c5c00dc241a95bc66e288cca7b1552625f02c5ab5c816e94"


def legacy(name):
    return json.loads((DATA / "integrity.json").read_bytes())["sha256"][name].removeprefix(
        "sha256:"
    )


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
        paths.extend((ROOT / folder).rglob("*.py"))
        paths.extend((ROOT / folder).rglob("*.md"))
    return {
        p.relative_to(ROOT).as_posix(): "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
        if p.is_file() and p.name != "jev-integrity.json" and not p.name.startswith(".")
    }


def replay():
    """Execute only pinned project code, without SDKs, model calls or network."""
    for revision, module, expected, library in (
        (PLAN["base"], "ablation", "local-quality-v2.json", PLAN["base_library_sha256"]),
        ("23c515060bd4e92e80b66e31663dd69e2894650c", "challenge", "local-quality-v3.json", V3),
        ("42909af75d63cc31a49703579ac0585782967588", "boundaries", "local-boundaries-v4.json", V3),
        (
            "124d0c275ba6f4e97afffa529dfbcd9e31aaa168",
            "jev_only",
            "jev-only-v7.json",
            "65aad5172e5c4a05b0d7b964420984c2d02ecc3b5014840f7aef274d2a801058",
        ),
        (
            "d8a5503d2c20e7f59cf8f3f6e3c4dd062c68d700",
            "jev_pilot",
            "jev-pilot-v8.json",
            "fbfd5e6a38aece45f58366e59781fb2e0d73339d5dfcd99b3f49d720c2db3449",
        ),
        (
            "e332860cc3371c2d7e00e949646cc47aea0c9b78",
            "preflight",
            "jev-preflight-v9.json",
            "f48b46b7390019ebcfb056e8b183f51c70cfedc1d193ae003de114a11e78aaa8",
        ),
    ):
        if digest(source_files(revision)) != library:
            raise ValueError("unexpected historical implementation")
        archive = git(
            "archive",
            revision,
            "src",
            "research",
            "evidence",
            "pilot/replay.py",
            "pilot/fixture_plan.py",
            "uv.lock",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with tarfile.open(fileobj=io.BytesIO(archive)) as tree:
                for entry in tree:
                    if entry.isfile() and (
                        entry.name.endswith((".py", ".json")) or entry.name == "uv.lock"
                    ):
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
    if (DATA / "integrity.json").read_bytes() != git("show", f"{LEGACY}:evidence/integrity.json"):
        raise ValueError("historical manifest changed")
    frozen = data["sha256"]
    current = json.loads((DATA / "jev-integrity.json").read_bytes())
    if current["sha256"] != inventory():
        raise ValueError("Jev release inventory changed")
    for path, expected in frozen.items():
        if path.startswith("evidence/") and current["sha256"].get(path) != expected:
            raise ValueError(f"historical evidence changed: {path}")
    for item in data["studies"]:
        revision = item["implementation"]
        if digest(source_files(revision)) != item["library_sha256"]:
            raise ValueError("recorded library revision differs")
        for name in item["sources"]:
            if (
                "sha256:" + hashlib.sha256(git("show", f"{revision}:{name}")).hexdigest()
                != frozen[name]
            ):
                raise ValueError(f"measured source changed: {name}")
        print(item["id"], revision)


if __name__ == "__main__":
    print("v2", PLAN["base"], digest(reference()))
    verify()
    replay()
