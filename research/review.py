"""Build a portable, offline Graphite review from public numeric evidence and local controls."""

import argparse
import asyncio
import base64
import hashlib
import html
import json
import re
import statistics
from pathlib import Path

from examples.coding import capture

from .agent_tables import methods
from .correction.proof import PINS, traffic
from .execution import agent, reconcile, repeated, v57, v58
from .execution.v53 import selections
from .plot import font
from .provenance import DATA, ROOT
from .qualification.recount import report


def read(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def load(v):
    return json.loads(agent.read(v, "analysis"))


def transfer_cases(transfer, control):
    review = []
    for i, w in enumerate(v57.worlds()):
        case = transfer["rows"][i]
        if case["domain"] != w.domain or [list(t) for t in w.needed] != case["required"]:
            raise ValueError("unmatched source")
        facts = []
        for j, (k, a, b) in enumerate(w.needed):
            source = next(x for x in w.history if x.id == k)
            call = next(x for x in w.history if x.id == source.call_id)
            facts.append(
                dict(
                    kind=call.name,
                    ref=json.loads(call.text)["ref"],
                    text=source.text.encode()[a:b].decode(),
                    index=j,
                )
            )
        facts.sort(
            key=lambda x: ["issue", "routing", "transfer", "owner", "bulletin", "quality"].index(
                x["kind"]
            )
        )
        alternatives = {k: case["arms"][k] for k in v58.READERS}
        for name, key in control["rows"][i]["indices"].items():
            alternatives["route_" + name] = control["rows"][i]["paths"][key]
        review.append(
            dict(
                domain=w.domain,
                cue=w.cue,
                facts=facts,
                truth=case["truth"],
                cap=w.cap,
                before=case["before"],
                same=w.same_page,
                arms=alternatives,
            )
        )
    if len(review) != 32:
        raise ValueError("incomplete historical comparison")
    return review


async def packet_evidence(coding):
    raw = capture()
    if hashlib.sha256(raw).hexdigest() != coding["snapshots"]:
        raise ValueError("changed historical packet")
    recorded = {}
    rows = []
    async for _, _, _, arms, _ in selections(raw):
        row = {}
        for method, out in arms.items():
            row[method] = out.stdin_sha256
            if method != "full":
                recorded.setdefault(out.stdin_sha256, out.stdin.decode())
        rows.append(row)
    for row, step in zip(rows, coding["steps"], strict=True):
        if not all(step["methods"][name]["sha256"] == value for name, value in row.items()):
            raise ValueError("changed output")
    lab = {}
    for session in json.loads(raw)["sessions"]:
        log = {k["id"]: k["text"] for k in session["history"]}
        lab[session["steps"][0]["site"]] = dict(
            failed=log["attempt"],
            final=log["fix"],
            before=[line for line in log["still_red"].splitlines() if line.startswith("FAIL")],
            smoke=log["smoke"],
            identity=log["identity"],
            precedence=log["precedence"],
        )
    return recorded, lab


def payload():
    coding, transfer, control = load(53), load(58), load(59)
    ledger = read("agent-usage")
    if reconcile.summary() != ledger:
        raise ValueError("usage mismatch")
    recorded, lab = asyncio.run(packet_evidence(coding))
    cols = []
    r = read("jev-v61-profile")
    for name in ("257", "mixed", "single", "small", "chat", "verified"):
        times = [
            statistics.median(repeated.metrics(p[a])[name] for p in r["runs"]) / 1e6
            for a in ("base", "candidate")
        ]
        cols.append([name, *times, r["analysis"]["medians"][name]])
    actors, grades = read("jev-v65-record")["jobs"]
    observations = [
        dict(
            audits=case["audits"],
            failures=grade["failures"],
            pressured=case["pressured"],
            steps=[[s["before"], s["after"]] for s in case["steps"]],
        )
        for case, grade in zip(actors["payload"]["rows"], grades["payload"], strict=True)
    ]
    pins = read("agent-sources")
    for v, (contract, code, plan, record) in PINS.items():
        commits = dict(plan=plan, analysis=record)
        if contract:
            commits.update(contract=contract, record=record)
        pins[str(v)] = dict(
            code=code, files={f"jev-v{v}-{kind}.json": ref for kind, ref in commits.items()}
        )
    return dict(
        catalog=coding,
        flow=transfer_cases(transfer, control),
        network=load(56),
        ledger=ledger,
        summary=transfer["summary"]["totals"],
        strong=control["totals"],
        methods=methods(),
        qa=report(),
        costs=cols,
        src=pins,
        stress=read("jev-v62-profile"),
        sdk=read("jev-v60-bridge"),
        verifiedPackets=recorded,
        lab=lab,
        architecture=load(64),
        actions=load(65),
        positions=load(66),
        mixed=load(67),
        observations=observations,
        turns=traffic(),
        switch=load(63)["switch"]["stages"][-1],
    )


def picture():
    def uri(suffix):
        return (
            "data:image/svg+xml;base64,"
            + base64.b64encode((DATA / f"attempts{suffix}.svg").read_bytes()).decode()
        )

    return (
        '<picture><source media="(max-width:690px)" srcset="'
        + uri("-mobile")
        + '"><img alt="Measured host latency distributions" src="'
        + uri("")
        + '"></picture>'
    )


def render(revision, validation=None):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected full revision")
    data = payload()
    if validation is not None:
        if validation["commit"] != revision:
            raise ValueError("wrong validation record")
        data["validation"] = {k: validation[k] for k in ("figures", "matrix")}
    obj = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    text = Path(__file__).with_suffix(".html").read_text()
    fields = dict(
        FONT=font("sans"),
        MONO=font("mono"),
        LICENSE=html.escape((ROOT / "research/fonts/OFL.txt").read_text()),
        REV=revision,
        SHORT=revision[:12],
        PLOT=picture(),
        JSON=obj.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"),
    )
    for key, val in fields.items():
        text = text.replace("@@" + key + "@@", val)
    if re.search("@@[A-Z]+@@", text):
        raise ValueError("unresolved template field")
    return text


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("dest", type=Path)
    cli.add_argument("--validation", type=Path)
    args = cli.parse_args()
    output = render(
        args.revision, json.loads(args.validation.read_bytes()) if args.validation else None
    )
    with args.dest.open("x", encoding="utf-8") as file:
        file.write(output)
