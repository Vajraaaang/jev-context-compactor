"""Reproduce hosted price projections without a network, clock or model."""

from fractions import Fraction

import pytest

from research.v05.hosted import Workload, combine, lowest, observations, rates, read, standalone


def test_joint_pricing_and_window_eligibility():
    offers = [
        dict(route="undersized", context=8192, input=0, output=0),
        dict(route="a", context=16384, input=40, output=1350),
        dict(route="b", context=32768, input=200, output=1250),
    ]
    assert lowest(Workload(1, 1000, 1), offers)["route"] == "a"
    assert lowest(Workload(1, 1, 1000), offers)["route"] == "b"
    with pytest.raises(ValueError):
        lowest(Workload(1, 2, 1), offers[:1])
    with pytest.raises(ValueError):
        lowest(Workload(1, 2, 1), [dict(offers[1], output=-1)])


def test_distinct_reader_work_excludes_reuse():
    panels = observations()
    assert panels["LongBench 16K, original three methods"] == Workload(45, 322319, 45)
    total = combine(iter(panels.values()))
    assert total == Workload(1448, 5796117, 50795)
    quotes = rates()
    assert total.quote(quotes["huggingface"]) == 300417930
    assert total.quote(quotes["prime"]) == 446817270


def test_original_v05_reading_and_selection_are_both_charged():
    q = read("v05-qwen-16k-analysis")["arms"]
    prices = rates()
    reader, total, accepted = standalone(q["v05"], prices["huggingface"])
    assert reader == 64537 * 40 + 15 * 1350
    assert total == reader + 238073 * 21 == 7601263
    assert accepted == Fraction(total, 9)
    _, full, reference = standalone(q["full"], prices["huggingface"])
    assert full == 198268 * 40 + 15 * 1350 == 7950970
    assert reference == Fraction(full, 7)
    assert round(100 * (1 - total / full), 2) == 4.40
    assert round(float(100 * (1 - accepted / reference)), 2) == 25.64
    assert standalone(q["v05"], prices["prime"])[1] == 8901003
    assert standalone(dict(q["v05"], accepted=0), prices["prime"])[2] is None
    with pytest.raises(ValueError):
        standalone(read("v05-lb4096-analysis")["arms"]["v05"], prices["huggingface"])
