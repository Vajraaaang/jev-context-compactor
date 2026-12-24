"""Shared, non-networked manifest and receipt checks for the agent studies."""

import json
from dataclasses import asdict
from time import perf_counter_ns

from jev_compactor.protocol import dumps

from ..provenance import DATA
from .analysis import responses
from .journal import Study, binding, check, sha
from .v20 import waves


def read(version, kind):
    prefix = "agent" if kind == "measured" else "jev"
    return (DATA / f"{prefix}-v{version}-{kind}.json").read_bytes()


def manifest(v, requests, **fields):
    protocol = read(v, "plan")
    spec = json.loads(protocol)
    unique = {}
    for q in requests:
        check(unique.setdefault(q.digest, q) == q)
    seq = tuple(unique.values())
    check(0 < len(seq) == len({q.body for q in seq}) <= spec["max_requests"])
    return dict(protocol=sha(protocol), requests=[binding(q) for q in seq], **fields), seq


def freeze(v, data):
    doc, seq = data
    body = read(v, "manifest")
    check((dumps(doc) + "\n").encode() == body)
    spec = json.loads(read(v, "plan"))
    check(doc["protocol"] == sha(read(v, "plan")))
    check(dumps(doc["requests"]) == dumps([binding(q) for q in seq]), "request sequence changed")
    return Study(
        spec["id"], sha(body), spec["cost_limit_nano"], len(seq), spec["parallel"], spec["seconds"]
    ), seq


def load(v, data):
    spec, seq = freeze(v, data)
    record = json.loads(read(v, "measured"))
    check(record["definition"] == asdict(spec) and record["complete"])
    rows = record["attempts"]
    check(len(rows) == len(seq) and sorted(r["index"] for r in rows) == list(range(len(seq))))
    check(
        all(
            tuple(binding(seq[r["index"]])) == (r["body"], r["digest"], r["count"])
            and r["started"]
            and "result" in r
            for r in rows
        )
    )
    return record, {r["digest"]: r["result"] for r in rows}


def scores(v, data):
    record, usage = load(v, data)
    return responses(data[1], record), usage


def batch(v, data, *, reader=False):
    spec, seq = freeze(v, data)

    async def execute(send):
        async def process(i, q):
            t = perf_counter_ns()
            if reader:
                await send.read_choice(q)
            else:
                await send(q)
            return i, perf_counter_ns() - t

        await waves(send, seq, process)

    return spec, seq, execute


def scoring_tree(revision):
    """Reconstruct the research subset. No examples, benchmark files or applications."""
    from .proof import archive

    paths = [
        "src",
        "research/controls",
        "research/execution",
        "research/provenance.py",
        "research/ablation.py",
        "research/measure.py",
        "pilot/replay.py",
        "pilot/fixture_plan.py",
        "uv.lock",
        "evidence/offline-v2-plan.json",
        "evidence/offline-v3-plan.json",
    ]
    files = archive(revision, paths)
    from ..provenance import git

    names = git("ls-tree", "-r", "--name-only", revision, "evidence").decode().splitlines()
    manifests = [
        n
        for n in names
        if n.startswith(("evidence/jev-v5", "evidence/agent-v5"))
        and n.endswith(("-plan.json", "-manifest.json", "-measured.json"))
    ]
    files.update(archive(revision, manifests))
    return files
