# Running the offline integrations

## v0.5 host contract

[Window](agent_window.py) verifies the original client items, exact local provider payload and tool schemas before export. Use `payload(selection)` for the entire input object. The items array alone omits trusted instructions or declarations. A JSONL selection cannot stand in for a native selection made under a different budget.

[ObligationLedger](validation.py) requires every modified path, every suite and authentic launch and finish events. Install the source and ledger into [ReviewHost](review_host.py). A review carries failures and pending evidence. A staged completion needs `completion=True`, complete current approvals and a final single-use `take`. Recovery handles expire on replacement, revocation or deadline. The examples use in-memory storage under one owner. The host remains responsible for persisting and authenticating observations and enforcing actual workspace permissions.

The catalog, workflow, handoff and large-history examples below replay earlier layouts with [the historical planner](../research/legacy.py). Their measurements remain bound to the original views and budgets.

## Catalog debugging and release review

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.coding
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.handoffs
```

[Catalog](coding.py) copies a deliberately broken [two-module project](catalog/) into a fresh directory for every variant and candidate. It runs real unit tests, parallel reads, dependency inspection, changes to two files, an incorrect intermediate patch and final verification. The source is project-owned. Run only in a trusted checkout. Never import untrusted repository code into a host with secrets. Production tools need a separate sandbox. The graded reader only picks from fixed proposals. [Canonical packet, control and branch results](../research/AGENT-STUDIES.md#did-a-repair-pass) include per-stage budgets, complete and omitted records, recovery, verified source intervals, costs and independently graded failures. The example emits the original recorded time fields and zero network calls.

[Handoffs](handoffs.py) runs the four workflows below together and verifies each original V40 packet against seven controls and full history. It also exercises rejected superseded results, duplicate request IDs, denied handoff, separate human review and revocation. The incident objective change loses the correction. The support handoff keeps the earlier promise and pending approval. Research checks two different source revisions. [Machine-readable comparison](../evidence/jev-v62-handoffs.json) · [SDK integration](../research/INTEGRATIONS.md)

## Individual workflows

Run these from a checkout after `uv sync --locked`. Each command performs real local operations, uses the archived planner and shared verification API and emits sanitized JSON. All business events and customers are fictional. No model, server, secret, external tool, container or customer record is used.

| Task | Run | Failure to look for |
| --- | --- | --- |
| [Debug the CSV importer](debugging.py) | `.venv/bin/python -m examples.debugging` | A surviving log ID can hide a missing failure row. |
| [Correlate an incident](incident.py) | `.venv/bin/python -m examples.incident` | Two events can be separately visible without fitting together. |
| [Prepare a support handoff](support.py) | `.venv/bin/python -m examples.support` | A late decision can be well-formed and obsolete. |
| [Reconsider a research claim](researcher.py) | `.venv/bin/python -m examples.researcher` | A change in objective can require a previously omitted source. |

## Concurrent review and stale decisions

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.orchestration
```

[ReviewHost](review_host.py) uses one event loop, conversation and Jev session. It is small enough to read independently of [the demonstration](orchestration.py). The host installs each source or objective change with a new revision, admits monotone request numbers and keeps at most four staging operations and one ready packet. It verifies source ranges before staging. The caller must use the same request and revision for `take`. Consumption, expiry, a superseding update or permission revocation invalidates the slot. The accept-and-take step is local. A multi-process host must make its own permission and source check transactional with the dispatch.

The demonstration builds all four project sources locally. It delays responses from [the sealed V40 recording](../evidence/independent-v40-measured.json) to overlap the first objective with a new one. Any missing, duplicate or changed body aborts the replay. All four old decisions are superseded. Debugging and incident B fail their required evidence checks. Support and research B deliver once. An independent human review request identifies the specific records to protect and receives a separate cap. Revoking a subsequently staged result prevents its use. None of these checks authorize a tool action. See [the recorded handoffs](../evidence/jev-v48-replay.json) and [the strong control that won](../research/INDEPENDENT.md#transfer-to-running-code).

## Verify a million-token source

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.large_history
```

[The integration example](large_history.py) prepares 192 synthetic telemetry exchanges. The default plan rejects the request count. A separate, explicitly wider plan binds every body to a recorded Jev reply. It verifies the 1,341,724-token source and the 21,181-token selection under a 24,576-token cap, then requires a byte-identical repeat with no additional callback. The 192-body setting is specific to the demonstration. Never raise caps automatically, submit sensitive material without permission, or treat the supplied score cache as durable accounting. [The measured trace](../research/INDEPENDENT.md#v44-live-timeline) includes an objective-change miss.

## Replay a real Jev response

Use the synthetic release inspector to see what happens when a new report competes with an older batch. It accepts a generated release ID and one of `clearance`, `readiness`, `unsigned` or `older`. The fixed case below changes the owner's decision. Add `--json` for all nine records and handoff hashes. The inspector stays outside the installed runtime.

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.inspect_case grammar-1903 clearance
```

A 361-token split packet keeps the older approval. The recorded reader would proceed. Checking the known ranges against the source blocks that handoff. Joint and mandatory selection both produce the same 362-token packet containing the correction. The [replay](../research/execution/inspect_case.py) enforces real response bindings and uses the recorded classification only for the matching input. It sends nothing and never executes the recommendation. In a host, obtain current IDs from trusted state. The synthetic issuance metadata is not an authentication scheme.

## Reading a report

[Shared code](decisions.py) runs two distinct integration paths.

1. **Fixed-cap preview.** The host supplies a real pressure case. The plan needs Jev. Without approved responses, `pressure.status` is `jev_required`. There is no selected output, no substitute ranking and no reader action. `requests` and `questions` describe what would be required. `overflow` shows the minimum cost when a protection exceeds a cap.
2. **Known commitments.** A separate application request pins specific existing evidence and allows exactly the mandatory token floor. It verifies source bytes and reports retained ranges and omissions. These calls use **different protections and caps** and say nothing about ranking quality. No failed request automatically falls back to a mandatory handoff. In an application the host must explicitly define the new request and check its available budget.

<!-- begin handoffs -->

| Workflow | First input | Preview cap | Unsent batches | Questions | Separate verified handoffs, tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| debugging | 15,516 | 620 | 9 | 66 | 3,156 → 314 |
| incident | 20,464 | 690 | 11 | 85 | 19,713 → 377 |
| researcher | 1,081 | 365 | 4 | 28 | 287 → 285 → 287 → 384 |
| support | 691 | 390 | 2 | 10 | 306 → 306 |

<!-- end handoffs -->

The support row shows the first customer's preview and both independent reviews. The last column lists separate decisions in execution order, never cumulative compression of an earlier selection. All counts include the output schema. [V11 plan](../evidence/jev-workflows-v11-plan.json) · [Measured reports](../evidence/jev-workflows-v11.json) · [Tests](../tests/test_workflows.py) · [Jev integration](../README.md#connecting-jev) · [Host safety](../ARCHITECTURE.md#security-and-migration)

### Debugging

The host lists a temporary project, reads its [parser](readers.py), inspects three implementations, and writes and rereads real CSV files. Four runs observe two failures, then one, then none twice. Quoted delimiters and embedded newlines distinguish the producer hypothesis from a parsing defect. The first review requires the failing row in the second log. The next asks for the newline fix and the larger run's outcome. A host can take required test IDs from a trusted runner. Never execute code from an observation. No model authored the patch.

### Incident and multi-tool orchestration

One read finishes early. The host rejects an incomplete parallel batch and a duplicate observation, accepts the complete out-of-order results, and cancels an uncommitted speculative read. A truncated health response becomes an explicit error record. A cancelled operation does not prove a remote side effect was absent.

The 1,200 synthetic events span three services. A billing event for request `r684` and a later gateway timeout cannot share one page at the initial cap. The separate full-log review needs a much larger budget. A real local join creates a new, explicit observation. The later handoff includes that pair, the failed probe, the correction and the unresolved restriction. The timeout alone cannot establish settlement. In production, reconcile active operations and require human authorization before any write.

### Support

Two customers use the same record IDs. An asynchronous review is delayed while a shipping request changes and a manager's approval remains pending. Each session rejects a duplicate request number and the older handoff. The final payload contains the original and revised requests, the approval state and a previous commitment. The retrieved article has no authority. Its omission in a mandatory-only payload demonstrates host controls, not injection resistance. Bind delivery to the live tenant and revision with a durable idempotency check outside this single-loop example.

### Research

The host reads the project's two independent local records and fingerprints them. Tool results are derived tabulations, while assistant entries contain interpretations. The outstanding question about decisions stays protected. A request for the first source, then the second, then the first again produces the same first and third bytes. The joint review records both sources and a revised interpretation. This checks recoverability from the canonical transcript. It does not certify the scientific interpretation.

## Matched historical controls

Run `.venv/bin/python -m research.demos.debugging`, `.venv/bin/python -m research.demos.incident`, `.venv/bin/python -m research.demos.support` or `.venv/bin/python -m research.demos.researcher` to inspect [V3](../evidence/workflows-v3.json). The [comparison code](../research/demos/decisions.py) runs only in research. Each policy uses the same source, protections, cap and instructions. An asterisk means a required span was absent. Tests match each initial V11 preview to the corresponding V3 source hash, obligations and budget. No matched V11 Jev result exists.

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
