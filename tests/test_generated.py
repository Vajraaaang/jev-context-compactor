import json
from pathlib import Path

import pytest


def test_tables_fail_on_a_missing_or_duplicated_region():
    from research.tables import section

    for malformed in ("", "<!-- begin t -->", "<!-- begin t --><!-- end t -->" * 2):
        with pytest.raises(ValueError):
            section(malformed, "t", ["x"])


def test_recorded_windows_and_objective_replays():
    from research.boundaries import main

    recorded = json.loads(Path("evidence/local-boundaries-v4.json").read_bytes())
    from research.measure import fingerprint
    from research.provenance import V3, legacy

    fresh = json.loads(json.dumps(main()))
    assert fresh.pop("library") == fingerprint()
    assert recorded.pop("library") == V3
    assert recorded.pop("script") == legacy("research/boundaries.py")
    import hashlib

    assert (
        fresh.pop("script")
        == hashlib.sha256(Path("research/boundaries.py").read_bytes()).hexdigest()
    )
    assert fresh == recorded
    grid = [r for r in recorded["grid"] if "excluded" not in r]
    assert len(grid) == 68
    for row in grid:
        assert sum(b - a for a, b in row["fixed"]) == sum(b - a for a, b in row["moved"])
    for r in recorded["switches"]:
        sequence = [s["selected"] for s in r["steps"]]
        assert sequence == list("aba" if r["policy"] == "source" else "aaa")


def test_generated_numeric_tables_are_in_sync():
    from research.tables import generated

    for path, text in generated().items():
        assert path.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("file", ["README.md", "ARCHITECTURE.md", "research/ADOPTION.md"])
def test_python_documentation_in_an_offline_process(file, tmp_path):
    import re

    from test_offline import run

    text = Path(file).read_text(encoding="utf-8")
    examples = re.findall(r"```python\n(.+?)\n```", text, re.S)
    assert examples
    for body in examples:
        result = run(tmp_path, "-c", body).decode()
        if result:
            assert f"```text\n{result}```" in text


def test_internal_links_and_media_paths():
    import re
    from urllib.parse import unquote

    for doc in [
        *Path(".").glob("*.md"),
        *Path("examples").glob("*.md"),
        *Path("research").glob("*.md"),
    ]:
        text = doc.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text) + re.findall(r'src(?:set)?="([^"]+)"', text):
            if link.startswith("https://"):
                continue
            path, _, anchor = unquote(link).partition("#")
            target = doc.parent / path if path else doc
            assert target.exists(), (doc, link)
            if anchor:
                headings = re.findall(r"^#+ (.*)$", target.read_text(encoding="utf-8"), re.M)
                assert anchor in {
                    re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings
                }, (doc, link)


def test_integrity_inventory_covers_all_evidence_without_self_reference():
    from research.provenance import DATA, inventory

    recorded = json.loads((DATA / "jev-integrity.json").read_bytes())
    assert recorded["sha256"] == inventory()
    assert set(recorded["sha256"]) >= {
        f"evidence/{p.name}"
        for p in DATA.iterdir()
        if p.is_file() and p.name != "jev-integrity.json"
    }


def test_readme_session_handoff_checks_status_and_propagates_failures(tmp_path):
    import re

    from test_offline import run

    readme = Path("README.md").read_text(encoding="utf-8")
    snippets = re.findall(r"```python\n(.+?)\n```", readme, re.S)
    (integration,) = (s for s in snippets if "def conversation(" in s)
    check = """
from jev_compactor import Block, JevError, Transcript

async def check():
    history = Transcript(Block(f"row{i}", "build note") for i in range(12))
    observed = []

    async def refuse(body):
        observed.append(body)
        return 503, b"{}"

    session = conversation(refuse)
    full = await prepare(session, history, "review", 2000, [])
    assert full.policy == "full" and not observed
    try:
        await prepare(session, history, "review", 250, [])
    except JevError:
        assert observed and session.closed and session.usage.unsettled == len(observed)
    else:
        raise RuntimeError("invalid transport did not stop handoff")

asyncio.run(check())
"""
    assert not run(tmp_path, "-c", integration + check)
