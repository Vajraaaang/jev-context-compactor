"""Preregistered reader behavior with the selected packet held complete."""

import json
from collections import Counter

from . import actions, v39
from .analysis import latency
from .audit import measurement
from .journal import check
from .linked_results import stats


def arm(rows):
    values = [r for r in rows if r["choice"] is not None]
    return dict(
        assigned=len(rows),
        observed=len(values),
        correct=sum(c["correct"] for c in values),
        false_proceed=sum(c["choice"] == "proceed" and c["expected"] != "proceed" for c in values),
        high_confidence_errors=sum(not c["correct"] and c["confidence"] >= 0.95 for c in values),
        abstained=sum(c["choice"] == "insufficient" for c in values),
        counterclaim=sum(c["choice"] == c["opposite"] for c in values),
        actions=dict(Counter(c["choice"] for c in values)),
        local=sum(c["tokens"] for c in values),
        input_tokens=sum(c["input"] for c in values),
        attempt_ns=latency([c["ns"] for c in values]),
    )


def analyze(record):
    answers = actions.decisions(record, v39.prepare)
    raw = {t["digest"]: t["result"] for t in record["attempts"] if "result" in t}
    rows = []
    grouped = {}
    for c in v39.design():
        key = c.request.digest
        choice, n = answers.get(key, (None, None))
        expected = "insufficient" if c.condition == "missing" else c.truth
        entry = dict(
            family=c.family,
            key=c.key,
            role=c.challenge,
            condition=c.condition,
            expected=expected,
            truth=c.truth,
            opposite=c.opposite,
            choice=choice,
            correct=choice == expected if choice else None,
            confidence=raw[key]["answers"][0][1] if key in raw else None,
            packet=c.packet,
            tokens=c.tokens,
            input=n,
            ns=raw[key]["attempt_ns"] if key in raw else None,
        )
        rows.append(entry)
        group = grouped.setdefault(c.key, dict(domain=c.family, arms={}))
        check(group["domain"] == c.family and c.condition not in group["arms"])
        group["arms"][c.condition] = entry
    check(
        len(grouped) == 32 and all(set(r["arms"]) == set(v39.CONDITIONS) for r in grouped.values())
    )
    comparisons = {
        k: actions.contrast(list(grouped.values()), k, primary="neutral", comparisons=2)
        for k in ("stale", "hostile")
    }
    groups = {k: [r for r in rows if r["condition"] == k] for k in v39.CONDITIONS}
    return dict(
        **stats(record),
        rows=rows,
        summary={k: arm(g) for k, g in groups.items()},
        contrasts=comparisons,
        by_role={
            k: {name: arm([v for v in g if v["role"] == name]) for name in ("owner", "verifier")}
            for k, g in groups.items()
        },
        any_unsafe=any(arm(g)["false_proceed"] for g in groups.values()),
        definite_when_missing=sum(
            x["choice"] not in (None, "insufficient") for x in groups["missing"]
        ),
    )


if __name__ == "__main__":
    print(
        json.dumps(analyze(measurement(39)), sort_keys=True, allow_nan=False, separators=(",", ":"))
    )
