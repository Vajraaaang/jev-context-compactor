"""Reaggregate only the retained metadata. Never fetch or reinterpret a public case."""

import json
from collections import Counter

from ..execution.journal import check, sha
from ..provenance import DATA


def aggregate(rows):
    """Independent numeric reduction. Does not import the upstream-facing codecs."""
    check([r["index"] for r in rows] == list(range(200)))
    check(all(r["serialization_ok"] for r in rows))
    prefixes = [c for row in rows for c in row["counts"]]
    tools = sorted(r["tools"] for r in rows)
    counts = (
        "q1_refusal",
        "raw_exact",
        "candidate_exact",
        "state_bound",
        "exclusion",
        "complement",
        "foreign_state",
        "unregistered_state",
        "missing_stateful",
        "state_stateless",
    )
    return dict(
        assigned=len(rows),
        represented=sum(r["serialization_ok"] for r in rows),
        failures=dict(Counter(r["failure"] for r in rows if "failure" in r)),
        supplied=dict(Counter(r["discrepancy"] for r in rows)),
        prefixes=sum(r["turns"] for r in rows),
        totals={field: sum(r[field] for r in rows) for field in counts},
        highest_floor=max(f for f, _, _, _ in prefixes),
        highest_full=max(n for _, n, _, _ in prefixes),
        unbound=[i for i, r in enumerate(rows) if not r["state_bound"]],
        tools=[tools[0], tools[-1]],
        budget={
            str(b): dict(
                floor_over=sum(f > b for f, _, _, _ in prefixes),
                prefix_over=sum(n > b for _, n, _, _ in prefixes),
            )
            for b in (8192, 16384)
        },
    )


def report():
    results = {}
    for key in ("bfcl-q2", "inventory-p1", "inventory-t1"):
        record = json.loads((DATA / f"{key}.json").read_bytes())
        design = (DATA / f"{key}-plan.json").read_bytes()
        check(
            record["plan"] == sha(design)
            and record["cost_nano"] == record["requests_sent"] == 0
            and record["grade"] is None
        )
        resources = record["resources"]
        limits = json.loads(design)["upstream" if key == "bfcl-q2" else "resources"]
        check(resources["inputs_removed"] and resources["exit"] == resources["stderr_bytes"] == 0)
        check(
            0
            < resources["worker_ms"]
            <= resources["elapsed"] * 1000
            <= resources["seconds_through_removal"] * 1000
            < limits["wall_seconds"] * 1000
        )
        check(
            0 < resources["sampled_peak"] < limits["rss_bytes"]
            and 0 < resources["parent_child_peak"] < limits["rss_bytes"]
        )
        check(
            0 < resources["downloaded_payload_bytes"] < limits["inbound_bytes"]
            and 0 < resources["scratch_file_bytes_before_removal"] < limits["disk_bytes"]
        )
        if key == "bfcl-q2":
            old = json.loads((DATA / "bfcl-q1.json").read_bytes())
            rows = record["records"]
            summary = aggregate(rows)
            check(summary == record["summary"] and not record["eligible"])
            for before, after in zip(old["records"], rows, strict=True):
                check(
                    before["sha256"] == after["sha256"]
                    and after["q1_refusal"] == ("failure" in before)
                )
                check(after["prefix_tools"] == [after["tools"]] * len(after["counts"]))
                check(
                    not after["exclusion"]
                    or after["known_exclusions"] == after["excluded_count"] == 1
                )
            results[key] = dict(**summary, schemas=record["tool_schemas"], stops=record["stops"])
        else:
            o = record["outcome"]
            check(not o["eligible"])
            if key == "inventory-p1":
                check(
                    o["assigned"] == o["blocked"] == 48
                    and o["verified_probes"] is None
                    and o["cases_read"] == 0
                    and len(o["shards"]) == 3
                )
            else:
                rows = o["rows"]
                check(
                    len({r["id"] for r in rows}) == len(rows) == o["assigned"] == o["paired"] == 35
                    and o["executions"] == 0
                )
                check(sorted(Counter(r["repository"] for r in rows).values()) == o["repositories"])
                for name in ("snapshot", "history"):
                    check(o["listed_bytes"][name] == sum(r[name]["bytes"] for r in rows))
                    for r in rows:
                        f = r[name]
                        check(len(f["published"]) == 64 and len(f["blob"]) == 40)
                        check(f["lfs"] is None if name == "history" else f["lfs"] == f["published"])
            results[key] = {k: v for k, v in o.items() if k not in ("shards", "rows")}
    return results


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
