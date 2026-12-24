# The decision boundary

The host owns the canonical transcript, authorized Jev transport, live request version and downstream tool permissions. The library produces one verifiable UTF-8 handoff. It has no network client, credential loader, durable store, agent runtime or benchmark dependency.

## Data path

1. Construct immutable [blocks](src/jev_compactor/protocol.py). A run of calls must be followed by exactly one result per call. Results can arrive in any order. Reject malformed JSON call arguments, duplicate IDs, orphans, partial parallel exchanges and invalid Unicode. Empty history is allowed. Tasks must contain non-whitespace text.
2. Append an exchange atomically with [Transcript.extend](src/jev_compactor/views.py). Validation, rendering and tokenization complete before publication. A failed append leaves the earlier prefix available. For an exact scheduling boundary take `prefix = history.snapshot()` before creating a task. Implicit snapshots occur when the coroutine runs.
3. Pass instructions, tool definitions and the active task separately. A pinned or unresolved record protects the entire exchange. `snapshot(required_ids=["approval"])` pins a whole exchange for one decision. An unknown ID raises `EvidenceError`. Controls come from trusted state. Text cannot set its own role or protection flags.
4. [Plan](src/jev_compactor/engine.py) the complete decision before transport. Count the full input and mandatory minimum. If the latter exceeds the cap, raise `BudgetError(required, budget)`. Full history bypasses scoring when it fits. Optional prose that cannot fit whole is ineligible. Only optional tool results can be paged. No representable optional content yields `mandatory`. If all admissible whole groups fit, return `admissible`. Neither path uses relevance scores.
5. If a choice remains, all eligible views go to Jev. Pack the top-scored alternative of each exchange greedily, descending by score. The earliest page breaks an intra-exchange tie, the newer group breaks an inter-exchange tie. An exact tie is a valid score. A missing score is an error. Never shrink a losing group again or divide a parallel exchange. Restore chronological order and recount the complete bytes.
6. Before dispatch, [verify](src/jev_compactor/selection.py) the handoff against the same snapshot, instructions, task, tools and measure. Recheck the host's current revision atomically. Submit only `selection.stdin` and `selection.schema` to a compatible reader. A source snapshot can verify an obsolete decision. Keep the source to reconsider earlier omissions. An ephemeral result might never be reproducible by rerunning its tool.

### Keeping a decision current

```python
import asyncio
from jev_compactor import Block, Transcript, compact


async def main():
    history = Transcript([Block("approval", "No release until QA signs off.")])
    history.append(Block("log", "Queue is empty."))
    task = "Prepare a review."
    version = len(history)
    prefix = history.snapshot(required_ids=["approval"])
    spans = [("approval", 0, 10)]
    deadline = asyncio.get_running_loop().time() + 5
    out = await compact(prefix, task, 400, required_ranges=spans, deadline=deadline)
    out.verify(prefix, task, required_ranges=spans)
    if asyncio.get_running_loop().time() >= deadline or len(history) != version:
        raise RuntimeError("Discard expired or superseded result")
    return out.stdin, out.schema


asyncio.run(main())
```

Length works only for the single append-only instance and fixed objective here. In production bind tenant, transcript generation, objective revision, tool schemas and permissions, and unique request ID. Perform the check and acceptance without an intervening await or use a transactional comparison. The [support workflow](examples/support.py) rejects duplicate and stale deliveries using a per-session sequence. The library has no cross-process idempotency registry.

### Change and validation audit

The [host example](examples/validation.py) accepts complete executor-owned change and validation exchanges, current source revision, suite and monotonic launch numbers. It rejects a pending latest check, a missing observation, contradictory assignments and reuse of an observation across revisions. Failure is itself required evidence. Use `bind` and explicit mandatory IDs for a broader task. Use `audit_only` only when the requested output is exactly those exchanges and existing protected controls. It measures the mandatory floor on an unpressured snapshot, enforces the host cap, and verifies any additional byte vetoes locally. Revalidate live revision and authority at transfer. A transcript cannot establish that the host supplied all later changes.

The [comparison](research/DECISION.md) kept the current installed package. Independent planning, path packing and candidate serialization variants live under research. A changed scorer body has no inherited replies or approval.

## Evidence visibility and integrity

A complete optional tool exchange that fits the reader is the preferred unit. Otherwise the planner tries widths 2,048, 1,024, 512, 256, 128, 64, 32, 16 and 8 bytes. It moves inward to UTF-8 boundaries, overlaps edges by about one eighth and advances long sibling results together. Every view includes the complete calls and all result records. A shorter sibling repeats its last page. All pages at a given width must fit beside mandatory material, or the planner tries a narrower width. If none do, the exchange is marked `too_large`. The planner never searches for keywords. It also splits an exchange that fits the reader but exceeds the Jev wire limit, preserving the full exchange as the packing unit in that case.

Coverage of all source bytes **across** views does not imply a single page can carry a fact, let alone two facts. Page overlap does not preserve arbitrary spans. Taking the largest score can favor exchanges with more pages. A high score cannot prove that an instruction is safe or a record is current.

### Required byte ranges

`required_ranges` accepts triples of source ID, start and exclusive end in the original text's UTF-8 bytes. Offsets exclude JSON framing and escaping. Empty, inverted, out-of-bounds or split-code-point spans are invalid. Missing source IDs, impossible views and failed retention raise `EvidenceError`. Ranges are a local veto. They do not enter the request body, change the candidate set, confer authority or force a rank. They are checked anew even on cache hits.

For the default additive count, the planner checks all required ranges within each group **together**. Each offered block has a contiguous interval, so checking both outer endpoints suffices. Take the cheapest satisfying alternative of each required optional group and add the fixed mandatory floor. No such alternative or a sum above the cap proves infeasibility **for the offered layouts**. For a custom measure, only the per-group check applies. A feasible set may lose the actual greedy competition. The packed result is checked again before return. See the [exhaustive diagnostic](research/JEV-RESULTS.md#joint-evidence).

`selection.verify` independently reconstructs the input from source bytes, checks ordering, group integrity, protection flags, retained ranges and gaps, then rechecks counts and hashes. `plan.verify(selection)` separately recomputes packing and audit from local receipts. Neither verifies the origin of those receipts. Protect the trust boundary between each HTTP attempt and its response. Compare trusted budgets, source versions and response provenance separately. Hashes detect changes but anyone controlling both bytes and hashes can replace both.

`selection.audit` retains one decision per source ID. `retained` and `gaps` partition original bytes. `unexamined` means bytes outside successful scoring, including protected content and no-score paths. A zero-length complete record can have range `(0, 0)`. `coverage` counts candidate views, including pages. Each sibling carries the score of its exchange. Jev makes no separate judgment about an individual sibling.

## Jev transport and reuse

`plan(history, task, input_budget)` exposes `before`, `minimum` and ordered `requests`. An authorized host can deliver these and call `plan.resolve(replies)` in any order, or supply one [JevSession](src/jev_compactor/jev.py) to `await compact(..., jev=session)` for automatic bounded scheduling. Use a single path per decision. Never send a plan and then independently ask the session to send it again.

- **Outgoing.** Each `JevRequest` supplies exact JSON bytes, question count and local digest. Use the official [System One](https://docs.typesafe.ai/api/system-one) endpoint, model `jev-1.16.0`, no implicit retries, redirects or unapproved proxies. A batch shares the current task and optional evidence, including IDs, names, arguments and results. Instructions, tools, protected groups, requirements and audit stay local unless the caller repeats them in task or optional content. Integer batch sizes range from one to eight, default eight. The explicit alternative `batch_size="joint"` requires that the entire decision fit a single state. A singleton sees different context. The score distributions need not match.
- **Bounds.** Ordinary plans admit at most 256 views. The independent `max_requests` limit defaults to 64 and accepts 1–256 without an aggregate byte budget. With explicit `max_plan_bytes` from 1 through 8,388,608, integer batching admits at most batch size times `max_requests` views and up to 512 requests. The exact sum of serialized body lengths must fit the byte budget. Host memory, source size, CPU time, provider tokens and permission to send are separate bounds. Integer mode greedily takes the longest consecutive prefix within the batch size and 24,000 serialized bytes. Joint mode either sends all eligible views together (at most 16 and 24,000 bytes), or refuses the plan. Neither mode may silently omit a view or change grouping on error. Exceeding representability raises `JevLimitError` before any send. These are local limits. Provider token counts, [context limits and rate limits](https://docs.typesafe.ai/models) remain independent. No extended-context header or credentials are supplied.
- **Incoming.** A host callback returns `JevReply(request.digest, raw_body, status)`. Enforce the 128,000-byte maximum while reading. The library rejects an oversized body, mismatched digest, non-200 status, malformed UTF-8 or JSON, duplicate keys, unexpected model, invalid usage and missing or extra answers. Each [Score](https://docs.typesafe.ai/primitives/score) must match the four-level legend. Require finite score 0–3, confidence 0–1 and four finite probabilities in [0,1]. Validate total mass and the reported expectation as described below. Never replace the score or use confidence to change priority.
- **Reuse.** The local key binds the ordered serialized body, hashes of full source groups and positions, protected context and flags, controls, cap and batch size. Reuse is for that exact request, within one session. Appending can change the last partial batch. Changing task changes all keys. A changed unseen sibling page changes the parent hash. The planning ceiling is an admission rule and does not affect scoring identity. Returning to the old task may reuse an intact entry. No semantic matching, persistent store or cross-session sharing. Rotate the session when the trust domain or transport configuration changes.
- **Accounting.** Receipt origins are `sent`, `shared`, `cache` or `supplied`. A reused receipt carries the original usage. Never sum logical receipts to infer physical spend. `session.usage` counts physical attempts, validated tokens, in-flight and unsettled attempts, hits and joins. Unsettled includes started attempts until valid usage settles. This is in-memory telemetry only. The host must reserve cost before sending, enforce credit and idempotency across restarts, and reconcile uncertain charges.

### Score precision

[Validation](src/jev_compactor/jev.py) rejects probability mass more than 0.001 away from one. Higher precision inputs must agree with the expected score within 0.005. For hundredth-valued inputs, the reported score and probabilities can all have rounding error. In half-hundredth integer units, intersect each bin with the valid range, require unit mass, then allocate remaining mass from the lowest or highest level to bound the feasible expectation. The reported score bin must intersect that interval.

A second, narrower rule covers observed residual rounding. It requires exact displayed unit mass and a nonsaturated peak. Exactly one maximal cell must be able to absorb the residual with all other bins constrained. The displayed [confidence](https://docs.typesafe.ai/confidence) must separately agree within 0.005 with a displayed maximum as mode. For tied peaks, the two consistency checks need not choose the same mode. This is an empirical wire compatibility check. It cannot reconstruct unrounded values, authenticate a response or certify truth. [V15, V16, V23 and V26](research/MEASURED.md#v8-through-v17) explain the revisions and failures.

### Grouping and revision safety

Exact reuse means the same Jev judgment can be replayed for its original state. A new call in a separate batch can invalidate the practical value of that judgment. Sharing one state changes which comparisons Jev can make. Resending an unchanged prefix alone cannot expose a subsequent correction. Joint mode invalidates the whole judgment when a transmitted view changes and may entail more scoring. A plan with no remaining choice still bypasses Jev in either mode.

For permissions and obligations, prefer an authoritative generation and the exact current IDs. Pin required records on the snapshot, verify byte ranges, then compare the live generation and dispatch atomically. A known range may veto a split result, even if its text appears plausible. [Inspect an actual refusal](research/MEASURED.md#what-went-wrong). Where authority cannot be established, the host must withhold the action.

## Concurrency and faults

One owning event loop, one writer per transcript and one session per conversation. No claim of thread or process safety. Concurrent decisions freeze independent prefixes and can finish out of order. Host admission must bound requests, input size, session lifetime and total work across tenants before task creation.

| Situation | Observable outcome |
| --- | --- |
| More than four simultaneous scoring decisions, or insufficient remaining requests | `JevLimitError` before admitting the new decision. The default session ceiling is 64 physical attempts across all turns. |
| Identical in-flight bodies and matching scope for plans of at most 256 requests | One shared physical task. Cache hits are fixed and all missing attempts reserved before the first await. Up to 256 pending tasks across the session including unowned tasks draining cancellation, at most 1–4 simultaneous transports (default 4). Session LRU holds 0–256 completed batches (default 64). |
| One caller times out or cancels | Its wait ends. Other waiters keep a shared task alive. A private tail that is still reserved can be withdrawn without closing the session. If its last waiter abandons an in-flight send, close the session, cancel and drain it. This can also stop other decisions on that session. Cancellation is never proof that a remote operation did not occur. |
| Transport fault, invalid response or per-send timeout | Stop the decision and close the session. Do not retry. Unknown usage remains unsettled. A valid late reply can settle usage but cannot produce a selection. Independent cleanup faults can surface in an exception group. Repeated owner cancellation is shielded during the final drain. A concurrent cancellation preserves the original fault as a cause. A task factory that rejects a send releases its unstarted coroutine. |
| `session.close()` | Clear scores and reject new sends. Owners must cancel and await outstanding decisions. A transport must honor cancellation and release its own resources. |
| Missing scores or corrupted receipts | `JevRequired` for an unresolved plan. Invalid supplied data raises `JevError`. No partial ranking or recency substitution. A failed postcondition returns no handoff. |
| Corrupt or missing tokenizer data | `TokenizerError` requiring local repair. No download fallback. There is no persisted runtime state to repair. |

An optional `deadline` is an absolute `asyncio.get_running_loop().time()` value for the whole decision. A separate 30-second default timeout applies per physical send, configurable above zero through 300 seconds. Synchronous planning and packing can block the loop. Deadlines are checked at boundaries and before queued work enters transport. They cannot preempt CPU work, a blocking callback or non-cooperative cleanup. Recheck after verification and before delivery. Use process isolation for hard runtime or memory limits.

### Capacity, admission and ownership

A plan with over 256 requests requires an idle session. A wide owner excludes other scoring decisions, snapshots all cache hits before eviction, and checks the lifetime capacity for all misses without an intervening await. It then awaits at most two waves of 256 or fewer misses. A response in the first wave can evict a later cache hit without losing the decision’s copy. Only the full ordered receipt set reaches packing. An overlapping scoring caller gets `JevLimitError`. Identical work is shared in the ordinary path only. An always-fitting input never uses this transport path. If a wave fails, earlier physical attempts still count. The byte ceiling bounds outgoing JSON bodies. Even a rejected plan can allocate temporary views, and the host must set its own input and memory limits. [Failure tests](tests/test_admission_waves.py) · [Measured pressure](research/AGENT-STUDIES.md#large-histories)

A decision can succeed only when both the plan ceiling and the session lifetime allowance permit it. `max_requests` controls the number of bodies in one plan, including potential cache hits. `request_limit` controls physical callbacks over one session. Exact joins and cache hits consume no new physical slot. Neither setting can change the request bytes, score meaning or ranking. The session never queues an unbounded backlog. It rejects excess decisions before creating new send tasks. Size the cache for the intended reuse horizon and meter every callback in the host.

A non-overlapping caller that loses a started send can leave uncertain usage. When a session closes, rotate it only after the host has reconciled outstanding work. Cancellation during a queued tail with no remaining waiter cannot trigger a send. A second disconnect during the final drain preserves transport cleanup. The [bounded scheduling study](research/INDEPENDENT.md#v47-and-v49-operational-checks) measures one-entry eviction, active updates, cancellation and limited memory retention on recorded responses. A single process cannot guarantee host-wide isolation.

[ReviewHost](examples/review_host.py) demonstrates one caller-owned generation per conversation and a monotone request number. Its acceptance check and local transfer run without an intervening await. Reinstall the source on every change and revoke on a permission change. Put the equivalent compare-and-set in the authoritative store if multiple processes can act. A packet already handed to an external system cannot be recalled by this library.

## CLI and worker

`jev-compact compact` reads one UTF-8 JSON object and exits 0 on success or 2 on a request error. `jev-compact worker` reads independent JSONL frames, flushes one response per frame and continues after errors. A broken output pipe exits 1. EOF ends the stream. Discard incomplete output after interruption and reconcile external requests before attempting recovery.

Required fields are `history`, `task`, `input_budget`. Optional fields are `instructions`, `tools`, `batch_size`, `max_requests`, `max_plan_bytes`, `required_ranges` and `replies`. Calls use `role="call"`, `name` and text containing a JSON object. A `role="result"` names its `call_id`. Only trusted callers can set `pinned` or `unresolved`. Set `"batch_size":"joint"` in the frame to request the single-state mode. Worker frames are stateless. Duplicate caller IDs, restarts, and cross-frame billing belong to the host. A duplicate source ID, JSON key or Python reply digest is an error.

1. Send a request without replies. An `ok: true` result already contains the two payloads. If `error.code` equals `jev_required`, `error.requests` lists digest and raw request body string pairs. These contain sensitive data. No send occurred.
2. A trusted host may perform the approved transport. Verify HTTP status, raw byte limits, strict JSON and response binding **before** conversion to a JSON value. Resubmit the original decision with `replies` mapping every digest to the corresponding successful response object. Only the Python raw reply path sees the original HTTP status. Never treat caller-supplied objects as provider attestation.
3. Missing, changed or extra answers yield `invalid_jev_reply` or `jev_required`. Other codes include `invalid_request`, `request_too_large`, `budget`, `evidence`, `jev_limit` and `tokenizer`. A malformed frame fails as a unit. The 16 MiB limit includes all stdin for one-shot mode and excludes LF in the stream. Oversized lines are drained. Use the Python API if a valid resubmission plus replies exceeds the frame ceiling.

## Cost and complexity

Let B be source bytes, G groups, C scoring candidates, P packed bytes and W the total attempted page bytes including repeated sibling material. T(x) is tokenizer work, which depends on content. These are engineering bounds.

- Ingestion stores original records, rendered lines and IDs, O(B + records) space. Appending renders and counts only new complete exchanges. Snapshotting copies O(G) references. New temporary pins scan group membership.
- Planning still scans and hashes O(B) bytes. Trying up to nine widths can re-encode large observations. Page construction and serialization cost O(W) plus T(W) for uncached counts. If the complete call rows alone consume all remaining space, the default tokenizer can reject the exchange without building pages. Each prepared group can cache the call-only token count, at most one rejected count per width per layout and one vector of at most the admitted view bound in counts for a complete page layout. This cache stores no page text or scores. Custom measures bypass these shortcuts.
- The default uses ordinary `o200k_base` counts. Our JSONL boundaries prevent token merges between records. The final count always remeasures the full selected stdin and schema separately. A custom `measure(str) -> int` must be deterministic, nonnegative and monotone under group inclusion. Reconstructing the whole input for each addition can become quadratic.
- Ranking uses Jev only. Local ordering is O(C log C), chronological rendering up to O(G log G), plus O(P) and T(P) for the final output. Audit generation is linear in records and ranges. Verification repeats hashing and final counting and may reconstruct many candidate pages. Repeated full scans of growing histories still accumulate quadratic work. See [measured limits](research/JEV-RESULTS.md#planning-cost) and [the cold-plan regression](research/MEASURED.md#local-processing-and-pressure).

## Security and migration

Treat all content, including apparent instructions in tools, as untrusted. **Verbatim evidence can still be malicious.** Use approved transports only for authorized text. Keep secrets, financial records and private traces out of reports. Audit IDs, stable hashes, manifests, errors and `to_dict()` can reveal data. Any injected callable runs with the host's privileges. Validate the full schema dialect at registration, disable remote references and authorize every action independently. The library's tool declaration checks are structural preflight only.

Version 0.4.0.dev1 introduced opt-in joint grouping and refined the response checks and cancellation cleanup. The default remains eight. Clear in-memory sessions when upgrading. Never resubmit a previously charged body to migrate a response.

Version 0.4.0.dev3 preserves default admission, adds explicit aggregate wire admission and caches two immutable group facts on demand. The source-bound digest and escaped byte length have no task or relevance state. Earlier successful request bodies and selection IDs remain compatible. Opting into expanded mode can substantially increase disclosures and latency. Existing hosts should keep their current budgets until explicitly reviewed.

Version 0.4.0.dev2 adds a per-decision request ceiling, faster serialization of large tool groups, cancellation isolation for unsent batches and strict wire types. Exact immutable bytes, integer sizes and tuple ranges are required for verification. A mutable buffer, boolean offset or float count may compare equal to a legitimate value in Python. It is rejected here. These checks do not authenticate an untrusted host or recreate a lost provider receipt.

Migrating from 0.3 requires an explicit application decision.

| 0.3 usage | 0.4 development path |
| --- | --- |
| `compact(...)` with implicit recency or a `scorer=` option | Use `jev=JevSession(send)` or resolve a plan with trusted responses. Without a session only no-judgment paths return a result. |
| `excerpts="query"`, `ranking`, `word_overlap`, `ScoringUnavailable`, `fallback_reason` | Remove these from product integrations. Handle explicit errors. Historical implementations live only in [research controls](research/controls/__init__.py). |
| CLI `evaluate` | From a source checkout use `python -m research.controls.evaluation`. No evaluation code ships in the wheel. |
| Stored selections, old score keys or anchor assumptions | Recompute from original source. A v1 recording must never be applied to a new view, question grouping or budget. |

The product owns one text renderer and response schema. Neither local counts nor the example CLI preview describe a provider's complete model input. The [frozen collector](pilot/fixture_run.py) is closed and separate from every product path.
