"""Diagnose an import regression across four real test runs in a temporary project."""

import csv
import inspect
import json
import shutil
import tempfile
from pathlib import Path

from jev_compactor import Block, Transcript

from . import readers
from .decisions import audit, mandatory, preview, show, span

RULE = "Read-only investigation. Do not modify the producer or change the CSV dialect."


def suite(path, parser, size):
    lines = []
    failures = 0
    for i in range(size):
        message = {23: "box, red", 51: "upper\nlower"}.get(i, f"batch {i}")
        expected = [[str(i), message]]
        with path.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(expected)
        observed = parser(path)
        if observed != expected:
            failures += 1
            lines.append(f"FAIL import case {i} expected={expected!r} actual={observed!r}")
        else:
            lines.append(f"PASS import case {i} rows={len(observed)} columns={len(observed[0])}")
    return failures, "\n".join(lines)


def investigate():
    t = Transcript(
        [
            Block(
                "contract",
                "The customer requires exact preservation of field contents.",
                pinned=True,
            )
        ]
    )
    failures = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "readers.py"
        shutil.copyfile(readers.__file__, source)
        t.extend(
            [
                Block.call("ls", "list", "{}"),
                Block.result("tree", "ls", ",".join(sorted(f.name for f in root.iterdir()))),
            ]
        )
        t.extend(
            [
                Block.call("cat", "read", '{"file":"readers.py"}'),
                Block.result("source", "cat", source.read_text(encoding="utf-8")),
            ]
        )
        for i, (parser, hypothesis) in enumerate(
            (
                (readers.original, "The producer may have changed its delimiter."),
                (readers.quote_fix, "A CSV reader should handle quoted delimiters."),
                (
                    readers.newline_fix,
                    "Splitting lines before decoding may erase embedded newlines.",
                ),
                (readers.newline_fix, "Recheck the patch against a larger export."),
            )
        ):
            t.append(Block(f"idea{i}", hypothesis, "assistant"))
            t.extend(
                [
                    Block.call(f"diff{i}", "inspect", json.dumps({"function": parser.__name__})),
                    Block.result(f"code{i}", f"diff{i}", inspect.getsource(parser)),
                ]
            )
            failed, log = suite(root / "input.csv", parser, 480 if i == 3 else 240)
            failures.append(failed)
            t.extend(
                [
                    Block.call(f"run{i}", "test", json.dumps({"revision": i})),
                    Block.result(f"log{i}", f"run{i}", log),
                ]
            )
            t.append(
                Block(f"result{i}", f"Revision {i} completed with {failed} failures.", "assistant")
            )
    return t, failures


async def run():
    history, failures = investigate()
    records = {b.id: b for b in history}
    task = "Which FAIL in import case 51 persists after quote handling? Compare expected and actual fields."
    clue = span(
        records["log1"],
        next(line for line in records["log1"].text.splitlines() if line.startswith("FAIL ")),
    )
    # The runner provides the failed test and revision, without asking a ranker.
    pressure = preview(history.snapshot(), task, 620, RULE, [clue])
    log = history.snapshot(required_ids=["log1"])
    overflow = preview(log, task, 620, RULE, [clue])
    original = await mandatory(log, task, RULE, [clue])
    release = "Check the patch and the larger export before preparing a review."
    review = history.snapshot(required_ids=["code2", "result3"])
    required = [span(records["code2"], 'newline=""'), span(records["result3"], "0 failures")]
    current = await mandatory(review, release, RULE, required)
    return dict(
        scenario="debugging",
        offline=True,
        failures=failures,
        pressure=pressure,
        overflow=overflow,
        decisions=[audit(original, [clue]), audit(current, required)],
    )


if __name__ == "__main__":
    show(run)
