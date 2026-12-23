"""One post hoc test of whether simple form structure suffices on the V20 packets."""

import asyncio
import json
import re

from jev_compactor import plan

from ..execution import actions, choice, v20, v21
from ..execution.journal import RATE, binding, check, sha
from ..execution.v16 import outcome
from ..provenance import DATA
from .matched import control, score

PROTOCOL = DATA / "jev-v22.1-plan.json"


def words(s):
    return set(re.findall(r"\w+", s.casefold()))


def similarity(query, option):
    """No labels or outcomes. Argument values take precedence over a heading."""
    call, result = option.views
    values = [v.casefold() for v in json.loads(call.block.text).values() if isinstance(v, str)]
    if not values:
        pieces = re.split(r"[.?!\r\n]", result.block.text)
        values = words(next((s for s in pieces if s.strip()), ""))
    return sum(v in query for v in values) / max(1, len(values))


async def select(world):
    case = world.case
    p = plan(case.history, case.task, case.cap)
    tri = (await score(case.task, p))["char3"]
    query = words(case.task)
    weights = {
        str(i): 2 * similarity(query, g) + tri[str(i)] / 10 for i, g in enumerate(p._options)
    }
    return control(p, weights)


async def collect(worlds):
    return [await select(w) for w in worlds]


def main():
    worlds = list(v20.worlds())
    selections = asyncio.run(collect(worlds))
    manifest, reqs = v21.metadata()
    index = {r.digest: binding(r) for r in reqs}
    answers = actions.decisions(json.loads((DATA / "jev-v21-measured.json").read_bytes()))
    original = json.loads((DATA / "jev-v20-manifest.json").read_bytes())["rows"]
    rows = []
    for w, out, prior in zip(worlds, selections, manifest["rows"], strict=True):
        i = len(rows)
        check(
            prior["index"] == i
            and out.source_sha256 == original[i]["source"]
            and out.budget == prior["cap"] == original[i]["cap"]
        )
        req = choice.question(out)
        action, cost = None, None
        if req.digest in answers:
            check(index[req.digest] == binding(req))
            action, inputs = answers[req.digest]
            cost = inputs * RATE
        metrics = outcome(w.case, out)
        paired = {}
        for method in ("jev", "fields"):
            reference = prior["arms"][method]
            a = metrics["outcome"] == "hit"
            b = reference["outcome"] == "hit"
            paired[method] = dict(
                identical=req.digest == reference["reader"],
                comparison="win"
                if a and not b
                else "loss"
                if b and not a
                else "both"
                if a
                else "neither",
            )
        rows.append(
            dict(
                domain=w.case.domain,
                layout=w.case.variant,
                **metrics,
                reader=req.digest,
                paired=paired,
                choice=action,
                supported_correct=metrics["outcome"] == "hit" and action == w.action,
                logical_nano=cost,
            )
        )
    table = {}
    for layout in ("text", "structured", "all"):
        group = [r for r in rows if layout in ("all", r["layout"])]
        matching = [r for r in group if r["choice"] is not None]
        contrast = {
            name: dict(
                identical=sum(r["paired"][name]["identical"] for r in group),
                **{
                    key: sum(r["paired"][name]["comparison"] == key for r in group)
                    for key in ("win", "loss", "both", "neither")
                },
            )
            for name in ("jev", "fields")
        }
        table[layout] = dict(
            count=len(group),
            complete=sum(r["outcome"] == "hit" for r in group),
            supported_correct=sum(r["supported_correct"] for r in matching),
            available=len(matching),
            logical_known_nano=sum(r["logical_nano"] for r in matching),
            contrast=contrast,
        )
    return dict(
        study="jev-prefix-control-v22.1",
        protocol=sha(PROTOCOL.read_bytes()),
        rows=rows,
        summary=table,
        requests_sent=0,
    )


if __name__ == "__main__":
    print(json.dumps(main(), sort_keys=True, separators=(",", ":"), allow_nan=False))
