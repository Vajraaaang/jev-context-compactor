"""Recompute matched-cap fixture results from recorded scores. No API client is imported."""

import argparse
import asyncio
import json
from dataclasses import asdict
from hashlib import sha256
from statistics import mean

from jev_compactor.protocol import load_object
from research.controls import ScoringUnavailable, compact
from research.controls.evaluation import POLICIES, _evidence
from research.controls.fixtures import LABELS, cases

from .fixture_plan import EVIDENCE, FREEZE, FREEZE_SHA256, MODEL, fingerprint, frozen

RECORDING = EVIDENCE / "jev-scores.json"
RECORDING_SHA256 = "a6e5168b173081ff7bc088358a0b839d55d8835a5a217c5d78320813a303d8f9"


def validate(data, request_ids):
    """Require an ordered prefix of exactly one frozen run, including any unusable scores."""
    rows = data.get("responses")
    if (
        set(data) != {"freeze_sha256", "model", "input_nanodollars", "responses", "interruption"}
        or data["freeze_sha256"] != FREEZE_SHA256
        or data["model"] != MODEL
        or type(data["input_nanodollars"]) is not int
        or data["input_nanodollars"] != 21
        or not isinstance(rows, list)
        or len(rows) > len(request_ids)
    ):
        raise ValueError("invalid recording header")
    scores = {}
    for key, row in zip(request_ids, rows, strict=False):
        if (
            not isinstance(row, dict)
            or set(row) != {"sha256", "score", "input_tokens", "output_tokens"}
            or row["sha256"] != key
            or type(row["input_tokens"]) is not int
            or not 1 <= row["input_tokens"] <= 65536
            or type(row["output_tokens"]) is not int
            or row["output_tokens"] < 0
        ):
            raise ValueError("mismatched response or usage")
        value = row["score"]
        if value is not None and (type(value) not in (int, float) or not 0 <= value <= 3):
            raise ValueError("invalid score")
        scores[key] = value
    stop = data["interruption"]
    if stop is None:
        if len(rows) != len(request_ids):
            raise ValueError("incomplete recording")
    elif (
        len(rows) == len(request_ids)
        or not isinstance(stop, dict)
        or set(stop) != {"status", "reserved", "started"}
        or type(stop["reserved"]) is not bool
        or type(stop["started"]) is not bool
        or (stop["started"] and not stop["reserved"])
        or (
            stop["status"] is not None
            and (
                not stop["started"]
                or type(stop["status"]) is not int
                or not 100 <= stop["status"] <= 599
            )
        )
    ):
        raise ValueError("invalid interruption")
    return scores


def _ranking(case, selection, view):
    """Labeled group vs every other eligible group. A raw-score tie gets half credit."""
    known = {a.id: a for a in view.audit if a.group_score is not None}
    groups = list(dict.fromkeys(d.group for d in known.values()))
    positives = set()
    for source, clue in LABELS[case.name]:
        d = known.get(source)
        if d is None:
            return None
        content = next(b.text for b in case.history if b.id == source).encode()
        start = content.index(clue.encode())
        end = start + len(clue.encode())
        if any(i < end and j > start for i, j in d.unexamined):
            return None
        positives.add(d.group)
    if len(positives) == len(groups) or selection.policy == "fallback":
        return None
    weights = {d.group: d.group_score for d in selection.audit if d.group_score is not None}
    if selection.policy == "recency":
        weights = {group: i for i, group in enumerate(groups)}
    if set(weights) != set(groups):
        raise ValueError("unequal candidate views")
    pairs = [(weights[a], weights[b]) for a in positives for b in groups if b not in positives]
    return mean(1 if x > y else 0.5 if x == y else 0 for x, y in pairs)


async def report(data):
    requests = await frozen()
    scores = validate(data, list(requests))

    async def recorded(task, candidate):
        value = scores[fingerprint(task, candidate)]
        if value is None:
            raise ScoringUnavailable
        return value

    rows = []
    plan = load_object(FREEZE.read_text(encoding="utf-8"))
    for case, entry in zip(cases(), plan["cases"], strict=True):
        args = (case.history, case.task, case.budget)
        outputs = {name: await compact(*args, scorer=fn) for name, fn in POLICIES.items()}
        view = outputs["tied"]
        needs = set(entry["candidates"].values())
        if len(needs) != view.coverage.scored:
            raise ValueError("candidate coverage mismatch")
        if needs.issubset(scores):
            outputs["jev"] = await compact(*args, scorer=recorded)
        outcomes = {}
        for name, chosen in outputs.items():
            chosen.verify(case.history, case.task)
            outcomes[name] = {
                "hits": _evidence(case, chosen),
                "after": chosen.after,
                "policy": chosen.policy,
                "coverage": asdict(chosen.coverage),
                "selection": {d.id: d.retained for d in chosen.audit if d.retained},
                "changed": chosen.stdin != outputs["recency"].stdin,
                "ranking": _ranking(case, chosen, view),
                "stdin_sha256": chosen.stdin_sha256,
            }
        rows.append(
            {
                "case": case.name,
                "cap": case.budget,
                "before": view.before,
                "required": len(LABELS[case.name]),
                "candidates": len(needs),
                "policies": outcomes,
            }
        )
    common = [r for r in rows if "jev" in r["policies"]]
    ranked = [r for r in common if r["policies"]["jev"]["ranking"] is not None]
    summary = {}
    for name in ("jev", *POLICIES):
        outcomes = [r["policies"][name] for r in common]
        diffs = [
            int(r["policies"]["jev"]["hits"] == r["required"])
            - int(r["policies"][name]["hits"] == r["required"])
            for r in common
        ]
        summary[name] = {
            "all": sum(o["hits"] == r["required"] for o, r in zip(outcomes, common, strict=True)),
            "clues": sum(o["hits"] for o in outcomes),
            "changed": sum(o["changed"] for o in outcomes),
            "wins": diffs.count(1),
            "losses": diffs.count(-1),
            "ties": diffs.count(0),
            "tokens": sum(out["after"] for out in outcomes),
            "on_scored": sum(
                out["hits"] == row["required"]
                for out, row in zip(outcomes, common, strict=True)
                if row["candidates"] and row["policies"]["jev"]["policy"] == "ranked"
            ),
            "rank_macro": mean(r["policies"][name]["ranking"] for r in ranked) if ranked else None,
        }
    tokens = sum(row["input_tokens"] for row in data["responses"])
    stop = data["interruption"]
    return {
        "cases": rows,
        "summary": summary,
        "matched": len(common),
        "assigned": len(rows),
        "clues": sum(r["required"] for r in common),
        "rank_cases": len(ranked),
        "scored_cases": sum(r["policies"]["jev"]["policy"] == "ranked" for r in common),
        "responses": len(scores),
        "valid_scores": sum(v is not None for v in scores.values()),
        "fallbacks": sum(r["policies"]["jev"]["policy"] == "fallback" for r in common),
        "input_tokens": tokens,
        "output_tokens": sum(r["output_tokens"] for r in data["responses"]),
        "usage_nanodollars": tokens * data["input_nanodollars"],
        "outstanding_nanodollars": 2752512 if stop and stop["reserved"] else 0,
        "interruption": stop,
    }


def table(result):
    names = ("jev", *POLICIES)
    lines = [
        f"Offline replay · {MODEL} · clues retained at the original caps",
        f"{'Case':<15}{'Cap':>5}" + "".join(f"{s:>10}" for s in names) + "   Jev selection",
    ]
    for r in result["cases"]:
        p = r["policies"]
        cells = [f"{p[n]['hits']}/{r['required']}" if n in p else "-" for n in names]
        if "jev" not in p:
            label = "missing"
        elif not r["candidates"]:
            label = "no scoring"
        elif p["jev"]["policy"] == "fallback":
            label = "fallback"
        else:
            label = "changed" if p["jev"]["changed"] else "same as recency"
        lines.append(
            f"{r['case']:<15}{r['cap']:>5}" + "".join(f"{s:>10}" for s in cells) + f"   {label}"
        )
    lines.extend(["", "Policy       All clues   Scored   Clues   Jev W/L/T   Pairwise   Tokens"])
    for name, out in result["summary"].items():
        cases_hit = f"{out['all']}/{result['matched']}"
        clues = f"{out['clues']}/{result['clues']}"
        comparison = "-" if name == "jev" else f"{out['wins']}/{out['losses']}/{out['ties']}"
        scored = f"{out['on_scored']}/{result['scored_cases']}"
        rank = "-" if out["rank_macro"] is None else f"{out['rank_macro']:.1%}"
        lines.append(
            f"{name:<12}{cases_hit:>10}{scored:>9}{clues:>8}{comparison:>12}{rank:>11}{out['tokens']:>9,}"
        )
    lines.extend(
        [
            "",
            f"Matched {result['matched']}/{result['assigned']} · pairwise on {result['rank_cases']} visible-clue cases",
            f"{result['valid_scores']} valid scores · {result['responses']} accounted replies · {result['fallbacks']} fallback selections",
            f"{result['input_tokens']:,} input tokens · {result['output_tokens']:,} output tokens · USD {result['usage_nanodollars'] / 1e9:.9f} at published rates",
        ]
    )
    if result["interruption"] is not None:
        lines.append(
            f"Interrupted · USD {result['outstanding_nanodollars'] / 1e9:.9f} reserved, no retries"
        )
    lines.append("Fixture evidence only. Downstream task success remains unverified.")
    return "\n".join(lines)


def recording():
    """Verify the sanitized release artifact before decoding any scores."""
    raw = RECORDING.read_bytes()
    if sha256(raw).hexdigest() != RECORDING_SHA256:
        raise ValueError("recording checksum mismatch")
    return load_object(raw.decode())


def explain(result, data, case_name):
    """Inspect synthetic source text only. Score data comes from the frozen recording."""
    case = next(c for c in cases() if c.name == case_name)
    row = next(r for r in result["cases"] if r["case"] == case_name)
    plan = load_object(FREEZE.read_text(encoding="utf-8"))
    keys = next(e["candidates"] for e in plan["cases"] if e["case"] == case_name)
    scores = {r["sha256"]: r["score"] for r in data["responses"]}
    lines = [
        f"{case.name} · recorded {MODEL} · {row['before']:,} tokens before · cap {case.budget}",
        case.task,
        "",
        "Policy       Tokens    Clues   Retained source IDs",
    ]
    for name in ("jev", *POLICIES):
        outcome = row["policies"].get(name)
        if outcome is None:
            lines.append(f"{name:<12}missing")
            continue
        clues = f"{outcome['hits']}/{row['required']}"
        ids = ", ".join(outcome["selection"]) or "(none)"
        lines.append(f"{name:<12}{outcome['after']:>7}{clues:>9}   {ids}")
    lines.extend(["", "Jev score   Candidate       Evidence"])
    if not keys:
        lines.append("Scoring skipped by the shared fit and protection policy.")
    for b in case.history:
        if b.id not in keys:
            continue
        score = scores.get(keys[b.id])
        label = "-" if score is None else f"{score:.2f}"
        text = (
            b.text
            if b.role != "result" or len(b.text.encode()) < 140
            else f"Tool log · {len(b.text.encode()):,} source bytes"
        )
        lines.append(f"{label:<12}{b.id:<16}{text}")
    lines.append("")
    chosen = row["policies"].get("jev")
    if chosen is not None:
        for source, clue in LABELS[case_name]:
            raw = next(b.text.encode() for b in case.history if b.id == source)
            i = raw.index(clue.encode())
            j = i + len(clue.encode())
            pieces = chosen["selection"].get(source, ())
            present = any(a <= i and j <= b for a, b in pieces)
            lines.append(
                f"{'Retained' if present else 'Missed'} · {source} bytes [{i}, {j}) · {clue}"
            )
            if len(pieces) > 1:
                lines.append("Selected ranges · " + ", ".join(f"[{a}, {b})" for a, b in pieces))
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--json", action="store_true", help="include selected IDs, ranges, costs and digests"
    )
    mode.add_argument(
        "--case",
        choices=[c.name for c in cases()],
        help="inspect candidate scores and exact clue spans",
    )
    args = parser.parse_args()
    try:
        data = recording()
        result = asyncio.run(report(data))
    except (OSError, ValueError):
        parser.exit(2, "Missing or inconsistent frozen evidence. Replay cannot make requests.\n")
    if args.case:
        print(explain(result, data, args.case))
    elif args.json:
        print(json.dumps(result, indent=2, allow_nan=False))
    else:
        print(table(result))
