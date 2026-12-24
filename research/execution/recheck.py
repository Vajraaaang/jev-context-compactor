"""Verify the independent phase against committed source and sanitized outcomes only."""

import json
import tempfile

from ..provenance import DATA, _offline, digest, git, source_files
from ..qualification.audit import summary
from . import audit, cold, proof, residency, scale, scale_compare
from .journal import check, sha

LIVE = {
    37: (
        "fbf911380cd62abbeabc8cf6482cb8039078b8a7",
        "49c2a04ef6f8d69f6b0901fa680667d47984c1ff",
        ("execution.linked_results", "v37"),
    ),
    38: (
        "49c2a04ef6f8d69f6b0901fa680667d47984c1ff",
        "c024c3c6d030ac5a097c7b8ae9cda3de1ce7ae1f",
        ("execution.linked_results", "v38"),
    ),
    39: (
        "c9dd72ff1c1842df7490656be3be8a8786765c65",
        "fdb99088158c848b18d0fa7e8f6fc52a18bf0420",
        ("execution.v39_results",),
    ),
    40: (
        "b70580985d158e85f9dea243a63cdf97e3522f81",
        "ca7551da1d2631d2fb2eab71d5ae85112642085d",
        ("execution.v40_results",),
    ),
    44: (
        "8e3e35022231a9848e5b371460c77bff9340ffaf",
        "6e6b021576926df318c5c5a5c1ddd5d9ad3bcb74",
        ("execution.v44_results",),
    ),
    45: (
        "3c038f2518d4fa836dfd590a2bd17d5e9b4ec498",
        "166b7563b32535177035c2c72616197370c12f6c",
        ("execution.bundle_results", "v45"),
    ),
    46: (
        "166b7563b32535177035c2c72616197370c12f6c",
        "541a63f8050024524c5272ea15a83495727a2fc0",
        ("execution.bundle_results", "v46"),
    ),
}

STATIC_REV = "9271f6c96b2f7abe9d3549bf37467343a56e6127"
STATIC_RECORD = "197090e29b126795dd5406c860d0b5b6f7468777"
PACKER = "07d087516061a501070813833a3bfdd1da9bed05"
TIMED = {
    42: (
        "85e054499b783a260c16771d81e2a04f42611ebe",
        "8ab7292fb1f990b8d21625b452dbe79039aacb98",
        "scale",
    ),
    43: (
        "f97c60d5e9cf9ef30c12670e129fd2ca5b23e265",
        "f32051eb6f8e1ed957330a2118bf60de77c211c6",
        "scale_compare",
    ),
    47: (
        "9497072d79160ddf67a141c3f5e8c1f49884995e",
        "bb281dbac01e38b6b001a072a14d64519c582302",
        "residency",
    ),
}


def preserved(rev, name):
    raw = git("show", f"{rev}:evidence/{name}")
    check(raw == (DATA / name).read_bytes(), f"changed original evidence {name}")
    return raw


def static():
    raw = json.loads(preserved(STATIC_RECORD, "bfcl-q1.json"))
    design = preserved(STATIC_REV, "bfcl-q1-plan.json")
    pins = json.loads(design)
    allowed = preserved(STATIC_REV, "bfcl-q1-allow.json")
    check(raw["plan"] == sha(design) and raw["implementation"] == STATIC_REV)
    check(pins["worker"] == sha(git("show", f"{STATIC_REV}:research/qualification/bfcl.py")))
    check(
        pins["allow"] == sha(allowed) and set(pins["sha256"]) == set(json.loads(allowed)["objects"])
    )
    check(pins["environment"]["library"] == digest(source_files(STATIC_REV)))
    check(pins["environment"]["lock"] == sha(git("show", f"{STATIC_REV}:uv.lock")))
    check(summary(raw) == json.loads(_offline(DATA.parent, "research.qualification.audit")))
    print("BFCL Q1 numeric record verified without acquiring inputs")


def profiles():
    for v, (rev, stored, module) in TIMED.items():
        data = json.loads(preserved(stored, f"jev-v{v}-profile.json"))
        check(data["protocol"] == sha(preserved(rev, f"jev-v{v}-plan.json")))
        code = sha(git("show", f"{rev}:research/execution/{module}.py"))
        if v == 43:
            check(data["script"] == code and data["summary"] == scale_compare.compare(data["runs"]))
            versions = [digest(source_files(data[k])) for k in ("base", "candidate")]
            for i, run in enumerate(data["runs"]):
                check(run["library"] == versions[(i + i // 2) % 2] and run["requests_sent"] == 0)
        else:
            workers = data["runs" if v == 42 else "workers"]
            expected = digest(source_files(rev))
            check(all(w["library"] == expected and w["script"] == code for w in workers))
            check(data["summary"] == (scale.summary if v == 42 else residency.summarize)(workers))
        print("verified timing and engineering criteria", v)


def sealed_tree(rev):
    # These inputs were deliberately excluded from the private sending process.
    return {
        k: v
        for k, v in proof.tree(rev).items()
        if not k.startswith(("evidence/bfcl", "research/qualification/"))
    }


def final_profiles():
    program = "6fb6d79d55f7c5fb71a122fcb0b1b82f8ef69dec"
    data = json.loads(preserved("a1b2ef8e75aa2c6182f95a1e599e0f2c5250dff3", "jev-v49-profile.json"))
    check(data["script"] == sha(git("show", f"{program}:research/execution/cold.py")))
    protocol = preserved(program, "jev-v49-plan.json")
    check(sha(protocol) == data["protocol"] and data["summary"] == cold.summary(data["rows"]))
    versions = [digest(source_files(json.loads(protocol)[k])) for k in ("baseline", "candidate")]
    for i, run in enumerate(data["rows"]):
        check(run["library"] == versions[(i + i // 2) % 2])
    print("verified cold, cached and verification overhead")
    cases = preserved("3e0b5cb5da597e1347b8726d5e8e12afcd83de91", "jev-v48-replay.json")
    host = "185442d888c5fcfde82803901bef6d3114de0478"
    with tempfile.TemporaryDirectory() as tmp:
        files = proof.tree(host)
        files.update(proof.archive(host, ["examples"]))
        proof.proof(tmp, files, ("examples.orchestration",), "jev-v48-replay.json")
    check(_offline(DATA.parent, "examples.orchestration") == cases)
    current = json.loads(_offline(DATA.parent, "examples.large_history"))
    previous = json.loads((DATA / "jev-v44-analysis.json").read_bytes())["stages"][7]["coverage"]
    check(current["input_digest"] == previous["stdin"] and current["requests_sent"] == 0)
    print("verified host revocation and large-history examples")


def verify():
    static()
    profiles()
    with tempfile.TemporaryDirectory() as tmp:
        proof.proof(
            tmp,
            proof.tree("79cd1a2b2021bae8e496104c346a3a7a6b41d3e2"),
            ("execution.interpret",),
            "jev-v50-analysis.json",
        )
    final_profiles()
    check(tuple(LIVE) == audit.FOLLOW_UP)
    for version, (rev, first, command) in LIVE.items():
        files = sealed_tree(rev)
        name = f"independent-v{version}-measured.json"
        raw = preserved(first, name)
        r = json.loads(raw)
        check(r["implementation"] == rev and digest(source_files(rev)) == r["library"])
        check(proof.fingerprint(files) == r["tree"], f"wrong dispatch tree V{version}")
        check(sha(files[f"evidence/jev-v{version}-manifest.json"]) == r["definition"]["manifest"])
        files[f"evidence/{name}"] = raw
        if version == 40:
            # Only the offline stage reconstructed these snapshots.
            files.update(proof.archive(rev, ["examples"]))
        with tempfile.TemporaryDirectory() as d:
            proof.proof(d, files, command, f"jev-v{version}-analysis.json")
    files = proof.tree(PACKER)
    files.update(proof.archive(PACKER, ["examples"]))
    with tempfile.TemporaryDirectory() as d:
        proof.proof(d, files, ("execution.packing",), "jev-v41-analysis.json")
    check(
        _offline(DATA.parent, "research.execution.audit", "--cumulative")
        == (DATA / "independent-usage.json").read_bytes(),
        "physical cumulative accounting mismatch",
    )
    print("all physical charges and unresolved reservations reconciled")


if __name__ == "__main__":
    verify()
