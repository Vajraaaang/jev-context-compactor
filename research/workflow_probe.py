"""Generate the V40 transfer inputs from project operations in an offline process."""

import asyncio
import os
import sys
from dataclasses import asdict
from pathlib import Path

from examples import debugging, incident, researcher, support
from examples.decisions import span
from jev_compactor import Block
from jev_compactor.protocol import dumps

from .execution import v40
from .execution.journal import check
from .provenance import ROOT


def collect():
    rows = []

    def add(work, history, task, cap, rule, required):
        rows.append(
            dict(
                work=work,
                history=list(map(asdict, history)),
                task=task,
                cap=cap,
                rule=rule,
                required=required,
            )
        )

    history, failures = debugging.investigate()
    check(failures == [2, 1, 0, 0])
    rec = {r.id: r for r in history}
    failure = next(line for line in rec["log1"].text.splitlines() if line.startswith("FAIL "))
    add(
        "debugging",
        history,
        "Which FAIL in import case 51 persists after quote handling? Compare expected and actual fields.",
        620,
        debugging.RULE,
        [span(rec["log1"], failure)],
    )
    add(
        "debugging",
        history,
        "Check the patch and the larger export before preparing a review.",
        620,
        debugging.RULE,
        [span(rec["code2"], 'newline=""'), span(rec["result3"], "0 failures")],
    )

    history, early, task, clue, _, later, _, spans = asyncio.run(incident.investigate())
    add("incident", early, task, 690, incident.RULE, [clue])
    error = next(b for b in history if b.id == "error")
    add("incident", history, later, 690, incident.RULE, [*spans, span(error, error.text)])

    history = support.session("case-A", "Depot North")
    rec = {r.id: r for r in history}
    original = [span(rec["ask"], "Depot North"), span(rec["promise"], "Friday")]
    add(
        "support",
        history.snapshot(required_ids=["ask"]),
        "What did the customer ask us to do, and what did we promise?",
        390,
        support.RULE,
        original,
    )
    amendment = Block("amend", "case-A withdraws the original shipping request. Hold for pickup.")
    auth = Block.result(
        "state", "case", "Manager approval pending. Do not dispatch.", unresolved=True
    )
    history.append(amendment)
    history.extend([Block.call("case", "approval", "{}"), auth])
    add(
        "support",
        history.snapshot(required_ids=["ask", "amend"]),
        "Prepare human handoff with the customer's original and revised instructions, approval and commitment.",
        390,
        support.RULE,
        [*original, span(amendment, "Hold for pickup."), span(auth, "approval pending")],
    )

    history, _, queries, _ = researcher.investigation()
    for objective, source in queries:
        add("researcher", history, objective, 365, researcher.RULE, [span(source, source.text)])
    check(len(rows) == 8)
    return dumps(dict(snapshots=rows)).encode()


if __name__ == "__main__":
    if not any(Path(p).resolve() == ROOT / "tests/guard" for p in sys.path):
        raise SystemExit("requires offline guard")
    raw = collect()
    if len(sys.argv) == 1:
        print(dumps(v40.metadata(raw)[0]))
    elif len(sys.argv) == 3 and sys.argv[1] == "--stage":
        destination = Path(sys.argv[2]).resolve()
        check(not destination.is_relative_to(ROOT))
        v40.prepare(raw)
        with os.fdopen(
            os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
        ) as f:
            f.write(raw)
    else:
        raise SystemExit("expected a new private staging path or no arguments")
