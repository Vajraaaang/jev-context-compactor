"""Check source digests and replay historical diagnostics from their own Git trees."""

import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import tomllib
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
        ROOT / "research/offline.sb",
        ROOT / "research/review.html",
        ROOT / "research/v05/economics.html",
        ROOT / "src/jev_compactor/py.typed",
        ROOT / ".github/workflows/ci.yml",
        ROOT / "LICENSE",
        ROOT / "NOTICE",
        *ROOT.glob("*.md"),
    ]
    for folder in ("src/jev_compactor", "research", "examples", "pilot", "tests"):
        paths.extend((ROOT / folder).rglob("*.py"))
        paths.extend((ROOT / folder).rglob("*.md"))
        paths.extend((ROOT / folder).rglob("*.tsv"))
    return {
        p.relative_to(ROOT).as_posix(): "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(paths)
        if p.is_file() and p.name != "jev-integrity.json" and not p.name.startswith(".")
    }


REPLAYS = (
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
    (
        "3c46b5255fe699afd782a60aa354a72d919f63f5",
        "page_pairs",
        "jev-pages-v12.json",
        "4f067b6d13428a4fa5b06357b6141b4c5b2b99e2dade0a76030a8a2edd25b7bc",
    ),
    (
        "7193399f6a1da8680c001e7e6475f9d82e841d6a",
        "batch_cost",
        "jev-batches-v13.json",
        "4f067b6d13428a4fa5b06357b6141b4c5b2b99e2dade0a76030a8a2edd25b7bc",
    ),
)

# Record-producing code, then the commit which checked in its immutable output.
STUDIES = {
    "jev-only-v7.json": (
        "124d0c275ba6f4e97afffa529dfbcd9e31aaa168",
        "d8a5503d2c20e7f59cf8f3f6e3c4dd062c68d700",
    ),
    "jev-pilot-v8.json": (
        "d8a5503d2c20e7f59cf8f3f6e3c4dd062c68d700",
        "06664e3ca80b64c9a9ede75b524bd47c0ab9d219",
    ),
    "jev-preflight-v9.json": (
        "e332860cc3371c2d7e00e949646cc47aea0c9b78",
        "8e58c0b07878b9b38402d27e0aaf6847f5397758",
    ),
    "jev-planning-v10.2.json": (
        "c046c08b6d174e98541f0963ed6df687c3907ce0",
        "1511f4c9893ae6cdd37b54d8a28c6675e9251492",
    ),
    "jev-workflows-v11.json": (
        "f27db6f205ab08dd255ebc95f50c11d3315ec361",
        "1511f4c9893ae6cdd37b54d8a28c6675e9251492",
    ),
    "jev-pages-v12.json": (
        "3c46b5255fe699afd782a60aa354a72d919f63f5",
        "a51f0c23a5296aa6b75fe63b8076568303c75d7d",
    ),
    "jev-batches-v13.json": (
        "7193399f6a1da8680c001e7e6475f9d82e841d6a",
        "07f72c10cbb3e5e3537b0c04e9a7aba5906574c5",
    ),
}


def studies():
    result = {}
    for name, (implementation, recorded) in STUDIES.items():
        record = (DATA / name).read_bytes()
        if record != git("show", f"{recorded}:evidence/{name}"):
            raise ValueError(f"changed study record: {name}")
        data = json.loads(record)
        library = digest(source_files(implementation))
        if "library" in data and library != data["library"]:
            raise ValueError(f"unexpected library: {name}")
        if "versions" in data:
            if data["driver"] != implementation or data["libraries"] != {
                k: digest(source_files(v)) for k, v in data["versions"].items()
            }:
                raise ValueError("CPU implementation mismatch")
            for path, key in (
                ("research/planning.py", "script"),
                ("uv.lock", "lock"),
                ("evidence/jev-planning-v10.2-plan.json", "protocol"),
            ):
                if hashlib.sha256(git("show", f"{implementation}:{path}")).hexdigest() != data[key]:
                    raise ValueError("CPU driver inputs changed")
        result[name] = dict(implementation=implementation, recorded=recorded, library=library)
    return result


def _offline(root, module, *arguments):
    with tempfile.TemporaryDirectory() as home:
        worker = subprocess.run(
            [sys.executable, "-P", "-m", module, *arguments],
            cwd=root,
            timeout=120,
            env={
                "HOME": home,
                "PYTHONPATH": os.pathsep.join(map(str, (ROOT / "tests/guard", root / "src", root))),
                "PYTHONNOUSERSITE": "1",
                "PATH": "/usr/bin:/bin",
            },
            check=True,
            capture_output=True,
        )
        if worker.stderr != b"offline guard active\n":
            raise ValueError(f"missing offline guard or unexpected stderr: {module}")
        return worker.stdout


def replay():
    """Execute only pinned project code, without SDKs, model calls or network."""
    for revision, module, expected, library in REPLAYS:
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
            if _offline(root, f"research.{module}") != (DATA / expected).read_bytes():
                raise ValueError(f"replay mismatch: {module}")
            print("byte-identical", expected)


def compatibility():
    """Compare current behavior separately, preserving both true code identities."""
    from .legacy import adapter_digest
    from .measure import fingerprint

    for module, name, key in (
        ("ablation", "local-quality-v2.json", "analysis_sha256"),
        ("jev_only", "jev-only-v7.json", "library"),
        ("jev_pilot", "jev-pilot-v8.json", "library"),
        ("preflight", "jev-preflight-v9.json", "library"),
        ("page_pairs", "jev-pages-v12.json", "library"),
        ("batch_cost", "jev-batches-v13.json", "library"),
    ):
        original = json.loads((DATA / name).read_bytes())
        fresh = json.loads(_offline(ROOT, f"research.{module}"))
        current = (
            fingerprint()
            if key == "library"
            else hashlib.sha256((ROOT / "research/ablation.py").read_bytes()).hexdigest()
        )
        expected = {**original, key: current}
        if key == "library":
            path = f"research/{module}.py"
            historical = git("show", f"{STUDIES[name][0]}:{path}")
            if hashlib.sha256(historical).hexdigest() != original["script"]:
                raise ValueError(f"historical driver mismatch: {module}")
            expected["script"] = adapter_digest(ROOT / path, original["script"])
            print("archived driver", original["script"], "adapter", expected["script"])
        if "lock" in original:
            # The release number changed. Require every dependency byte to stay identical.
            old_lock = git("show", f"{STUDIES[name][0]}:uv.lock")
            new_lock = (ROOT / "uv.lock").read_bytes()
            prior = b'name = "jev-context-compactor"\nversion = "0.4.0.dev0"'
            version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf8"))[
                "project"
            ]["version"]
            updated = f'name = "jev-context-compactor"\nversion = "{version}"'.encode()
            if (
                original["lock"] != hashlib.sha256(old_lock).hexdigest()
                or old_lock.count(prior) != 1
                or old_lock.replace(prior, updated) != new_lock
            ):
                raise ValueError(f"unexpected lockfile difference: {module}")
            expected["lock"] = hashlib.sha256(new_lock).hexdigest()
        if fresh != expected:
            raise ValueError(f"current behavior differs: {module}")
        print("offline replay outputs match", name, key, current)

    recorded = json.loads((DATA / "jev-workflows-v11.json").read_bytes())
    for module in ("debugging", "incident", "researcher", "support"):
        if json.loads(_offline(ROOT, f"examples.{module}")) != recorded[module]:
            raise ValueError(f"workflow drift: {module}")
        print("workflow matches", module)


def verify():
    data = json.loads((DATA / "integrity.json").read_bytes())
    if (DATA / "integrity.json").read_bytes() != git("show", f"{LEGACY}:evidence/integrity.json"):
        raise ValueError("historical manifest changed")
    frozen = data["sha256"]
    current = json.loads((DATA / "jev-integrity.json").read_bytes())
    if current["studies"] != studies() or current["sha256"] != inventory():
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
    compatibility()
    from .execution.proof import verify as verify_measurements

    verify_measurements()

    from .execution.recheck import verify as verify_follow_up

    verify_follow_up()

    from .execution.agent_proof import verify as verify_agent_studies

    verify_agent_studies()
    from .correction.proof import verify as verify_architecture

    verify_architecture()
