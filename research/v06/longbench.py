"""Four offline phases for the separate LongBench development ablation.

Build immutable requests and host-only numeric maps. This module cannot send them.
No stage consumes answer keys. Grading is a separate join after the last closure.
"""

import argparse
import json
import os
import resource
import time
from dataclasses import asdict, replace
from pathlib import Path

from examples.agent_window import EvidenceStore
from research.v05.packets import Bundle
from research.v05.public import choice, digest, ensure, file_digest
from research.v06.checks import Panel, Reference, requirements
from research.v06.host import Lookup, checks, review
from research.v06.interventions import Grant, joint, joint_offer
from research.v06.replay import Frozen, assigned, packets

JOBS = ("v6prime", "v6check", "v6seek", "v6final")
ARMS = ("intact", "fine", "joint", "check", "recover", "combined")


class Batch:
    """Only exact body plus required binding allows a cache hit. Never silently rebind."""

    def __init__(self, folder, name, frozen):
        self.records = frozen.receipts
        self.prior = {}
        self.directory = folder
        for path in sorted(folder.glob("*.map")):
            doc = json.loads(path.read_bytes())
            ensure(path.stem != name, "manifest already prepared")
            ensure(not set(doc["bindings"]) & self.prior.keys(), "overlapping physical maps")
            self.prior.update(doc["bindings"])
        ensure(set(self.records) <= self.prior.keys())
        self.bundle = Bundle(folder, name, self.prior, self.records)

    def add(self, req, binding):
        h = digest(req.body)
        if h in self.prior:
            ensure(
                self.prior[h] == binding and h in self.records,
                "unsettled or ambiguous prior binding",
            )
        values = self.bundle.append([req], [binding])
        ensure(values == [h], "conflicting question binding")
        return h

    def ask(self, q):
        return self.add(q.request, q.binding)

    def read(self, data):
        req = choice(data.stdin, schema=data.schema)
        return self.add(req, digest(req.body))

    def pick(self, q, expected):
        ensure(q.key == expected and self.prior[q.key] == q.binding, "different sealed question")
        rec = self.records[q.key]
        if rec["status"] != "ok":
            ensure(rec["status"] in ("reject", "rate"))
            return None
        return q.from_observation(q.key, self.prior[q.key], rec)


def record(row):
    return {
        k: v for k, v in row.items() if k not in ("trace", "blocks", "retained", "stdin", "schema")
    }


def once(fn, *args):
    start = time.perf_counter_ns()
    before = time.process_time_ns()
    try:
        value = fn(*args)
    except OverflowError:
        value = "overflow"
    return value, (time.perf_counter_ns() - start, time.process_time_ns() - before)


def charge(row, duration):
    row["elapsed_ns"] += duration[0]
    row["cpu_ns"] += duration[1]
    row["rss"] = max(row["rss"], resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def question_on(batch, row, q, purpose):
    h = batch.ask(q)
    row.setdefault("extra", []).append([purpose, h])
    return h


def restore(data):
    refs = tuple(
        Reference(r["id"], tuple(tuple(v) for v in r["ranges"]), r["source"], r["via"])
        for r in data["references"]
    )
    x = Panel(
        data["stdin"].encode(), data["schema"].encode(), refs, data["incomplete"], data["after"]
    )
    ensure(x.key == data["key"])
    return x


def save_panel(x):
    return dict(
        stdin=x.stdin.decode(),
        schema=x.schema.decode(),
        after=x.after,
        incomplete=x.incomplete,
        key=x.key,
        references=[asdict(r) for r in x.references],
    )


def match(value, item):
    ensure(
        (value["i"], value["d"], value["l"], value["h"])
        == (item.number, item.domain, item.length, item.difficulty)
    )


def start(batch, frozen, item, views):
    """First tier decisions and task-only requirement type. Joint input has no label."""
    out = {"i": item.number, "arm": "first"}
    for mode, source in views.items():
        match(source, item)
        row = record(source)
        out[mode] = row
        if row["status"] == "packed":
            req = choice(source["stdin"].encode(), schema=source["schema"].encode())
            ensure(batch.add(req, digest(req.body)) == row["reader"], "changed reader identity")
    base = out["intact"]
    if base["status"] != "packed":
        return out
    meta, proposal = frozen.resolve(item, "intact", wire=True)
    ensure(meta["audit"] == base["audit"])
    note, dt = once(requirements, item.task)
    out.update(kind=batch.ask(note) if note != "overflow" else None, kind_ns=dt)
    offer, dt = once(joint_offer, proposal.plan, proposal.base)
    ensure(offer != "overflow")
    out.update(joint=batch.ask(offer.question) if offer else None, joint_ns=dt)
    return out


def second(batch, frozen, item, first):
    out = dict(i=item.number, arm="second")
    base = first["intact"]
    if base["status"] != "packed":
        return out
    meta, proposal = frozen.resolve(item, "intact", wire=True)
    ensure(meta["audit"] == base["audit"])
    j = out["joint"] = {**base, "arm": "joint", "extra": []}
    charge(j, first["joint_ns"])
    revised = proposal
    if first["joint"]:
        offer = joint_offer(proposal.plan, proposal.base)
        x = batch.pick(offer.question, first["joint"])
        j["extra"].append(["joint", first["joint"]])
        if not x or not x.answer(offer.question):
            j.update(status="joint_unavailable", reader=None)
            revised = None
        else:
            result, dt = once(joint, proposal.plan, proposal.base, x)
            charge(j, dt)
            revised = replace(proposal, selected=result, joint_pick=x)
            x = result.packet
            j.update(
                packet=digest(x.stdin),
                audit=result.seal(),
                after=x.after,
                reader=batch.read(x),
                wire=len(choice(x.stdin).body),
            )
    # Saving host data in private maps allows subsequent checks to be byte-for-byte reproducible.
    out["initial"] = save_panel(proposal.panel)
    if revised:
        out["alternative"] = save_panel(revised.panel)
    category = first.get("kind")
    pick = batch.pick(requirements(item.task), category) if category else None
    for ref, label in (("initial", "check"), ("alternative", "combined")):
        if ref not in out:
            continue
        row = out[label] = dict(base if ref == "initial" else j)
        row.update(arm=label, extra=list(row.get("extra", [])))
        charge(row, first["kind_ns"])
        if category:
            row["extra"].append(["detect", category])
        if not pick:
            row["status"] = "detection_unavailable" if category else "check_overflow"
            continue
        packet = restore(out[ref])
        row["kind"] = pick.answer(requirements(item.task)) or "unknown"
        qs, dt = once(checks, item.task, packet, pick)
        charge(row, dt)
        if qs == "overflow":
            row["status"] = "check_overflow"
            continue
        row["claims"] = [question_on(batch, row, q, "check") for q in qs]
    return out


def recheck(batch, task, category, packet, keys):
    picker = batch.pick(requirements(task), category)
    qs = checks(task, packet, picker)
    picks = [batch.pick(q, h) for q, h in zip(qs, keys, strict=True)]
    if any(x is None for x in picks):
        return None
    return review(task, packet, picker, picks)


def describe_report(row, check):
    if check is None:
        row.update(status="check_unavailable", gate="unavailable")
        return
    row["gate"] = check.report.state
    row["claims_result"] = [[r.need, r.status, len(r.evidence)] for r in check.report.requirements]


def recoverable(batch, frozen, item, first, second, branch):
    meta, p = frozen.resolve(item, "intact", wire=True)
    ensure(meta["audit"] == first["intact"]["audit"])
    if branch == "combined" and first["joint"]:
        offer = joint_offer(p.plan, p.base)
        answer = batch.pick(offer.question, first["joint"])
        updated = joint(p.plan, p.base, answer)
        p = replace(p, selected=updated, joint_pick=answer)
    ensure(p.selected.seal() == second[branch]["audit"])
    return p


def grant(p):
    ids = frozenset(b.id for b in p.plan.spec.history if b.role == "result")
    return Grant(p.plan.source, 1, ids)


def third(batch, frozen, item, first, second):
    out = dict(i=item.number, arm="third")
    for branch, ref in (("check", "initial"), ("combined", "alternative")):
        if branch not in second:
            continue
        row = out[branch] = dict(second[branch])
        if row["status"] != "packed":
            continue
        current = restore(second[ref])
        result, dt = once(recheck, batch, item.task, first["kind"], current, row["claims"])
        charge(row, dt)
        describe_report(row, result)
        if not result or not result.report.gap or result.report.gap == "coverage":
            continue
        proposal = recoverable(batch, frozen, item, first, second, branch)
        gate = Lookup(proposal, result, grant(proposal))
        menu, dt = once(gate.menu)
        out[branch + "_time"] = dt
        if menu == "overflow":
            out[branch + "_overflow"] = True
        elif menu:
            out[branch + "_offer"] = batch.ask(menu.question)
    return out


def fallback(base, arm):
    return dict(base, arm=arm, extra=list(base.get("extra", ())))


def last(batch, frozen, item, first, second, third):
    """One source read per distinct decision. All actual scoring data remain private."""
    result = dict(i=item.number, arm="fourth")
    i = first["intact"]
    joint_row = second.get("joint", i)
    checked = third.get("check", i)
    result["intact"] = i
    result["fine"] = first["fine"]
    result["joint"] = fallback(joint_row, "joint")
    result["check"] = fallback(checked, "check")
    done = {}
    for arm, ref, branch, template in (
        ("recover", "initial", "check", checked),
        ("combined", "alternative", "combined", third.get("combined", joint_row)),
    ):
        row = result[arm] = fallback(template, arm)
        if row["status"] != "packed":
            continue
        if branch + "_time" in third:
            charge(row, third[branch + "_time"])
        if third.get(branch + "_overflow"):
            row["status"] = "lookup_overflow"
            continue
        h = third.get(branch + "_offer")
        if not h:
            continue
        row["extra"].append(["request", h])
        row["offered"] = 1
        original = restore(second[ref])
        test = recheck(batch, item.task, first["kind"], original, row["claims"])
        p = recoverable(batch, frozen, item, first, second, branch)
        auth = grant(p)
        gate = Lookup(p, test, auth)
        menu = gate.menu()
        decision = batch.pick(menu.question, h)
        if not decision:
            row.update(status="lookup_unavailable")
            continue
        selected = decision.answer(menu.question)
        if selected in (None, "decline"):
            row["declined"] = 1
            continue
        key = decision.binding, original.key
        if key not in done:
            store = EvidenceStore()
            store.append(p.plan.spec.history, generation=auth.generation)
            try:
                done[key] = once(gate.take, decision, store)
            finally:
                store.revoke()
        retrieved, dt = done[key]
        charge(row, dt)
        if retrieved is None:
            row["lookup_no_fit"] = 1
            continue
        ensure(retrieved != "overflow")
        retrieved.verify(p, test.report, auth, decision)
        revised = retrieved.panel
        ensure(revised.key != original.key)
        row.update(
            fetches=1,
            fetch_bytes=retrieved.region.end - retrieved.region.start,
            displaced=len(retrieved.displaced),
            region=asdict(retrieved.region),
            revised=save_panel(revised),
            after=revised.after,
            packet=digest(revised.stdin),
            reader=batch.read(revised),
            wire=len(choice(revised.stdin, schema=revised.schema).body),
            initial_gate=row["gate"],
        )
        row.pop("gate")
        row.pop("claims_result")
        qs, dt = once(checks, item.task, revised, test.task_choice)
        charge(row, dt)
        if qs == "overflow":
            row.update(status="recheck_overflow")
            continue
        row["confirm"] = [question_on(batch, row, q, "recheck") for q in qs]
    return result


def close(batch, item, first, final):
    rows = []
    for arm in ARMS:
        r = dict(final[arm])
        ensure(r["arm"] == arm)
        match(r, item)
        if r["status"] == "packed" and r.get("fetches"):
            packet = restore(r["revised"])
            value, dt = once(recheck, batch, item.task, first["kind"], packet, r["confirm"])
            charge(r, dt)
            describe_report(r, value)
        if r["status"] == "packed" and arm in ("check", "recover", "combined"):
            ensure(r["gate"] in ("estimated_supported", "incomplete", "unknown"))
        rows.append(r)
    return rows


def run(root, jobs, private, phase):
    os.umask(0o077)
    frozen = Frozen(jobs)
    idx = (*JOBS, "closed").index(phase)
    path = private / "closed.jsonl"
    if idx == len(JOBS):

        class Closed:
            def __init__(self):
                self.records = frozen.receipts
                self.prior = {
                    k: v for name in JOBS for k, v in frozen.read(name)["bindings"].items()
                }

            pick = Batch.pick

        batch = Closed()
        ensure(not path.exists())
        final_rows = []
    else:
        batch = Batch(jobs, phase, frozen)
    history = [{r["i"]: r for r in frozen.read(tag)["rows"]} for tag in JOBS[:idx]]
    ensure(all(len(m) == 503 for m in history))
    if idx == 0:
        streams = [packets(private, k) for k in ("intact", "fine")]
    for count, item in enumerate(assigned(root, "intact")):
        previous = [m[item.number] for m in history]
        if idx == 0:
            row = start(
                batch,
                frozen,
                item,
                {k: next(source) for k, source in zip(("intact", "fine"), streams, strict=True)},
            )
        elif idx == 1:
            row = second(batch, frozen, item, *previous)
        elif idx == 2:
            row = third(batch, frozen, item, *previous)
        elif idx == 3:
            row = last(batch, frozen, item, *previous)
        else:
            final_rows.extend(close(batch, item, previous[0], previous[-1]))
            continue
        batch.bundle.rows.append(row)
        if count % 50 == 49:
            print(phase, count + 1, len(batch.bundle.new), flush=True)
    if idx == len(JOBS):
        ensure(len(final_rows) == 503 * len(ARMS))
        with path.open("x") as stream:
            for row in final_rows:
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
        print("sealed", file_digest(path))
    else:
        ensure(len(batch.bundle.rows) == 503)
        batch.bundle.finish()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("jobs", type=Path)
    cli.add_argument("private", type=Path)
    cli.add_argument("phase", choices=(*JOBS, "closed"))
    arg = cli.parse_args()
    run(arg.root, arg.jobs, arg.private, arg.phase)
