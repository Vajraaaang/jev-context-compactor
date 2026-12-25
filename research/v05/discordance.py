"""Post-grading packet audit. Use sealed numerical observations without making requests."""

import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from jev_compactor.tiles import ranked
from research.provenance import DATA
from research.v05.grading import longbench_labels
from research.v05.packets import by_number
from research.v05.public import (
    CHOICE_LIMIT,
    PRIMARY,
    SCORE_LIMITS,
    bounded_measure,
    choice,
    context,
    control,
    digest,
    ensure,
    file_digest,
    jc,
    numeric_score,
    split,
    transcript,
)

PRIMARY_TAGS = ("lbcal_reader", "lbmain_reader")


def views(selection):
    return {
        int(x.id[1:]): x.retained for x in selection.audit if x.id.startswith("r") and x.retained
    }


def reconstruct(item, source, receipts):
    """Align selection, rank and batch to source byte intervals, never to an answer key."""
    parts = tuple(split(item.context))
    ensure("".join(parts) == item.context)
    h = transcript(jc, parts)
    i = item.number
    b = source[i, "bm25"]
    ctx = context(h, item.task, PRIMARY)
    bm = control(ctx, item.task, "bm25", wire_limit=CHOICE_LIMIT if "pre_wire" in b else None)
    bm.verify(h, item.task)
    ensure(bm.stdin_sha256 == b["packet"] and digest(choice(bm.stdin).body) == b["reader"])
    base = views(bm)
    lengths = [len(x.encode()) for x in parts]
    ensure(all(spans == ((0, lengths[g]),) for g, spans in base.items()))
    out = dict(i=i, lengths=lengths, lexical=sorted(base), kept={}, tiles=[], ranks=[])
    j = source[i, "v05"]
    if j["status"] != "packed":
        ensure(j["status"] == "plan_limit" and not j["scores"] and not j["reader"])
        return out
    kwargs = dict(measure=bounded_measure(PRIMARY)) if "pre_wire" in j else {}
    p = jc.plan(h, item.task, PRIMARY, **SCORE_LIMITS, **kwargs)
    ensure([digest(q.body) for q in p.requests] == j["scores"])
    result = p.resolve(
        numeric_score(jc, q, receipts[k]) for q, k in zip(p.requests, j["scores"], strict=True)
    )
    p.verify(result)
    result.verify(h, item.task, **kwargs)
    ensure(result.stdin_sha256 == j["packet"] and digest(choice(result.stdin).body) == j["reader"])
    ensure(result.after == j["after"])
    out["kept"] = views(result)
    candidates = iter(p._options)
    for batch, q in enumerate(p.requests):
        for _ in range(q.count):
            tile = next(candidates)
            ensure(tile.views[-1].block.id == f"r{tile.index}")
            for a, b in tile.views[-1].ranges:
                out["tiles"].append((tile.index, a, b, batch))
    ensure(next(candidates, None) is None)
    for priority, (_, g, ranges) in enumerate(ranked(p._options, result.receipts), 1):
        for a, b in ranges[-1]:
            out["ranks"].append((g, a, b, priority))
    for name in ("ranks", "tiles"):
        offsets = [0] * len(parts)
        for g, a, b, _ in sorted(out[name]):
            ensure(offsets[g] == a < b <= lengths[g])
            offsets[g] = b
        ensure(offsets == lengths)
    return out


def private_map(root, folder, dest):
    """Reconstruction needs the cleared dataset. The temporary map stays outside Git."""
    os.umask(0o077)
    original = json.loads((DATA / "v05-lb4096.json").read_bytes())
    source = {}
    for tag in PRIMARY_TAGS:
        payload = json.loads((folder / (tag + ".map")).read_bytes())
        ensure(payload["job"]["sha"] == file_digest(folder / (tag + ".jsonl")))
        for z in payload["rows"]:
            key = z["i"], z["arm"]
            ensure(key not in source)
            source[key] = z
    ensure(len(source) == 503 * 6)
    receipts = json.loads((folder / "receipts.json").read_bytes())
    ensure({x["i"] for x in original["items"]} == set(range(503)))
    with dest.open("x") as output:
        for item in by_number(root, range(503)):
            row = reconstruct(item, source, receipts)
            output.write(json.dumps(row, separators=(",", ":")) + "\n")


def read_map(path):
    with path.open("rb") as f:
        for i, line in enumerate(f):
            row = json.loads(line)
            ensure(row["i"] == i)
            row["kept"] = {int(k): v for k, v in row["kept"].items()}
            yield row


def geometry(row):
    """Whether the two readers saw the same source bytes is distinct from relevance."""
    lengths, kept = row["lengths"], row["kept"]
    bm = set(row["lexical"])
    sizes = {g: sum(b - a for a, b in spans) for g, spans in kept.items()}
    split_batches = defaultdict(set)
    for g, _, _, batch in row["tiles"]:
        split_batches[g].add(batch)
    split_read = {g for g, batches in split_batches.items() if len(batches) > 1}
    return dict(
        n=len(lengths),
        original=sum(lengths),
        bm=len(bm),
        jev=len(kept),
        partial=sum(size < lengths[g] for g, size in sizes.items()),
        shared=len(bm & set(kept)),
        shared_bytes=sum(sizes.get(g, 0) for g in bm),
        bm_bytes=sum(lengths[g] for g in bm),
        jev_bytes=sum(sizes.values()),
        split_batches=len(split_read),
        split_delivered=len(set(kept) & split_read),
        split_lexical=len(bm & split_read),
    )


def inspect(path, items):
    rows = []
    for row, item in zip(read_map(path), sorted(items, key=lambda it: it["i"]), strict=True):
        ensure(row["i"] == item["i"])
        j = item["arms"]["v05"]["earned"]
        b = item["arms"]["bm25"]["earned"]
        status = "both" if j == b == 1 else "win" if j else "loss" if b else "neither"
        ensure((j is None) == (not row["tiles"]))
        rows.append(dict(i=row["i"], pair=status, refused=int(j is None), **geometry(row)))
    return rows


def group(rows):
    eligible = [x for x in rows if not x["refused"]]
    return dict(
        assigned=len(rows),
        answered=len(eligible),
        no_overlap=sum(not x["shared"] for x in eligible),
        partial=sum(x["partial"] > 0 for x in eligible),
        split=sum(x["split_batches"] > 0 for x in eligible),
        split_delivered=sum(x["split_delivered"] > 0 for x in eligible),
        split_lexical=sum(x["split_lexical"] > 0 for x in eligible),
        shared_bytes=sum(x["shared_bytes"] for x in eligible),
        lexical_bytes=sum(x["bm_bytes"] for x in eligible),
        jev_bytes=sum(x["jev_bytes"] for x in eligible),
    )


def groups(rows):
    ensure(Counter(r["pair"] for r in rows) == dict(win=82, loss=47, both=199, neither=175))
    return {
        k: group([r for r in rows if r["pair"] == k]) for k in ("win", "loss", "both", "neither")
    }


def span(row, g, a, b):
    """A manually inspected source span. Offsets are bytes in the neutral read."""
    ensure(0 <= a < b <= row["lengths"][g])
    spans = row["kept"].get(g, [])
    retained = sum(max(0, min(b, y) - max(a, x)) for x, y in spans)
    loc = {}
    for name in ("ranks", "tiles"):
        pieces = [(x, y, v) for number, x, y, v in row[name] if number == g and a < y and x < b]
        ensure(sum(min(b, y) - max(a, x) for x, y, _ in pieces) == b - a)
        loc[name] = sorted({v for x, y, v in pieces})
    return dict(
        group=g,
        begin=a,
        end=b,
        retained=retained,
        bm25=int(g in row["lexical"]),
        edge_gap=int(
            not retained and any(y <= a for _, y in spans) and any(x >= b for x, _ in spans)
        ),
        **loc,
    )


# Post hoc examples. No passages, prompts, reference letters or predicted text.
ANCHORS = {
    26: [(9, 3130, 3380)],
    28: [(18, 2250, 2950)],
    106: [(14, 313, 440), (14, 4705, 4890)],
    155: [(23, 900, 1160)],
    159: [(238, 4300, 4440)],
    186: [(1, 2960, 3015)],
    187: [(5, 3530, 4150)],
    217: [(75, 1880, 2120), (75, 3220, 3880), (78, 1225, 1470)],
    259: [(6, 80, 590), (26, 3760, 3845)],
    307: [(188, 361, 367)],
    327: [(4, 5040, 5370)],
    448: [(14, 1530, 1950), (15, 2790, 2970)],
    466: [(2, 1630, 2212), (12, 1420, 1540), (51, 5570, 5730)],
}
GAMES = (229, 306, 402, 414)


def game(item, row, gold):
    """Confirm the entire record is visible, then recompute the relevant statistic."""
    _, options = item.task.rsplit("\nChoices:\n", 1)
    candidates = {k: int(v) for k, v in re.findall(r"\(([A-D])\) player_(\d+)", options)}
    ensure(len(candidates) == len(set(candidates.values())) == 4)
    start = item.context.index("[", item.context.index('"round_records"'))
    rounds, size = json.JSONDecoder().raw_decode(item.context[start:])
    end = len(item.context[: start + size].encode())
    evidence = span(row, 0, 0, end)
    ensure(evidence["retained"] == end and len(rounds) == 20)
    players = range(10)
    ensure(all(len(r["responses"]) == len(players) for r in rounds))

    def compared(scores):
        best = max(scores.values())
        keyed = scores[candidates[gold]]
        return dict(
            global_ties=sum(v == best for v in scores.values()),
            at_global_max=int(keyed == best),
            tied_offered=sum(scores[i] == keyed for i in candidates.values()),
            higher_offered=sum(scores[i] > keyed for i in candidates.values()),
        )

    if item.number in (306, 414):
        values = {i: sum(r["responses"][i] for r in rounds) for i in players}
        result = {"total": compared(values)}
    else:
        result = {}
        for mode in ("shared", "sole", "fractional"):
            weights = [
                dict(
                    shared=1, sole=int(r["winner_num"] == 1), fractional=1 / max(r["winner_num"], 1)
                )[mode]
                for r in rounds
            ]
            values = {
                i: sum(
                    w
                    for r, w in zip(rounds, weights, strict=True)
                    if r["responses"][i] == r["winner"]
                )
                for i in players
            }
            result[mode] = compared(values)
    return dict(rows=len(rounds), evidence=evidence, comparisons=result)


def reduce_audit(root, path):
    primary = DATA / "v05-lb4096.json"
    data = json.loads(primary.read_bytes())["items"]
    rows = inspect(path, data)
    index = {r["i"]: r for r in read_map(path)}
    cases = sorted([*ANCHORS, *GAMES])
    ensure(set(cases) <= {r["i"] for r in rows if r["pair"] == "loss" and not r["refused"]})
    labels = longbench_labels(root / "longbench.json")
    examples = {}
    for item in by_number(root, cases):
        i = item.number
        row = index[i]
        if i in GAMES:
            examples[str(i)] = game(item, row, labels[i][0])
        else:
            examples[str(i)] = dict(spans=[span(row, *r) for r in ANCHORS[i]])
    return dict(primary=file_digest(primary), rows=rows, groups=groups(rows), examples=examples)


def grams(text):
    words = [x.casefold() for x in re.findall(r"\w+", text)]
    return {tuple(words[i : i + 5]) for i in range(len(words) - 4)}


def audit_fragments(row, parts, target, distractors):
    """Literal support proxy. It can neither prove relevance nor decide a cause of error."""
    keys = grams(target).difference(*(grams(v) for v in distractors))
    keys = {x for x in keys if sum(map(len, x)) >= 20 and len(set(x)) >= 2}
    ensure(len(parts) == len(row["lengths"]))
    present, kept, bm, edges = set(), set(), set(), set()
    batches = defaultdict(set)
    tiles = defaultdict(list)
    for g, a, b, k in row["tiles"]:
        tiles[g].append((a, b, k))
    initial = {t[0] for t in keys}
    if keys:
        for g, part in enumerate(parts):
            if not part:
                continue
            matches = list(re.finditer(r"\w+", part))
            for i in range(len(matches) - 4):
                if matches[i].group().casefold() not in initial:
                    continue
                key = tuple(v.group().casefold() for v in matches[i : i + 5])
                if key not in keys:
                    continue
                a = len(part[: matches[i].start()].encode())
                b = len(part[: matches[i + 4].end()].encode())
                present.add(key)
                if g in row["lexical"]:
                    bm.add(key)
                spans = row["kept"].get(g, ())
                if any(u <= a and b <= v for u, v in spans):
                    kept.add(key)
                if any(v <= a for _, v in spans) and any(u >= b for u, _ in spans):
                    edges.add(key)
                batches[key].update(k for c, d, k in tiles[g] if c <= a and b <= d)
    separate = bool(
        len(present) >= 2 and all(batches.values()) and not set.intersection(*batches.values())
    )
    return dict(
        eligible=len(keys),
        present=len(present),
        kept=len(kept),
        bm25=len(bm),
        gap_only=len(edges - kept),
        separate=int(separate),
        missing_from_batches=sum(not v for v in batches.values()),
    )


def fragments(root, path):
    """Read labels only after the scored and compressed views are immutable."""
    from research.v05.public import LB_HASH, LETTERS

    release = root / "longbench.json"
    ensure(file_digest(release) == LB_HASH)
    result = []
    iterator = read_map(path)
    with release.open("rb") as f:
        raw = []
        for line in f:
            if line.strip() == b"{":
                ensure(not raw)
                raw = [line]
            elif raw:
                raw.append(line)
                if line.strip() in (b"}", b"},"):
                    d = json.loads(b"".join(raw).rstrip().rstrip(b","))
                    raw = []
                    row = next(iterator)
                    ensure(row["i"] == len(result))
                    key = d["answer"]
                    ensure(key in tuple(LETTERS))
                    target = d["choice_" + key]
                    other = [d["choice_" + c] for c in LETTERS if c != key]
                    parts = tuple(split(d["context"]))
                    ensure([len(c.encode()) for c in parts] == row["lengths"])
                    record = audit_fragments(row, parts, target, [d["question"], *other])
                    result.append(dict(i=row["i"], **record))
    ensure(len(result) == 503 and not raw and next(iterator, None) is None)
    return result


def fragment_groups(rows, values):
    by_condition = defaultdict(Counter)
    for r, v in zip(rows, values, strict=True):
        ensure(r["i"] == v["i"])
        ensure(0 <= v["kept"] <= v["present"] <= v["eligible"])
        ensure(0 <= v["bm25"] <= v["present"] and v["gap_only"] <= v["present"] - v["kept"])
        if r["refused"]:
            continue
        c = by_condition[r["pair"]]
        c["assigned"] += 1
        c["present"] += int(v["present"] > 0)
        c["kept"] += int(v["kept"] > 0)
        c["bm25"] += int(v["bm25"] > 0)
        c["both"] += int(v["bm25"] > 0 and v["kept"] > 0)
        c["separate"] += v["separate"]
        c["gap_only"] += int(v["gap_only"] > 0)
        c["not_seen_intact"] += int(v["missing_from_batches"] > 0)
    return {k: dict(v) for k, v in by_condition.items()}


def verify_audit(record, folder=DATA):
    primary = folder / "v05-lb4096.json"
    ensure(file_digest(primary) == record["primary"])
    items = json.loads(primary.read_bytes())["items"]
    rows = record["rows"]
    ensure(groups(rows) == record["groups"])
    ensure(fragment_groups(rows, record["literal"]) == record["fragment_groups"])
    for i, (x, row) in enumerate(zip(items, rows, strict=True)):
        ensure(i == x["i"] == row["i"])
        j = x["arms"]["v05"]["earned"]
        b = x["arms"]["bm25"]["earned"]
        ensure(
            row["pair"] == ("both" if j == b == 1 else "win" if j else "loss" if b else "neither")
        )
        ensure(row["refused"] == int(j is None))
        ensure(0 <= row["shared"] <= min(row["jev"], row["bm"]) <= row["n"])
        ensure(0 <= row["shared_bytes"] <= min(row["jev_bytes"], row["bm_bytes"]))
        ensure((row["shared_bytes"] == 0) == (row["shared"] == 0))
        ensure(0 <= row["partial"] <= row["jev"] and (j is None) == (row["jev"] == 0))
        ensure(row["split_batches"] >= max(row["split_delivered"], row["split_lexical"]))
    examples = record["examples"]
    ensure(set(examples) == {str(i) for i in (*ANCHORS, *GAMES)})
    for k, case in examples.items():
        i = int(k)
        ensure(rows[i]["pair"] == "loss" and not rows[i]["refused"])
        if i in GAMES:
            ensure(case["rows"] == 20)
            spans = [case["evidence"]]
            ensure(spans[0]["retained"] == spans[0]["end"] and spans[0]["begin"] == 0)
        else:
            spans = case["spans"]
            ensure([(s["group"], s["begin"], s["end"]) for s in spans] == ANCHORS[i])
        for s in spans:
            ensure(0 <= s["retained"] <= s["end"] - s["begin"])
            ensure(0 <= s["group"] < rows[i]["n"] and min(s["ranks"]) >= 1)
            ensure(
                0 <= min(s["tiles"]) <= max(s["tiles"]) < items[i]["arms"]["v05"]["score_requests"]
            )
            ensure(not s["edge_gap"] or not s["retained"])


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scratch", type=Path)
    cli.add_argument("--receipts", type=Path)
    cli.add_argument("--reduce", type=Path)
    args = cli.parse_args()
    path = args.scratch / "longbench-geometry.jsonl"
    ensure(bool(args.receipts) != bool(args.reduce))
    if args.receipts:
        private_map(args.scratch, args.receipts, path)
    else:
        audit = reduce_audit(args.scratch, path)
        details = fragments(args.scratch, path)
        audit.update(literal=details, fragment_groups=fragment_groups(audit["rows"], details))
        verify_audit(audit)
        with args.reduce.open("x") as dest:
            dest.write(json.dumps(audit, sort_keys=True, separators=(",", ":")) + "\n")
