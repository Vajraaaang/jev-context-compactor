# BFCL long-context qualification

**Stop before a model evaluation.** Q1 accounted for 200 assigned inputs. The isolated process reconstructed 182 exactly through a reversible tool description mapping. Eighteen cases failed the function-set check. One additional represented case had an unbound simulator state key. The unmodified runtime rejected the native parameter dialect on all 128 declarations. The environment still needs an independent sandbox review.

[Input allowlist](../evidence/bfcl-q1-allow.json) · [Frozen protocol](../evidence/bfcl-q1-plan.json) · [Sanitized outcomes](../evidence/bfcl-q1.json) · [Static checks](qualification/bfcl.py) · [Recount](qualification/audit.py) · [Next approvals](PORTFOLIO.md)

Q1 is a static feasibility assessment. Zero actions, zero model requests, no score, no upstream code execution, no references or grading materials, no submission and $0 external expenditure. A nonzero number of successful representations cannot clear a 200-case all-or-fail gate.

## Population and custody

The authorization was restricted to the [multi-turn long-context input revision](https://github.com/ShishirPatil/gorilla/tree/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/berkeley-function-call-leaderboard/bfcl_eval/data) at `6ea57973c7a6097fd7c5915698c54c17c5b1b6c8`. The [pinned repository license](https://github.com/ShishirPatil/gorilla/blob/6ea57973c7a6097fd7c5915698c54c17c5b1b6c8/LICENSE) and [dataset card](https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/blob/61fc0608cfd831fcfbbaa676ebdfef0ed963eeda/README.md) identify Apache 2.0. The [authors](https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html) describe eight custom simulator domains. This review supported private local inspection of those public files. It provides no blanket authorization to disclose a dataset to a service or redistribute upstream content.

Only the specified input and eight tool documentation objects were admitted, with public tree and license metadata for verification. Git object hashes, lengths and paths were fixed at `e0bb87b`. SHA-256s, isolated runner fingerprints, the product and analysis code, budget tiers, accounting and stop rules were sealed at `9271f6c` before parsing the cases. Preflight used only synthetic messages and public tool descriptions. The task input had no read permission in preflight.

The parent used cleared environment variables, public HTTPS and no credentials. One noninteractive arm64 CPython 3.13.5 process then analyzed the sealed files offline. Its macOS sandbox denied writes, child processes and network access. The analysis did not dynamically load any benchmark module. Synthetic startup checks failed initially because the interpreter required root-directory metadata and Darwin rejected hard memory limits. Corrected preflight denied a sentinel read and a write. The parent sampled resident memory at 10 ms with a 1.5 GiB stop threshold, and the worker checked its high-water mark against 2 GiB. Sampling cannot give the same enforcement guarantee as an OS memory controller.

| Resource | Observed | Ceiling |
| --- | ---: | ---: |
| Public payload bytes including metadata | 515,733 | 256 MiB |
| Scratch file bytes immediately before removal | 660,510 | 1 GiB |
| Worker high-water memory reported by parent | 122,306,560 bytes | 2 GiB |
| Worker time | 9.469 seconds | Included in total |
| Time from first metadata lookup through removal | 517.09 seconds | 1,800 seconds |

The nine input objects were deleted after the single pass. The retained evidence contains counts, positions, hashes, flags and fixed reason codes. No upstream worktree, source text, action, reference answer or simulator state is packaged.

## What the counts mean

- **Tool representation.** The native argument objects use types such as `dict` and `float`. The experimental codec translates only type positions to `object` and `number`, preserves defaults and names and retains descriptions and response metadata. All 128 translated declarations passed structural checks and inverted to their original JSON content. This does not prove semantic equivalence under an upstream executor. The runtime's normal tool validation was unchanged.
- **Input representation.** For each supported message prefix the current task was separate from earlier user evidence. No future question or privileged simulator state was included. The local application serialized instructions, tools and messages and counted the exact UTF-8 stdin and response schema. Rebuilding the protected prompt, reversing nested turn boundaries and joining it with host-only state restored 182 original input lines byte for byte, excluding line separators.
- **State and dependencies.** The representation preserved order, classes, task fields and the original state for those 182 documents. Of them, 123 declared multiple classes. State keys were a subset of declared classes on 181. A matching key set alone cannot validate dependencies between tool calls. Calls, live tool results, changing simulator state, dependency order and reset behavior remain untested. All represented cases would require an upstream simulator at execution time.
- **Budgets.** There were 672 measured user-message prefixes. The highest non-history floor, including tools and task, was 6,029 tokens. The highest conservative protected prefix was 6,180. None exceeded 8,192 or 16,384. All 18 refused cases have unknown budget outcomes. The pressure this category is intended to introduce can come from later observations. There is no evidence here that any real trajectory would trigger compaction.

## Failure register

Positions are zero-based in the pinned input file. They identify records without redistributing identifiers or content.

| Check | Positions | Diagnosis and disposition |
| --- | --- | --- |
| Function-set check | 0, 1, 2, 3, 5, 9, 10, 16, 18, 19, 22, 24, 25, 27, 31, 36, 40, 45 | The frozen branch refused either a nonempty exclusion or supplied declarations differing from the complete static list. The code used one reason for both. A different order or subset could suffice to trigger it. The retained diagnostic cannot tell which occurred in any individual case. Do not relabel the 18 cases or grant them successful reconstruction. |
| State binding | 96 | One declared class, two initial state keys and 22 tools. Both user prefixes and the original line round-tripped. The host could not bind every state key to a declared class. Whether the extra key is inert, an alias or a required simulator dependency is unresolved. |
| Native parameter types | All eight schema files | A reversible research transformation passes a structural check where the production dialect fails. Require a separate equivalence review before any use for official evaluation. |
| Independent environment gate | Entire category | No upstream runtime was launched. Its isolation, state reset, tool semantics and side effects have not been independently cleared. |

The 18 refusals cluster in the first 50 positions. The authors describe domain ordering, but the refusal record alone cannot establish a particular root cause. Independent synthetic tests reproduce both branches and an extra state key. They establish the check's behavior only. No Q1 input was retried or repaired.

## Reproduce what remains verifiable

```sh
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.qualification.audit
.venv/bin/python -m pytest -q tests/test_bfcl_static.py
.venv/bin/python -m research.provenance
```

The first command reaggregates the retained numbers. The second exercises synthetic fixtures. The third checks the original code, lockfile, measurement and allowlist against Git. None reacquires or parses upstream cases. The [Q2 proposal](PORTFOLIO.md#q2--bfcl-function-and-state-compatibility) is the smallest next authorization that could clarify the unresolved configuration semantics.
