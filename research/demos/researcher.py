"""Historical controls for the two-study comparison."""

from examples.researcher import RULE, investigation

from .decisions import compare, refuse, show, span


async def run():
    t, hashes, objectives, local = investigation()
    a, b = (s for _, s in objectives)
    results = []
    for task, source in [*objectives, objectives[0]]:
        results.append(
            await compare(t.snapshot(), task, 365, [span(source, source.text)], instructions=RULE)
        )
    review = await compare(
        t.snapshot(required_ids=["r1", "r2", "revision"]),
        "Review the two studies together without equating their endpoints.",
        500,
        [span(x, x.text) for x in (a, b, local)],
        instructions=RULE,
    )
    refusal = await refuse(
        t.snapshot(required_ids=["r1", "r2", "revision"]), objectives[0][0], 300, RULE
    )
    return dict(
        scenario="researcher",
        offline=True,
        decisions=results,
        review=review,
        source_hashes=hashes,
        refusal=refusal,
    )


if __name__ == "__main__":
    show(run)
