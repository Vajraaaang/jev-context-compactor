import pytest


def test_duplicate_physical_body_or_wrong_count_is_not_admissible():
    from research.jev_pilot import validate_manifest

    with pytest.raises(ValueError):
        validate_manifest([{"body": "same", "questions": 1}] * 128)
    with pytest.raises(ValueError):
        validate_manifest([{"body": str(i), "questions": 1} for i in range(127)])


def test_wrong_evidence_order_is_rejected():
    from jev_compactor import Block, plan
    from research.jev_pilot import same_evidence

    data = [Block(f"b{i}", f"event {i}") for i in range(8)]
    p = plan(data, "review", 215)
    q = plan(data[::-1], "review", 215, batch_size=1)
    with pytest.raises(ValueError):
        same_evidence(p, q)
