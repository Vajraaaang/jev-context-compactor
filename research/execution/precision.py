"""Predeclared V15 numerical compatibility analysis. No conversion to reader input."""

import json
import math
from collections import Counter

from ..provenance import DATA
from .analysis import accounting, latency
from .journal import binding, check


def feasible(probabilities, score, *, residual=False):
    """Exact bins in units of 1/200. Fill remaining probability at cheapest levels first."""
    values = [*probabilities, score]
    if (
        len(probabilities) != 4
        or any(
            type(v) not in (int, float) or not 0 <= v <= 3 or round(v * 100) / 100 != v
            for v in values
        )
        or max(probabilities) > 1
    ):
        return False
    nominal = [2 * round(v * 100) for v in probabilities]
    lo = [max(0, v - 1) for v in nominal]
    hi = [min(200, v + 1) for v in nominal]

    def bound(order, lower, upper):
        mass = 200 - sum(lower)
        total = sum(i * v for i, v in enumerate(lower))
        for i in order:
            add = min(mass, upper[i] - lower[i])
            total += i * add
            mass -= add
        return total

    def possible(lower, upper):
        target = 2 * round(score * 100)
        return (
            sum(lower) <= 200 <= sum(upper)
            and bound(range(4), lower, upper) <= target + 1
            and bound(range(3, -1, -1), lower, upper) >= target - 1
        )

    if possible(lo, hi):
        return True
    if residual and sum(nominal) == 200:
        for i, n in enumerate(nominal):
            if n == max(nominal):
                a, b = lo.copy(), hi.copy()
                a[i], b[i] = 0, 200
                if possible(a, b):
                    return True
    return False


def assess(cell):
    p = cell["probabilities"]
    s = cell["score"]
    return dict(
        legacy=math.isclose(sum(p), 1, abs_tol=0.001)
        and math.isclose(sum(i * v for i, v in enumerate(p)), s, abs_tol=0.005),
        nearest=feasible(p, s),
        residual=feasible(p, s, residual=True),
    )


def analyze(record, reqs):
    entries = record["attempts"]
    check(len(entries) <= len(reqs))
    failures = {k: [] for k in ("legacy", "nearest", "residual")}
    mass, mean = Counter(), Counter()
    decimals = True
    validated = 0
    for i, entry in enumerate(entries):
        check(
            entry["index"] == i
            and binding(reqs[i]) == (entry["body"], entry["digest"], entry["count"])
        )
        if "result" not in entry:
            continue
        result = entry["result"]
        data = result["diagnostic"]
        check(
            data["model_match"]
            and data["fields_match"]
            and data["keys_match"]
            and data["usage_valid"]
            and data["count"] == len(data["cells"]) == reqs[i].count
        )
        for j, c in enumerate(data["cells"]):
            check(all(c[k] for k in ("present", "kind", "legend", "fields", "probability_keys")))
            check(
                0 <= c["score"] <= 3
                and 0 <= c["confidence"] <= 1
                and len(c["probabilities"]) == 4
                and all(0 <= v <= 1 for v in c["probabilities"])
            )
            vector = c["probabilities"]
            check(
                c["mass_error"] == math.fsum(vector) - 1
                and c["mean_error"] == math.fsum(n * v for n, v in enumerate(vector)) - c["score"]
            )
            decimals &= all(round(v * 100) / 100 == v for v in [*vector, c["score"]])
            mass[round(c["mass_error"], 7)] += 1
            mean[round(c["mean_error"], 7)] += 1
            for name, ok in assess(c).items():
                if not ok:
                    failures[name].append((i, j))
        validated += 1
    total = accounting(entries)
    total["questions"] = sum(r["count"] for r in entries if "result" in r)
    result = dict(
        assigned=len(reqs),
        observed=validated,
        missing=len(reqs) - validated,
        totals=total,
        hundredths=decimals,
        mass_error_histogram=sorted(mass.items()),
        mean_error_histogram=sorted(mean.items()),
        attempt_ns=latency(
            [r["result"]["attempt_ns"] for r in entries if "result" in r], small=True
        ),
        models={
            k: dict(
                rejected_requests=len({i for i, _ in vals}),
                rejected_questions=len(vals),
                locations=vals,
            )
            for k, vals in failures.items()
        },
    )
    check(not record["complete"] or result["missing"] == 0)
    return result


def both():
    from . import v14, v15

    return {
        key: analyze(
            json.loads((DATA / f"jev-{key}-measured.json").read_bytes()), module.prepare()[1]
        )
        for key, module in [("v14", v14), ("v15", v15)]
    }


if __name__ == "__main__":
    print(json.dumps(both(), sort_keys=True, separators=(",", ":"), allow_nan=False))
