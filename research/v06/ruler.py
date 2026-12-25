"""Post-run join of the outcome-blind RULER subset to the unchanged reader study."""

import json
from collections import Counter
from pathlib import Path

from research.provenance import DATA
from research.v05.fit import crossover, lines
from research.v05.grading import evidence, ruler_grader
from research.v05.local_usage import bindings, periods, settings
from research.v05.public import ensure, file_digest
from research.v05.resources import summarize
from research.v05.ruler import CATEGORY, FAMILIES, assignments, samples
from research.v05.statistics import RESAMPLES
from research.v06.replay import packets
from research.v06.ruler_inputs import schedule
from research.v06.statistics import summary

BINDINGS = "807ac1ef5b3beee6154fae2d638cc68c4cd29c695da7ec6e5cb542ed2740ca0a"
NEW = "f5a59db2ec78b43132b9aa7b5370685ef153463a7e263335b571026fd4c76a33"
COUNTS = "412b210c040b840021bcd10d55e14a4a22bab360cb2964cac90781ea0e1d4285"
UNCAPPED = "98def1ce6990f6020b90b34003b814deb81e4c9f6e0d07936cd45cf0e7edd74e"


def inputs(root, private):
    profile = root / "rintact-reader"
    ensure(
        file_digest(root / "rintact-packets.jsonl") == NEW
        and file_digest(private / "rintact-link.jsonl") == BINDINGS
    )
    ensure(file_digest(root / "rintact-counts.json") == COUNTS)
    new, matched = schedule(root, private)
    ensure(
        lines(private / "rintact-link.jsonl") == matched
        and lines(root / "rintact-packets.jsonl") == new
    )
    outputs = lines(profile / "outputs.jsonl")
    starts = lines(profile / "started.jsonl")
    assigned = [(r["i"], r["arm"], r["d"], r["l"]) for r in new]
    checks = bindings(
        new,
        outputs,
        starts,
        json.loads((root / "rintact-counts.json").read_bytes()),
        settings(root / "run_local_metered.py"),
        assigned,
    )
    timing = periods(lines(profile / "times.jsonl"))
    stats = summarize(root, ["rintact"])
    stats.update(checks=checks, clock=timing)
    prior = lines(root / "rmain-reader/outputs.jsonl")
    ensure(len(prior) == 1300)
    lookup = {(r["i"], r["arm"]): r for r in prior + outputs}
    ensure(len(lookup) == len(prior) + len(outputs))
    return matched, lookup, stats


def extract(root, private, folder):
    ensure(file_digest(root / "ruler-full-counts.json") == UNCAPPED)
    sizes = {x["i"]: x for x in json.loads((root / "ruler-full-counts.json").read_bytes())}
    ensure(len(sizes) == 260 and all(x["prompt"] + x["allowance"] > 8192 for x in sizes.values()))
    main = folder / "v05-ruler-main.json"
    original = {r["i"]: r for r in json.loads(main.read_bytes())["items"]}
    ensure(len(original) == 260)
    matched, lookup, stats = inputs(root, private)
    eligible = {r["i"]: r for r in matched}
    queue = {r["i"]: r for r in packets(private, "ruler")}
    grade = ruler_grader(root)
    items = []
    for x, meta in zip(samples(root, "main", 4), assignments("main", 4), strict=True):
        i, length, family, j = meta
        if j not in (2, 3):
            continue
        linked = eligible.pop(i)
        base = original[i]
        r = queue.pop(i)
        ensure(
            x.number == r["i"] == i and x.domain == r["d"] == base["d"] == FAMILIES.index(family)
        )
        ensure(length == x.length == r["l"] == base["l"])
        old = base["arms"]["v05"]
        c = {
            k: old[k]
            for k in (
                "before",
                "trigger",
                "local_score",
                "score_input",
                "score_output",
                "score_requests",
                "score_nano",
                "held_nano",
                "absent",
                "invalid",
                "active_ns",
            )
        }
        c.update(
            earned=None,
            possible=1,
            reader_nano=0,
            reader_input=0,
            remote_reader_input=0,
            status=r["status"],
            after=r.get("after"),
            rss=r["rss"],
            cpu_ns=r["cpu_ns"],
            wall_ns=r["elapsed_ns"] + old["active_ns"],
            adapter_ns=r["adapter_ns"],
        )
        dataset = root / "ruler-main" / str(length) / family / "validation.jsonl"
        truth = lines(dataset)[j]["outputs"]
        if r["status"] == "packed":
            arm = linked["prior"] or "intact"
            output = lookup[i, arm]
            ensure(output["input_sha"] == linked["input_sha"])
            hits, targets = evidence(family, x.context, r["retained"], truth)
            if output["status"] == "ok":
                a, b = grade(family, output["text"], truth)
                if linked["prior"]:
                    c0 = base["arms"][arm]
                    ensure((a, b) == (c0["earned"], c0["possible"]))
                c.update(
                    status="graded",
                    earned=a,
                    possible=b,
                    reader_input=output["prompt"],
                    reader_local_out=output["output"],
                    reader_wall_ns=output["ns"],
                    local_reuse=int(bool(linked["prior"])),
                    mlx_peak=output["peak"],
                )
                c["wall_ns"] += output["ns"]
                c["cpu_ns"] += output["cpu"]
                c["rss"] = max(c["rss"], output["rss"])
            else:
                ensure(
                    output["status"]
                    in ("context_overflow", "interrupted", "unavailable", "timeout")
                )
                c["status"] = output["status"]
        else:
            ensure(r["status"] == "score_unavailable" and old["status"] == "score_unavailable")
            hits, targets = 0, 1 if family.startswith("qa") else len(truth)
        c.update(retained=hits, targets=targets, complete=int(hits == targets))
        items.append(
            dict(
                i=i,
                l=length,
                d=x.domain,
                family=CATEGORY[x.domain],
                full_prompt=sizes[i]["prompt"],
                allowance=sizes[i]["allowance"],
                intact=c,
            )
        )
    ensure(not eligible and not queue)
    return dict(
        source=file_digest(main),
        assignments=items,
        profile=stats,
        extra_api_nano=0,
        reuse=dict(Counter(r["prior"] or r["status"] for r in matched)),
    )


def analyze(data, folder=DATA, *, n=RESAMPLES):
    main = folder / "v05-ruler-main.json"
    ensure(data["source"] == file_digest(main) and data["extra_api_nano"] == 0)
    original = {r["i"]: r for r in json.loads(main.read_bytes())["items"]}
    items = []
    armset = ("v04", "bm25", "suffix", "edges")
    expected = [(i, size, f) for i, size, f, j in assignments("main", 4) if j in (2, 3)]
    ensure(len(data["assignments"]) == 130 and sum(data["reuse"].values()) == 130)
    ensure(data["profile"]["checks"]["assignments"] == 31)
    for row, (i, length, f) in zip(data["assignments"], expected, strict=True):
        ensure(row["i"] == i and row["l"] == length and row["d"] == FAMILIES.index(f))
        ensure(row["family"] == CATEGORY[row["d"]] and row["full_prompt"] + row["allowance"] > 8192)
        cells = original[i]["arms"]
        x = row["intact"]
        ensure(
            0 <= x["retained"] <= x["targets"]
            and x["complete"] == int(x["retained"] == x["targets"])
        )
        for key in (
            "score_input",
            "score_requests",
            "score_nano",
            "before",
            "invalid",
            "held_nano",
        ):
            ensure(x[key] == cells["v05"][key])
        if x["earned"] is not None:
            ensure(0 < x["after"] <= 4096 and x["reader_input"] + row["allowance"] <= 8192)
        items.append({**original[i], "family": row["family"], "arms": {**cells, "intact": x}})

    def paired(cohort):
        result = summary(cohort, "v05", armset[1:], field="family", n=n)
        for key, val in result["pairs"].items():
            a, b = (result["arms"][k] for k in ("intact", key))
            val["per_hour_active"] = crossover(a, b, a["wall_ns"]["total"], b["wall_ns"]["total"])
        return result

    full = paired(items)
    full["unstarted"] = paired([r for r in items if r["l"] > 16])
    return full


if __name__ == "__main__":
    import argparse

    from research.v05.public import digest

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--scratch", type=Path)
    cli.add_argument("--private", type=Path)
    args = cli.parse_args()
    path = args.folder / "v06-ruler.json"
    result = args.folder / "v06-ruler-analysis.json"
    if args.scratch:
        d = extract(args.scratch, args.private, args.folder)
        summary0 = analyze(d, args.folder)
        raw = json.dumps(d, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"
        with path.open("x") as f:
            f.write(raw)
        with result.open("x") as f:
            f.write(
                json.dumps(
                    dict(source=digest(raw.encode()), **summary0),
                    allow_nan=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    d = json.loads(path.read_bytes())
    out = json.loads(result.read_bytes())
    ensure(out.pop("source") == file_digest(path) and out == analyze(d, args.folder))
    print("verified", out["numerical_gate"])
