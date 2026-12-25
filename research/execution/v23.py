"""Held-out double-log investigations with one literal and one symptom query."""

import asyncio
import csv
import random
import re
import time
from dataclasses import dataclass
from pathlib import Path

from jev_compactor import Block, JevSession, Transcript
from jev_compactor.protocol import dumps
from jev_compactor.views import pages, snapshot
from research.legacy import compact, plan

from ..controls.matched import control, score, trigram
from ..controls.synthetic import _terms
from ..controls.views import Candidate
from ..provenance import DATA
from .journal import Study, binding, check, sha
from .v16 import Task, outcome

SOURCE = Path(__file__).with_name("incidents.tsv")
PROTOCOL = DATA / "jev-v23-plan.json"
CATEGORIES = ("hardware", "scheduling", "records", "supplies")
METHODS = ("line", "char3", "bm25", "tfidf", "rrf", "overlap", "recency", "tail")
DISCOUNT = re.compile(r"\b(?:draft|withdrawn|preliminary|superseded|unverified|obsolete)\b", re.I)
FILLERS = (
    "Routine capacity scan finished.",
    "Supplies checked after the evening shift.",
    "Desk reported a schedule adjustment.",
    "A replacement handset was received.",
    "The register was archived last month.",
    "Operator confirmed the new location.",
    "Routine processing complete.",
    "Recorded voltage was within tolerance.",
    "A new order for packaging was submitted.",
    "A replacement part was installed.",
    "Two appointments were moved to Wednesday.",
    "A catalog entry was corrected.",
)


@dataclass(frozen=True)
class Incident:
    task: Task
    truth: str
    same: bool


def corpus():
    check(
        sha(SOURCE.read_bytes())
        == "6034b950f06e736573b5f5595b9f191c884419024398e824611a2f3f4734c1aa"
    )
    with SOURCE.open(encoding="utf-8") as f:
        families = list(csv.DictReader(f, delimiter="\t"))
    check(len(families) == 32)
    rng = random.Random(2381)
    codes = rng.sample(range(10000, 80000), 64)
    for i, data in enumerate(families):
        codeset = codes[2 * i : 2 * i + 2]
        # A family is balanced by construction. Category assignments are grade-only.
        # Distinct log channels co-page with an unrelated sibling at each position.
        texts = ((data["traced"], data["alternative"]), (data["current"], data["earlier"]))
        events = {}
        empty = set(range(16))
        labels = [[], []]
        for topic in range(2):
            same = (i // 4 + topic) % 2 == 0
            first = rng.choice(sorted(empty))
            empty.remove(first)
            second = rng.choice([j for j in sorted(empty) if (j // 8 == first // 8) == same])
            empty.remove(second)
            for ordinal, position in enumerate((first, second)):
                log = (topic + i // 2) % 2
                line = (448 * position + 160) // 84
                tag = "VERIFIED" if not ordinal else ("DRAFT" if not topic else "WITHDRAWN")
                body = f"case M{codeset[topic]} {tag} {texts[topic][ordinal]}"
                events[log, line] = body
                labels[topic].append((f"stream{log}", 84 * line + 6, 84 * line + 6 + len(body)))
        logs = []
        for log in range(2):
            lines = []
            for k in range(100):
                item = events.get(
                    (log, k),
                    f"case M{80000 + 200 * i + 100 * log + k} VERIFIED {rng.choice(FILLERS)}",
                )
                text = f"{k:03d} | {item}".ljust(83) + "\n"
                check(len(text.encode()) == 84)
                lines.append(text)
            logs.append(Block.result(f"stream{log}", f"inspect{log}", "".join(lines)))
        history = (
            Block("audit", "Read only. A human owns all follow-up.", unresolved=True),
            Block.call("inspect0", "log", '{"region":"south"}'),
            Block.call("inspect1", "log", '{"region":"north"}'),
            *reversed(logs),
        )
        questions = (
            f"Find the final verified cause for case M{codeset[0]}. Which team should investigate?",
            f"{data['symptom']} Find the verified cause and responsible team.",
        )
        floor = max(plan(history, q, 100000).minimum for q in questions)
        cap = floor + max(g.tokens for g in pages(snapshot(history)[1], 512)) + 12
        for t, query in enumerate(questions):
            case = Task(
                data["setting"],
                ("literal", "symptom")[t],
                history,
                query,
                cap,
                (labels[t][0],),
                (labels[t][1],),
            )
            yield Incident(case, CATEGORIES[(i + 1 - t) % 4], (i // 4 + t) % 2 == 0)


def page_index(p, span):
    key, start, end = span
    found = [
        i
        for i, g in enumerate(p._options)
        for v in g.views
        if v.block.id == key and any(a <= start < end <= b for a, b in v.ranges)
    ]
    check(len(found) == 1, "marker must be visible in exactly one page")
    return found[0]


def prepared(incident):
    c = incident.task
    p = plan(c.history, c.task, c.cap)
    check(len(p._options) == 19 and [r.count for r in p.requests] == [8, 8, 3])
    check(list(p._options) == list(pages(snapshot(c.history)[1], 512)))
    actual, decoy = [page_index(p, s) for s in (*c.required, *c.risk)]
    check((actual // 8 == decoy // 8) == incident.same and actual != decoy)
    return p


def lines(task, p):
    # The comparator sees exactly the visible portions, never missing lines
    # or a label. Fragments at both page edges are eligible too.
    candidates = []
    for i, g in enumerate(p._options):
        for v in g.views:
            if v.block.role != "result":
                continue
            for a, b in v.ranges:
                for text in v.block.text.encode()[a:b].decode().splitlines():
                    if text.strip() and not DISCOUNT.search(text):
                        candidates.append(
                            (i, Candidate(str(len(candidates)), dumps({"text": text})))
                        )
    values = trigram(task, [x for _, x in candidates])
    result = dict.fromkeys(map(str, range(len(p._options))), 0.0)
    for page, candidate in candidates:
        result[str(page)] = max(result[str(page)], values[candidate.id])
    return result


async def controls(c, p):
    methods = await score(c.task, p)
    methods["tail"] = {str(i): 3 * i / len(p._options) for i in range(len(p._options))}
    methods["line"] = lines(c.task, p)
    return {k: control(p, methods[k]) for k in METHODS}


async def metadata():
    rows = []
    for event in corpus():
        c = event.task
        p = prepared(event)
        baseline = await controls(c, p)
        full = plan(c.history, c.task, p.before).resolve()
        k, a, b = c.required[0]
        text = next(t for t in c.history if t.id == k).text.encode()[a:b].decode()
        rows.append(
            dict(
                domain=c.domain,
                task=c.variant,
                same_batch=event.same,
                source=full.source_sha256,
                cap=c.cap,
                before=p.before,
                required=c.required,
                risk=c.risk,
                overlap=len(_terms(text) & _terms(c.task)),
                page=page_index(p, c.required[0]),
                decoy=page_index(p, c.risk[0]),
                requests=[binding(r) for r in p.requests],
                full=outcome(c, full),
                baseline={k: outcome(c, out) for k, out in baseline.items()},
            )
        )
    return dict(
        study="jev-incidents-v23",
        protocol=sha(PROTOCOL.read_bytes()),
        source=sha(SOURCE.read_bytes()),
        rows=rows,
    )


def prepare():
    raw = (DATA / "jev-v23-manifest.json").read_bytes()
    check(raw == (dumps(asyncio.run(metadata())) + "\n").encode())
    reqs = tuple(r for e in corpus() for r in prepared(e).requests)
    check(len(reqs) == len({r.body for r in reqs}) == 192 and sum(r.count for r in reqs) == 1216)
    spec = Study("jev-incidents-v23", sha(raw), 70_000_000, len(reqs), 4, 900)
    return spec, reqs, execute


async def execute(send):
    for i, event in enumerate(corpus()):
        c = event.task
        p = prepared(event)
        history = Transcript(c.history)
        j = JevSession(send, concurrency=3, request_limit=3, timeout=60)
        try:
            t = time.perf_counter_ns()
            result = await compact(history, c.task, c.cap, jev=j)
            v = time.perf_counter_ns()
            result.verify(history, c.task)
            p.verify(result)
            check(j.usage.requests == 3 and j.usage.unsettled == 0)
            send.note(i, v - t, time.perf_counter_ns() - v)
            await asyncio.sleep(max(0, 0.8 - (time.perf_counter_ns() - t) * 1e-9))
        finally:
            j.close()


if __name__ == "__main__":
    print(dumps(asyncio.run(metadata())))
