"""Recompute matched-cap fixture results from recorded scores. No API client is imported."""

import argparse
import asyncio
import json
from dataclasses import asdict
from statistics import mean

from jev_compactor import ScoringUnavailable, compact
from jev_compactor.evaluation import POLICIES, _evidence
from jev_compactor.fixtures import LABELS, cases
from jev_compactor.protocol import load_object

from .fixture_plan import EVIDENCE, FREEZE, FREEZE_SHA256, MODEL, fingerprint, frozen

RECORDING = EVIDENCE / "jev-scores.json"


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
    lines.extend(["", "Policy       All clues   Clues   Jev W/L/T   Pairwise"])
    for name, out in result["summary"].items():
        cases_hit = f"{out['all']}/{result['matched']}"
        clues = f"{out['clues']}/{result['clues']}"
        comparison = "-" if name == "jev" else f"{out['wins']}/{out['losses']}/{out['ties']}"
        rank = "-" if out["rank_macro"] is None else f"{out['rank_macro']:.1%}"
        lines.append(f"{name:<12}{cases_hit:>10}{clues:>8}{comparison:>12}{rank:>11}")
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if not RECORDING.is_file():
        parser.exit(2, "No recording installed. Offline replay cannot make requests.\n")
    result = asyncio.run(report(load_object(RECORDING.read_text(encoding="utf-8"))))
    print(json.dumps(result, indent=2, allow_nan=False) if args.json else table(result))
