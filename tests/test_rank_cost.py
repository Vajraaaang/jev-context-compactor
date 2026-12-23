def test_rank_measurement_refuses_incomplete_results():
    import pytest

    from research.rank_cost import summarize

    with pytest.raises(ValueError):
        summarize([])
