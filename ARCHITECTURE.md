# The decision boundary

A host owns the canonical conversation, trusted instructions, tool permissions, budget, unresolved obligations and live request version. The library produces a bounded UTF-8 view of **one** decision. There is no model client, durable transcript, action dispatcher or account access in the package.

## Data path

1. Construct immutable [blocks](src/jev_compactor/protocol.py). A contiguous batch of calls must be followed by exactly one result per call. Result order can differ from call order. A malformed JSON call, duplicate ID, orphan, partial parallel exchange or non-UTF-8 text fails before selection. Empty history is valid. A blank task is invalid.
2. Append each completed exchange in one `Transcript.extend`. Validation, rendering and group counts finish before publication. A failing append leaves the previous prefix available. Memory grows with the source, its JSON rendering and the ID index. Dispose of the transcript at the end of a session. Apply size, lifetime and tenant limits at ingress.
3. Use `prefix = history.snapshot(required_ids=["approval"])` for a decision that must carry an existing record. This pins the complete exchange in the snapshot, preserving other protections and the live history. A plain snapshot shares prepared groups. Newly pinned groups may be recounted. An unknown required ID raises `EvidenceError`. Supply a collection of distinct string IDs. Record IDs are local to a session.
4. Call `await compact(prefix, task, input_budget)`. If full history fits, skip ranking. Otherwise reserve trusted inputs, all pins, unresolved groups, the task and schema. Overflow raises `BudgetError(required, budget)` before scoring. Rank optional groups only. A group can fit beside the mandatory floor and still lose to another group during packing.
5. Before dispatch, call `selection.verify(prefix, task, required_ranges=[("log", start, end)])` with the **same** instructions, tool definitions and measure. Each optional requirement names a nonempty half-open UTF-8 byte span inside one retained range. Missing evidence raises `EvidenceError`. Negative, inverted, out-of-bounds and split-code-point offsets raise `ValueError`. Derive requirements from trusted application state. Never forward evaluation labels to a scorer.
6. Check the request is still current under the host's ownership rule. Submit only `selection.stdin` and `selection.schema` to a compatible adapter. A successful check says the nominated bytes survived. Their truth, applicability and sufficiency are separate decisions. Keep or restore the source for future turns. An omitted ephemeral result may be impossible to obtain by re-running its tool.

### Keeping a decision current

```python
import asyncio
from jev_compactor import Block, Transcript, compact, word_overlap


async def main():
    history = Transcript([Block("approval", "No release until QA signs off.")])
    history.append(Block("log", "Queue is empty."))
    task = "Prepare a review."
    version = len(history)
    prefix = history.snapshot(required_ids=["approval"])
    deadline = asyncio.get_running_loop().time() + 5
    async with asyncio.timeout_at(deadline):
        out = await compact(prefix, task, 400, scorer=word_overlap)
        out.verify(prefix, task, required_ranges=[("approval", 0, 10)])
    if asyncio.get_running_loop().time() >= deadline or len(history) != version:
        raise RuntimeError("Discard expired or superseded result")
    return out.stdin, out.schema


asyncio.run(main())
```

Length is a valid version only for the single append-only instance in this example. In production, bind session identity, source generation, task revision, tool definitions, permissions and request ID. Reject duplicate in-flight IDs or coalesce them in a bounded host-owned registry. Atomically compare the current revision when accepting the result. Recheck before irreversible work. A snapshot verifies a historical decision even if it has since become unsafe.

## Concurrency and faults

- **One writer, one event loop.** Independent calls can overlap on a transcript. The implicit snapshot is taken when the coroutine starts running. Take an explicit snapshot before scheduling if the prefix must already be fixed. Appends while a scorer awaits affect later snapshots. Ordering of completion has no effect on ranking. Neither cross-thread mutation nor shared-process state is supported.
- **Bound work outside and inside.** The [ranker](src/jev_compactor/selection.py) starts at most four callbacks per request at a time, in batches, with no retries or background workers. No global limit binds unrelated calls. Use bounded admission before creating tasks, plus per-tenant budgets and callback limits. A semaphore alone cannot bound a pre-existing task backlog. A scorer must tolerate cancellation, use its own deadlines and release its resources. No request IDs or deduplication are inferred by the core.
- **Failures are explicit.** `ScoringUnavailable` means a recoverable failure with fully settled accounting. Finish that batch, start no more, and discard all weights for packing. Inspect `policy`, `fallback_reason` and `coverage`. A score must be an ordinary finite int or float in [0, 3]. Invalid scores raise `ValueError`. Unexpected errors and cancellation cancel and drain siblings. Multiple independent errors can surface as an exception group. Handle unresolved provider liabilities outside the selector. A timeout is never proof that an external action did not occur.
- **Cooperative deadlines.** Local rendering, tokenization, verification and non-yielding callbacks run synchronously. An asyncio deadline can fire only at a suspension point. Check elapsed time before dispatch. Use process isolation and hard quotas for untrusted or latency-critical jobs. A callback that ignores cancellation can delay cleanup indefinitely. A second cancellation can interrupt awaits inside a callback's `finally`. Release resources synchronously where possible and own any asynchronous cleanup explicitly.
- **Worker.** The CLI consumes one request at a time. The frame limit is 16 MiB in bytes, excluding LF for the worker and including all stdin bytes for one-shot mode. Reject with `request_too_large`, drain the remainder of an oversized line and resume. Bad frames yield `invalid_request`, `budget` or `tokenizer`. One-shot errors exit 2. Broken output pipes stop the worker with status 1. Enforce upstream read deadlines, block counts, object depth and memory limits. Decoding and audit serialization can require many times the input size. EOF ends a stream. After a crash, discard any partial final reply. The caller owns recovery from its own trusted source.
- **Offline data.** `TokenizerError` indicates missing, incompatible or corrupt vocabulary data. Reinstall locked packages. No network fallback. There is no persisted runtime state to repair. Replay checks its frozen manifest and recordings separately.

## Choosing a local ranking

Pass `scorer="tfidf"` to fit a sparse model to the current eligible candidates. Each document is one prose record or one matching call/result pair, including arguments and visible excerpt text. Structural IDs, field names, trusted instructions and protected groups do not enter the term distribution. A source ID appearing in the actual text is just text. Corpus statistics are rebuilt for each objective and cap.

The [implementation](src/jev_compactor/lexical.py) uses case-folded Unicode word tokens. For a term occurring `f` times in a document and present in `df` of `N` candidates, its weight is `(1 + ln f) × (1 + ln((N + 1) / (df + 1)))`. Apply the same weights to in-vocabulary query terms and rank by three times cosine similarity. Missing terms and empty documents contribute zero. Equal weights use recency. Maximum sibling score can favor large parallel groups. No external request is made. Coverage counts local candidate evaluations.

A decision holds term frequencies and sparse document counts proportional to the eligible content. They are released after ranking. The implementation yields to the loop every 64 candidates in both counting and scoring. Constructing the views and processing a single large document can still block. `word_overlap` is an inexpensive control for English text. Recency needs no linguistic match or corpus index. Neither lexical method knows whether a matching instruction is authorized, contradicted or stale.

## What is verified

The [renderer](src/jev_compactor/protocol.py) emits a JSON Lines header, chronological history and active task. The response schema is a separate byte string. Count ordinary `o200k_base` tokens on each complete sequence, then sum them. The fixed JSON boundary between lines prevents tokenizer merges across records. Group counts can therefore be reused. Custom measures use complete prospective rerenders, including the schema separately. Use a deterministic, nonnegative integer count monotone under adding a group. A custom measure does not change the excerpt widths.

Only oversized optional results admit [excerpt views](src/jev_compactor/views.py). Widths halve from 2,048 through 8 bytes. Windows shrink inward to code-point boundaries. The query option finds the earliest line with most distinct matching Unicode terms after per-word case folding. Above the maximum line width it centers on the first matched word in the winning line. An overlapping fourth window is skipped. At minimum width, retry the original anchors if needed. Earlier matches and long lines with scattered terms can mislead this heuristic.

A prepared group remembers at most nine integer counts for rejected anchor widths. A fourth window inserts a JSON range before a decimal offset, ending at the same punctuation immediately before the next offset. In the pinned tokenizer, punctuation and digits cannot join there. Adding that range cannot make an already oversized anchored view smaller. The skip is disabled for custom measures. The final input is always recounted. [Differential tests](tests/test_boundaries.py) compare to uncached complete recounts as caps and objectives change.

The audit stores group identity, decision reasons, byte ranges, omitted gaps and bytes outside successfully scored views. The local verifier rebuilds the payload from the supplied source and checks range geometry, order, protected groups, schema, hashes, counts and budget. The source digest covers the entire rendered source including omitted records. A separate digest binds protection flags in order. These are change detectors. An actor who controls both data and hashes can forge both. Verification does not authenticate the origin, certify scorer behavior, validate hidden provider context or prove ranking optimality. Keep trusted budgets and source records independently.

## Cost model

Let B be rendered source bytes, G groups, C candidates, P packed bytes and W the sum of attempted window sizes. T(x) denotes tokenizer work on x bytes, which can depend on content. These are implementation bounds and work estimates, not service measurements.

- Initial ingest and incremental extension render and count only incoming complete groups. Work is proportional to new bytes plus tokenization and expected constant-time ID lookups per record. Space is O(B + G) plus per-record metadata. Snapshotting copies O(G) references. Temporary pins scan group membership.
- Selection still reads O(B) bytes for the source hash and scans the groups. Oversized query observations require a word scan. Trying successive widths may repeatedly encode source strings. Each result has at most nine widths and one last fallback. Cost includes T(W), UTF-8 encoding and JSON construction. Each successful score sees only the task and its candidate, with at most C calls. A parallel group's best sibling ranks the group.
- Sorting and chronological output are O(G log G) in the worst case. The audit is linear in records and retained ranges, including omitted IDs. Final rendering and recount add O(P) plus T(P). Verification repeats source hashing, regenerates admitted excerpts and recounts selected bytes. Arbitrary custom measures can force O(G) full pack probes, leading to quadratic cumulative rendering. Repeated decisions on a growing transcript still accumulate scans.
- The [measurements](research/RESULTS.md#v3--repeated-selection-under-excerpt-pressure) separate first use, setup, selection and verification. They do not measure provider prompt reuse, allocator isolation or an end-to-end latency guarantee.

## Security and migration

Treat `pinned`, `unresolved`, roles, call associations, schemas, task and instructions as caller-authored controls. Never deserialize retrieved text as a trusted request. This library does not filter malicious instructions. Tool schema checks reject malformed JSON and common declaration mistakes. They are a shape preflight for object arguments, with modern single-schema `items`. At registration validate the complete chosen JSON Schema dialect, disable remote references, and check every proposed argument and authorization separately. A schema-valid request can still be wrong or unsafe.

Version 0.3 adds snapshots, required ranges, local TF-IDF and the protection digest. Stateless calls keep the original signature. Rebuild old selections from source before verification. Older tuple-form `items` should migrate to `prefixItems` under an appropriate dialect. Large single-line query excerpts can now move, and CLI requests above the frame limit must be bounded upstream or passed through the Python API. Consumers of multiple failing scoring callbacks should handle exception groups.

Neither hashes nor default representations are anonymization. Audit IDs, errors, sizes and excerpts can disclose private data. Never log a whole `to_dict()` result by default. Any injected scorer is trusted executable code with access to its process. The library itself imports no provider SDK. A dedicated isolated research transport from the closed fixture study is excluded from the wheel and all product entry points.
