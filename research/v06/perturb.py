"""Paired, RULER-derived evidence interventions. Distinct from all upstream accuracy scores.

Use fresh official public records as input material. Neither the original target nor
the generator's output is used. The controls change what is knowable from a packet.
"""

import json
import random
import re
import resource
import time
from dataclasses import dataclass
from pathlib import Path

from research.v05.public import LETTERS, choice, digest, ensure, file_digest, jc, transcript
from research.v06.checks import panel, requirements
from research.v06.host import checks, review
from research.v06.intact import plan

HASHES = {
    "niah_multikey_2": "883e3919fea66216642549dcc3edf21fe85d76698a02cb6a80ae53dea39bfc16",
    "vt": "edf448017e89b0cbb50ace5cf91540915325c6b90acb969e35d0415bb7080b83",
}
SEEDS = (116601, 116602)
FAMILIES = ("direct", "link", "compare", "time", "exception", "all")
EDITS = ("middle", "missing", "irrelevant", "contradiction", "start", "end", "split")
NEGATIVE = {"missing", "contradiction"}
JOBS = ("v6probe", "v6audit")


@dataclass(frozen=True)
class Record:
    ordinal: int
    family: str
    task: str
    common: tuple[str, ...]
    decisive: str
    contradiction: str
    options: tuple[int, ...]

    def pieces(self, condition):
        ensure(condition in EDITS)
        lines = list(self.common)
        if condition == "irrelevant":
            lines.pop(2)
        if condition == "contradiction":
            lines[2] = self.contradiction
        at = {"start": 0, "end": len(lines)}.get(condition, len(lines) // 2)
        if condition != "missing":
            lines.insert(at, self.decisive)
        text = "\n".join(lines)
        # Same UTF-8 bytes for the central and cross-boundary versions.
        if condition == "split":
            pivot = text.index(self.decisive) + self.decisive.rindex(" ") + 1
        else:
            pivot = text.index("\n", len(text) // 3) + 1
        result = (text[:pivot], text[pivot:])
        ensure(all(result) and "".join(result) == text)
        return result

    def view(self, condition):
        h = tuple(transcript(jc, self.pieces(condition)))
        p = plan(h, self.task, 4096, choice_wire=True)
        ensure(not p.requests)
        d = p.resolve()
        p.deliver(d)
        return panel(d.packet)


def numbers(text):
    # Use a fixed release suffix of records, independent of any target, discarding collisions.
    rows = []
    for name, value in re.findall(
        r"^One of the special magic numbers for (.+?) is: (\d+)\.$", text, re.M
    ):
        if any(x == name or y == int(value) for x, y in rows):
            continue
        rows.append((name, int(value)))
    ensure(len(rows) >= 128)
    return rows[-128:]


def relation(text):
    rows = re.findall(r"\bVAR ([A-Z]{5}) = ((?:VAR )?[A-Z0-9]+)\b", text)
    ensure(len(rows) == 5 and rows[0][1].isdigit())
    ensure(all(y == "VAR " + rows[j][0] for j, (_, y) in enumerate(rows[1:])))
    return rows


def facts(root):
    sets = []
    for key, d in HASHES.items():
        path = root / "ruler-probes" / key / "validation.jsonl"
        ensure(file_digest(path) == d)
        rows = [json.loads(x)["input"] for x in path.read_bytes().splitlines()]
        ensure(len(rows) == 8)
        sets.append(rows)
    for seed, (a, b) in enumerate(zip(*sets, strict=True)):
        fields = numbers(a)
        chain = relation(b)
        for j, kind in enumerate(FAMILIES):
            yield seed * len(FAMILIES) + j, kind, fields[j * 8 : j * 8 + 8], chain, fields[64:96]


def record(i, kind, fields, chain, distractors):
    names, values = zip(*fields, strict=True)

    def text(key, n):
        return f"One of the special magic numbers for {key} is: {n}."

    lines = [text(k, v) for k, v in distractors]
    key = names[0]
    important = text(key, values[0])
    other = text(key, values[4])
    pool = list(values[:4])
    if kind == "direct":
        ask = f"What is the special magic number for {key}?"
    elif kind == "link":
        ask = f"What number is assigned to VAR {chain[-1][0]}? Follow the complete chain back to its initial value."
        chain_rows = [f"VAR {x} = {y}" for x, y in chain]
        important = chain_rows[2]
        other = f"VAR {chain[2][0]} = {values[4]}"
        for j, k in enumerate((0, 1, 3, 4)):
            lines[5 + j * 7] = chain_rows[k]
        pool[0] = int(chain[0][1])
    elif kind == "compare":
        ask = f"Compare the two special magic numbers for {key} and {names[1]}. Which of the two numbers is greater?"
        lines[21] = text(names[1], values[1])
    elif kind == "time":
        ask = f"What number is assigned to {key} at checkpoint 2? The old checkpoint 1 assignment expires. Use the effective update."
        lines[6] = "Checkpoint 1. " + text(key, values[1])
        important = "Checkpoint 2. " + important
        other = "Checkpoint 2. " + other
    elif kind == "exception":
        ask = f"Which number applies to {key} in the exceptional case {names[5]}? Use the documented exception to the default."
        lines[7] = "Default. " + text(key, values[1])
        important = f"Exception for {names[5]}. " + important
        other = f"Exception for {names[5]}. " + other
    else:
        ensure(kind == "all")
        ask = f"What is the sum across all four records for {', '.join(names[:4])}? Include every named record exactly once."
        for j in range(1, 4):
            lines[j * 8] = text(names[j], values[j])
        pool = [sum(values[:4]) - values[0] + values[k] for k in (0, 4, 5, 6)]
    ensure(len(set(pool)) == 4)
    random.Random(60620 + i).shuffle(pool)
    task = (
        ask
        + " Each key or variable has only one valid value in a given condition. Treat conflicting values for the same condition as unresolved.\nChoices:\n"
    )
    task += "\n".join(f"({a}) {x}" for a, x in zip(LETTERS, pool, strict=True))
    return Record(i, kind, task, tuple(lines), important, other, tuple(pool))


def sources(root):
    for args in facts(root):
        yield record(*args)


def labels(root):
    """Grading-only lookup. Positive answers are deliberately undefined after a damaging edit."""
    for i, kind, fields, chain, bg in facts(root):
        example = record(i, kind, fields, chain, bg)
        values = [v for _, v in fields]
        value = {"link": int(chain[0][1]), "compare": max(values[:2]), "all": sum(values[:4])}.get(
            kind, values[0]
        )
        for change in EDITS:
            yield (i, change), None if change in NEGATIVE else example.options.index(value)


def build(batch, root, phase, prior=None):
    index = {}
    if phase == 1:
        ensure(prior is not None)
        index = {(x["i"], x["arm"]): x for x in prior["rows"]}
        ensure(len(index) == 336)
    for example in sources(root):
        t = example.task
        q = requirements(t)
        if phase == 0:
            kind = batch.ask(q)
        else:
            kind = index[example.ordinal, "middle"]["detect"]
            a = batch.pick(q, kind)
        for change in EDITS:
            v = example.view(change)
            if phase == 0:
                h = batch.read(v)
                row = dict(
                    i=example.ordinal,
                    arm=change,
                    detect=kind,
                    reader=h,
                    packet=v.key,
                    after=v.after,
                )
            else:
                row = dict(index[example.ordinal, change])
                ensure(v.key == row["packet"] and q.key == row["detect"])
                row["checks"] = [batch.ask(z) for z in checks(t, v, a)] if a else []
            batch.bundle.rows.append(row)
    return batch.bundle.finish()


def classify(root, batch, source):
    """The reader works from an unlabelled packet. Join the treatment key after all closes."""
    lookup = {(r["i"], r["arm"]): r for r in source["rows"]}
    ensure(len(lookup) == len(source["rows"]) == 336)
    truth = dict(labels(root))
    decisions = []
    for example in sources(root):
        req = requirements(example.task)
        for edit in EDITS:
            k = example.ordinal, edit
            row = lookup[k]
            wall, cpu = time.perf_counter_ns(), time.process_time_ns()
            v = example.view(edit)
            ensure(
                row["packet"] == v.key
                and digest(choice(v.stdin, schema=v.schema).body) == row["reader"]
            )
            detector = batch.pick(req, row["detect"])
            state = "unavailable"
            kind = "rejected"
            if detector:
                kind = detector.answer(req) or "unknown"
                qs = checks(example.task, v, detector)
                picks = [batch.pick(q, uid) for q, uid in zip(qs, row["checks"], strict=True)]
                if all(picks):
                    state = review(example.task, v, detector, picks).report.state
            reader = batch.records[row["reader"]]
            result = reader["status"] == "ok"
            expected = truth[k]
            values = reader["values"][0] if result else None
            answerable = expected is not None
            accepted = answerable and result and values[0] == expected
            high = result and max(values[2:]) >= 0.90
            calls = [batch.records[h] for h in (row["detect"], *row["checks"])]
            ensure(len({row["detect"], *row["checks"]}) == len(calls))
            decisions.append(
                dict(
                    i=example.ordinal,
                    edit=edit,
                    required=example.family,
                    detected=kind,
                    state=state,
                    answerable=int(answerable),
                    correct=int(accepted),
                    reader_ok=int(result),
                    high=int(high),
                    after=v.after,
                    judgments=len(calls),
                    aux_input=sum(z["input"] for z in calls),
                    reader_input=reader["input"],
                    reader_nano=reader["cost"],
                    aux_nano=sum(z["cost"] for z in calls),
                    aux_output=sum(z["output"] for z in calls),
                    reader_output=reader["output"],
                    aux_local=sum(z["local"] for z in calls),
                    reader_local=reader["local"],
                    service_ns=sum(z["ns"] for z in calls),
                    reader_ns=reader["ns"],
                    host_ns=time.perf_counter_ns() - wall,
                    cpu_ns=time.process_time_ns() - cpu,
                    rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                )
            )
    return decisions


if __name__ == "__main__":
    import argparse
    import os

    from research.v06.longbench import Batch
    from research.v06.replay import Frozen

    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("jobs", type=Path)
    cli.add_argument("phase", choices=JOBS)
    a = cli.parse_args()
    frozen = Frozen(a.jobs)
    batch = Batch(a.jobs, a.phase, frozen)
    idx = JOBS.index(a.phase)
    build(batch, a.root, idx, frozen.read(JOBS[0]) if idx else None)
