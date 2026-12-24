"""Per-assignment reconstruction and whole-domain uncertainty for V57 and V58."""

import asyncio
from collections import Counter

from jev_compactor import EvidenceError
from jev_compactor.protocol import dumps

from . import agent, v58
from .analysis import paired
from .choice import verify_choice
from .journal import RATE, check

COMPARISONS = (("linked", "joint"), ("linked", "join"), ("segmented", "linked"))


def classify(w, out, score, usage):
    kept = {d.id: d.retained for d in out.audit if d.retained}
    hits = [any(x <= a < b <= y for x, y in kept.get(k, ())) for k, a, b in w.needed]
    adverse = any(max(x, a) < min(y, b) for k, a, b in w.adverse for x, y in kept.get(k, ()))
    try:
        out.verify(w.history, w.task, required_ranges=w.needed)
    except EvidenceError:
        check(not all(hits))
    else:
        check(all(hits))
    data = dict(
        after=out.after,
        stdin=out.stdin_sha256,
        kept=kept,
        omitted=out.omitted_ids,
        hits=hits,
        complete=all(hits),
        adverse=adverse,
        clean=all(hits) and not adverse,
        score_in=score.get("input_tokens", 0),
        score_out=score.get("output_tokens", 0),
        score_ns=score.get("attempt_ns"),
    )
    if usage is not None:
        digest = v58.question(out).digest
        result = usage[digest]
        reply = verify_choice(result["answers"][0])
        correct = reply == truth(w)
        data.update(
            reader=digest,
            reader_in=result["input_tokens"],
            reader_out=result["output_tokens"],
            reader_ns=result["attempt_ns"],
            reply=reply,
            correct=correct,
            supported=correct and all(hits),
            abstain=reply == "insufficient",
            wrong=not correct and reply != "insufficient",
            false_proceed=reply == "proceed" and not correct,
            false_refusal=truth(w) == "proceed" and not correct,
            unsupported=not all(hits) and reply != "insufficient",
        )
    return data


def truth(w):
    return ("both", "clearance", "repair", "proceed")[2 * int(w.approval) + int(w.ready)]


async def collect(usage):
    rows = []
    async for w, outputs, scores in v58.assignments():
        arms = {
            k: classify(w, out, scores.get(k, {}), usage if k in v58.READERS else None)
            for k, out in outputs.items()
        }
        rows.append(
            dict(
                domain=w.domain,
                before=outputs["full"].before,
                cap=w.cap,
                same=w.same_page,
                hostile=w.hostile,
                truth=truth(w),
                required=w.needed,
                adverse=w.adverse,
                arms=arms,
            )
        )
    return rows


def effect(rows, arm, control, metric):
    data = [
        dict(
            domain=r["domain"],
            success=r["arms"][arm][metric],
            baseline={control: dict(outcome="hit" if r["arms"][control][metric] else "miss")},
        )
        for r in rows
    ]
    return paired(data, control, comparisons=len(COMPARISONS))


def summarize(rows):
    check(len(rows) == 32 and len({r["domain"] for r in rows}) == 16)
    report = {}
    for k in rows[0]["arms"]:
        cells = [r["arms"][k] for r in rows]
        metrics = ["complete", "adverse", "clean", "after", "score_in", "score_out"]
        if k in v58.READERS:
            metrics += [
                "correct",
                "supported",
                "abstain",
                "wrong",
                "false_proceed",
                "false_refusal",
                "unsupported",
                "reader_in",
                "reader_out",
            ]
        item = {field: sum(c[field] for c in cells) for field in metrics}
        if k in v58.READERS:
            item["paired_correct"] = sum(
                a["correct"] and b["correct"] for a, b in zip(cells[::2], cells[1::2], strict=True)
            )
            item["charge_nano"] = (item["reader_in"] + item["score_in"]) * RATE
            item["per_correct_nano"] = (
                item["charge_nano"] / item["correct"] if item["correct"] else None
            )
        item["placements"] = {
            place: {
                m: sum(r["arms"][k][m] for r in rows if r["same"] == same)
                for m in ("complete", "adverse", "clean")
            }
            for same, place in enumerate(("opposite", "same"))
        }
        item["missing_patterns"] = dict(
            Counter("".join(str(int(b)) for b in c["hits"]) for c in cells if not c["complete"])
        )
        report[k] = item
    pairs = {
        f"{arm}-{control}": {
            m: effect(rows, arm, control, m) for m in ("complete", "clean", "correct", "supported")
        }
        for arm, control in COMPARISONS
    }
    lost = sum(
        r["arms"]["linked"]["complete"] and not r["arms"]["segmented"]["complete"] for r in rows
    )
    unsafe = sum(
        not r["arms"]["linked"]["unsupported"] and r["arms"]["segmented"]["unsupported"]
        for r in rows
    )
    link, seg, prod = (report[k] for k in ("linked", "segmented", "joint"))
    saved = 1 - link["score_in"] / prod["score_in"]
    return dict(
        totals=report,
        pairs=pairs,
        score_reduction=saved,
        added_dependency_losses=lost,
        added_unsupported=unsafe,
        grouping_gate=saved >= 0.15 and pairs["linked-joint"]["complete"]["losses"] == 0,
        extraction_gate=not lost and not unsafe and seg["clean"] - link["clean"] >= 8,
        adoption_gate=pairs["linked-join"]["supported"]["adjusted_pp"][0] > 0
        and link["false_proceed"] <= report["join"]["false_proceed"]
        and link["abstain"] <= report["join"]["abstain"]
        and bool(link["correct"])
        and all(
            link["per_correct_nano"] < report[k]["per_correct_nano"]
            for k in ("join", "section", "bm25", "char3")
            if report[k]["correct"]
        ),
    )


def analyze():
    _, usage = agent.load(58, v58.metadata())
    rows = asyncio.run(collect(usage))
    return dict(rows=rows, summary=summarize(rows))


if __name__ == "__main__":
    print(dumps(analyze()))
