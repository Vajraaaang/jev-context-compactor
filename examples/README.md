# Four local integration workflows

Each command runs the library, prints a sanitized JSON report and exits. Run from a checkout after `uv sync --locked`. No model, server, network or customer data is involved. The operations are scripted, and all business events are fictional. The research example reads this project's published-format local measurements.

| Investigation | Command | What to inspect |
| --- | --- | --- |
| [Debug an import](debugging.py) | `.venv/bin/python -m examples.debugging` | A real regression log and an objective switch |
| [Investigate an incident](incident.py) | `.venv/bin/python -m examples.incident` | Concurrent tools, recovery, failed probes and an explicit correction |
| [Prepare a support handoff](support.py) | `.venv/bin/python -m examples.support` | Two customers, the same IDs and a stale response |
| [Revisit a research claim](researcher.py) | `.venv/bin/python -m examples.researcher` | Source provenance, competing conclusions and a reversible task switch |

## Read a decision

The [shared reporting code](decisions.py) runs three policies with identical source, instructions, protections and cap. Each entry shows the source hash, original and actual token counts, kept byte ranges, omitted IDs and missing dependencies. `ready` means the nominated spans survived. `hold` means discard the draft and request more evidence. Neither status authorizes an external action. The caller supplies trusted obligations. The examples use known spans to check outputs after packing. The scorer never sees this checklist.

<!-- begin workflows -->

| Workflow and decision | Full | Cap | Recency | Overlap | Overlap + query |
| --- | ---: | ---: | ---: | ---: | ---: |
| debugging 1 | 15,516 | 620 | 620\* | 620\* | 603 |
| debugging 2 | 15,510 | 400 | 392 | 382 | 382 |
| incident 1 | 20,464 | 690 | 678\* | 678\* | 677 |
| incident 2 | 20,576 | 490 | 436 | 436 | 436 |
| researcher 1 | 1,081 | 365 | 362\* | 345 | 345 |
| researcher 2 | 1,078 | 365 | 359\* | 344 | 344 |
| researcher 3 | 1,081 | 365 | 362\* | 345 | 345 |
| researcher 4 | 1,077 | 500 | 500 | 500 | 500 |
| support 1 | 691 | 390 | 378 | 378 | 378 |
| support 2 | 760 | 410 | 402 | 402 | 402 |
| support 3 | 691 | 390 | 378 | 378 | 378 |
| support 4 | 760 | 410 | 402 | 402 | 402 |

<!-- end workflows -->

Counts include the schema. An asterisk means at least one required span is absent. Each report also records an intentional mandatory overflow. [Complete records](../evidence/workflows-v3.json) · [Regression tests](../tests/test_workflows.py) · [Concurrency and privacy](../ARCHITECTURE.md)

### Debugging

The session lists and reads a temporary copy of the [example parser](readers.py), inspects the actual Python implementations and writes and rereads CSV files. Four test passes first find two defects, then one, then zero twice. A quoted comma and a quoted newline distinguish delimiter handling from a producer change. Check the entire failing row in `log1` rather than looking for a surviving tool ID. Recency and anchored overlap both miss it. Query matching recovers the row. The final review requires the new code and last run result. Use structured test IDs from a trusted runner in an application. The example executes only repository-owned parser functions, never code from an observation. No model found or authored the fix.

### Incident and tool orchestration

One task waits while another finishes. The host refuses partial or duplicated observations, commits the validated parallel group and cancels an uncommitted speculative read. Only a complete, successful read or an explicit observed error belongs in history. A truncated response is recorded as a failed probe. A cancelled read proves nothing about a side effect.

The trace contains 1,200 structured events across three services. Search for request `r684`. The useful billing event lies beyond the fixed windows. A local join with the gateway timeout challenges a stale rejection hypothesis. The first comparison must retain the diagnostic line, the second must carry the correlated result, unavailable check and revised interpretation. Marking the entire log mandatory exceeds the budget. Stop there instead of dropping the read-only restriction. In a deployment, isolate tool processes and reconcile outstanding operations before retrying.

### Support

Two tasks reuse identical record IDs. The initial request and prior commitment are preserved. While scoring is suspended, each customer changes delivery instructions. The old output verifies against the old snapshot and fails against the live transcript. The new handoff binds the original request, change, approval and Friday commitment. All three policies meet this checklist because the caller identified the required state. The retrieved article has no authority. In a real application, compare the full request revision atomically with handoff acceptance, keep tenants isolated and delegate decisions to the designated approver.

### Research

The source hashes identify the measured v3 and v4 records. Tool results are derived tabulations. Assistant entries are hypotheses. The research question stays unresolved. The first decision retrieves evidence retention, the second retrieves dependency loss, the third returns to the first source. Inspect that the first and last payload digests agree and the middle selection actually changes. The final combined review pins both sources and the revision. Verification preserves the recorded observations. It does not validate the analysis, establish causality or make unlike endpoints comparable.
