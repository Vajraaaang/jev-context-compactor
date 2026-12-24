"""Validate only numeric rows. No V63 or subsequent workload may be repeated here."""

import json
from pathlib import Path

import pytest

from research.correction import followup, report
from research.qualification import preflight


def read(v, k):
    return Path(f"evidence/jev-v{v}-{k}.json").read_bytes()


@pytest.mark.parametrize("v", [64, 65, 66, 67])
def test_all_assigned_studies_are_closed_even_with_self_consistent_fingerprints(v):
    pins = json.loads(read(v, "plan"))
    args = dict(revision=pins["implementation"], study=pins["id"], worker=pins["worker"])
    pins["environment"] = preflight.environment(args["worker"])
    raw = json.dumps(pins).encode()
    with pytest.raises(preflight.Rejected, match="closed"):
        preflight.admit(raw, seal=preflight.digest(raw), **args)


@pytest.mark.parametrize("v", [64, 65, 66, 67])
def test_numeric_reduction_and_tamper(v):
    record = json.loads(read(v, "record"))

    def reduce():
        if v == 64:
            return report.summarize(json.loads(read(v, "contract")), record)
        return followup.summary(v, record, read(v, "plan"))

    assert reduce() == json.loads(read(v, "analysis"))
    record["provider_requests"] = 1
    with pytest.raises(ValueError):
        reduce()


def test_mixed_volume_does_not_claim_a_cold_token_saving():
    from research.correction.proof import traffic

    data = traffic()
    assert data["native"]["return"]["misses"] == 420
    assert data["fill"]["return"]["misses"] == 0
    assert data["fill"]["switch"]["score_local"] > data["native"]["switch"]["score_local"]


def test_original_hold_and_failed_experiments_stay_visible():
    d = json.loads(Path("evidence/agent-usage.json").read_bytes())
    assert d["totals"]["held_nano"] == 2752512 and d["totals"]["sent"] == 6067
    assert d["studies"]["54"]["sent"] == 0 and "55" not in d["studies"]
    assert not any(b"submissions" in read(v, "record") for v in (64, 65, 66, 67))
