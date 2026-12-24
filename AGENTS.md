# Development

Use Python 3.11+ and uv. Run these commands from the repository root.

```sh
uv sync --locked
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/mypy --strict examples/review_host.py examples/agent_window.py
.venv/bin/python -m pytest -q
.venv/bin/jev-compact demo
.venv/bin/python -m research.controls.evaluation --json | cmp evidence/offline.json -
.venv/bin/python examples/codex_stdin.py
.venv/bin/python -m pilot.fixture_plan
.venv/bin/python -m pilot.replay
.venv/bin/python -m pilot.study
for workflow in debugging incident support researcher; do
  PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m "examples.$workflow"
done
.venv/bin/python -m research.provenance
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.audit | cmp evidence/jev-live-summary.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.inspect_case
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.qualification.audit
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.audit --cumulative | cmp evidence/independent-usage.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.orchestration | cmp evidence/jev-v48-replay.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.large_history
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.coding
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m examples.handoffs | cmp evidence/jev-v62-handoffs.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.execution.reconcile | cmp evidence/agent-usage.json -
PYTHONPATH="$PWD/tests/guard" .venv/bin/python -m research.qualification.recount
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
uv build --offline
```

## Invariants

- Jev alone judges relevance in the product. No lexical prefilter, hybrid router, recency fallback or generic scorer injection. Only the research controls and historical replays may compare other rankers. Resolve every necessary Jev response or fail. Never score a full input that fits.
- Keep mandatory IDs and required byte ranges separate. A required range can veto an impossible plan or incomplete result. It must never influence scores, Jev request contents or packing order.
- After dependency setup, keep tests, examples, demo, reproduction and CI offline. Use dummy credentials only. Never start real inference or use a network-backed scorer from any of them.
- Keep `src/jev_compactor` independent of `pilot`, the TypeSafe SDK, Codex and Docker. Maintain a single renderer, selector and response schema.
- Keep trusted controls separate from text. Never split a parallel exchange, truncate protected content, mutate the source or put audit data in the agent input.
- Recount exact UTF-8 stdin plus schema before use. Verify ranges against source bytes. A missing vocabulary is a local error.
- Keep labels outside the scorer. Review the record diff and update README output alongside deliberate fixture or counting changes. Preserve tied, adverse, missed-clue and no-trigger controls.
- Keep the released fixture freeze and recording immutable. New results require a distinct plan and authorization.
- The LOCA pilot remains offline. Only a separately authorized, isolated parent may use the frozen fixture-only transport. Never enable it from product entry points, tests, examples, CI or replay. Keep failures, liabilities and exclusions visible. Never insert real credentials, ledgers, transcripts, submissions, grader data or upstream workspaces into Git.

## Research updates

- The [BFCL Q1](research/BFCL-Q1.md) one-pass input check is closed and failed eligibility. Only reaggregate its sanitized numeric record. All further public benchmark work is review-only. Get separate authorization before integration, execution, model calls or spending. Preserve the LOCA exclusions and the independent safety gate.
- Use the current fixture recording only with its original views and budgets. Keep experimental comparisons separately versioned. Never promote a local diagnostic to a public benchmark score.
- Regenerate figures with `.venv/bin/python -m research.plot`. Check both sizes, both themes and fallback fonts. Keep scripts and fonts outside the runtime package.
- See [the scorecard](BENCHMARKS.md) for fresh local CPU measurements. Do not replace recorded results with numbers from a different version or machine.
- Use complete Git history for provenance. The pinned v2, v3, v4, V7, V8, V9, V12 and V13 replays run with a process and network guard. The current tree has a different runtime fingerprint. Never rewrite a historical record to make the fingerprint match.
- Rebuild measured Markdown rows with `.venv/bin/python -m research.tables`. Review evidence, docs and the diff of `research.provenance.inventory()` against both inventories before deliberately updating `evidence/jev-integrity.json`. Leave `evidence/integrity.json` immutable. Keep the measured revision and source mappings intact.
- The provenance command includes the original v2 ablation comparison from its own Git tree. The current script carries a different analysis digest. Use [the Jev measurement guide](research/JEV-RESULTS.md) for a fresh CPU profile and keep all original timing records. The V8 pre-execution manifest stays frozen. A later separate grant stopped on the first response. Never retry the body or release its unknown charge on replay. See [the closed run](research/MEASURED.md) for the V8 and V14–V36 evidence and [the proof script](research/execution/proof.py) for exact revisions. Use the [independent phase](research/INDEPENDENT.md) and [source pins](research/execution/recheck.py) for V37–V50. Keep the earlier snapshot and the separate cumulative charge record intact. No live calls or funding are authorized by this file.

- Q2, P1 and T1 are closed with [failed gates and a correction](research/QUALIFICATION.md). Reaggregate sanitized results only. V54 stopped before a reservation. V55 was ineligible. Preserve every earlier record and the full V8 hold. [Agent studies](research/AGENT-STUDIES.md) use the original deadline. Only the existing, amended physical limit changed. No new execution permission arises from this document. The optional SDK study must stay isolated and offline.
