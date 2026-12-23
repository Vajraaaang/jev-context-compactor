def test_a_placement_that_cuts_a_required_edge_is_a_loss():
    from research.boundaries import hits

    assert hits(((0, 8), (20, 40)), [(0, 8), (35, 40)]) == [True, True]
    assert hits(((0, 8), (19, 39)), [(0, 8), (35, 40)]) == [True, False]
