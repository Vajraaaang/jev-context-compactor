"""Evaluate knowledge of support, independent of whether a forced answer happens to match."""

import argparse
import json
from collections import Counter
from pathlib import Path

from research.v05.public import digest, ensure, file_digest
from research.v05.statistics import RESAMPLES, clustered, distribution
from research.v05.usage import reduce
from research.v06.longbench import Batch
from research.v06.perturb import EDITS, FAMILIES, HASHES, JOBS, NEGATIVE, classify
from research.v06.replay import Frozen


def raw(root, jobs):
    frozen = Frozen(jobs)
    pre, ver = [frozen.read(name) for name in JOBS]

    class Checked:
        pick = Batch.pick

        def __init__(self):
            self.records = frozen.receipts
            self.prior = {**pre["bindings"], **ver["bindings"]}

    b = Checked()
    usage = reduce(jobs, json.loads((jobs / "totals.json").read_bytes()))
    periods = [x for x in usage["physical"] if x["name"] in JOBS]
    ensure(
        all(x["comparison"] for x in periods) and sum(x["calls"] for x in periods) == len(b.prior)
    )
    decisions = classify(root, b, ver)
    return dict(inputs=HASHES, physical=periods, items=decisions)


def counts(rows):
    taken = [x for x in rows if x["state"] == "estimated_supported"]
    all_amount = sum(x["reader_nano"] for x in rows)
    paid = sum(x["aux_nano"] for x in rows) + sum(x["reader_nano"] for x in taken)
    delivered = sum(x["correct"] for x in taken)
    correct = sum(x["correct"] for x in rows)
    return dict(
        n=len(rows),
        released=len(taken),
        unknown=sum(x["state"] == "unknown" for x in rows),
        incomplete=sum(x["state"] == "incomplete" for x in rows),
        failed=sum(x["state"] == "unavailable" for x in rows),
        wrong_release=sum(x["answerable"] and not x["correct"] for x in taken),
        false_supported=sum(not x["answerable"] for x in taken),
        missed_complete=sum(x["answerable"] and x["state"] != "estimated_supported" for x in rows),
        correct=correct,
        delivered_correct=delivered,
        high_wrong=sum(x["answerable"] and x["high"] and not x["correct"] for x in rows),
        high_unsupported=sum(not x["answerable"] and x["high"] for x in rows),
        class_exact=sum(x["required"] == x["detected"] for x in rows),
        forced_nano=all_amount,
        gated_nano=paid,
        direct_per_correct=all_amount / (correct * 1e9) if correct else None,
        gated_per_correct=paid / (delivered * 1e9) if delivered else None,
        service=distribution([x["service_ns"] + x["reader_ns"] for x in rows]),
        host=distribution([x["host_ns"] for x in rows]),
        cpu=distribution([x["cpu_ns"] for x in rows]),
        rss=max(x["rss"] for x in rows),
        checks=sum(x["judgments"] for x in rows),
        aux_input=sum(x["aux_input"] for x in rows),
        aux_local=sum(x["aux_local"] for x in rows),
        reader_input=sum(x["reader_input"] for x in rows),
        reader_local=sum(x["reader_local"] for x in rows),
    )


def summary(data, n=RESAMPLES):
    rows = data["items"]
    ensure(data["inputs"] == HASHES)
    key = {(r["i"], r["edit"]): r for r in rows}
    ensure(len(rows) == len(key) == 336 and set(key) == {(i, k) for i in range(48) for k in EDITS})
    for r in rows:
        ensure(r["required"] == FAMILIES[r["i"] % 6])
        ensure(r["answerable"] == int(r["edit"] not in NEGATIVE))
        ensure(r["correct"] <= r["reader_ok"] and r["correct"] <= r["answerable"])
        ensure(r["state"] in ("incomplete", "unknown", "unavailable", "estimated_supported"))
        ensure(r["detected"] == key[r["i"], "middle"]["detected"])
        ensure(r["reader_input"] * 21 == r["reader_nano"] and r["aux_nano"] == r["aux_input"] * 21)
    result = {}
    for name in EDITS:
        cohort = [key[i, name] for i in range(48)]
        group = counts(cohort)
        if name != "middle":
            series = []
            for i in range(48):
                v = {
                    t: dict(earned=int(key[i, t]["state"] == "estimated_supported"), possible=1)
                    for t in (name, "middle")
                }
                series.append(dict(i=i, family=i % 6, source=i // 6, arms=v))
            group["lost_support"] = sum(
                x["arms"]["middle"]["earned"] > x["arms"][name]["earned"] for x in series
            )
            group["gained_support"] = sum(
                x["arms"]["middle"]["earned"] < x["arms"][name]["earned"] for x in series
            )
            for tag in ("source", "family"):
                group[tag] = clustered(series, name, "middle", tag, 6, n)
        result[name] = group
    return dict(
        all=counts(rows),
        edits=result,
        positives=counts([x for x in rows if x["answerable"]]),
        negatives=counts([x for x in rows if not x["answerable"]]),
        by_type={k: counts([x for x in rows if x["required"] == k]) for k in FAMILIES},
        detector={
            k: dict(
                Counter(r["detected"] for r in rows if r["edit"] == "middle" and r["required"] == k)
            )
            for k in FAMILIES
        },
    )


def verify(folder):
    path = folder / "v06-perturb.json"
    d = json.loads(path.read_bytes())
    s = json.loads((folder / "v06-perturb-analysis.json").read_bytes())
    ensure(s.pop("source") == file_digest(path) and summary(d) == s)
    return s


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--root", type=Path)
    cli.add_argument("--jobs", type=Path)
    args = cli.parse_args()
    if args.root:
        d = raw(args.root, args.jobs)
        results = summary(d)
        text = json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        with (args.folder / "v06-perturb.json").open("x") as f:
            f.write(text)
        with (args.folder / "v06-perturb-analysis.json").open("x") as f:
            f.write(
                json.dumps(
                    dict(source=digest(text.encode()), **results),
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            )
    print(verify(args.folder)["all"])
