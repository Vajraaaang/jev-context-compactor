"""Offline public study reduction. No network, account material or untrusted execution."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist, stdev

from research.v05.grading import grade_longbench, grade_ruler, physical
from research.v05.packets import fixed_order
from research.v05.public import ARMS, BOOTSTRAP, SEED, digest, ensure, file_digest
from research.v05.statistics import RESAMPLES, compare, pair_terms, strata

LONG = (*ARMS, "full")
BRANCHES = {
    "lb4096": ("lbcal_reader", "lbmain_reader"),
    "lb2048": ("lb2cal_reader", "lb2main_reader"),
    "lookup": ("recovered",),
}


# Normal quantiles for the three prespecified two-sided contrasts and 80%
# power. The inverse CDF can vary by one binary64 step across platforms.
Z_CRITICAL = 2.39397979981851
Z_POWER = 0.8416212335729144


def design(items, left, right, field, k=3):
    """Paired empirical scale check. Very few clusters make this approximation fragile."""
    differences = [pair_terms(i, left, right)[0] for i in items]
    critical = Z_CRITICAL if k == 3 else NormalDist().inv_cdf(1 - 0.05 / (2 * k))
    correction = critical + Z_POWER
    mean = math.fsum(differences) / len(items)
    centered = defaultdict(float)
    for row, difference in zip(items, differences, strict=True):
        centered[row[field]] += difference - mean
    j = len(centered)
    sd = stdev(differences) if len(items) > 1 else None
    se = (
        math.sqrt(j / (j - 1) * math.fsum(x * x for x in centered.values())) / len(items)
        if j > 1
        else None
    )
    return dict(
        clusters=j,
        sd=sd,
        cluster_se=se,
        mde=correction * se if se else None,
        effective_n=(sd / se) * (sd / se) if sd and se else None,
    )


def verify_items(items, arms, *, cap):
    expected = set(arms)
    for item in items:
        ensure(item["arms"].keys() == expected)
        ensure(len({c["before"] for c in item["arms"].values()}) == 1)
        for arm, c in item["arms"].items():
            if arm not in ("v04", "v05") or not c["trigger"]:
                ensure(c["score_requests"] == 0)
            ensure(c["score_nano"] == 21 * c["score_input"])
            ensure(c["reader_nano"] == 21 * c["remote_reader_input"])
            if c["after"] is not None and arm != "full":
                ensure(0 < c["after"] <= cap)
            if c["wire"] is not None:
                ensure(c["wire"] <= (24000 if arm == "full" else 22500))
            if c["earned"] is not None:
                ensure(c["status"] == "graded" and c["absent"] == c["invalid"] == 0)
                ensure(0 <= c["earned"] <= c["possible"])


def summary(data, *, n=RESAMPLES):
    items = data["items"]
    lb = data["study"] in BRANCHES
    lookup = data["study"] == "lookup"
    arms = LONG if lb and not lookup else ARMS
    if lb:
        ensure(len(items) == (89 if lookup else 503))
        ensure(
            Counter(x["d"] for x in items)
            == ({3: 39, 4: 50} if lookup else {0: 175, 1: 125, 2: 81, 3: 39, 4: 50, 5: 33})
        )
        if not lookup:
            ensure(
                sum(r["cal"] for r in items) == 30 and {r["i"] for r in items} == set(range(503))
            )
    else:
        ensure(data["study"] in ("ruler-cal", "ruler-main", "ruler-extra", "ruler-more"))
        from research.v05.ruler import CATEGORY

        ensure(len(items) == data["assigned"] and all(0 <= x["d"] < len(CATEGORY) for x in items))
        items = [{**x, "family": CATEGORY[x["d"]]} for x in items]
    verify_items(items, arms, cap=data["cap"])
    ensure(data["physical"]["cost"] == 21 * data["physical"]["input"])
    unit = "d" if lb else "family"
    result = compare(items, arms, field=unit, integrity=data["integrity"], n=n)
    if lb and "marginals" in data:
        for a, x in data["marginals"].items():
            ensure(len(x["choices"]) == 4 and sum(x["choices"]) == result["arms"][a]["observed"])
            ensure(0 <= x["identical"] <= x["ties"] <= result["arms"][a]["observed"])
        result["marginals"] = data["marginals"]
    result["design"] = {k: design(items, "v05", k, unit) for k in ("bm25", "suffix", "edges")}
    result["strata"] = {
        field: strata(items, field, arms)
        for field in (("d", "l", "h", "cal") if lb else ("l", "d", "family"))
    }
    if lb and not lookup:
        other = [r for r in items if not r["cal"]]
        result["outside_calibration"] = compare(
            other, arms, integrity=data["integrity"], n=n, item_sensitivity=False
        )
    if not lb:
        result["variant_sensitivity"] = compare(
            items, arms, field="d", integrity=data["integrity"], n=n, item_sensitivity=False
        )
        result["sweep"] = {
            str(i): strata([r for r in items if r["d"] == i], "l", arms)
            for i in sorted({v["d"] for v in items})
        }
    return result


def longbench(root, folder, tag, receipts):
    names = BRANCHES[tag]
    rows = []
    for label in names:
        value = json.loads((folder / (label + ".map")).read_bytes())
        ensure(file_digest(folder / (label + ".jsonl")) == value["job"]["sha"])
        rows.extend(value["rows"])
    lookup = tag == "lookup"
    marginals = {}
    items = grade_longbench(
        root, rows, receipts, set(fixed_order(root, True)), recovery=lookup, marginals=marginals
    )
    measures = physical(rows, receipts)
    return dict(
        study=tag,
        items=items,
        marginals=marginals,
        cap=2048 if tag == "lb2048" else 4096,
        assigned=len(items),
        physical=measures,
        integrity=not measures["held"] and not measures["absent"],
        seed=SEED,
        bootstrap=BOOTSTRAP,
        resamples=RESAMPLES,
    )


def ruler(root, folder, tag, series, n, names, receipts):
    packets = [root / (label + "-packets.jsonl") for label in names]
    outputs = [root / (label + "-reader") / "outputs.jsonl" for label in names]
    items = grade_ruler(root, series, n, packets, outputs, receipts)
    rows = [r for k in names for r in json.loads((folder / (k + ".map")).read_bytes())["rows"]]
    measures = physical(rows, receipts)
    local = []
    for path in outputs:
        with path.open("rb") as stream:
            for raw in stream:
                rec = json.loads(raw)
                if rec.get("status") == "ok" and not rec["reuse"]:
                    local.append(
                        {k: rec[k] for k in ("prompt", "output", "ns", "peak", "rss", "cpu")}
                    )
    from research.v05.ruler import assignments

    model = dict(
        calls=len(local),
        **{k: sum(r[k] for r in local) for k in ("prompt", "output", "ns", "cpu")},
        peak=max((r["peak"] for r in local), default=0),
        rss=max((r["rss"] for r in local), default=0),
    )
    return dict(
        study=tag,
        items=items,
        cap=4096,
        assigned=len(list(assignments(series, n))),
        physical=measures,
        local=model,
        integrity=not measures["held"] and not measures["absent"],
        seed=SEED,
        bootstrap=BOOTSTRAP,
        resamples=RESAMPLES,
    )


def write(data, folder):
    """Publish only per-assignment metrics and aggregate statistics into the supplied directory."""
    name = data["study"]
    result = summary(data)
    path = folder / f"v05-{name}.json"
    raw = (json.dumps(data, separators=(",", ":"), allow_nan=False, sort_keys=True) + "\n").encode()
    with path.open("xb") as f:
        f.write(raw)
    with (folder / f"v05-{name}-analysis.json").open("xb") as f:
        f.write(
            (
                json.dumps(
                    dict(source=digest(raw), **result),
                    separators=(",", ":"),
                    allow_nan=False,
                    sort_keys=True,
                )
                + "\n"
            ).encode()
        )
    print(
        name,
        digest(raw),
        {a: (d["accepted"], d["missing"], d["total_nano"]) for a, d in result["arms"].items()},
    )


def verify(folder, tag):
    path = folder / f"v05-{tag}.json"
    data = json.loads(path.read_bytes())
    ensure(
        data["study"] == tag and data["resamples"] == RESAMPLES and data["bootstrap"] == BOOTSTRAP
    )
    sealed = json.loads((folder / f"v05-{tag}-analysis.json").read_bytes())
    ensure(sealed.pop("source") == file_digest(path))
    ensure(summary(data) == sealed)
    return sealed


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("tag")
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--observations", type=Path)
    cli.add_argument("--count", type=int)
    cli.add_argument("--jobs", nargs="+")
    args = cli.parse_args()
    if not args.scratch:
        verify(args.directory, args.tag)
        print("Verified", args.tag)
    else:
        receipts = json.loads((args.observations / "receipts.json").read_bytes())
        if args.tag in BRANCHES:
            data = longbench(args.scratch, args.observations, args.tag, receipts)
        else:
            ensure(args.tag.startswith("ruler-") and args.count and args.jobs)
            data = ruler(
                args.scratch,
                args.observations,
                args.tag,
                args.tag[6:],
                args.count,
                args.jobs,
                receipts,
            )
        write(data, args.directory)
