# Integration boundary

The application owns the transcript, authority, deadline, downstream tool policy and final commit. The library owns the local selection. [Window](../examples/agent_window.py) supplies a small adapter for client-owned Responses items. [ReviewHost](../examples/review_host.py) demonstrates revision, cancellation and single-use delivery in one event loop. [The real catalog repair](../examples/coding.py) and [workflow handoffs](../examples/handoffs.py) rebuild original, synthetic sources from local operations.

The [offline coding harness](CONTINUATION.md) exercises write and test cycles in disposable workspaces with a scripted client. The proposal for an autonomous model-driven run is separate. No native model execution has been authorized.

## Two exercised paths

[SDK check](sdk_check.py) · [Design](../evidence/jev-v60-plan.json) · [Results](../evidence/jev-v60-bridge.json)

1. **OpenAI Agents SDK 0.29.0.** The [input filter](https://openai.github.io/openai-agents-python/ref/run_config/#agents.run_config.RunConfig.call_model_input_filter) receives a model input and returns a new ModelInputData. The test uses the installed [turn preparation helper](https://github.com/openai/openai-agents-python/blob/v0.29.0/src/agents/run_internal/turn_preparation.py) to exercise the callback. The helper is internal and version-sensitive. The adapter requires exact matching client-owned message dictionaries and separate instructions. It projects full user and assistant text and function_call and function_call_output pairs with the original call IDs and JSON arguments. Unknown fields, native reasoning, incomplete exchanges, changed items and partial excerpts fail. No hosted conversation ID or previous_response_id is used.
2. **LangGraph 1.3.6.** The [graph](https://docs.langchain.com/oss/python/langgraph/graph-api) has a real asynchronous state node and distinct source and selected channels. The source stays intact. The consumer reads only the selected channel. This avoids deleting canonical messages or merging a replacement into an append reducer. It does not demonstrate a LangChain model, every Message type, durable checkpoints or restoration across processes.

Both exercised the four V52 patch checkpoints under the same original cap. Each matched the verified stdin digest and retained the same ordered native objects. All four started with 26 items including task and retained 8–9. A fifth case retained both parallel calls and both reverse-order results plus the task. The optional environment disabled tracing, had no credentials and denied writes, network and process launches. An import probe in urllib3 attempted to create an IPv6 socket. The first guard terminated preflight. Returning PermissionError before creation let the module handle unavailable IPv6. The OS network denial remained in force. There were no SDK model calls.

The proof ends before provider serialization. Native inputs require independent token accounting for wrappers, instructions, schemas, tool results and output headroom. Double-check host permissions and revision at transfer. A filter cannot restore hidden reasoning, checkpoint semantics, native prefix caching or outputs the host never stored. Avoid server-managed history and any state that would put removed items back into the request.

### Optional reproduction

Use CPython 3.13 on a trusted offline host with the three named SDK distributions preinstalled alongside the locked tokenizer and vocabulary. The versions in the record are openai-agents 0.29.0, openai 3.76.1 and langgraph 1.3.6. Development setup can install them in a separate disposable environment. They are absent from the library and default test dependencies. The following macOS example uses an already prepared interpreter in SDK_PY. The first process creates project-owned inputs, the second has no write or network access, and the file comparison checks the pinned result. No API key is needed. Never grant network access for this check.

```sh
set -o pipefail
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -c 'import sys; from examples.coding import capture; sys.stdout.buffer.write(capture())' |
  env -i PATH=/usr/bin:/bin PYTHONPATH="$PWD/src:$PWD" HOME=/nonexistent OPENAI_AGENTS_DISABLE_TRACING=1 LANGCHAIN_TRACING_V2=false \
  /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)(deny file-write*)(deny process-fork)(deny mach-lookup (global-name "com.apple.securityd"))' \
  "$SDK_PY" -B -P -m research.sdk_check | cmp evidence/jev-v60-bridge.json -
```

## Reviewed paths without native validation

| Runtime | Actual extension and state boundary | Consequence |
| --- | --- | --- |
| [OpenHands SDK](https://github.com/OpenHands/software-agent-sdk/blob/e463c498dae8d12e183b221efa39d0b2d140d67a/openhands-sdk/openhands/sdk/context/condenser/llm_summarizing_condenser.py) | A rolling condenser operates on event history and records a condensation event. | A production adapter would need to map action and observation identities and remembered versus forgotten events. Our text projection alone does not prove resume behavior. |
| [SWE-agent](https://github.com/SWE-agent/SWE-agent/blob/3ea751c087f32b16e039a2233dd6eefecef325d5/sweagent/agent/history_processors.py) | History processors rewrite role-tagged observations with exceptions for protected entries. | A candidate integration would preserve instance and environment tags, tool relationships and masking semantics. No upstream task was run. |
| [Claude Code](https://code.claude.com/docs/en/hooks#precompact) | PreCompact can block compaction. PostCompact is downstream of replacement. | Blocking or adding guidance cannot establish equivalent native replacement or retain otherwise opaque state. |
| [Codex](https://github.com/openai/codex/blob/09f14cb3afabf1c3920d0351ac1cad13a3709d3d/codex-rs/core/src/compact_remote_v2.rs) | The remote path handles retained items and replacement history. A [configuration prompt](https://learn.chatgpt.com/docs/config-file/config-reference) is a different boundary. | The existing stdin example verifies local bytes only. No Codex invocation, native compaction hook or provider savings were measured. |
| [Hermes](https://github.com/NousResearch/hermes-agent/blob/c1fd8fa5a7991c77351be28a0ae7a082ff191957/agent/context_compressor.py) | The compressor already considers tool-output reduction and protected context. | A buyer can add selective scoring inside its runtime. Testing a standalone packet does not establish an independent advantage over its full policy. |

## Current research implications

These are external publications. No result below was rerun. The [prior comparison](FRONTIER.md) covers provider compaction, Google, Claude, Codex, OpenCode, DCP, observation masking, extractors, memory, retrieval and the cost model.

- [CARTA](https://arxiv.org/abs/2612.14381) couples admission, compaction and eviction inside a serving engine. It can condition on actual prefix residency. A client with only request bytes cannot recover that information. Its replay throughput claims do not transfer to this hosted latency trace.
- [Context Has a Price](https://arxiv.org/abs/2611.22238) reports that cache discounts can reverse a cost conclusion from observation removal. Compare uncached input, cache hits and output payments per solved task. Our prefix or score reuse counters do not observe reader-side cache reads.
- [Scroll](https://arxiv.org/abs/2608.21690) stores an event log and a persistent execution environment. Programmatic projection can recover information on demand. Its search and state maintenance depend on the executed program. A sandbox, state reset and safe tool bindings become part of the cost and failure surface.
- [LOHA and anchored context distillation](https://arxiv.org/abs/2609.31430) retain recent observations and encode older ones as latent tokens. This requires compatible model training and representation support. Exact source verification would still need a side store.
- [Bud ContextCompact 2.0](https://arxiv.org/abs/2610.25516) studies compaction under constrained windows. The authors identify reasoning headroom as a failure mode. This motivates measuring solve rates with fixed output reserves rather than treating a packed prompt as a success.

## Smallest model-authored patch experiment

The coding demo stops at a verified, finite action menu. A separate approval would be needed to transmit the project-owned files to a generative model and execute returned edits. An economical integration smoke test would freeze four copies of the current project, one trial per copy and arm, identical full, BM25 and recorded Jev inputs at the patch boundary, and the unmodified held-back checks. Require an independent isolation review, a write allowlist limited to the two modules, no host mounts, secrets or network in the task, no retries, one generated diff per branch, no second attempt and no hidden scaffolding. Block edits to tests. Record apply errors, timeouts, unsupported edits and all 12 outcomes. Preserve the full reference as uncapped. Reject on any containment event. All four Jev branches must pass, with a strict win over BM25 and lower total cost per pass, before designing a larger independent study.

At [Haiku 5.5 lower-tier rates](https://platform.claude.com/docs/en/models/haiku-5-5/overview), a scenario of 12 × 6,000 input and 1,000 billed output tokens costs $0.0132. The input allowance would be 20,000 and total billed output 4,096 per request with a hard **$0.05** separate prepaid cap. The ceiling under those bounds is $0.048576 before taxes. Reject if total billable reasoning, taxes or endpoint terms cannot fit. No new Jev calls, paid compute or publication. Allow one local sandbox at a time, 2 CPUs, 2 GiB RAM, 1 GiB scratch, 60 s per branch and 30 minutes overall. A four-copy smoke test has no credible power for adoption. It ranks below independent public validation. No such authorization is assumed.
