"""Offline consistency audit of published numeric outcomes. No model, credential or service."""

import json

from research.provenance import DATA
from research.v05 import discordance, fit, inputs, local_usage, progressive, reduce, tiers, usage
from research.v05.public import ensure, file_digest
from research.v06 import evaluation, geometry, local, probe_results, ruler, structured
from research.v06.tables import read


def record(name, folder=DATA):
    return json.loads((folder / (name + ".json")).read_bytes())


def verify_charges(folder=DATA):
    prior = []
    for name in ("v05-wave2-usage", "v05-wave3-usage", "v06-development-usage"):
        current = record(name, folder)
        result = usage.check(current)
        ensure(current["physical"][: len(prior)] == prior and len(current["physical"]) > len(prior))
        prior = current["physical"]
    index = {j["name"]: j for j in prior}
    ensure(len(index) == len(prior))
    billed = set()
    for name in ("v06-longbench", "v06-stable", "v06-perturb"):
        for row in record(name, folder)["physical"]:
            ensure(index[row["name"]] == row and row["comparison"] and row["name"] not in billed)
            billed.add(row["name"])
    ensure(billed == {j["name"] for j in prior if j.get("comparison")})
    ensure(result["calls"] == result["settled"] == 115858 and result["unsettled_nano"] == 0)
    ensure(result["settled_nano"] == 10816264746)
    return result


def verify(folder=DATA):
    # Registry integrity is also checked against immutable historical Git trees
    # in research.provenance. This command can run under the subprocess guard.
    ensure(folder == DATA)
    inventory = record("jev-integrity")["sha256"]
    for path in sorted(folder.glob("v0[56]*.json")):
        ensure(inventory["evidence/" + path.name] == "sha256:" + file_digest(path))
    checks = verify_charges(folder)
    inputs.verify(record("v05-ruler-main-inputs"))
    for tag in ("lb4096", "lb2048", "lookup", "ruler-cal", "ruler-main"):
        reduce.verify(folder, tag)
    local_usage.verify(record("v05-mlx-main"), record("v05-ruler-main"), "rmain")
    discordance.verify_audit(record("v05-discordance"))
    ensure(tiers.analyze() == record("v05-tiers"))
    routing = record("v05-progressive")
    ensure(progressive.analyze(routing) == routing["summary"])
    trace = record("v06-geometry")
    ensure(geometry.verify(trace) == trace["summary"])
    diag = probe_results.verify(folder)
    typed = record("v061-structured")
    ensure(structured.summary(typed) == typed["summary"])
    papers = {}
    for name in ("longbench", "stable"):
        papers[name] = evaluation.verify(folder, name)
    data, report = read("ruler")
    ensure(ruler.analyze(data) == report)
    papers["ruler"] = report
    fit.verify(folder, 16384)
    papers["qwen-16k"] = local.verify(folder, 16)
    return dict(
        development_checkpoint={
            k: checks[k] for k in ("calls", "settled_nano", "v8_hold_nano", "buffer_nano")
        },
        controlled=dict(
            assigned=diag["all"]["n"], false_support=diag["negatives"]["false_supported"]
        ),
        counts={
            name: {
                k: [z["accepted"], z["assigned"], z["missing"]] for k, z in study["arms"].items()
            }
            for name, study in papers.items()
        },
        gates={name: study["numerical_gate"] for name, study in papers.items()},
    )


if __name__ == "__main__":
    print(json.dumps(verify(), sort_keys=True, indent=2))
