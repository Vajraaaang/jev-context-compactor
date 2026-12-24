"""Revision and receipt proof for V51 to V62. No supervisor, endpoint or account access."""

import json
import sys
from statistics import median

from ..provenance import DATA, ROOT, _offline, digest, git, source_files
from ..qualification.recount import report
from . import agent, pressure, proof, reconcile, repeated
from .journal import check, sha
from .recheck import preserved


def records():
    return json.loads((DATA / "agent-sources.json").read_bytes())


def replay():
    from examples.coding import capture

    from . import v52, v53, v54, v56, v57, v58, v59

    raw = capture()
    for v, mod in [(52, v52), (53, v53), (54, v54), (56, v56), (57, v57), (58, v58), (59, v59)]:
        data = mod.metadata(raw) if v in (52, 53) else mod.metadata()
        spec, requests = agent.freeze(v, data)
        check(spec.count == len(requests))
        if v != 54:
            agent.load(v, data)
    check(reconcile.summary() == json.loads((DATA / "agent-usage.json").read_bytes()))
    check(report()["bfcl-q2"]["assigned"] == 200)
    return True


def profiles(pins):
    a = json.loads(agent.read(51, "profile"))
    b = json.loads(agent.read(61, "profile"))
    for v, result, runner, old, new in [
        (51, a, "pressure", "old", "new"),
        (61, b, "repeated", "base", "candidate"),
    ]:
        code = pins[str(v)]["code"]
        base = json.loads(agent.read(v, "plan"))["base"]
        script = git("show", f"{code}:research/execution/{runner}.py")
        check(sha(script) == result["driver" if v == 51 else "script"])
        refs = {old: digest(source_files(base)), new: digest(source_files(code))}
        for pair in result["runs"]:
            check(all(pair[k]["library"] == h for k, h in refs.items()))
        check(
            (pressure if v == 51 else repeated).compare(result["runs"])
            == result["decision" if v == 51 else "analysis"]
        )
    bridge = json.loads(agent.read(60, "bridge"))
    selected = [
        row["methods"]["jev"]["sha256"]
        for row in json.loads(agent.read(53, "analysis"))["steps"]
        if row["phase"] == "patch"
    ]
    check(
        selected == [c["stdin"] for c in bridge["cases"][:-1]] and bridge["provider_requests"] == 0
    )
    dual = json.loads(agent.read(62, "profile"))
    rows = dual["runs"]
    check(dual["library"] == digest(source_files(pins["62"]["code"])))
    check(len(rows) == 12 and all(0 < r["rss"] < 2**30 for r in rows))
    for i, row in enumerate(rows):
        check(row["round"] == i and len(row["results"]) == 2)
        for n, job in enumerate(row["results"]):
            cancel = bool(i % 2 and n == 0)
            check(
                job["cancelled"] is cancel
                and job["attempts"] == (4 if cancel else 257)
                and job["unsettled"] == (4 if cancel else 0)
            )
    delta = median(r["post_gc"] for r in rows[-3:]) - median(r["post_gc"] for r in rows[1:4])
    check(
        dual["retained_delta"] == delta
        and dual["passed"] == (delta <= 8 * 2**20 and dual["elapsed_ns"] < 120 * 10**9)
    )


def verify():
    pins = records()
    errata = json.loads(
        preserved("e8a15b1139c400fcf9eb062fadefd5e1f76c59c5", "static-environment-correction.json")
    )
    for key, ref in pins.items():
        for name, commit in ref["files"].items():
            preserved(commit, name)
            check(
                git("log", "--diff-filter=A", "-1", "--format=%H", "--", "evidence/" + name)
                .decode()
                .strip()
                == commit
            )
        rev = ref["code"]
        if key in ("bfcl-q2", "inventory-p1", "inventory-t1"):
            plan = json.loads((DATA / (key + "-plan.json")).read_bytes())
            script = "q2" if key == "bfcl-q2" else "inventory"
            check(plan["worker"] == sha(git("show", f"{rev}:research/qualification/{script}.py")))
            # Acknowledge the original misstatement and verify both histories.
            # Never classify a retrospective reconstruction as a matching freeze.
            actual = errata["checkout"][key]
            prior = errata["prior"]
            check(actual["revision"] == rev)
            for field in ("library", "lock"):
                check(plan["environment"][field] == prior[field] != actual[field])
            for entry in (prior, actual):
                code = entry["revision"]
                check(entry["library"] == digest(source_files(code)))
                check(entry["lock"] == sha(git("show", f"{code}:uv.lock")))
            check(json.loads((DATA / (key + ".json")).read_bytes())["implementation"] == rev)
        elif int(key) in reconcile.VERSIONS:
            record = json.loads(agent.read(key, "measured"))
            check(
                record["implementation"] == rev and record["library"] == digest(source_files(rev))
            )
            files = agent.scoring_tree(rev)
            check(record["tree"] == proof.fingerprint(files), "isolated tree mismatch")
            check(files[f"evidence/jev-v{key}-manifest.json"] == agent.read(key, "manifest"))
            check(not any("bfcl" in p or "inventory-" in p or "qualification/" in p for p in files))
    profiles(pins)
    check(_offline(ROOT, "research.execution.agent_proof", "replay") == b"true\n")
    for module, v, kind in (
        ("examples.coding", 53, "analysis"),
        ("research.execution.v56", 56, "analysis"),
        ("research.execution.lineage_results", 58, "analysis"),
        ("research.execution.v59", 59, "analysis"),
        ("examples.handoffs", 62, "handoffs"),
    ):
        check(
            json.loads(_offline(ROOT, module)) == json.loads(agent.read(v, kind)),
            f"changed replay V{v}",
        )
    print(
        "Static metadata deviation, immutable stops, V51 to V62 manifests, amended usage and offline outputs verified"
    )


if __name__ == "__main__":
    if sys.argv[1:] == ["replay"]:
        print(json.dumps(replay()))
    elif not sys.argv[1:]:
        verify()
    else:
        raise SystemExit("unexpected arguments")
