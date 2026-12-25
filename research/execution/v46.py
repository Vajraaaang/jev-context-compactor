"""One reader per identical held-out packet. Each arm remains independently attributable."""

import json
from dataclasses import asdict
from time import perf_counter_ns as clock

from jev_compactor.protocol import dumps
from research.legacy import plan

from ..controls.join import select
from ..provenance import DATA
from . import v20, v38, v45
from .analysis import responses
from .audit import measurement
from .journal import Study, binding, check, sha
from .v16 import outcome

PROTOCOL = DATA / "jev-v46-plan.json"


def packets():
    spec, reqs, _ = v45.prepare()
    record = measurement(45)
    check(asdict(spec) == record["definition"])
    answers = responses(reqs, record)
    use = {r["digest"]: r["result"] for r in record["attempts"] if "result" in r}
    prior = json.loads((DATA / "jev-v45-manifest.json").read_bytes())["rows"]
    rows = []
    readers = {}
    for (w, cue), row in zip(v45.situations(), prior, strict=True):
        c = w.case
        p, qs = v45.variants(w)
        outputs = dict(full=plan(c.history, c.task, p.before).resolve(), join=select(p, cue))
        for m, q in qs.items():
            if q.digest in answers:
                selection = (
                    p.resolve([answers[q.digest]])
                    if m == "joint"
                    else v45.resolve(p, q, answers[q.digest])
                )
                if m == "joint":
                    p.verify(selection)
                outputs[m] = selection
        arms = {}
        for k, out in outputs.items():
            check(
                out.source_sha256 == row["source"]
                and (k == "full" or (out.after <= c.cap and len(out.ids) == 7))
            )
            data = outcome(c, out)
            if k == "join":
                check(json.loads(dumps(data)) == row["baseline"])
            reader = v38.question(out)
            check(readers.setdefault(reader.digest, reader) == reader)
            usage = use[qs[k].digest] if k in qs else None
            arms[k] = dict(
                **data,
                reader=reader.digest,
                score_input=usage["input_tokens"] if usage else 0,
                attempt_ns=usage["attempt_ns"] if usage else None,
            )
        rows.append(dict(domain=c.domain, variant=c.variant, cap=c.cap, before=p.before, arms=arms))
    return record, rows, tuple(readers.values())


def metadata():
    rec, rows, reqs = packets()
    check(rec["complete"] and all(set(row["arms"]) == set(v45.METHODS) for row in rows))
    check(len({r.body for r in reqs}) == len(reqs) <= 56)
    return dict(
        protocol=sha(PROTOCOL.read_bytes()),
        parent=sha((DATA / "independent-v45-measured.json").read_bytes()),
        requests=[binding(r) for r in reqs],
        rows=[{k: v["reader"] for k, v in row["arms"].items()} for row in rows],
    ), reqs


def prepare():
    doc, reqs = metadata()
    raw = (DATA / "jev-v46-manifest.json").read_bytes()
    check((dumps(doc) + "\n").encode() == raw)

    async def execute(send):
        async def read(i, q):
            t = clock()
            await send.read_choice(q)
            return i, clock() - t

        await v20.waves(send, reqs, read)

    return Study("jev-bundle-reader-v46", sha(raw), 30000000, len(reqs), 4, 600), reqs, execute


if __name__ == "__main__":
    print(dumps(metadata()[0]))
