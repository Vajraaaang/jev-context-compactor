"""Post-closure paired LongBench join. Public output has no answers, prompts or model text."""

import json
import time
from collections import Counter
from pathlib import Path

from research.provenance import DATA
from research.v05.grading import PARSER, functions, longbench_labels, union_ns
from research.v05.public import ARMS as CONTROLS
from research.v05.public import LETTERS, choice, digest, ensure, file_digest
from research.v05.reduce import BRANCHES
from research.v05.statistics import RESAMPLES
from research.v05.usage import reduce
from research.v06.geometry import PINS, example
from research.v06.longbench import ARMS, JOBS, Batch, record, restore
from research.v06.replay import Frozen, packets
from research.v06.statistics import ablation, cost_floor, summary

STABLE = "v6stable"
SIMPLE = ("bm25", "suffix", "edges")
LOW = ("intact", "v05", "v04", *SIMPLE)
ALL = (*ARMS, *CONTROLS)


def prepare_stable(jobs, private):
    ensure(file_digest(private / "stable.jsonl") == PINS["stable"])
    frozen = Frozen(jobs)
    batch = Batch(jobs, STABLE, frozen)
    for row in packets(private, "stable"):
        if row["status"] == "packed":
            q = choice(row["stdin"].encode(), schema=row["schema"].encode())
            ensure(batch.add(q, digest(q.body)) == row["reader"])
        batch.bundle.rows.append(record(row))
    ensure(len(batch.bundle.rows) == 503)
    return batch.bundle.finish()


def answer(h, observations, truth, parse):
    if not h:
        return None, 0
    rec = observations[h]
    ensure(rec["kind"] == "choice")
    if rec["status"] != "ok":
        ensure(rec["status"] in ("reject", "rate"))
        return None, 0
    idx, _, *probs = rec["values"][0]
    ensure(type(idx) is int and 0 <= idx < 4 and len(probs) == 4 and probs[idx] == max(probs))
    letter = LETTERS[idx]
    ensure(parse(f"The correct answer is ({letter})") == letter)
    return int(letter == truth), int(probs[idx] >= 0.9)


def cell(row, receipts, truth, parse):
    base = list(dict.fromkeys(row["scores"]))
    checks = list(dict.fromkeys(h for _, h in row.get("extra", ())))
    rd = [row["reader"]] if row.get("reader") else []
    ensure(
        len(base) == len(row["scores"]) and len(set(base + checks + rd)) == len(base + checks + rd)
    )
    start = time.perf_counter_ns()
    direct, high = answer(row.get("reader"), receipts, truth, parse)
    status = row["status"]
    if status == "packed":
        if direct is None:
            status = "reader_unavailable"
        elif row.get("gate", "estimated_supported") != "estimated_supported":
            status = "withheld"
        else:
            status = "graded"
    # A forced diagnostic answer may already have been purchased for the unchecked arm.
    # Standalone deployment pays for the reader only if the gate would release it.
    authorized = status in ("graded", "reader_unavailable")
    scored = [receipts[k] for k in base]
    aux = [receipts[k] for k in checks]
    forced = [receipts[k] for k in rd]
    ensure(all(r["kind"] == "score" for r in scored))
    ensure(all(r["kind"] == "choice" for r in aux + forced))
    reader = forced if authorized else []
    selection = scored + aux
    traffic = selection + reader
    ensure(
        all(
            r["status"] in ("ok", "rate", "reject") and r["cost"] == 21 * r["input"]
            for r in traffic
        )
    )

    def total(rows, key):
        return sum(r[key] for r in rows)

    ns = union_ns(traffic)
    processing = row["elapsed_ns"]
    input_units = total(selection, "input")
    remaining = total(reader, "input")
    score_nano = input_units * 21
    reader_nano = remaining * 21
    t = dict(
        status=status,
        earned=direct if status == "graded" else None,
        possible=1,
        forced=direct,
        confident=high,
        before=row["before"],
        after=row.get("after"),
        wire=row.get("wire"),
        trigger=int(row["trigger"]),
        top_skipped=int(row.get("skipped_top", 0)),
        score_requests=len(selection),
        score_input=input_units,
        score_nano=score_nano,
        local_score=total(selection, "local"),
        score_output=total(selection, "output"),
        reader_requests=len(reader),
        reader_input=remaining,
        reader_nano=reader_nano,
        remote_reader_input=remaining,
        local_reader=total(reader, "local"),
        reader_output=total(reader, "output"),
        base_input=total(scored, "input"),
        judgment_input=total(aux, "input"),
        judgment_calls=len(aux),
        held_nano=total(traffic, "held"),
        invalid=sum(x["status"] != "ok" for x in traffic),
        forced_nano=score_nano + total(forced, "cost"),
        cached_nano=total(scored, "cost"),
        warm_nano=total(aux, "cost") + reader_nano,
        adapter_ns=row["adapter_ns"],
        host_ns=processing,
        wall_ns=processing + ns,
        warm_ns=processing + union_ns(aux + reader),
        active_ns=ns,
        cpu_ns=row["cpu_ns"],
        rss=row["rss"],
        recovered=row.get("fetches", 0),
        fetch_bytes=row.get("fetch_bytes", 0),
        offered=row.get("offered", 0),
        declined=row.get("declined", 0),
        no_fit=row.get("lookup_no_fit", 0),
        displaced=row.get("displaced", 0),
        repacked=0,
    )
    if row["arm"] in ("check", "recover", "combined"):
        t.update(
            gate=row.get("gate", "unavailable"),
            kind=row.get("kind", "unavailable"),
            previous_gate=row.get("initial_gate", "unchanged"),
            checks=row.get("claims_result", []),
            stages={},
        )
        for step in ("joint", "detect", "check", "request", "recheck"):
            entries = [receipts[k] for name, k in row.get("extra", []) if name == step]
            t["stages"][step] = [
                len(entries),
                total(entries, "input"),
                total(entries, "output"),
                total(entries, "cost"),
            ]
        ensure(sum(v[-1] for v in t["stages"].values()) == total(aux, "cost"))
    ensure(
        not t["held_nano"]
        and t["score_nano"] + t["reader_nano"] == t["warm_nano"] + t["cached_nano"]
    )
    ensure(t["after"] is None or 0 < t["after"] <= row["cap"])
    ensure(t["wire"] is None or t["wire"] <= 22500)
    ensure(not (t["earned"] is not None and t["invalid"]))
    t["grading_ns"] = time.perf_counter_ns() - start
    return t


def reference(tag, frozen, truth, parse):
    path = DATA / ("v05-" + tag + ".json")
    original = json.loads(path.read_bytes())["items"]
    ensure([x["i"] for x in original] == list(range(503)))
    seen = set()
    for job in BRANCHES[tag]:
        data = frozen.read(job)
        for row in data["rows"]:
            i, a = row["i"], row["arm"]
            if a not in CONTROLS:
                continue
            ensure((i, a) not in seen)
            seen.add((i, a))
            dest = original[i]["arms"][a]
            direct, high = answer(row.get("reader"), frozen.receipts, truth[i][0], parse)
            ensure(direct == dest["earned"])
            active = union_ns([frozen.receipts[row["reader"]]]) if row.get("reader") else 0
            dest.update(
                confident=high,
                forced=direct,
                cached_nano=dest["score_nano"],
                warm_nano=dest["reader_nano"],
                host_ns=dest["wall_ns"] - dest["active_ns"],
                warm_ns=dest["wall_ns"] - dest["active_ns"] + active,
            )
    ensure(len(seen) == 503 * len(CONTROLS))
    for r in original:
        r["arms"].pop("full")
    return path, original


def trace466(d, records, second):
    initial = {k: v["kept"] for k, v in d["clue"].items()}
    locations = {}
    for r in records:
        if r["i"] != 466:
            continue
        key = r["arm"]
        ref = "alternative" if key in ("joint", "combined") else "initial"
        if key == "fine":
            kept = initial[key]
        elif "revised" in r or ref in second:
            packet = restore(r.get("revised") or second[ref])
            ensure(digest(packet.stdin) == r["packet"])
            kept = {}
            for v in packet.references:
                name = r["region"]["id"] if v.id == "recovery_result" else v.id
                ensure(name.startswith("r"))
                kept.setdefault(name[1:], []).extend([list(span) for span in v.ranges])
            for spans in kept.values():
                spans.sort()
        else:
            kept = {}
        locations[key] = example(initial["v05"], kept)
    return locations


def extract(root, jobs, private, *, stable=False):
    frozen = Frozen(jobs)
    truth = longbench_labels(root / "longbench.json")
    (parse,) = functions(root / "longbench/pred.py", PARSER, "extract_answer")
    tag = "lb2048" if stable else "lb4096"
    path, items = reference(tag, frozen, truth, parse)
    if stable:
        records = frozen.read(STABLE)["rows"]
        names = (STABLE,)
    else:
        records = list(map(json.loads, (private / "closed.jsonl").read_bytes().splitlines()))
        names = JOBS
    keys = {h for name in names for h in frozen.read(name)["bindings"]}
    prior = Counter()
    needed = set()
    for r in records:
        i = r["i"]
        item = items[i]
        ensure(item["d"] == r["d"] and item["h"] == r["h"] and item["l"] == r["l"])
        name = "intact" if stable else r["arm"]
        ensure(name not in item["arms"])
        c = cell(r, frozen.receipts, truth[i][0], parse)
        item["arms"][name] = c
        prior.update(r["scores"])
        for h in [r.get("reader"), *(key for _, key in r.get("extra", []))]:
            if h:
                needed.add(h)
                if h not in keys:
                    prior.update([h])
    ensure(keys <= needed and not keys.intersection(prior), "unattributed request")
    sealed = reduce(jobs, json.loads((jobs / "totals.json").read_bytes()))
    periods = [v for v in sealed["physical"] if v["name"] in names]
    ensure(all(r["comparison"] for r in periods))
    ensure(sum(r["calls"] for r in periods) == len(keys))
    sources = dict(prior=file_digest(path), assignments=file_digest(DATA / "v06-geometry.json"))
    extra = {}
    if not stable:
        second = next(r for r in frozen.read(JOBS[1])["rows"] if r["i"] == 466)
        geometry = json.loads((DATA / "v06-geometry.json").read_bytes())
        extra.update(case=trace466(geometry, records, second))
    return dict(
        study=tag,
        cap=2048 if stable else 4096,
        items=items,
        sources=sources,
        physical=periods,
        previous_calls=len(prior),
        previous_nano=sum(frozen.receipts[k]["cost"] for k in prior),
        integrity=True,
        **extra,
    )


def gates(items, name):
    cells = [r["arms"][name] for r in items]
    support = [c for c in cells if c["gate"] == "estimated_supported"]
    direct = [c for c in cells if c["forced"] is not None]
    recovered = [c for c in cells if c["recovered"]]
    summary = dict(
        offered=sum(c["offered"] for c in cells),
        declined=sum(c["declined"] for c in cells),
        unavailable=sum(c["no_fit"] for c in cells),
        fetched=len(recovered),
        after_supported=sum(c["gate"] == "estimated_supported" for c in recovered),
        forced_correct=sum(c["forced"] for c in direct),
        forced_n=len(direct),
        still_wrong=sum(c["forced"] == 0 for c in support),
        supported=len(support),
        checked=sum(c["gate"] != "unavailable" for c in cells),
        kinds=dict(Counter(c["kind"] for c in cells)),
        requirements=dict(Counter(status for c in cells for _, status, _ in c["checks"])),
        calls={},
    )
    for stage in ("joint", "detect", "check", "request", "recheck"):
        summary["calls"][stage] = [sum(c["stages"][stage][j] for c in cells) for j in range(4)]
    if name in ("recover", "combined"):
        prior = "intact" if name == "recover" else "joint"
        summary["already_right"] = sum(
            bool(r["arms"][name]["recovered"] and r["arms"][prior]["earned"] == 1) for r in items
        )
        summary["changed"] = dict(
            Counter(
                str((r["arms"][prior]["earned"] or 0) * 2 + (r["arms"][name]["forced"] or 0))
                for r in items
                if r["arms"][name]["recovered"]
            )
        )
    return summary


def analyze(d, *, n=RESAMPLES):
    stable = d["study"] == "lb2048"
    items = d["items"]
    ensure(d["sources"]["prior"] == file_digest(DATA / ("v05-" + d["study"] + ".json")))
    ensure(d["sources"]["assignments"] == file_digest(DATA / "v06-geometry.json"))
    ensure([r["i"] for r in items] == list(range(503)))
    methods = LOW if stable else ALL
    for it in items:
        ensure(set(it["arms"]) == set(methods))
        for _, c in it["arms"].items():
            ensure(c["warm_nano"] + c["cached_nano"] == c["score_nano"] + c["reader_nano"])
            ensure(c["earned"] is None or c["forced"] == c["earned"])
            ensure(not c.get("recovered") or (c.get("offered") and 0 < c["fetch_bytes"] <= 1536))
            ensure(c["after"] is None or 0 < c["after"] <= d["cap"])
            ensure(c["wire"] is None or c["wire"] <= 22500)
    primary = summary(items, "v05", SIMPLE, integrity=d["integrity"], n=n)
    ref = primary["arms"][primary["strongest"]]
    primary["score_floor"] = cost_floor(primary["arms"]["intact"], ref)
    if stable:
        groups = {}
        for r in items:
            a, b = (r["arms"][x] for x in ("v05", "intact"))
            k = (
                ("yes" if a["earned"] is not None else "no")
                + "_"
                + ("yes" if b["earned"] is not None else "no")
            )
            g = groups.setdefault(k, Counter())
            g.update(
                dict(
                    n=1,
                    old=a["earned"] or 0,
                    new=b["earned"] or 0,
                    new_nano=b["reader_nano"] + b["score_nano"],
                )
            )
        primary["availability"] = {k: dict(r) for k, r in groups.items()}
    else:
        primary.update(
            ablation=ablation(items, ARMS, n=n),
            checks={k: gates(items, k) for k in ("check", "recover", "combined")},
        )
        ensure(
            d["case"]["intact"]["coverage"] == [0, 1, 0]
            and d["case"]["fine"]["coverage"] == [0, 1, 1]
        )
    return primary


def verify(folder, name):
    path = folder / ("v06-" + name + ".json")
    raw = json.loads(path.read_bytes())
    table = json.loads((folder / ("v06-" + name + "-analysis.json")).read_bytes())
    ensure(table.pop("source") == file_digest(path) and table == analyze(raw))
    return table


if __name__ == "__main__":
    import argparse
    import os

    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("name", choices=("longbench", "stable"))
    cli.add_argument("--root", type=Path)
    cli.add_argument("--private", type=Path)
    cli.add_argument("--jobs", type=Path)
    cli.add_argument("--prepare", action="store_true")
    args = cli.parse_args()
    if args.prepare:
        ensure(args.name == "stable")
        prepare_stable(args.jobs, args.private)
    elif args.root:
        data = extract(args.root, args.jobs, args.private, stable=args.name == "stable")
        report = analyze(data)
        raw = json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
        path = args.folder / ("v06-" + args.name + ".json")
        with path.open("x") as out:
            out.write(raw)
        with (args.folder / ("v06-" + args.name + "-analysis.json")).open("x") as out:
            out.write(
                json.dumps(
                    dict(source=digest(raw.encode()), **report),
                    sort_keys=True,
                    allow_nan=False,
                    separators=(",", ":"),
                )
                + "\n"
            )
        print("sealed", digest(raw.encode()))
    else:
        print("reduced", verify(args.folder, args.name)["numerical_gate"])
