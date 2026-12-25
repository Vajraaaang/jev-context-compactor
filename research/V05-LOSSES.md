# Why the 47 BM25-only wins matter

At 4,096 tokens Jev v0.5 answered 82 questions that BM25 missed. BM25 answered 47 that v0.5 missed. **Five of those 47 were blocked by planning. The other 42 reached the reader.** On several of the latter, the input already contained enough information to identify the official answer. A change to the packer alone has no demonstrated way to recover all 47.

This diagnosis follows grading. It uses the [sealed 503-item comparison](V05-LONGBENCH.md), the [offline audit](v05/discordance.py) and a [numeric record](../evidence/v05-discordance.json). It does not change any score. Each example number is a zero-based public release ordinal. All 503 BM25 packets and 491 available v0.5 packets were reconstructed, verified against their sources and matched to the actual reader request digests. Unavailable v0.5 cases had no paid scores or direct answer. No fresh request was needed.

## Planning

All 12 v0.5 refusals occurred among the 108 long questions. Nine exceeded the request limit and three the aggregate byte limit. Four of the five BM25-only wins caused by refusals were code items (143, 357, 371, 427). Item 449 was structured data. Item 357 hit the byte ceiling, the others the request ceiling. These five remained unavailable at 2,048 as well.

BM25 led 61 to 58 on all 108 long items. On the 96 for which v0.5 produced a packet, v0.5 led 58 to 56. Feasibility changes the comparison. Dropping the failures would hide the cost of that limitation. Even crediting all five as hypothetical new successes would require unmeasured additional work. Nothing here establishes that a higher request limit would obtain those answers.

## What reached the reader

Only answered pairs enter the overlap measurements. A shared read means at least one common source byte in an observation, excluding tool calls and task text. The last column sums shared bytes over all pairs before dividing by the BM25 byte count. A partial read has at least one retained interval and one omitted interval.

| Outcome | Assigned | Answered pairs | No shared read | Any partial read in v0.5 | BM25 bytes also in v0.5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 only | 47 | 42 | 18 | 41 | 26.86% |
| v0.5 only | 82 | 82 | 46 | 81 | 21.14% |
| Both | 199 | 199 | 62 | 190 | 37.87% |
| Neither | 175 | 168 | 49 | 161 | 37.22% |

Partial reads were nearly universal in both directions. Low overlap also occurred more often among the v0.5-only wins. Neither statistic identifies a cause on its own.

### Lost and retained passages

- **A cut through the middle at 466.** Jev ranked read 2 third. The packet retained bytes [0, 1436) and [4257, 5691). The inspected clue [1630, 2212) fell entirely inside the gap. BM25 retained the whole read. A second explanation in read 51 ranked fourth and was absent from both packets. A related fact in read 12 ranked first and reached both readers. The three facts were scored in batches 0, 19 and 4 respectively. This is a concrete example of a packing loss and an additional ranking miss. It does not prove a different packet would have changed the answer.
- **A near miss at 259.** Read 6 contained the relevant instructions and ranked fourth. BM25 retained it. v0.5 retained related specifications from read 26, with insufficient detail in the inspected passage to establish the full claim. The observations were in different batches.
- **Evidence present at 327.** Both packets retained the explicit limitation in read 4, bytes [5040, 5370). That passage ranked first. Only the BM25 packet produced the correct answer. Other context or interpretation could matter even with the key sentence available.
- **A checkable reader failure at 306 and 414.** Both v0.5 packets preserved the entire 20-round numerical record. Summing over all ten participants gave a unique maximum matching the official answer each time. Jev Choice missed both. BM25 lacked that full record and still selected the correct option. Forced choice can reward an answer without establishing that the model used the relevant evidence.
- **Ambiguous scoring at 229 and 402.** Both numerical records were also intact. Counting every shared victory, counting only sole victories and dividing credit among tied winners yield different rankings. At 229 the key is highest among the offered choices only under the latter two rules. At 402 the key ties another offered choice under shared credit and trails under the other two rules. Keep both official outcomes. Treat these examples separately from the two unambiguous arithmetic misses.
- **Additional limits.** The audited spans at 26, 106, 159, 217 and 448 show relevant content retained. At 448 the two supporting passages came from distinct requests and both survived. At 307 a named entity survived but the question required comparing records across the source. At 28 and 186 a potentially relevant BM25 passage was absent from v0.5. At 155 and 187 the retained text raised an interpretation or label concern. These are observations about individual spans. None is a new correctness judgment.

### Can different requests explain the losses?

Splitting a single observation across requests is different from scoring related observations in different requests. Only two of 491 scored cases split an observation across requests, including one loss (41) and one joint success (193). Neither arm actually delivered any of the split observations in either case. Cross-request separation of distinct facts remains possible.

As an exploratory check on all 503 items, the evaluator case-folded word sequences from the gold option, excluded sequences present in the question or any distractor, and looked for exact five-word sequences containing at least 20 word characters and two distinct words within an original read. For each match it checked the corresponding contiguous bytes in the existing packet and mapped the source position back to the Jev request. This proxy is sparse, cannot detect most paraphrases, and cannot determine whether a fact was necessary. It is used only after selection and grading.

| Answered pairs | N | Any such source match | v0.5 kept any | BM25 kept any | Both kept some | Matches require multiple batches |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 only | 42 | 8 | 3 | 6 | 3 | 2 |
| v0.5 only | 82 | 6 | 5 | 2 | 2 | 0 |
| Both | 199 | 28 | 19 | 17 | 16 | 8 |
| Neither | 168 | 12 | 5 | 5 | 4 | 2 |

Only 28 and 432 among the answered losses had multiple identifiable sequences with no one batch containing all of them. This criterion also occurred in eight joint successes. The result leaves most failures unattributed. Testing jointly scored passages would require a separate matched experiment.

## What the recovery evidence supports

Of the 47 losses, smaller packets already answered 16, missed 25 and could not serve six. Only eleven losses belonged to the two domains in the lookup panel. Four were blocked before selection. Three of the other seven were already correct at 2,048. Two requested another observation and only one became correct (402, with the tie ambiguity above). Across the full panel the lookup policy gained only two net answers over 2,048 and lost 13 relative to 4,096. Doubling the allowance changes both the candidate views and the final packet. More context did not always help.

## Would progressive expansion help?

**Every simulated v0.5 expansion policy cost more per success than going straight to 4K.** This [post hoc analysis](v05/progressive.py) uses only the [recorded two-tier outcomes and exact shared costs](../evidence/v05-progressive.json). It did not call either model. Start at 2K. If the first plan is impossible, use a feasible 4K plan. Otherwise switch to 4K when the largest returned Choice probability falls strictly below the threshold. Use the larger answer even when the smaller one was correct. Each policy bears the exact union of its required requests on each item. The largest probability is a routing variable for this diagnostic, without a calibration claim.

| v0.5 policy | Used 4K | With an earlier answer | Correct / 503 | Standalone USD | USD / correct | Relative to direct 4K |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Direct 4K | 491 | 0 | 281 | 2.708839560 | 0.009640 | 1.00× |
| Expand only if unavailable | 19 | 0 | 262 | 3.290868966 | 0.012561 | 1.30× |
| Below 50% | 104 | 85 | 272 | 3.750965694 | 0.013790 | 1.43× |
| Below 75% | 251 | 232 | 276 | 4.301948763 | 0.015587 | 1.62× |
| Below 90% | 345 | 326 | 279 | 4.627839174 | 0.016587 | 1.72× |
| Always expand when feasible | 491 | 472 | 281 | 5.302221435 | 0.018869 | 1.96× |

The change in tile width at 4,096 made almost all scoring bodies different. Across the two caps, just **18 v0.5 score calls** were reusable on the same question, worth $0.000374577. v0.4 shared 6,462 score calls. The much larger cross-study reuse count in the physical ledger includes other arms. A future cap-independent layout could reduce this repeated expense, but even removing the entire second scoring pass would leave the initial cost.

The stored analysis includes both versions and all three controls at every threshold. Paired item and domain intervals use 10,000 draws and adjustment over five controls or references times five switching rules. The original win criteria remain separate. Even a clairvoyant policy that selected the cheaper correct v0.5 packet on each item and spent nothing when both were wrong would obtain 311/503 at $0.006058 per correct, **31.59 times** the direct 4K BM25 cost. The analogous v0.4 policy could obtain 316. These are unattainable bounds for maximizing correct answers from the recorded pair of packets.

### A constraint on any later design

At the observed reader rate and the current 281 acceptances, the 1.25× economic ceiling against direct BM25 leaves only $0.017197874 for scoring after the $0.050151696 reader cost. That is a **99.35% cut** from $2.658687864. With the current selection bill, even 503 correct answers and a free reader would cost $0.005286 per success, 27.57 times the observed BM25 price. Packing alone cannot close the gap for this use case. This argument does not establish the result for a slower or more expensive full-context reader.

The evidence argues against a blanket rewrite or a general claim that one fetch restores accuracy. A separately versioned test of retaining a high-ranked passage intact could address a demonstrated omission. A successful successor must also preserve accuracy against the [same full reader](V05-QWEN.md) and reduce cost per correct answer including every scoring and recovery call. These observations are exploratory and cannot establish that result.
