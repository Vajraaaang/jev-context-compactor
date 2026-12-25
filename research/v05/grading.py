"""Grade after blind packet construction. Keep predictions, labels and source text private."""

import ast
import json
import re
from collections import defaultdict

from research.v05.public import (
    ARMS,
    DIFFICULTY,
    DOMAINS,
    LB_HASH,
    LENGTH,
    LETTERS,
    digest,
    ensure,
    file_digest,
    split,
)
from research.v05.statistics import RATE

PARSER = "ab63f77866a1c0dc770582bc3fe6b014c3b4be4667399b0ee267075780c6a138"
RULER_EVAL = "b9a5fcbded7209663d97670496c74dbcd6358ddbe3d9887a0c5f0c4f974bfe1c"
RULER_METRICS = "6740467c17b8dc06b6b30f4f97e54ce8de81db0dd879f1538d0b6b5727f4bd5f"


def functions(path, expected, *names):
    """Compile only the named, pinned offline grading functions, never the upstream client."""
    source = path.read_bytes()
    ensure(digest(source) == expected)
    tree = ast.parse(source)
    tree.body = [node for node in tree.body if type(node) is ast.FunctionDef and node.name in names]
    ensure(len(tree.body) == len(names))
    ns = {"re": re}
    exec(compile(tree, path.name, "exec"), ns)
    return tuple(ns[k] for k in names)


def union_ns(records):
    ranges = sorted((r["end_ns"] - r["ns"], r["end_ns"]) for r in records)
    end = total = 0
    for a, b in ranges:
        ensure(0 < a < b)
        total += max(0, b - max(a, end))
        end = max(b, end)
    return total


def costs(row, receipts):
    """Standalone warm-input cost. Count a shared body once per arm and item."""
    scores = list(dict.fromkeys(row.get("scores", [])))
    ids = list(
        dict.fromkeys(
            x for x in (row.get("initial_reader"), row.get("decision"), row.get("reader")) if x
        )
    )
    s = [receipts[x] for x in scores if x in receipts]
    r = [receipts[x] for x in ids if x in receipts]
    ensure(all(x["kind"] == "score" for x in s) and all(x["kind"] == "choice" for x in r))
    ensure(not set(scores).intersection(ids))
    ensure(all(x["cost"] == x["input"] * RATE for x in s + r))
    d = {}
    for prefix, values in (("score", s), ("reader", r)):
        d[prefix + "_requests"] = len(values)
        for k in ("input", "output", "cost"):
            d[prefix + "_" + ("nano" if k == "cost" else k)] = sum(x[k] for x in values)
        d["local_" + prefix] = sum(x["local"] for x in values)
    d.update(
        remote_reader_input=d["reader_input"],
        held_nano=sum(x["held"] for x in s + r),
        absent=len(scores) + len(ids) - len(s) - len(r),
        invalid=sum(x["status"] != "ok" for x in s + r),
    )
    d["active_ns"] = union_ns(s + r)
    return d


def base_cell(row, receipts):
    d = costs(row, receipts)
    wall = sum(row.get(k, 0) for k in ("plan_wall", "pack_wall", "action_wall", "fetch_wall"))
    cpu = sum(row.get(k, 0) for k in ("plan_cpu", "pack_cpu", "action_cpu", "fetch_cpu"))
    d.update(
        status=row["status"],
        earned=None,
        possible=1,
        after=row.get("after"),
        before=row["before"],
        trigger=int(row["trigger"]),
        wire=row.get("wire"),
        wall_ns=wall + d["active_ns"],
        cpu_ns=cpu,
        rss=row["rss"],
        repacked=int("pre_wire" in row),
    )
    if "detail" in row:
        ensure(
            row["detail"]
            in (
                "too many Jev requests",
                "Jev plan exceeds the aggregate request byte budget",
                "too many Jev pages for one decision",
                "too many Jev questions for one decision",
            )
        )
        d["limit"] = row["detail"]
    return d


def longbench_labels(path):
    ensure(file_digest(path) == LB_HASH)
    labels = []
    with path.open("rb") as f:
        raw = []
        for line in f:
            if line.strip() == b"{":
                ensure(not raw)
                raw = [line]
            elif raw:
                raw.append(line)
                if line.strip() in (b"}", b"},"):
                    rec = json.loads(b"".join(raw).rstrip().rstrip(b","))
                    raw = []
                    ensure(rec["answer"] in tuple(LETTERS))
                    labels.append(
                        (
                            rec["answer"],
                            DOMAINS.index(rec["domain"]),
                            LENGTH.index(rec["length"]),
                            DIFFICULTY.index(rec["difficulty"]),
                        )
                    )
    ensure(len(labels) == 503 and not raw)
    return labels


def grade_longbench(root, rows, receipts, calibrated, *, recovery=False, marginals=None):
    (extract,) = functions(root / "longbench/pred.py", PARSER, "extract_answer")
    gold = longbench_labels(root / "longbench.json")
    results = {}
    for row in rows:
        i = row["i"]
        ensure(type(i) is int and 0 <= i < len(gold))
        answer, d, length, h = gold[i]
        ensure((d, length, h) == (row["d"], row["l"], row["h"]))
        item = results.setdefault(
            i, dict(i=i, d=d, l=length, h=h, cal=int(i in calibrated), arms={})
        )
        ensure(row["arm"] not in item["arms"])
        record = base_cell(row, receipts)
        item["arms"][row["arm"]] = record
        if recovery:
            record.update(
                recovered=int(row.get("fetch_bytes", 0) > 0), evidence=row.get("fetch_bytes", 0)
            )
        if row["status"] != "packed":
            continue
        result = receipts.get(row["reader"])
        if not result or result["status"] != "ok":
            record["status"] = "reader_unavailable"
            continue
        ensure(not record["invalid"] and not record["absent"])
        ensure(row["wire"] <= (24000 if row["arm"] == "full" else 22500))
        letter = result["values"][0][0]
        ensure(type(letter) is int and 0 <= letter < 4)
        parsed = extract(f"The correct answer is ({LETTERS[letter]})")
        ensure(parsed == LETTERS[letter])
        record.update(earned=int(parsed == answer), status="graded")
        if marginals is not None:
            # No per-item answer or prediction enters a published artifact.
            m = marginals.setdefault(row["arm"], dict(choices=[0] * 4, ties=0, identical=0))
            m["choices"][letter] += 1
            probs = result["values"][0][2:]
            ensure(len(probs) == 4)
            m["ties"] += int(probs.count(max(probs)) > 1)
            m["identical"] += int(len(set(probs)) == 1)
    expected = {i for i, (_, d, _, _) in enumerate(gold) if not recovery or d in (3, 4)}
    arms = set(ARMS) if recovery else {*ARMS, "full"}
    ensure(set(results) == expected and all(x["arms"].keys() == arms for x in results.values()))
    return [results[k] for k in sorted(results)]


def covered_parts(text, kept):
    """Reconstitute contiguous source ranges only. Never bridge an omitted gap."""
    raw = text.encode()
    cursor = last = 0
    out = []
    for n, part in enumerate(split(text)):
        b = part.encode()
        for i, j in kept.get("r" + str(n), ()):
            ensure(0 <= i <= j <= len(b) and last <= cursor + i)
            a, z = cursor + i, cursor + j
            ensure(raw[a:z] == b[i:j])
            if out and a == last:
                out[-1][1] = z
            else:
                out.append([a, z])
            last = z
        cursor += len(b)
    ensure(cursor == len(raw))
    return [raw[i:j].decode() for i, j in out]


def evidence(family, context, kept, truth):
    parts = covered_parts(context, kept)

    def hit(x):
        return any(x in p for p in parts)

    if family == "vt":
        keys = [
            re.search(r"\bVAR " + re.escape(v) + r" = (?:VAR )?[A-Z0-9]+\b", context) for v in truth
        ]
        ensure(all(keys))
        retained = sum(hit(m.group()) for m in keys)
    else:
        retained = sum(hit(x) for x in truth)
    if family.startswith("qa"):
        return int(retained > 0), 1
    return retained, len(truth)


def ruler_grader(root):
    p = root / "ruler/scripts/eval"
    (post,) = functions(p / "evaluate.py", RULER_EVAL, "postprocess_pred")
    all_targets, any_target = functions(
        p / "synthetic/constants.py", RULER_METRICS, "string_match_all", "string_match_part"
    )

    def grade(family, prediction, truth):
        cleaned = post(prediction, {})
        ensure(truth and all(type(t) is str and t for t in truth))
        hits = sum(t.lower() in cleaned.lower() for t in truth)
        if family.startswith("qa"):
            k, n, metric = int(hits > 0), 1, any_target
        else:
            k, n, metric = hits, len(truth), all_targets
        ensure(metric([cleaned], [truth]) == round(100 * (k / n), 2))
        return k, n

    return grade


def physical(assigned, receipts):
    """Unique physical cost, independent of per-arm cost and order of first use."""
    shared = defaultdict(set)
    for r in assigned:
        for key in [
            *r.get("scores", []),
            r.get("initial_reader"),
            r.get("decision"),
            r.get("reader"),
        ]:
            if key is not None:
                shared[key].add((r["i"], r["arm"]))
    rows = [receipts[k] for k in shared if k in receipts]
    return dict(
        logical=sum(len(v) for v in shared.values()),
        calls=len(rows),
        absent=len(shared) - len(rows),
        shared=sum(len(v) > 1 for v in shared.values()),
        **{
            k: sum(r[k] for r in rows) for k in ("cost", "held", "input", "output", "local", "wire")
        },
    )


def grade_ruler(root, series, n, packets, outputs, receipts):
    from research.v05.ruler import FAMILIES, assignments, samples

    grade = ruler_grader(root)
    observed = {}
    for path in outputs:
        for raw in path.read_bytes().splitlines():
            r = json.loads(raw)
            key = (r["i"], r["arm"])
            ensure(key not in observed)
            observed[key] = r
    inputs = {}
    for path in packets:
        with path.open("rb") as stream:
            for raw in stream:
                r = json.loads(raw)
                key = (r["i"], r["arm"])
                ensure(key not in inputs)
                if r["status"] == "packed":
                    ensure(digest(r.pop("stdin").encode()) == r["packet"])
                    r.pop("schema")
                inputs[key] = r
    previous = None
    items = []
    for sample, (i, length, name, j) in zip(
        samples(root, series, n), assignments(series, n), strict=True
    ):
        ensure(i == sample.number and FAMILIES[sample.domain] == name)
        f = root / ("ruler-" + series) / str(length) / name / "validation.jsonl"
        if previous != f:
            dataset = [json.loads(raw) for raw in f.read_bytes().splitlines()]
            previous = f
        x = dataset[j]
        truth = x["outputs"]
        item = dict(i=i, d=sample.domain, l=length, generated=x["length"], arms={})
        for arm in ARMS:
            key = (i, arm)
            r = inputs.pop(key)
            pred = observed.pop(key)
            ensure(r["l"] == length and r["d"] == sample.domain)
            c = base_cell(r, receipts)
            item["arms"][arm] = c
            if r["status"] == "packed":
                retained, targets = evidence(name, sample.context, r["retained"], truth)
            else:
                retained, targets = 0, 1 if name.startswith("qa") else len(truth)
            c.update(retained=retained, targets=targets, complete=int(retained == targets))
            if r["status"] != "packed":
                ensure(pred["status"] == r["status"])
                continue
            if pred["status"] != "ok":
                ensure(
                    pred["status"] in ("context_overflow", "interrupted", "unavailable", "timeout")
                )
                c["status"] = pred["status"]
                continue
            ensure(0 < pred["prompt"] + pred["output"] <= 8192)
            k, m = grade(name, pred["text"], truth)
            c.update(
                status="graded",
                earned=k,
                possible=m,
                reader_input=pred["prompt"],
                reader_local_out=pred["output"],
                reader_wall_ns=pred["ns"],
                local_reuse=int(pred["reuse"]),
                mlx_peak=pred["peak"],
            )
            c["cpu_ns"] += pred["cpu"]
            c["wall_ns"] += pred["ns"]
            c["rss"] = max(c["rss"], pred["rss"])
        items.append(item)
    ensure(not inputs and not observed)
    return items
