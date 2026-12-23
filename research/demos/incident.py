"""Historical comparisons on the local incident workflow."""

from examples.incident import RULE, investigate

from .decisions import compare, refuse, show


async def run():
    t, prefix, task, clue, _, review, required, spans = await investigate()
    first = await compare(prefix, task, 690, [clue], instructions=RULE)
    second = await compare(t.snapshot(required_ids=required), review, 490, spans, instructions=RULE)
    refusal = await refuse(t.snapshot(required_ids=["events"]), task, 690, RULE)
    return dict(
        scenario="incident",
        offline=True,
        decisions=[first, second],
        refusal=refusal,
        checks=[
            "partial refused",
            "duplicate refused",
            "batch committed",
            "cancel drained",
            "failure recorded",
        ],
    )


if __name__ == "__main__":
    show(run)
