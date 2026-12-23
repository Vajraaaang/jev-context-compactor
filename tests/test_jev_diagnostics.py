def test_family_pairs_retain_ties_and_nonrandom_denominator():
    from research.jev_only import paired

    rows = [
        dict(family=f, required=1, policies={"jev": {"hits": a}, "r": {"hits": b}})
        for f, a, b in [("x", 1, 0), ("x", 1, 1), ("y", 0, 1), ("z", 0, 0)]
    ]
    d = paired(rows, "r")
    assert d["counts"] == [1, 1, 1, 1]
    assert d["delta_pp"] == 0 and d["omit_pp"] == [-50.0, 33.33]


def test_upper_bound_rejects_visible_but_overweight_groups():
    from research.jev_only import fits

    assert fits([("a", 0, 1), ("a", 1, 2)], {"a": ("x", 10, ((0, 2),))}, 10)
    assert not fits(
        [("a", 0, 1), ("b", 0, 1)], {"a": ("x", 6, ((0, 2),)), "b": ("y", 6, ((0, 2),))}, 10
    )
    assert not fits([("a", 0, 2)], {"a": ("x", 5, ((0, 1),))}, 10)
