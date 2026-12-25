"""Exercise all four host workflows with authenticated-shape recorded results only."""

import asyncio
import json

from jev_compactor import BudgetError, Transcript
from research.controls import matched
from research.execution import v40
from research.execution.analysis import responses
from research.execution.audit import measurement
from research.execution.journal import check
from research.legacy import plan
from research.provenance import DATA
from research.workflow_probe import collect

from .orchestration import KNOWN, exercise


async def run(raw, archive):
    controls = await exercise(raw, archive)
    rows = []
    for d, h, p, _ in v40.plans(raw):
        scores = await matched.score(d["task"], p)
        arms = {k: matched.control(p, v) for k, v in scores.items()}
        arms["full"] = plan(h, d["task"], p.before, instructions=d["rule"]).resolve()
        arms["jev"] = p.resolve(archive[q.digest] for q in p.requests)
        p.verify(arms["jev"])
        results = {}
        for name, out in arms.items():
            results[name] = dict(**v40.facts(d, h, out), omitted=out.omitted_ids)
        earlier = len(rows) % 2 == 0
        if not earlier:
            recovery = controls[d["work"]]["human"]
            pinned = Transcript(h).snapshot(required_ids=KNOWN[d["work"]])
            try:
                plan(pinned, d["task"], recovery["after"] - 1, instructions=d["rule"])
            except BudgetError as exc:
                check(exc.required == recovery["after"])
            else:
                raise RuntimeError("unsafe handoff under pressure")
            check(
                (controls[d["work"]]["current"] == "evidence_refused")
                == (not results["jev"]["complete"])
            )
        rows.append(
            dict(
                work=d["work"],
                objective="A" if earlier else "B",
                before=p.before,
                cap=d["cap"],
                required=d["required"],
                policy=d["rule"],
                methods=results,
                source=p._ctx.source_hash,
            )
        )
    prior = json.loads((DATA / "jev-v40-analysis.json").read_bytes())["rows"]
    for row, record in zip(rows, prior, strict=True):
        check(
            row["source"] == record["source"]
            and row["methods"]["jev"]["stdin"] == record["selected"]["stdin"]
        )
    return dict(cases=rows, transfers=controls, network_calls=0)


def replay():
    raw = collect()
    archive = responses(v40.prepare(raw)[1], measurement(40))
    return asyncio.run(run(raw, archive))


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, separators=(",", ":")))
