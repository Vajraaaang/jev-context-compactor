# Development

Use Python 3.11+ and uv. Run these commands from the repository root.

```sh
uv sync --locked
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/mypy
.venv/bin/python -m pytest -q
.venv/bin/jev-compact demo
.venv/bin/jev-compact evaluate --json | cmp evidence/offline.json -
.venv/bin/python examples/codex_stdin.py
.venv/bin/python -m pilot.fixture_plan
.venv/bin/python -m pilot.replay
.venv/bin/python -m pilot.study
.venv/bin/python -m research.ablation | cmp evidence/local-quality-v2.json -
.venv/bin/python -m research.provenance
.venv/bin/python -m research.tables --check
.venv/bin/python -m research.plot --check
uv build --offline
```

## Invariants

- After dependency setup, keep tests, examples, demo, reproduction and CI offline. Use dummy credentials only. Never start real inference or use a network-backed scorer from any of them.
- Keep `src/jev_compactor` independent of `pilot`, the TypeSafe SDK, Codex and Docker. Maintain a single renderer, selector and response schema.
- Keep trusted controls separate from text. Never split a parallel exchange, truncate protected content, mutate the source or put audit data in the agent input.
- Recount exact UTF-8 stdin plus schema before use. Verify ranges against source bytes. A missing vocabulary is a local error.
- Keep labels outside the scorer. Review the record diff and update README output alongside deliberate fixture or counting changes. Preserve tied, adverse, missed-clue and no-trigger controls.
- Keep the released fixture freeze and recording immutable. New results require a distinct plan and authorization.
- The LOCA pilot remains offline. Only a separately authorized, isolated parent may use the frozen fixture-only transport. Never enable it from product entry points, tests, examples, CI or replay. Keep failures, liabilities and exclusions visible. Never insert real credentials, ledgers, transcripts, submissions, grader data or upstream workspaces into Git.

## Research updates

- Public benchmarks are review-only. Get separate authorization before integration, execution, model calls or spending. Preserve the LOCA exclusions and the independent safety gate.
- Use the current fixture recording only with its original views and budgets. Keep experimental comparisons separately versioned. Never promote a local diagnostic to a public benchmark score.
- Regenerate figures with `.venv/bin/python -m research.plot`. Check both sizes, both themes and fallback fonts. Keep scripts and fonts outside the runtime package.
- See [the scorecard](BENCHMARKS.md) for fresh local CPU measurements. Do not replace recorded results with numbers from a different version or machine.
- Use complete Git history for provenance. The pinned v3 and v4 replays run with a process and network guard. The current tree has a different runtime fingerprint. Never rewrite a historical record to make the fingerprint match.
- Rebuild measured Markdown rows with `.venv/bin/python -m research.tables`. Review evidence, docs and the diff of `research.provenance.inventory()` against `evidence/integrity.json` before deliberately updating the inventory. Keep the measured revision and source mappings intact.
