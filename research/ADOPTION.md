# Would a team buy this?

**Default recommendation.** Start with provider-native compaction when native state and tool replay matter. If the application owns the history, compare preserving required groups plus a recent suffix, observation masking and a lexical ranker. Consider this package for verifiable handoffs with source-byte provenance. There is no demonstrated commercial moat or validated demand.

## What is harder than a weekend implementation?

Basic overlap, recency, BM25 and an extra log window are easy to reproduce. Even a source store with deterministic pointers has [substantial prior art](FRONTIER.md). The harder ongoing work is maintaining one verified wire contract across tool protocols, concurrent revisions, failure and budget accounting, and proving when the omissions affect real decisions. The library covers a narrow text protocol today. Integrating a provider's hidden state, multimodal messages, asynchronous tool continuations, tenant access controls or durable recovery remains the host's job.

The most promising direction is a **checkable handoff**. The [joint feasibility study](JEV-RESULTS.md#joint-evidence) found impossible combinations that individual checks missed. An application must already know which ranges matter. If the host knows every necessary dependency, pinning just those exchanges may eliminate the reason to buy ranking at all. A host independently identifies obligations, source generations and minimal evidence ranges. The selector must either demonstrate they survived or refuse to proceed. Future research should measure both unsafe dispatches and needless refusals. A policy that refuses everything has no utility. No algorithm here determines the smallest sufficient context from text alone.

## Break-even test

Compare equal assigned tasks, including failures. Over the same accounting period, count the following once for each arm.

- **Inference** equals uncached input, cache reads, writes and storage at their respective rates, plus output, scoring, summaries, embeddings, retrieval tools, retries and all subsequent decisions. Separate overlapping billing fields using actual provider receipts. Preexisting cache hits are an opportunity cost if the policy destroys them.
- **Operations** include amortized preparation, memory, indexing, verification, CPU, tool runtime, failure recovery, support and priced user delay. Charge delay only if it has a measurable marginal cost. Account for setup and maintenance over the adoption horizon.
- **Consequences** include residual failed-task cost after excluding work already counted. Include engineering time saved only when measured and attributable. Divide total cost by valid completions only if positive. Report both assignment-level and success-normalized cost alongside quality, tail latency and integrity.

For a baseline and a candidate, define `D` as baseline cost minus candidate cost before terminal failures. It includes actual cache disruption, all repeated work and maintenance. For `N` assigned tasks, a success-rate change `p` and a constant residual loss `L` per failed task, net benefit is `D + N × p × L`. When L is positive, the break-even change is `-D / (N × L)`. If the severity distribution changes, use per-task losses instead. Never treat a reduction in serialized tokens as a dollar saving.

### Illustrative assumptions only

Suppose 10,000 assignments in a month avoid $80 in reader cost and $40 of duplicate work. Scoring adds $30, CPU $20, priced delay $15, lost cache $55 and integration plus maintenance $200. Residual cost per failure is $5. These numbers are arbitrary inputs for explaining the decision, unrelated to vendor pricing or measured product results.

```python
from decimal import Decimal as D

assignments, residual = 10_000, D("5")
avoided = D("80") + D("40")
extra = sum(map(D, ["30", "20", "15", "55", "200"]))
delta = (extra - avoided) / (assignments * residual)
print(f"{delta:.2%} or {delta * assignments:.0f} additional successes to break even")
```

```text
0.40% or 40 additional successes to break even
```

That is a 0.40 percentage point gain. A 0.20 point improvement under these assumptions would still lose $100. The fixture-only scorer usage cannot supply a production price per successful task. Semantic scoring is worth considering only where **the relevant bytes were exposed**, a strong local baseline failed on independent examples, a controlled change corrected actual actions and the lower bound on incremental value exceeds cost. Gate scoring upstream for sensitive content. Record all uncertain liabilities. No authorization to use a scorer is implied.

### The price of one more request

In the [paged growth trace](JEV-RESULTS.md#when-larger-batches-cost-more), batches of four needed 36 more hypothetical sends than batches of eight but would expose 130,512 fewer local request tokens. That is about 3,625 local tokens per additional send. If billed token counts scaled by one common factor, multiply this threshold by that factor and the price per input token. Compare the result with the measured marginal cost of a physical send, including any extra waiting on the critical path. The scale factor, latency and downstream quality are unknown. The default lifetime budget would stop both traces. This arithmetic cannot choose a cheaper deployment.

## Five objections to adoption

These are internal evaluation perspectives. No lab or buyer reviewed or endorsed the project.

| Perspective | Strongest objection | Evidence today and remaining test |
| --- | --- | --- |
| Principal systems engineer at OpenAI | A custom prompt can lose native reasoning and tool state. | Canonical bytes, schema, chronological groups and protected obligations can be verified locally. A native protocol adapter and equal-reader continuations still need validation. |
| Research scientist at Anthropic | Retained text may be stale or never used. | Paired counterfactuals separate source visibility, rank and packing. All feasible v3 policies retained adverse content. Next measure actions under independently labeled updates and equal recovery rights. |
| Inference engineer at Google DeepMind | Smaller prompts can cost more through cache churn and extra steps. | Cold, warm and verification timing are separated. Identical request digests reduce repeated work only while the scoring inputs stay fixed. A longer common prefix coexisted with a failed objective switch. Get actual billing and cache receipts before optimizing for cost. |
| Reliability engineer at Meta | Large inputs can block the event loop and a cancelled remote action can still complete. | Bounded scoring batches, frame limits, snapshot checks and fault tests address local failures. Hosts still need process limits, durable idempotency, admission control, incident recovery and load tests. |
| Technical buyer | The paid ranker and extra processor have no demonstrated incremental return. | The local method tied Jev on the original cases. Two sparse controls later beat the local method. Use these as research comparators. Defer adoption absent a matched economic win. |

The [independent retrieval protocol](NEXT.md) closed after a separate private local pass with no Jev arm. The next [public proposal](PUBLIC.md#one-possible-qualification-step) is limited to feasibility if approved. A positive retrieval result still leaves end-to-end task success, latency under service load, security review, rights clearance and real customer economics unresolved.
