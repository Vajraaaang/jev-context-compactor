"""Retrospective two-tier accounting using only existing LongBench receipts.

The switch is applied to a completed forced-choice reader, never to a production
scorer. No new item or out-of-sample result is implied.
"""

import argparse
import json
from pathlib import Path

from research.provenance import DATA
from research.v05.public import ARMS, ensure, file_digest
from research.v05.reduce import BRANCHES
from research.v05.statistics import RESAMPLES, break_even, clustered, counts, pairs

LEVELS = (0, 50, 75, 90, 101)


def threshold(p):
    """Bucket the maximum returned option probability. Equality stays at the first tier."""
    ensure(0 <= p <= 1)
    return next(t for t in LEVELS[1:] if p < t / 100)


def index(folder, tag):
    records = {}
    for name in BRANCHES[tag]:
        path = folder / (name + ".map")
        d = json.loads(path.read_bytes())
        ensure(file_digest(path.with_suffix(".jsonl")) == d["job"]["sha"])
        for x in d["rows"]:
            k = x["i"], x["arm"]
            ensure(k not in records)
            records[k] = x
    ensure(len(records) == 503 * 6)
    return records


def join(folder):
    low = index(folder, "lb2048")
    high = index(folder, "lb4096")
    used = json.loads((folder / "receipts.json").read_bytes())
    rows = []
    for i in range(503):
        arms = {}
        for arm in ARMS:
            a, b = low[i, arm], high[i, arm]
            ensure(a["before"] == b["before"] and a["cap"] == 2048 and b["cap"] == 4096)
            for r in (a, b):
                ensure((r["status"] == "packed") == bool(r["reader"]))
                if not r["reader"]:
                    ensure(not r["scores"])
            t = 0
            if a["reader"]:
                q = used[a["reader"]]
                ensure(q["status"] == "ok" and q["kind"] == "choice")
                idx, _, *prob = q["values"][0]
                ensure(len(prob) == 4 and 0 <= idx < 4 and prob[idx] == max(prob))
                t = threshold(max(prob))
            # Exact request identity is required for any reduction in charged units.
            common = set(a["scores"]) & set(b["scores"])
            ensure(all(used[k]["status"] == "ok" and used[k]["kind"] == "score" for k in common))
            arms[arm] = dict(
                first_expansion=t,
                common_calls=len(common),
                common_inputs=sum(used[k]["input"] for k in common),
                same_read=int(bool(a["reader"]) and a["reader"] == b["reader"]),
            )
        rows.append(dict(i=i, arms=arms))
    return dict(
        records=rows, sources={t: file_digest(DATA / f"v05-{t}.json") for t in ("lb2048", "lb4096")}
    )


def expand(a, b, link, level):
    ensure(link["first_expansion"] in LEVELS and level in LEVELS)
    ensure((link["first_expansion"] == 0) == (a["earned"] is None))
    ensure(0 <= link["common_inputs"] <= min(a["score_input"], b["score_input"]))
    ensure(0 <= link["common_calls"] <= min(a["score_requests"], b["score_requests"]))
    ensure(a["held_nano"] == b["held_nano"] == 0)
    same = link["same_read"]
    ensure(same in (0, 1))
    if same:
        ensure(a["earned"] == b["earned"] and a["reader_input"] == b["reader_input"] > 0)
    extra = int(b["earned"] is not None and link["first_expansion"] <= level)
    score = a["score_input"] + extra * (b["score_input"] - link["common_inputs"])
    reader = a["reader_input"] + extra * b["reader_input"] * (1 - same)
    return dict(
        earned=(b if extra else a)["earned"],
        possible=1,
        status=(b if extra else a)["status"],
        held_nano=0,
        score_input=score,
        score_nano=score * 21,
        score_requests=a["score_requests"] + extra * (b["score_requests"] - link["common_calls"]),
        reader_input=reader,
        reader_nano=reader * 21,
        reader_requests=a["reader_requests"] + extra * b["reader_requests"] * (1 - same),
        expanded=extra,
        second=int(extra and a["earned"] is not None),
    )


def oracle(rows):
    """Even give an impossible oracle the option to skip every unsolved task for free."""
    costs = []
    for row in rows:
        correct = [c["score_nano"] + c["reader_nano"] for c in row if c["earned"] == 1]
        if correct:
            costs.append(min(correct))
    return dict(
        possible=len(costs),
        minimum_nano=sum(costs),
        per_correct=sum(costs) / (len(costs) * 1e9) if costs else None,
    )


def analyze(data, *, n=RESAMPLES):
    records = data["records"]
    ensure([r["i"] for r in records] == list(range(503)))
    items = []
    for tag in ("lb2048", "lb4096"):
        p = DATA / f"v05-{tag}.json"
        ensure(file_digest(p) == data["sources"][tag])
        v = json.loads(p.read_bytes())["items"]
        ensure([z["i"] for z in v] == list(range(503)))
        items.append(v)
    small, large = items
    result = dict(levels={}, optimistic={}, replicates=n)
    for arm in ARMS:
        result["optimistic"][arm] = oracle(
            [[x["arms"][arm], y["arms"][arm]] for x, y in zip(small, large, strict=True)]
        )
    for t in LEVELS:
        trial = []
        for first, second, record in zip(small, large, records, strict=True):
            ensure(first["d"] == second["d"] and set(record["arms"]) == set(ARMS))
            row = dict(i=first["i"], d=first["d"], arms={})
            for k in ARMS:
                row["arms"][k] = expand(first["arms"][k], second["arms"][k], record["arms"][k], t)
            row["arms"]["direct"] = second["arms"]["v05"]
            trial.append(row)
        methods = counts(trial, (*ARMS, "direct"))
        for k in ARMS:
            methods[k]["expanded"] = sum(x["arms"][k]["expanded"] for x in trial)
            methods[k]["second"] = sum(x["arms"][k]["second"] for x in trial)
        controls = ("bm25", "edges", "suffix")
        best = min(controls, key=lambda k: (-methods[k]["accepted"], methods[k]["total_nano"], k))
        comparisons = {}
        for k in ("direct", "v04", *controls):
            contrast = pairs(trial, "v05", k)
            a, b = methods["v05"], methods[k]
            contrast["break_even"] = break_even(a, b)
            contrast["ratio"] = (
                a["per_accepted_usd"] / b["per_accepted_usd"] if b["per_accepted_usd"] else None
            )
            # Five cutoffs and five contrasts, all exploratory.
            contrast["cluster"] = clustered(trial, "v05", k, "d", 25, n)
            contrast["item"] = clustered(trial, "v05", k, "i", 25, n)
            comparisons[k] = contrast
        result["levels"][str(t)] = dict(arms=methods, best=best, comparisons=comparisons)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--receipts", type=Path)
    args = cli.parse_args()
    name = args.folder / "v05-progressive.json"
    if args.receipts:
        data = join(args.receipts)
        data["summary"] = analyze(data)
        with name.open("x") as dest:
            dest.write(
                json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
            )
    else:
        data = json.loads(name.read_bytes())
        ensure(data["summary"] == analyze(data))
    print("checked", file_digest(name))
