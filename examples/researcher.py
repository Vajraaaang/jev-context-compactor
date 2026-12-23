"""Reconsider a hypothesis using the project's two independently versioned local records."""

import json
from hashlib import sha256
from pathlib import Path

from jev_compactor import Block, Transcript

from .decisions import compare, refuse, show, span

RULE = "Separate measured observations from interpretation. No causal or generalization claim."
DATA = Path(__file__).resolve().parents[1] / "evidence"


def sources():
    paths = ("local-quality-v3.json", "local-boundaries-v4.json")
    content = {path: (DATA / path).read_bytes() for path in paths}
    quality, geometry = (json.loads(content[p]) for p in paths)
    coverage = {r["method"]: r["complete"] for r in quality["cells"] if r["cap"] == 480}
    first = Block.result(
        "r1",
        "c1",
        f"Matched evidence retention at 480 tokens. Lexical anchors {coverage['overlap']}, "
        f"query windows {coverage['overlap+query']} of {len(quality['cases'])} cases.",
    )
    grid = [r for r in geometry["grid"] if "excluded" not in r]
    original, moved = (sum(all(r[k]) for r in grid) for k in ("original", "proposal"))
    second = Block.result(
        "r2",
        "c2",
        f"Adjacent dependency sensitivity over {len(grid)} placements. "
        f"Joint coverage fell from {original} to {moved} with a shifted middle window.",
    )
    if not moved < original:
        raise ValueError("revisit the interpretation after a record change")
    return first, second, {p: sha256(content[p]).hexdigest() for p in paths}


async def run():
    a, b, hashes = sources()
    first, second = (
        Block.call(f"c{i}", "tabulate", json.dumps({"source": name}))
        for i, name in enumerate(hashes, 1)
    )
    t = Transcript(
        [
            Block(
                "open",
                "Question outstanding. Does either intervention improve actual decisions?",
                unresolved=True,
            ),
            first,
            a,
            Block(
                "idea",
                "Hypothesis: moving a window toward a match always improves retention.",
                "assistant",
            ),
        ]
    )
    local = Block(
        "revision",
        "Revise the hypothesis. More target hits can coexist with loss of a nearby dependency.",
        "assistant",
    )
    t.extend([second, b, local])
    # Index actual experimental conditions as working notes, without copying raw transcripts.
    cells = json.loads((DATA / "local-quality-v3.json").read_bytes())["cells"]
    for i, cell in enumerate(cells):
        t.append(
            Block(
                f"index{i}",
                f"Index {cell['method']} at cap {cell['cap']}. See source table for counts.",
                "assistant",
            )
        )
    results = []
    objectives = [
        (
            "Report matched evidence retention for lexical anchors and query windows at 480 tokens.",
            a,
        ),
        ("What happened to joint coverage in the adjacent dependency sensitivity check?", b),
    ]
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
