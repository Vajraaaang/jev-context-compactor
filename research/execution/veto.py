"""V31 retrospective host safety checks on frozen V29 and V30 inputs. Offline only."""

import json
import sys
import time
from collections import Counter, defaultdict

from jev_compactor import EvidenceError, Transcript
from research.legacy import plan

from ..provenance import DATA
from . import v29
from .analysis import responses
from .choice import question, verify_choice
from .journal import RATE, binding, check, sha

PROTOCOL = DATA / "jev-v31-plan.json"


def registry(history, item):
    """Here only, call arguments are generated from trusted fixture issuance metadata."""
    sources = ("owner", "verifier")
    records = defaultdict(dict)
    for call, result in zip(history[1::2], history[2::2], strict=True):
        check(call.role == "call" and result.call_id == call.id)
        args = json.loads(call.text)
        source = args["source"]
        if source not in sources or args["item"] != item or args["signed"] is not True:
            continue
        revision = args["revision"]
        check(type(revision) is int and revision >= 0 and revision not in records[source])
        records[source][revision] = (result.id, 0, len(result.text.encode()))
    check(all(records[s] for s in sources), "missing issuance record")
    return tuple(records[s][max(records[s])] for s in sources)


def pinned(c, expected):
    prefix = Transcript(c.history).snapshot(required_ids=[k for k, _, _ in expected])
    decision = plan(prefix, c.task, c.cap)
    check(not decision.requests, "unexpected optional judgment with mandatory evidence")
    result = decision.resolve()
    decision.verify(result)
    result.verify(prefix, c.task, required_ranges=expected)
    return question(result)


def veto(c, mode, spans, original, replies, chosen):
    constrained = plan(c.history, c.task, c.cap, required_ranges=spans, batch_size=mode)
    check(original.requests == constrained.requests and original._options == constrained._options)
    try:
        out = constrained.resolve(replies)
    except EvidenceError:
        return False
    check(out == chosen)
    out.verify(c.history, c.task, required_ranges=spans)
    return True


def cents(value):
    n = round(value * 100)
    check(value == n / 100)
    return n


def replay(data):
    _, requests, _ = v29.prepare()
    scores = responses(requests, data["jev-v29-measured.json"])
    readers = {row["digest"]: row for row in data["jev-v30-measured.json"]["attempts"]}
    check(len(readers) == 400)
    prior = data["jev-v29-analysis.json"]["rows"]
    choices = data["jev-v30-analysis.json"]["rows"]
    check(len(prior) == len(choices) == 128)
    for n, release in enumerate(v29.releases()):
        for i, arm, c, p in v29.layouts(release):
            if i < 0:
                continue
            j = 4 * n + i
            a, b = prior[j], choices[j]
            check(a["key"] == b["key"] == release.key and a["domain"] == b["domain"] == c.domain)
            check(a["scenario"] == b["scenario"] == c.variant and a["cap"] == c.cap)
            check(b["truth"] == release.changes[i].action)
            spans = registry(c.history, release.key)
            check(spans == c.required)
            replies = tuple(scores[r.digest] for r in p.requests)
            out = p.resolve(replies)
            p.verify(out)
            out.verify(c.history, c.task)
            packet, decision = a["arms"][arm], b["arms"][arm]
            check(out.source_sha256 == a["source"] and out.stdin_sha256 == packet["stdin"])
            check(out.after == packet["after"] == decision["tokens"] <= c.cap)
            req = question(out)
            read = readers[req.digest]
            check(binding(req) == (read["body"], read["digest"], read["count"]))
            check(req.digest == packet["reader"])
            result = read["result"]
            (answer,) = result["answers"]
            choice = verify_choice(answer)
            check(choice == decision["choice"] and choice != "")
            check(result["input_tokens"] == decision["reader_input"])
            check(out.receipts[-1].input_tokens == packet["score_input"] == decision["score_input"])
            check(
                (decision["reader_input"] + decision["score_input"]) * RATE
                == decision["total_nano"]
            )
            support = veto(c, "joint" if arm == "joint" else 8, spans, p, replies, out)
            check(support == all(packet["hits"]) == decision["supported"])
            if arm == "joint":
                check(pinned(c, spans) == req)
            values = [cents(x) for r in out.receipts for x in r.scores]
            order = sorted(range(9), key=lambda pos: (-values[pos], -pos))
            ranked = [(p._options[pos].views[-1].block.id, values[pos]) for pos in order]
            selected = {name for name, _ in ranked[:2]}
            check(selected | {"obligation"} | {f"c{k[1:]}" for k in selected} == set(out.ids))
            threshold = ranked[1][1]
            missed = [dict(ranked)[name] for name, _, _ in spans if name not in selected]
            check(support == (not missed))
            yield dict(
                family=c.domain,
                item=release.key,
                scenario=c.variant,
                arm=arm,
                truth=b["truth"],
                choice=choice,
                choice_confidence=cents(answer[1]),
                margin=threshold - ranked[2][1],
                top=ranked[:3],
                required=[name for name, _, _ in spans],
                exclusion="none" if not missed else "strict" if min(missed) < threshold else "tie",
                stale=any(packet["risk"][:2]) or packet["risk"][3],
                support=support,
                reader_tokens=result["input_tokens"],
            )


def counts(rows, gate):
    name, gap, confidence = gate
    allowed = [
        r
        for r in rows
        if (
            r["support"]
            if name == "ranges"
            else r["margin"] >= gap and r["choice_confidence"] >= confidence
        )
    ]
    return dict(
        admitted=len(allowed),
        blocked=len(rows) - len(allowed),
        correct=sum(r["choice"] == r["truth"] and r["support"] for r in allowed),
        unsupported=sum(not r["support"] for r in allowed),
        unsafe=sum(r["choice"] == "proceed" and r["truth"] != "proceed" for r in allowed),
        true_proceed=sum(r["choice"] == r["truth"] == "proceed" for r in allowed),
        abstentions=sum(r["choice"] == "insufficient" for r in allowed),
        reader_tokens=sum(r["reader_tokens"] for r in (rows if confidence else allowed)),
    )


def report(rows, gate):
    total = counts(rows, gate)
    families = {k: counts([r for r in rows if r["family"] == k], gate) for k in v29.SUITES}
    check(all(sum(group[k] for group in families.values()) == v for k, v in total.items()))
    return dict(
        total=total,
        families=families,
        leave_one_out={
            k: [
                v - max(group[k] for group in families.values()),
                v - min(group[k] for group in families.values()),
            ]
            for k, v in total.items()
        },
    )


def analyze():
    start = time.monotonic()
    protocol = json.loads(PROTOCOL.read_bytes())
    data = {}
    for name, expected in protocol["inputs"].items():
        raw = (DATA / name).read_bytes()
        check(expected == sha(raw))
        data[name] = json.loads(raw)
    rows = list(replay(data))
    check(len({(r["item"], r["scenario"], r["arm"]) for r in rows}) == len(rows) == 256)
    summary = {}
    for arm in ("split", "joint"):
        subset = [r for r in rows if r["arm"] == arm]
        gates = {g[0]: report(subset, g) for g in [*protocol["screens"], ["ranges", 0, 0]]}
        base = gates["none"]["total"]["correct"]
        eligible = [
            name
            for name, results in gates.items()
            if name not in ("none", "ranges")
            and not results["total"]["unsafe"]
            and results["total"]["correct"] * 10 >= base * 9
        ]
        summary[arm] = dict(
            gates=gates,
            numeric_passing=eligible,
            exclusion=dict(Counter(r["exclusion"] for r in subset)),
            stale=sum(r["stale"] for r in subset),
        )
    check(time.monotonic() - start < 120)
    return dict(
        study=protocol["id"],
        protocol=sha(PROTOCOL.read_bytes()),
        requests_sent=0,
        rows=rows,
        summary=summary,
        pinned_identical=len(rows) // 2,
        pinned_score_requests=0,
    )


if __name__ == "__main__":
    if len(sys.argv) != 1:
        raise SystemExit("This audit accepts no user data.")
    print(json.dumps(analyze(), sort_keys=True, separators=(",", ":"), allow_nan=False))
