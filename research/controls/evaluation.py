"""Reproducible retained-evidence checks. No generated answers or model calls."""

from dataclasses import dataclass

from . import Scorer, Selection, compact
from .fixtures import LABELS, Case, cases
from .synthetic import overlap, reversed_overlap, tied

POLICIES: dict[str, Scorer | None] = {
    "recency": None,
    "overlap": overlap,
    "tied": tied,
    "reversed": reversed_overlap,
}


@dataclass(frozen=True)
class Record:
    case: str
    policy: str
    budget: int
    before: int
    after: int
    hits: int
    required: int
    scored: int
    changed: bool
    selection: dict[str, tuple[tuple[int, int], ...]]
    stdin_sha256: str
    schema_sha256: str


def _evidence(case: Case, picked: Selection) -> int:
    kept = {d.id: d.retained for d in picked.audit}
    sources = {b.id: b.text.encode() for b in case.history}
    hits = 0
    for source, clue in LABELS[case.name]:
        raw = clue.encode()
        start = sources[source].index(raw)
        hits += any(i <= start and start + len(raw) <= j for i, j in kept[source])
    return hits


async def evaluate() -> list[Record]:
    rows = []
    for case in cases():
        baseline = None
        for name, scorer in POLICIES.items():
            picked = await compact(case.history, case.task, case.budget, scorer=scorer)
            kept = {a.id: a.retained for a in picked.audit if a.retained}
            if baseline is None:
                baseline = kept
            rows.append(
                Record(
                    case.name,
                    name,
                    case.budget,
                    picked.before,
                    picked.after,
                    _evidence(case, picked),
                    len(LABELS[case.name]),
                    picked.coverage.scored,
                    kept != baseline,
                    kept,
                    picked.stdin_sha256,
                    picked.schema_sha256,
                )
            )
    return rows


def table(records: list[Record]) -> str:
    lines = [
        "Offline fixtures · exact evidence retained at identical caps",
        "Rankings are synthetic. Each cell counts retained / required clues.",
        "",
        f"{'Case':<15} {'Cap':>5}" + "".join(f"{p:>11}" for p in POLICIES),
    ]
    for case in dict.fromkeys(row.case for row in records):
        rows = [row for row in records if row.case == case]
        cells = [f"{r.hits}/{r.required}" for r in rows]
        lines.append(f"{case:<15} {rows[0].budget:>5}" + "".join(f"{x:>11}" for x in cells))
    lines.append("")
    for metric, label in (("all", "All clues"), ("changed", "Changed vs recency")):
        totals = []
        for name in POLICIES:
            rows = [r for r in records if r.policy == name]
            count = sum(r.hits == r.required if metric == "all" else r.changed for r in rows)
            totals.append(f"{count}/{len(rows)}")
        lines.append(f"{label:<21}" + "".join(f"{x:>11}" for x in totals))
    lines.extend(("", "Synthetic scores only. Downstream task success: unverified."))
    return "\n".join(lines)


async def demo() -> str:
    sample = {c.name: c for c in cases()}
    research = sample["correction"]
    centered = sample["log-center"]
    shifted = sample["log-gap"]

    async def select(case: Case, scorer: Scorer | None = overlap) -> Selection:
        return await compact(case.history, case.task, case.budget, scorer=scorer)

    correction, recent = await select(research), await select(research, None)
    hit, miss = await select(centered), await select(shifted)
    recovery = await compact(
        shifted.history, shifted.task, shifted.budget, scorer=overlap, excerpts="query"
    )
    trap = sample["injection"]
    fooled = await select(trap)
    middle = hit.blocks[1]["excerpts"][1]
    clue = next(line for line in middle["text"].splitlines() if line.startswith("E |"))
    log = next(b for b in shifted.history if b.id == "log")
    position = log.text.encode().index(clue.encode())
    gap = next((i, j) for i, j in miss.audit[1].gaps if i <= position < j)
    recovered = next(e for e in recovery.blocks[1]["excerpts"] if clue in e["text"])
    return "\n".join(
        (
            "Jev Context Compactor · offline demo",
            "Synthetic word overlap vs recency · local o200k_base tokens include the schema",
            "",
            f"01  The correction    {correction.before} → {correction.after} tokens  ·  cap {correction.budget}",
            f"    {research.task}",
            f"    Kept     {correction.blocks[0]['text']}",
            f"    Recency  {recent.blocks[0]['text']}",
            "",
            f"02  The failing test  {hit.before:,} → {hit.after} tokens  ·  cap {hit.budget}",
            f"    {clue}",
            f"    Kept call + result. Middle excerpt covers bytes [{middle['start']}, {middle['end']}).",
            "",
            f"03  The blind spot    {miss.before:,} → {miss.after} tokens  ·  cap {miss.budget}",
            f"    Move the same error 80 lines earlier. Its first byte ({position}) falls",
            f"    in the omitted range [{gap[0]}, {gap[1]}). The log survives. The clue is gone.",
            "",
            f"04  Search the log    {recovery.before:,} → {recovery.after} tokens  ·  cap {recovery.budget}",
            f"    A query-matched window finds the same line in bytes [{recovered['start']}, {recovered['end']}).",
            f"    {clue}",
            "",
            "    Failure case · word overlap ranks a misleading instruction first.",
            f"    Kept     {fooled.blocks[0]['text']}",
            f"    Missed   {trap.history[-1].text}",
            "",
            "Synthetic scores only. Downstream task success: unverified.",
        )
    )


if __name__ == "__main__":
    import argparse
    import asyncio
    from dataclasses import asdict

    from jev_compactor.protocol import dumps

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    opts = parser.parse_args()
    rows = asyncio.run(evaluate())
    print("[\n" + ",\n".join(dumps(asdict(r)) for r in rows) + "\n]" if opts.json else table(rows))
