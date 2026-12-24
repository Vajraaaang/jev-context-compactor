"""Frozen implementation and record checks. Never run a study or recreate a submission."""

import json
from hashlib import sha256
from itertools import pairwise

from ..execution.proof import archive
from ..provenance import DATA, ROOT, _offline, digest, git, source_files
from .report import check

PINS = {
    63: (
        None,
        "182741347f58e4cc47211c06ab301b7ac24d746d",
        "941445d950cf1254a118c3d7233d21b9bce9bfb9",
        "ba004a1d77bf15ef2020b1ff947c74c8ac6fb609",
    ),
    64: (
        "772788d6b49727bfc8e17ee620e7353ea9d713e8",
        "131f62c201c696bcd3839151adfa0ad13e99e0a1",
        "151e86b7b6d18c914b461eca88528d4b1a906a6c",
        "61cce8b214c548b946805ace61fd71b27bc8c723",
    ),
    65: (
        "e6153bcc3c8272b93aa7f3a334a206315ce9c43f",
        "c1db7ebc8832679f18496da05ae8708094894512",
        "73a9f87795b830423b889d15e982b92e1f0cf334",
        "edc7225ee4fecb31989b4663243eaecab4d3e7fa",
    ),
    66: (
        "e6153bcc3c8272b93aa7f3a334a206315ce9c43f",
        "c1db7ebc8832679f18496da05ae8708094894512",
        "73a9f87795b830423b889d15e982b92e1f0cf334",
        "edc7225ee4fecb31989b4663243eaecab4d3e7fa",
    ),
    67: (
        "0e7521c1185c55cb9862dd1d91d9fb9d90e27756",
        "6c80c49d6f3e8625e8384a20b11af07a871e8ff3",
        "fe804f0ef89df4c18ec1c0154afa5ddee941528e",
        "5aca1b24b7762608bcb7636ca123a6fb5e22137c",
    ),
}


def read(v, kind):
    return (DATA / f"jev-v{v}-{kind}.json").read_bytes()


def traffic():
    record = json.loads(read(67, "record"))
    saved = json.loads(read(67, "analysis"))
    turns = json.loads(read(67, "contract"))["turns"]
    data = {}
    for method in ("native", "balanced", "fill"):
        samples = [r["payload"] for r in record["jobs"] if r["job"].endswith("-0-" + method)]
        check(len(samples) == 8)
        data[method] = {
            turn: {
                k: sum(rows[i][k] for rows in samples)
                for k in ("misses", "hits", "score_local", "questions", "wire", "after")
            }
            for i, turn in enumerate(turns)
        }
        for k in data[method][turns[0]]:
            check(
                sum(row[k] for row in data[method].values()) == saved["arms"][method]["totals"][k]
            )
    return data


def _sha(value):
    return sha256(value).hexdigest()


def _preserved(path, commit):
    first = git("log", "--diff-filter=A", "-1", "--format=%H", "--", path).decode().strip()
    check(
        first == commit and (ROOT / path).read_bytes() == git("show", f"{commit}:{path}"),
        f"changed {path}",
    )


def verify():
    for v, (contract, code, plan, publication) in PINS.items():
        chain = [rev for rev in (contract, code, plan, publication) if rev]
        for older, newer in pairwise(chain):
            check(git("merge-base", older, newer).decode().strip() == older)
        for kind, rev in [
            ("contract", contract),
            ("plan", plan),
            ("record", publication if contract else None),
            ("analysis", publication),
        ]:
            if rev:
                _preserved(f"evidence/jev-v{v}-{kind}.json", rev)
        pins = json.loads(read(v, "plan"))
        check(pins["implementation"] == code)
        if v == 63:
            check(json.loads(read(63, "analysis"))["provider_requests"] == 0)
            continue
        check(pins["contract"] == _sha(read(v, "contract")))
        if v == 64:
            _preserved("research/ACCEPTANCE.md", contract)
            check(pins["criteria"] == _sha((ROOT / "research/ACCEPTANCE.md").read_bytes()))
        env = pins["environment"]
        check(env["library"] == digest(source_files(code)))
        check(env["lock"] == _sha(git("show", f"{code}:uv.lock")))
        sources = archive(
            code, ["research", "examples", "tests/guard/sitecustomize.py"], all_files=True
        )
        check(all(_sha(sources[path]) == value for path, value in env["support"].items()))
        check(env["worker"] == _sha(sources[pins["worker"]]))
        check(env["preflight"] == _sha(sources["research/qualification/preflight.py"]))
        record = json.loads(read(v, "record"))
        check(record["seal"] == _sha(read(v, "plan")))
        check(record["revision" if v == 64 else "implementation"] == code)
        check(record["provider_requests"] == record["spend_nano"] == 0)
        if v == 64:
            _offline(ROOT, "research.correction.report")
        else:
            _offline(ROOT, "research.correction.followup", "verify", str(v))
    traffic()
    print("Closed V63 pins and V64-V67 sources, chronology and numeric reductions verified")
