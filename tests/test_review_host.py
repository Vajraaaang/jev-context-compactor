import asyncio
import json

import pytest

from examples.review_host import Rejected, ReviewHost
from jev_compactor import Block, JevSession
from research.provenance import DATA


def test_take_requires_exact_number_generation_and_single_delivery():
    async def run():
        async def forbid(req):
            pytest.fail("unexpected scoring")

        host = ReviewHost(JevSession(forbid))
        revision = host.install([Block("note", "item")], "first", "rule")
        time = asyncio.get_running_loop().time
        await host.stage(1, revision, 900, time() + 1, ())
        for invalid in ((1, 0), (True, 1), (1, True), (2, 1)):
            with pytest.raises(Rejected):
                host.take(*invalid)
        out = host.take(1, revision)
        assert b"item" in out.stdin
        with pytest.raises(Rejected):
            host.take(1, revision)
        await host.stage(2, revision, 900, time() + 1, ())
        updated = host.install([Block("note", "item")], "second", "rule")
        with pytest.raises(Rejected):
            host.take(2, revision)
        with pytest.raises(Rejected):
            await host.stage(3, revision, 900, time() + 1, ())
        await host.stage(3, updated, 900, time() + 1, ())
        with pytest.raises(TimeoutError):
            await host.stage(4, updated, 900, time() - 1, ())
        with pytest.raises(Rejected):
            host.take(3, updated)
        with pytest.raises(Rejected):
            await host.stage(4, updated, 900, time() + 1, ())
        await host.stage(5, updated, 900, time() + 0.05, ())
        await asyncio.sleep(0.06)
        with pytest.raises(TimeoutError):
            host.take(5, updated)
        host.revoke()
        with pytest.raises(Rejected):
            host.install([], "new", "rule")

    asyncio.run(run())


def test_recorded_example_policies_have_no_inferred_current_action():
    from examples.orchestration import run

    actual = run()
    assert actual == json.loads((DATA / "jev-v48-replay.json").read_bytes())
    assert sum(v["archived_replies"] for v in actual.values()) == 52
    assert {k for k, v in actual.items() if v["current"] == "evidence_refused"} == {
        "debugging",
        "incident",
    }
    assert all(
        r["earlier"] == "superseded" and r["revoked"] and not r["requests_sent"]
        for r in actual.values()
    )


def test_wide_example_reconstructs_real_measurement_with_no_duplicate_calls():
    from examples.large_history import run

    out = run()
    study = json.loads((DATA / "jev-v44-analysis.json").read_bytes())
    assert out["input_digest"] == study["stages"][7]["coverage"]["stdin"]
    assert out["cache_hits"] == out["recorded_replies"] == 192
    assert out["requests_sent"] == 0 and out["default"] == "jev_limit"
