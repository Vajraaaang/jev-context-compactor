"""Check warm accounting without constructing any Jev replies."""

import json
from collections import OrderedDict
from pathlib import Path

import pytest

from research import batch_cost as cost
from research.legacy import adapter_digest, plan


def test_batch_limits_and_complete_prefix_totals():
    data = json.loads((cost.DATA / "jev-batches-v13.json").read_bytes())
    assert not data["advance"] and data["requests_sent"] == 0
    assert data["protocol"] == cost.sha(cost.PROTOCOL.read_bytes())
    assert adapter_digest(cost.__file__, data["script"]) == cost.sha(
        Path(cost.__file__).read_bytes()
    )
    for cap, n in cost.SERIES.items():
        rows = data["traces"][str(cap)]
        assert len(rows) == n
        actual = cost.summarize(rows)
        assert data["summary"][str(cap)] == actual
        assert not actual["8"]["failed"] and not actual["16"]["failed"]
        for name, arm in actual.items():
            assert arm["paired"] + len(arm["failed"]) == n
            spent = 0
            first = None
            for i, row in enumerate(rows, 1):
                if i in arm["failed"]:
                    assert row["arms"][name] == {"failure": "request_limit"}
                    continue
                spent += row["arms"][name]["warm"][0]
                if first is None and spent > 64:
                    first = i
            assert first == arm["first_stop"] and spent == arm["warm"]["total"][0]
            assert arm["warm"]["maximum_nano"] == spent * 65536 * 42
    assert data["summary"]["1440"]["16"]["warm"]["delta"][0] > 0
    assert data["summary"]["280"]["16"]["warm"]["delta"][0] < 0


def test_byte_ceiling_can_split_the_last_appended_pair_across_batches():
    history, task = list(cost.trace(1440))[4]
    base = plan(history, task, 1440)
    assert [r.count for r in base.requests] == [8, 2]
    wider = cost.regroup(base, task, 16)
    assert [r.count for r in wider] == [9, 1]
    with pytest.raises(ValueError):
        plan(history, task, 1440, batch_size=16)
    with pytest.raises(ValueError):
        cost.account([*wider, *wider], OrderedDict())
