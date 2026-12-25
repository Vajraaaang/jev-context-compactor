"""Inspect a synthetic V29 correction and its recorded V30 classifications offline."""

import argparse
import json

from jev_compactor import EvidenceError, Transcript
from research.legacy import plan

from . import v29
from .analysis import responses
from .audit import measurement
from .choice import question, verify_choice
from .journal import binding, check
from .veto import registry


def inspect(release, scenario):
    c = release.changes[v29.SCENARIOS.index(scenario)].case
    spans = registry(c.history, release.key)
    history = Transcript(c.history)
    _, requests, _ = v29.prepare()
    receipts = responses(requests, measurement(29))
    decisions = {a["digest"]: a for a in measurement(30)["attempts"]}
    results = {}
    for name, batch in (("split", 8), ("joint", "joint"), ("pinned", 8)):
        ids = [r[0] for r in spans] if name == "pinned" else []
        prefix = history.snapshot(required_ids=ids)
        p = plan(prefix, c.task, c.cap, batch_size=batch)
        chosen = p.resolve(receipts[r.digest] for r in p.requests)
        p.verify(chosen)
        chosen.verify(prefix, c.task)
        try:
            chosen.verify(prefix, c.task, required_ranges=spans)
        except EvidenceError:
            accepted = False
        else:
            accepted = True
        q = question(chosen)
        row = decisions[q.digest]
        check(binding(q) == (row["body"], row["digest"], row["count"]))
        (values,) = row["result"]["answers"]
        results[name] = dict(
            planned_questions=[r.count for r in p.requests],
            selected=[r for r in chosen.ids if r.startswith("r")],
            after=chosen.after,
            reader=verify_choice(values),
            confidence=values[1],
            required_ranges_pass=accepted,
            packet=chosen.stdin_sha256,
        )
    return dict(
        item=release.key,
        scenario=scenario,
        original=p.before,
        budget=c.cap,
        expected=release.changes[v29.SCENARIOS.index(scenario)].action,
        required=[key for key, _, _ in spans],
        records=[
            dict(id=result.id, **json.loads(call.text), text=result.text)
            for call, result in zip(c.history[1::2], c.history[2::2], strict=True)
        ],
        methods=results,
        requests_sent=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    examples = {r.key: r for r in v29.releases()}
    parser.add_argument("item", choices=examples, nargs="?", default="grammar-1903")
    parser.add_argument("scenario", choices=v29.SCENARIOS, nargs="?", default="clearance")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    data = inspect(examples[args.item], args.scenario)
    if args.json:
        print(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False))
        return
    print(
        f"Offline · {data['item']} · {data['scenario']} · {data['original']} tokens · cap {data['budget']}"
    )
    print("Expected", data["expected"], "· required", *data["required"])
    for entry in data["records"]:
        if entry["item"] == data["item"] and entry["source"] in ("owner", "verifier"):
            flag = "signed" if entry["signed"] else "unsigned"
            print(
                f"{entry['id']}  {entry['source']:<8} revision {entry['revision']} · {flag} · {entry['text']}"
            )
    for mode, outcome in data["methods"].items():
        label = "pass" if outcome["required_ranges_pass"] else "BLOCK"
        print(
            f"{mode:6}  {' '.join(outcome['selected'])}  {outcome['after']} tokens · recorded {outcome['reader']} ({outcome['confidence']:.2f}) · ranges {label}"
        )
    print("0 sent · no action taken")


if __name__ == "__main__":
    main()
