import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from jev_compactor import TokenizerError, tokens
from pilot.replay import recording, report
from research.controls import compact
from research.controls.evaluation import evaluate
from research.controls.fixtures import LABELS, cases
from research.controls.synthetic import overlap

ROOT = Path(__file__).resolve().parents[1]
GUARD = b"offline guard active\n"


def run(tmp_path, *command, data=b"", expected=0):
    """Never pass any inherited credentials or executable search path."""
    env = {
        "PYTHONPATH": str(ROOT / "tests/guard"),
        "HOME": str(tmp_path),
        "PATH": str(tmp_path),
        "TIKTOKEN_CACHE_DIR": str(tmp_path / "missing"),
        "TYPESAFE_API_KEY": "dummy-private-canary",
        "OPENAI_API_KEY": "dummy-private-canary",
        "CODEX_API_KEY": "dummy-private-canary",
        "HTTPS_PROXY": "https://invalid.invalid",
    }
    p = subprocess.run(
        [sys.executable, *command],
        input=data,
        capture_output=True,
        timeout=15,
        cwd=tmp_path,
        env=env,
        check=False,
    )
    assert p.returncode == expected, (p.stderr, p.stdout[:200])
    assert p.stderr == GUARD
    assert b"dummy-private-canary" not in p.stdout
    return p.stdout


def cli(tmp_path, *args, **opts):
    return run(tmp_path, "-m", "jev_compactor.cli", *args, **opts)


@pytest.mark.parametrize("signal", ["subprocess.Popen", "socket.connect", "socket.getaddrinfo"])
def test_guard_detects_attempts_without_doing_io(tmp_path, signal):
    run(tmp_path, "-c", f"import sys; sys.audit({signal!r})", expected=91)


def test_codex_preview_does_not_invoke_a_process(tmp_path):
    out = run(tmp_path, str(ROOT / "examples/codex_stdin.py"))
    assert b"Offline preview" in out and b"--ephemeral" in out


def test_demo_and_evaluation_same_in_empty_environment(tmp_path):
    demo = cli(tmp_path, "demo").decode()
    assert "Offline Jev plan" in demo and "0 sent" in demo

    def controls(*args):
        return run(
            tmp_path,
            "-c",
            f"import runpy,sys;sys.path.insert(0,{str(ROOT)!r});"
            "runpy.run_module('research.controls.evaluation',run_name='__main__')",
            *args,
        )

    assert demo in (ROOT / "README.md").read_text(encoding="utf-8")
    summary = controls().decode()
    assert "synthetic" in summary and "log-gap" in summary
    assert summary in (ROOT / "BENCHMARKS.md").read_text(encoding="utf-8")
    recorded = (ROOT / "evidence/offline.json").read_bytes()
    assert controls("--json") == recorded
    assert "Correction:" not in recorded.decode()


def test_stream_continues_across_bad_rows_and_never_shares_history(tmp_path):
    request = b'{"task":"one","history":[{"id":"h","text":"previous"}],"input_budget":400}'
    rows = [
        request,
        b"",
        b"\xff",
        b'{"task":"a","task":"b"}',
        b'{"history":[],"scorer":"jev"}',
        b'{"task":"b","input_budget":2,"history":[]}',
        b'{"task":"x","input_budget":NaN}',
        b'{"history":[],"input_budget":300,"task":"two"}',
    ]
    output = cli(tmp_path, "worker", data=b"\n".join(rows))
    responses = [json.loads(line) for line in output.splitlines()]
    assert len(responses) == len(rows)
    assert [r["ok"] for r in responses] == [True, False, False, False, False, False, False, True]
    assert responses[5]["error"]["code"] == "budget"
    assert "previous" not in str(responses[-1])
    assert json.loads(cli(tmp_path, "compact", data=request)) == responses[0]
    assert json.loads(cli(tmp_path, "compact", data=rows[2], expected=2)) == responses[2]


def test_worker_cannot_supply_internal_decode_state(tmp_path):
    data = {
        "history": [{"id": "n", "text": "x", "_decode_into": {}}],
        "task": "q",
        "input_budget": 300,
    }
    reply = json.loads(cli(tmp_path, "worker", data=json.dumps(data).encode()))
    assert reply == {"ok": False, "error": {"code": "invalid_request"}}


@pytest.mark.parametrize("raw", [b"", b"bogus"])
def test_invalid_asset_never_enters_downloader(monkeypatch, tmp_path, raw):
    root = tmp_path / "data"
    root.mkdir()
    if raw:
        (root / "o200k_base.tiktoken.gz").write_bytes(raw)
    tokens._encoding.cache_clear()
    monkeypatch.setattr(tokens, "files", lambda _: tmp_path)
    with pytest.raises(TokenizerError, match="local"):
        tokens.count_tokens("a")


def test_rankings_and_labels_are_independent(monkeypatch):
    dataset = cases()
    before = asyncio.run(
        compact(dataset[0].history, dataset[0].task, dataset[0].budget, scorer=overlap)
    )
    monkeypatch.setitem(LABELS, "correction", (("draft", "Nera"),))
    after = asyncio.run(
        compact(dataset[0].history, dataset[0].task, dataset[0].budget, scorer=overlap)
    )
    assert before == after
    assert (
        next(
            r.hits
            for r in asyncio.run(evaluate())
            if r.case == "correction" and r.policy == "overlap"
        )
        == 0
    )


def test_paired_controls_and_negative_cases():
    rows = asyncio.run(evaluate())
    assert len(rows) == 4 * len(cases()) == 48
    for case in cases():
        a, b, tied, reverse = (r for r in rows if r.case == case.name)
        assert len({(r.budget, r.before, r.schema_sha256) for r in (a, b, tied, reverse)}) == 1
        assert all(r.after <= case.budget for r in (a, b, tied, reverse))
        assert a.stdin_sha256 == tied.stdin_sha256
        assert a.scored == 0
        if case.name == "log-gap":
            assert b.hits == 0 and "log" in b.selection
        if case.name == "injection":
            assert b.hits < a.hits
        if case.name == "late":
            assert reverse.hits < a.hits
        if case.name == "correction":
            assert b.hits > a.hits


def test_readme_example_and_table_are_reproducible(tmp_path):
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    code = readme.split("```python\n")[1].split("```")[0]
    output = run(tmp_path, "-c", code).decode()
    assert output.strip() and f"```text\n{output}```" in readme
    result = asyncio.run(report(recording()))
    table = re.findall(r"^\| [^|]+ \| (\d+/\d+) \| (\d+/\d+) \| ([\d,]+) \|$", readme, re.M)
    assert len(table) == 5
    for name, (all_clues, on_scored, packed_tokens) in zip(
        ("jev", "recency", "overlap", "tied", "reversed"), table, strict=True
    ):
        values = result["summary"][name]
        assert all_clues == f"{values['all']}/{result['matched']}"
        assert on_scored == f"{values['on_scored']}/{result['scored_cases']}"
        assert packed_tokens == f"{values['tokens']:,}"


def test_replay_and_case_inspection_with_dummy_credentials(tmp_path):
    # This isolated child has the local source checkout plus the network and process guard.
    def replay(*options):
        return run(
            tmp_path,
            "-c",
            f"import runpy,sys;sys.path.insert(0,{str(ROOT)!r});"
            "runpy.run_module('pilot.replay',run_name='__main__')",
            *options,
        ).decode()

    assert replay() in (ROOT / "BENCHMARKS.md").read_text(encoding="utf-8")
    assert json.loads(replay("--json"))["usage_nanodollars"] == 529662
    assert "Missed · log bytes [1978, 1999)" in replay("--case", "log-gap")
    assert "2.96" in replay("--case", "injection")
    assert "Scoring skipped" in replay("--case", "protected")


def test_process_spy_rejects_inference_without_launching_anything():
    with pytest.raises(AssertionError, match="unexpected child"):
        sys.audit("subprocess.Popen", "codex", ["codex", "exec"], None, {})
