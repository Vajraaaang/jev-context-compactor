"""V12 is a structural upper bound. It cannot supply ranked decisions."""

import json

import pytest

from jev_compactor.views import pages, snapshot
from research.page_pairs import DATA, DESIGN, ORIGINAL, check, join, sha, source, summarize


def test_verified_union_cannot_mix_exchanges_or_duplicate_overlap():
    groups = snapshot(source("\n"))
    first, second, third, *_ = pages(groups[1], 256)
    both = join(first, second)
    check(both, groups[1])
    assert both.views[-1].ranges == ((0, 480),)
    apart = join(first, third)
    check(apart, groups[1])
    assert apart.views[-1].ranges == ((0, 256), (448, 704))
    with pytest.raises(ValueError):
        join(first, groups[2])


def test_no_advance_under_frozen_traffic_and_coverage_gates():
    data = json.loads((DATA / "jev-pages-v12.json").read_bytes())
    assert data["requests_sent"] == 0
    assert data["previous"] == sha(ORIGINAL.read_bytes())
    assert data["protocol"] == sha(DESIGN.read_bytes())
    info = summarize(data["cases"], json.loads(ORIGINAL.read_bytes())["cases"])
    assert data["summary"] == info
    assert info["pair"]["requests"] == info["single"]["requests"]
    assert info["pair"]["body_bytes"] == info["single"]["body_bytes"]
    for arm in ("pair", "narrow"):
        assert not info[arm]["advance"]
        assert sum(info[arm]["stats"]["all"]["counts"]) == 432
    assert info["narrow"]["requests"] > 1.25 * info["single"]["requests"]
