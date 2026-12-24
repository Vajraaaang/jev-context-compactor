# Would a team buy this?

**Latest recommendation.** [The coding use case](#agent-phase-economics) is cheaper with straightforward local retrieval. Grouped Jev merits narrower evaluation on implicit dependencies where a trusted graph exists but the starting ID is unknown.

**Default recommendation.** Start with provider-native compaction when native state and tool replay matter. If the application owns the history, compare preserving required groups plus a recent suffix, observation masking and a lexical ranker. Consider this package for verifiable handoffs with source-byte provenance. There is no demonstrated commercial moat or validated demand.

## What is harder than a weekend implementation?

Basic overlap, recency, BM25 and an extra log window are easy to reproduce. Even a source store with deterministic pointers has [substantial prior art](FRONTIER.md). The harder ongoing work is maintaining one verified wire contract across tool protocols, concurrent revisions, failure and budget accounting, and proving when the omissions affect real decisions. The library covers a narrow text protocol today. Integrating a provider's hidden state, multimodal messages, asynchronous tool continuations, tenant access controls or durable recovery remains the host's job.

The most promising direction is a **checkable handoff**. The [joint feasibility study](JEV-RESULTS.md#joint-evidence) found impossible combinations that individual checks missed. An application must already know which ranges matter. If the host knows every necessary dependency, pinning just those exchanges may eliminate the reason to buy ranking at all. A host independently identifies obligations, source generations and minimal evidence ranges. The selector must either demonstrate they survived or refuse to proceed. [V31](MEASURED.md#what-went-wrong) tested false permissions and needless refusals on known records. The harder problem is discovering minimum requirements when those IDs are unknown. A policy that refuses everything has no utility. No algorithm here determines the smallest sufficient context from text alone.

## Independent phase economics

**The latest results justify a narrow experiment where semantic linkage is genuinely hard. The purchase case remains unproven.** A buyer should require better end-to-end utility than the cheapest feasible method. A host with a trusted index can often pin mandatory records directly. A provider with a native state protocol may preserve information this text interface cannot express.

[Matched cases and uncertainty](INDEPENDENT.md) · [Exact economic inputs](../evidence/jev-v50-analysis.json) · [Physical reconciliation](../evidence/independent-usage.json)

| Comparison | Extra correct | Change in standalone inference USD | Cost per correct relative to comparator |
| --- | ---: | ---: | ---: |
| V38 joint versus signed join | 28 | +0.004181331 | 2.24× |
| V38 joint versus full | 2 | +0.003089919 | 1.98× |
| V46 grouped versus joint | 0 | −0.000156996 | 0.80× |
| V46 grouped versus signed join | 7 | +0.000336693 | 1.11× |
| V46 grouped versus full | 0 | +0.000226128 | 1.58× |

In V38 the observed price of one extra correct classification against the join is $0.00014933325 before other costs. Suppose 1,000 agents each encountered this exact 96-decision mix once. Jev selection and reading would cost $6.102789 versus $1.921458 for the join and $3.012870 for full. The additional 28,000 correct classifications versus the join would have to cover $4.181331 plus all extra integration, latency, network, retry, audit, security and storage costs. These are scaled arithmetic scenarios. No arrival frequency, customer willingness to pay, marginal failure cost or actual fleet savings was measured.

The [V44 terminal selection](INDEPENDENT.md#v44-live-timeline) saved 1,320,543 local input tokens. Its 192 scoring bodies alone cost $0.041475861 for 1,975,041 billed inputs across the trace. If each saved local token exactly replaced a billable uncached reader token, parity against a hypothetical admissible full reader would require $0.0314082 per million reader inputs. That omits the other objective, time and downstream rework. The six inexpensive methods returning identical bytes give a more serious challenge. Relative to those packets there was no marginal reader saving. Hash-equivalent score reuse can still leave substantial local processing and final verification cost.

**What a team might buy.** Preserving the linkage from an immutable source through signed host revisions, verified tool relationships and a single-use handoff is useful. The production path still outsources identity, materiality, authentication, pricing, idempotency and cross-process recovery to the application. A competent team can build the label join and a basic transcript compressor quickly. A credible advantage would require evidence that the verified boundary reduces unsafe or failed actions under independent pressure and pays for its additional latency. The grouping pilot is a research candidate only. Its trusted partitions are too restrictive to generalize from 14 cases.

## Measured break-even

**The current evidence supports a narrow technical capability. A general purchase is hard to justify.** The [V29–V30 transfer study](MEASURED.md#two-record-release-decisions) contains enough provider usage to reconstruct a limited comparison. Its unit is one next-action classification. No model instruction was executed and the business value of a corrected classification is unknown.

All amounts below use the [introductory global rate](https://docs.typesafe.ai/models) on actual input counts. Every policy bears one reader per assignment. Count the initial scoring prefix once per release, followed by the four hypothetical updates. The physical experiment shared identical requests. The following amounts model standalone policies and must stay separate from [actual spend](MEASURED.md#physical-usage).

| Comparison over 128 updates | Additional cost of joint | Additional correct answers | Interpretation |
| --- | ---: | ---: | --- |
| Split scoring | $0.003335535 | 54 | About $0.00006177 per extra correct classification before operations. Eight false permissions were also avoided. |
| Full input | $0.004387488 | 0 | Full was cheaper and equally accurate, when allowed to exceed the local cap. |
| Signed lookup | $0.005633376 | 0 | Identical packets. Lookup could absorb another $0.00004401 per update in operations before the estimated cost tie. |

The signed lookup reads trusted issuance fields. An application must already know how to obtain and maintain them. Pinning the known IDs used no relevance calls at the study cap. Joint selection still needs authorization to send optional data to another processor. Its strongest potential use is in less structured histories where safe mandatory context is known, secondary clues are nonliteral and a matched index or simple window actually fails.

The full baseline used 171,968 reader tokens. Joint used 112,640 plus 268,256 scoring tokens. At zero output cost, no cache hits, fixed traffic and equal other expenses, the **reader input rate must exceed 4.52 times the scorer rate** for joint to cost less than full. If the reader rate is identical, joint costs 2.21 times full. This calculation holds token counts and outcomes fixed. A different reader may change both.

```python
from decimal import Decimal as D

rate = D(21) / D(10**9)
joint = (49_696 + 218_560 + 112_640) * rate
split = (49_696 + 59_712 + 112_653) * rate
extra = (joint - split) / (128 - 74)
ratio = D(268_256) / (171_968 - 112_640)
print(f"${extra:.8f} per extra correct classification")
print(f"{ratio:.2f} times the scoring rate for reader-input parity")
```

```text
$0.00006177 per extra correct classification
4.52 times the scoring rate for reader-input parity
```

An effective cache discount on full history can eliminate the token advantage. At equal billed rates for cached and uncached scoring, replace the reader counts with each arm's billable equivalents before dividing. If the difference is zero or negative, lower reader traffic cannot cover any positive scoring cost. A host that withholds unsafe actions may save harm while also delaying valid actions. Price each consequence once. The limits above ignore network delay, integration, index maintenance, recovery, appeals, storage, output-price changes and data governance.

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
| Principal systems engineer at OpenAI | A custom prompt can lose native reasoning and tool state. | Python and JSONL reconstruct identical verified bytes. Native continuation equivalence, multimodal calls and provider-private state remain untested. |
| Research scientist at Anthropic | A template shortcut can explain the apparent benefit. | A post hoc sentence rule matched all 128 V20 packets. A preregistered metadata control matched the 128 later transfer packets. The advantage in V38 is limited to paraphrased requests. Independent tasks with equal recovery rights and a strong local semantic comparator are outstanding. |
| Inference engineer at Google DeepMind | Smaller prompts can cost more through cache churn and extra steps. | V18 reused 360 request slots, but V28 joint scoring cost 2.37 times split on appends. V30 full input was cheaper. Measure actual reader cache receipts together with latency and total cost per task. |
| Reliability engineer at Meta | A correctly signed earlier statement can be dangerously stale. | The host's known ranges vetoed 54 incomplete packets. The library drains interrupted sends and rejects excess work. Cross-host admission, stale generation invalidation, recovery of uncertain provider charges and service load tests remain deployment requirements. |
| Technical buyer | An existing index can solve the problem for less. | The signed lookup tied joint at 30% of the estimated inference cost on V30. V38 improved decisions but cost 2.24 times as much per correct action as the join. A separate processor also increases disclosure and latency. Require improvement on an independently graded workflow after realistic integration costs. |

The [independent retrieval protocol](NEXT.md) closed after a separate private local pass with no Jev arm. The [first BFCL qualification](BFCL-Q1.md) failed. Future work requires the [specific approvals](PORTFOLIO.md). A positive retrieval result still leaves end-to-end task success, latency under service load, security review, rights clearance and real customer economics unresolved.

## Agent phase economics

**The coding example favors a local implementation.** Across the four V53 branches, Jev cost $0.003079020 for the patch checkpoint versus BM25 at $0.000077070. Both yielded four passing branches. There is no observed avoided failure to pay for the extra $0.003001950. Adding the other objectives worsens the case. The earlier clue-recovery failures also demonstrate why selecting good evidence and verifying sufficient evidence are separate decisions.

**A conditional break-even exists on the [ownership-transfer experiment](AGENT-STUDIES.md#reassigning-an-issue).** Against issue TF-IDF, grouped Jev spent $0.001990548 versus $0.000802200 over 32 logical decisions, with 31 versus 12 correct. The incremental $0.001188348 divided by 19 is $0.000062545 per additional correct answer. Equal per-assignment operations are assumed. An extra $0.01 of implementation and delay cost per batch would raise that threshold to about $0.000589 per additional correct decision. At the measured rates the cost-per-correct margin allows only $0.000081802 extra across all 32 decisions before parity with TF-IDF. No production margin has been demonstrated.

Against full history the extra $0.000668724 bought three observed classifications, or $0.000222908 each. Full cost less per correct answer. When a trusted issue ID was already known it was possible to send the identical successful or refused packet at $0.000803796 total. The extra cost of finding the link has no demonstrated payoff in that situation. In the V56 switch, BM25 kept the required evidence on both terminal objectives without scorer traffic, compared with 514 total live requests and $0.073404996 for the complete paced Jev timeline. There is no reader or solved-task evidence on that trace.

The comparison uses actual input receipts priced separately per policy. It cannot price unknown rework, deployment queues, storage, integration effort, additional disclosure review or the marginal loss of reader cache. Price only *realized* reductions in those costs. A credible buyer should require a larger, independently graded task continuation with fixed computation and metered reader caching. The leverage in this design is verified provenance and host-controlled vetoes. A private engineering team can copy syntax-aware retrieval or a direct join quickly. Correct tool lifetimes, stale authorization, cancellation accounting and audited source-to-delivery integrity are the harder maintenance burden. No paid demand is established.

## After the offline comparison

**Keep the host improvement and defer buying ranking for general coding.** [V64–V67](DECISION.md) measured offline mechanisms. There is still no billed, autonomous, end-to-end win. The older four successful patch decisions already used 3,781 Jev reader inputs against 3,670 for BM25. Even a free scorer leaves a 111-token deficit at equal input pricing. The 39.95× patch cost is scoped to a single menu choice on four variations. It excludes investigation, subsequent actions and final grading.

At equal historical input prices the grouped ownership result used 56,512 scoring and 38,276 reading inputs for 31 supported decisions. Full cost 62,944 / 28 = 2,248 per supported answer and exceeded the cap. With those outcomes fixed, grouping could spend at most 31 × 2,248 − 38,276 = **31,412 scoring tokens** to match the uncapped reference. That would require 44.42% fewer billed scoring inputs. The much smaller margin against issue TF-IDF cannot pay for unmeasured overhead by assumption.

The [V65 audit](DECISION.md#a-narrower-handoff) used 7,806 reader tokens for the known edit and test, versus 8,680 with a suffix and 10,290 with mandatory IDs plus optional tie ranking. All three covered the 16 audits. Minimum-only delivery also avoided 70 planned calls versus ranking the remainder. Use it only for a fully specified audit. If missing optional evidence forces more later tool work, that work belongs in the cost.

The [V67 numeric record](../evidence/jev-v67-record.json) has a conditional break-even. Across the eight initial, append and switch prefixes, filling spare space costs 178,433 extra local scoring tokens. A complete return saves 2,486,342 because the two objectives fit in a 256-entry cache. If a fraction `r` of that exact return work would recur, the token advantage is `2,486,342 × r − 178,433`. It changes sign at **7.18%**. This sensitivity calculation assumes the same trace mix, exact hits and no change in downstream behavior. It is neither customer demand nor a billing observation.

For illustration, if each local scoring token cost exactly the historical 21 nanodollars, a complete return would leave $0.048466089 across the eight timelines to cover all additional operating cost. Without returns the deficit would be $0.003747093. Actual billed inputs for the changed layout are unknown. The new layout added 0.2783 seconds of local processing across eight median timelines. It reduced the modeled paced switch floor, but no actual queue or provider wall-time saving has been measured. A larger entry budget for the original method could remove much of the advantage.

Before adoption compare the best available method on each workload using actual uncached and cached reader charges, output and reasoning, scorer bills and holds, tool executions, recovery, preparation, memory, uptime, queueing, identity maintenance and engineering time. Price residual harm separately. The decision is cost per **accepted** outcome at the same safety bar, including failed work. The [separate proposals](CONTINUATION.md) are conditional designs. No approval or account change is implied.
