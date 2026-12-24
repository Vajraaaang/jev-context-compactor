"""Pin independent live-study source trees and replay only their sanitized numeric records."""

import hashlib
import io
import json
import sys
import tarfile
import tempfile
from pathlib import Path

from ..provenance import DATA, _offline, digest, git, source_files
from .analysis import latency
from .journal import check, sha

# Implementation reviewed before dispatch, then the first record-bearing revision.
PINS = {
    8: ("0ae5bdedea85731413912a5f91b90dd91c2b5329", "7cbd8fa45ca61c340366f26020e295566955c7fc"),
    14: ("0cd3bd82d885ee40c314f08ce2d923220d283d29", "7cc890ec870070ce7cd0634bf387e56009b412bb"),
    15: ("ec0c4227af033616e8fbe94c5bec30847b88df2b", "4bd82af69b577be2d45f9931503ecc103146339d"),
    16: ("9767592f83ec059984b91c96cafaa4a7865b2f67", "4b236657482dae96ed341590d6e3e7b6f07d9e8f"),
    17: ("9305195290b3a9ec2260fb9a3f5abe7abb47c597", "9caed712cb6fb2a8c24e96b905e9f447ffbb50f7"),
    18: ("c88f35a30c58b95e137949b3bb7f13775892a085", "e3f29e21b3a639c35ef634eaf10bc12ea0827853"),
    19: ("39d0a7a835f7c7ebca0e58d550291afaa9394b48", "5f2853bcc61a89b3e445b600154d7c64b3bf2164"),
    20: ("bffedf61e01b091ac03969d1a4d001996c5e67e1", "dc5cce68e18a9bbc5ca41f0d0fff950b80df3d14"),
    21: ("dc5cce68e18a9bbc5ca41f0d0fff950b80df3d14", "d9397178df580a492c4a781cd16113182a8d0821"),
    23: ("be7f37c0bf4e808d6f4820847137ccd7a1ad66fd", "dee3bef35971883bebcde1abe9bff9456f75537a"),
    27: ("10a443e53af039684f97cab5c2a13dae311fcf46", "f7e25ea98e1cbb86087f586dfb87aed568e9102c"),
    28: ("7ccdd1996722facae23f02529f740526fbdd3eb0", "2807670f745be3d64157e53ac3003e5c7c77f729"),
    29: ("ba9fc681b584e45f293e25184b4f8c1a07e99923", "9461e3f61f49bbffe82839d769185f70f0ee3a18"),
    30: ("9461e3f61f49bbffe82839d769185f70f0ee3a18", "7533825428032dbeeb4e6506058192ce83dd6b20"),
}

V8_RUNTIME = "d8a5503d2c20e7f59cf8f3f6e3c4dd062c68d700"
PROFILE = "aa357f0181699562ff12be4b8fcb42e2730377fb"
ANALYSIS = {
    8: ("execution.v8_results",),
    15: ("execution.precision",),
    16: ("execution.v16_results",),
    17: ("execution.v17_results",),
    18: ("execution.v18_results",),
    19: ("execution.v19_results",),
    20: ("execution.actions", "v20"),
    21: ("execution.actions", "v21"),
    23: ("execution.routes", "v23"),
    27: ("execution.v27_results",),
    28: ("execution.v28_results",),
    29: ("execution.transfer", "v29"),
    30: ("execution.transfer", "v30"),
}
EXTRA = (
    ("59b2b6f5e28192957351b9bca740143843dd8940", "controls.prefix", "jev-v22.1-analysis.json"),
    ("33b2f47a0c01dc3cb2545e1a1a3958a8d43f2780", "execution.quantization", "jev-v26-analysis.json"),
    ("d5f30d6dbb0b1b804b6ef48a704fd1d16567e820", "execution.veto", "jev-v31-analysis.json"),
    ("55196f160ca0b722811fbd5efef22901a6567df3", "execution.minimum", "jev-v35-analysis.json"),
    ("7062e6eda26e05a1d90c9b10642a8f2b64c2fcf1", "execution.alignment", "jev-v36-analysis.json"),
)


def archive(rev, paths, *, all_files=False):
    raw = git("archive", rev, *paths)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as tree:
        for member in tree:
            if not member.isfile():
                continue
            name = member.name
            if all_files or name.endswith((".py", ".json", ".tsv")) or name == "uv.lock":
                files[name] = tree.extractfile(member).read()
    return files


def tree(rev):
    return archive(
        rev, ["src", "research", "pilot/replay.py", "pilot/fixture_plan.py", "evidence", "uv.lock"]
    )


def original():
    inputs = archive(
        V8_RUNTIME,
        [
            "src",
            "research/controls",
            "research/ablation.py",
            "research/provenance.py",
            "research/measure.py",
            "research/jev_pilot.py",
            "pilot/replay.py",
            "pilot/fixture_plan.py",
            "evidence/jev-pilot-v8-plan.json",
            "evidence/offline-v2-plan.json",
            "evidence/offline-v3-plan.json",
            "uv.lock",
        ],
        all_files=True,
    )
    inputs.update(
        archive(PINS[8][0], ["research/execution", "evidence/jev-pilot-v8.json"], all_files=True)
    )
    return inputs


def fingerprint(files):
    return sha(
        b"".join(
            name.encode() + b"\0" + hashlib.sha256(files[name]).digest()
            for name in sorted(files, key=Path)
        )
    )


def proof(directory, files, command, expected):
    root = Path(directory)
    for name, raw in files.items():
        path = root / name
        check(path.resolve().is_relative_to(root.resolve()), "archive traversal")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    module = command[0] if command[0].startswith("examples.") else f"research.{command[0]}"
    actual = _offline(root, module, *command[1:])
    check(actual == (DATA / expected).read_bytes(), f"replay mismatch: {expected}")
    print("measured replay", expected)


def portable_sums(files, version):
    """On 3.11 only, reproduce the compensated float sums of the measurement interpreter."""
    if sys.version_info >= (3, 12):
        return
    if version in (15, 17):
        name = "research/execution/precision.py"
        expressions = (b"sum(vector)", b"sum(n * v for n, v in enumerate(vector))")
    elif version in (20, 21, 22):
        name = "research/ablation.py"
        expressions = (b"sum(\n            idf[t]",)
    else:
        return
    for expr in expressions:
        check(files[name].count(expr) == 1)
        files[name] = files[name].replace(expr, b"math.f" + expr)
    print("Python 3.11 compatibility: math.fsum in", name)


def profile():
    """Recompute timing statistics without substituting a new machine's performance."""
    name = "jev-v19-profile.json"
    raw = (DATA / name).read_bytes()
    check(raw == git("show", f"{PINS[18][1]}:evidence/{name}"))
    data = json.loads(raw)
    check(data["library"] == digest(source_files(PROFILE)))
    check(data["script"] == sha(git("show", f"{PROFILE}:research/execution/profile_costs.py")))
    check(data["protocol"] == sha(git("show", f"{PROFILE}:evidence/jev-v19-profile-plan.json")))
    check(data["requests_sent"] == 0 and len(data["times_ns"]) == 179)
    for label, values in zip(data["fields"], zip(*data["times_ns"], strict=True), strict=True):
        check(latency(values) == data["summary"][label])
    print("profile inputs and statistics verified", name)


def host_profiles():
    """Verify the original worker code and re-evaluate every measured retention rule."""
    from . import compare_host as driver
    from .host_cost import summarize

    def original(rev, name):
        data = (DATA / name).read_bytes()
        check(data == git("show", f"{rev}:evidence/{name}"))
        return json.loads(data)

    def source(rev, file):
        return sha(git("show", f"{rev}:research/execution/{file}.py"))

    raw = original("004807ec78f581c6b7148e848a4aceee3a87e9a7", "jev-v32.1-profile.json")
    worker = "1fdd00fd9407a5ca565d78cf223bb7535adb4a5d"
    check(raw["summary"] == summarize(raw["runs"]))
    check(raw["runs"][0]["library"] == digest(source_files(worker)))
    check(raw["runs"][0]["script"] == source(worker, "host_cost"))
    attribution = original("1d6adbb4a4d6b668716347a28cb0b2353b2b611d", "jev-v33-attribution.json")
    check(attribution["script"] == source("fe2fa9b4ed754345d36b55ed6603e0782d35cc0e", "call_floor"))
    check(attribution["protocol"] == sha((DATA / "jev-v33-plan.json").read_bytes()))
    costs = {
        k.split(":")[-1]: v["cumulative_ns"]
        for k, v in attribution["wall"]["buckets"].items()
        if k.startswith("engine.py:")
    }
    check(
        attribution["fraction"] == costs["_alternatives"] / costs["plan"] >= 0.20
        and attribution["advance"]
    )
    for version, program, revision in (
        (
            "33.1",
            "c79d856b3cd550d10728834380409b1d9298842e",
            "ef75eb995174ce34c2cd89717abe946b916b181f",
        ),
        (
            "34",
            "e7ea8e62c2acf788931c69dd6af2fa41a0d3bf28",
            "ccd6ee3598a8cee692695dd58d614ccc81955480",
        ),
    ):
        r = original(revision, f"jev-v{version}-profile.json")
        protocol = (DATA / f"jev-v{version}-plan.json").read_bytes()
        spec = json.loads(protocol)
        check(r["driver"] == source(program, "compare_host") and r["protocol"] == sha(protocol))
        pair = (spec["base"], spec.get("candidate", driver.BOUND))
        check(set(pair) == set(r["versions"]))
        for rev in pair:
            item = r["versions"][rev]
            check(item["revision"] == rev and item["library"] == digest(source_files(rev)))
            check(item["driver"] == source(rev, "host_cost"))
        for i, row in enumerate(r["runs"]):
            rev = pair[(i // 2 + i) % 2]
            check(
                row["library"] == r["versions"][rev]["library"]
                and row["script"] == r["versions"][rev]["driver"]
            )
            check(row["pressure"]["peak_pending"] == 256 and row["pressure"]["callbacks"] == 4)
            check(row["protocol"] == raw["runs"][0]["protocol"])
        check(driver.comparison(r["runs"], version) == r["comparison"])
    print("verified V32.1, V33, V33.1 and V34 measurements and gates")


def verify():
    profile()
    host_profiles()
    for version, (rev, stored) in PINS.items():
        name = f"evidence/jev-v{version}-measured.json"
        raw = git("show", f"{stored}:{name}")
        check(raw == (DATA.parent / name).read_bytes(), f"changed measurement V{version}")
        record = json.loads(raw)
        check(record["implementation"] == rev)
        files = original() if version == 8 else tree(rev)
        check(fingerprint(files) == record["tree"], f"source fingerprint mismatch V{version}")
        if version == 8:
            check(record["runtime"] == V8_RUNTIME)
        else:
            source = {
                Path(k).name: v
                for k, v in files.items()
                if k.startswith("src/jev_compactor/") and k.endswith(".py")
            }
            check(record["library"] == digest(dict(sorted(source.items()))))
        portable_sums(files, version)
        if version != 8:
            manifest = f"evidence/jev-v{version}-manifest.json"
            check(sha(files[manifest]) == record["definition"]["manifest"])
        files[name] = raw
        if version not in ANALYSIS:
            print("source verified", version)
            continue
        expected = (
            "jev-precision-analysis.json" if version == 15 else f"jev-v{version}-analysis.json"
        )
        with tempfile.TemporaryDirectory() as tmp:
            proof(tmp, files, ANALYSIS[version], expected)
    for rev, module, expected in EXTRA:
        files = tree(rev)
        if module == "controls.prefix":
            portable_sums(files, 22)
        with tempfile.TemporaryDirectory() as tmp:
            proof(tmp, files, (module,), expected)
    check(
        _offline(DATA.parent, "research.execution.audit")
        == (DATA / "jev-live-summary.json").read_bytes(),
        "measurement charges changed",
    )


if __name__ == "__main__":
    verify()
