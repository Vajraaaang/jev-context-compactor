"""Gated V64 child. Nothing in this module opens an assignment at import time."""

import json
import resource
import sys
import time
from pathlib import Path

from ..qualification import preflight as gate
from .contract import job_names


def quality(contract, raw):
    from . import exercises as e
    from . import history
    from . import workloads as w
    from .exercises import ensure

    ensure(e.digest(raw) == "2f4d3c61e2d08221c9187247bdf9396d35c30fe602454982daeebe2ca0bc426d")
    cues = [line.split("\t") for line in raw.decode().splitlines()]
    ensure(len(cues) == contract["units"] and all(len(x) == 4 for x in cues))
    projects = []
    graphs = []
    seeds = contract["seeds"]
    for i, texts in enumerate(cues):
        projects.append(
            {
                kind: e.validation_case(w.project(seeds["projects"] * 100 + i, kind))
                for kind in contract["validation_states"]
            }
        )
        graphs.append(
            {
                kind: e.graph_case(w.graph(seeds["graphs"] * 100 + i, kind, texts))
                for kind in contract["graph_states"]
            }
        )
    return dict(projects=projects, graphs=graphs, v40=history.workflows(), v45=history.bundles())


def systems(contract, arm):
    from jev_compactor import count_tokens

    from . import exercises as e
    from . import workloads as w

    def load(make, *args):
        t = e.clock()
        source = make(*args)
        generation = e.clock() - t
        rows = e.profile(arm, source)
        return dict(generation_ns=generation, rows=rows)

    start = e.clock()
    count_tokens("init")
    setup = e.clock() - start
    seeds = contract["seeds"]
    small = [load(w.stream, seeds["streams"] * 100 + i) for i in range(contract["units"])]
    wide = load(w.wide, seeds["wide"], contract["limits"]["shards"])
    e.ensure(all(row["before"] >= 10**6 for row in wide["rows"]), "wide trace too short")
    return dict(arm=arm, setup_ns=setup, small=small, wide=wide)


def analyze():
    plan = gate.claim(analyze)
    guard = sys.modules.get("sitecustomize")
    if (
        not guard
        or Path(guard.__file__).resolve() != gate.ROOT / "tests/guard/sitecustomize.py"
        or not sys.dont_write_bytecode
    ):
        raise gate.Rejected("missing process guard")
    if (gate.ROOT / "evidence/jev-v64-analysis.json").exists():
        raise gate.Rejected("comparison is closed")
    started = time.perf_counter_ns()
    raw = (gate.ROOT / "evidence/jev-v64-contract.json").read_bytes()
    if (
        gate.digest(raw) != plan["contract"]
        or gate.digest((gate.ROOT / "research/ACCEPTANCE.md").read_bytes()) != plan["criteria"]
    ):
        raise gate.Rejected("wrong preregistration")
    contract = json.loads(raw)
    job = sys.argv[-1]
    if job not in job_names(contract):
        raise gate.Rejected("unknown assignment")
    answer = (
        quality(contract, Path(__file__).with_name("issues.tsv").read_bytes())
        if job == "quality"
        else systems(contract, job.split(":")[1])
    )
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    if peak >= contract["limits"]["peak_rss"]:
        raise gate.Rejected("worker exceeded memory")
    return dict(job=job, rss=peak, wall_ns=time.perf_counter_ns() - started, answer=answer)
