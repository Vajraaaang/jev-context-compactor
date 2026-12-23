"""Historical comparisons on the same local import investigation."""

from examples.debugging import RULE, investigate

from .decisions import compare, refuse, show, span


async def run():
    history, failures = investigate()
    records = {b.id: b for b in history}
    task = "Which FAIL in import case 51 persists after quote handling? Compare expected and actual fields."
    clue = span(
        records["log1"],
        next(line for line in records["log1"].text.splitlines() if line.startswith("FAIL ")),
    )
    first = await compare(history.snapshot(), task, 620, [clue], instructions=RULE)
    release = "Check the patch and the larger export before preparing a review."
    second = await compare(
        history.snapshot(required_ids=["code2", "result3"]),
        release,
        400,
        [span(records["code2"], 'newline=""'), span(records["result3"], "0 failures")],
        instructions=RULE,
    )
    refusal = await refuse(history.snapshot(required_ids=["log1"]), task, 620, RULE)
    return dict(
        scenario="debugging",
        offline=True,
        failures=failures,
        decisions=[first, second],
        refusal=refusal,
    )


if __name__ == "__main__":
    show(run)
