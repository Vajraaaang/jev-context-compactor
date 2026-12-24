"""Only synthetic documents. No public acquisition or upstream evaluation."""

import json

import pytest
from test_bfcl_static import declaration, item

from research.qualification import bfcl, q2


@pytest.mark.parametrize(
    ("variant", "reason"),
    [
        (None, "absent"),
        ([], "empty"),
        (["x"], "nondeclaration"),
        (42, "type"),
        ([{"name": "missing"}], "unknown"),
        ([{"name": "measure"}], "content"),
    ],
)
def test_declaration_reasons(variant, reason):
    assert q2.compare(variant, [declaration()]) == reason


def test_loader_reset_is_separate_from_original_and_from_state():
    a = declaration()
    b = {**a, "name": "other"}
    assert q2.compare([b, a], [a, b]) == "order"
    assert q2.compare([b, b], [a, b]) == "duplicate"
    assert q2.compare([a], [a, b]) == "subset"
    d = item()
    t = {"message_api": {x["name"]: bfcl.project(x) for x in (a, b)}}

    def assess():
        return q2.inspect(d, json.dumps(d).encode(), t, bfcl.DOMAINS, set(), " hint")

    base = assess()
    d.update(function=[a], excluded_function=["other"])
    d["initial_config"]["TravelAPI"] = {}
    out = assess()
    assert out["q1_refusal"] and out["raw_exact"] and out["candidate_exact"]
    assert out["complement"] and out["prefix_tools"] == [2, 2] and out["foreign_state"] == 1
    assert not out["state_bound"] and out["counts"] == base["counts"]
    d["initial_config"]["alias"] = {}
    assert assess()["unregistered_state"] == 1
    d["involved_classes"] = ["alias"]
    assert assess()["failure"] == "unregistered_class"
