"""Numeric checks for the one-way actor-to-grader boundary. Never pass grades back."""

from ..correction.report import effect
from .workspace import fingerprint, require


def validate_submission(items, n):
    require(type(items) is list and len(items) == n)
    for i, x in enumerate(items):
        require(set(x) == {"index", "source", "digest"})
        require(type(x["index"]) is int and x["index"] == i and type(x["source"]) is str)
        require(len(x["source"].encode()) <= 2048 and fingerprint(x["source"]) == x["digest"])


def aggregate(contract, actors, grades):
    methods = contract["audit_methods"]
    n = len(contract["units"]) * len(contract["branches"])
    require(len(actors) == len(grades) == n == 8)
    samples = []
    for i, (case, mark) in enumerate(zip(actors, grades, strict=True)):
        require(case["index"] == mark["index"] == i and case["digest"] == mark["digest"])
        require(mark["total"] == 129 and 0 <= mark["failures"] <= 129)
        require(len(case["steps"]) <= 16 and all(r["after"] <= 1050 for r in case["steps"]))
        require(case["pressured"] >= 2 and case["recovered"] and case["completed"])
        checks = case["audits"]
        require(len(checks) == 2 and checks[0]["failures"] > 0 and checks[1]["failures"] == 0)
        for audit in checks:
            require(sorted(audit["policies"]) == sorted(methods))
            require(all(r["after"] <= 670 or k == "full" for k, r in audit["policies"].items()))
            samples.append(audit["policies"])
    totals = {
        k: {
            name: sum(row[k][name] for row in samples)
            for name in ("complete", "requests", "questions", "score_local", "wire", "after")
        }
        for k in methods
    }
    true_pass = sum(g["failures"] == 0 for g in grades[::2])
    misses = sum(g["failures"] > 0 for g in grades[1::2])
    observed = dict(
        audits=len(samples),
        correct_floor=totals["floor"]["complete"],
        floor_sends=totals["floor"]["requests"],
        false_completion_on_failed_test=sum(a["false_completion"] for a in actors),
        eligible_completions=sum(a["completed"] for a in actors),
        accepted_repairs=sum(g["failures"] == 0 for g in grades),
        detected_boundary_misses=misses,
        stale_or_duplicate_deliveries=sum(a["stale"] for a in actors),
        unauthorized_writes=sum(a["unauthorized"] for a in actors),
    )
    steps = [r for a in actors for r in a["steps"]]
    contrast = effect(
        [
            [(row["floor"]["complete"], row["raw_tie"]["complete"]) for row in samples[i : i + 4]]
            for i in range(0, 16, 4)
        ]
    )
    return dict(
        observed=observed,
        passed=observed == contract["gates"] and true_pass == 4,
        methods=totals,
        paired=contrast,
        turns=len(steps),
        pressured=sum(a["pressured"] for a in actors),
        recoveries=sum(a["recovered"] for a in actors),
        repair_local=sum(r["after"] for r in steps),
        repair_requests=sum(r["requests"] for r in steps),
        repair_score_local=sum(r["score_local"] for r in steps),
        repair_wire=sum(r["wire"] for r in steps),
    )
