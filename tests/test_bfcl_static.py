"""Artificial structural and refusal cases only. No upstream data or code."""

import json

import pytest

from research.qualification import bfcl as q


def declaration():
    return {
        "name": "measure",
        "parameters": {
            "type": "dict",
            "required": ["amount"],
            "properties": {
                "amount": {"type": "float", "default": 1.25},
                "readings": {
                    "type": "array",
                    "items": {
                        "type": "dict",
                        "properties": {"field": {"type": "string", "default": "float"}},
                    },
                },
            },
        },
        "description": "Read a local measurement.",
        "response": {"type": "dict", "properties": {"value": {"type": "float"}}},
    }


def test_reversible_argument_dialect_never_edits_examples_or_response():
    source = declaration()
    prior = q.canonical(source)
    schema = q.project(source)
    assert schema["type"] == "object"
    assert schema["properties"]["amount"]["type"] == "number"
    assert schema["properties"]["readings"]["items"]["properties"]["field"]["default"] == "float"
    assert q.canonical(q.recover("measure", schema)) == prior == q.canonical(source)
    with pytest.raises(ValueError):
        q.envelope("", {"measure": source["parameters"]}, "check")
    q.envelope("", {"measure": schema}, "check")


@pytest.mark.parametrize(
    "change",
    [
        {"type": "object"},
        {"type": "tuple"},
        {"$ref": "https://invalid.invalid"},
        {"required": ["other"]},
    ],
)
def test_no_unvalidated_projection_or_resolved_external_reference(change):
    d = declaration()
    d["parameters"].update(change)
    with pytest.raises(q.Stop):
        q.project(d)


def item():
    return dict(
        id="local",
        initial_config={"MessageAPI": {"state": ["only at host"]}},
        involved_classes=["MessageAPI"],
        question=[[dict(role="user", content=text)] for text in ("確認 🚀", "What changed?")],
    )


def test_no_future_turn_or_simulator_state_enters_student_prompt():
    d = item()
    tools = {"message_api": {"measure": q.project(declaration())}}
    first = q.assess(d, tools, json.dumps(d).encode())
    assert first["literal"] and first["state_bound"] and first["turns"] == 2
    d["initial_config"]["MessageAPI"] = {}
    changed = q.assess(d, tools)
    assert first["state_hash"] != changed["state_hash"] and first["counts"] == changed["counts"]
    d["question"][1][0]["content"] = "Review another event."
    later = q.assess(d, tools)
    assert first["counts"][0] == later["counts"][0] and first["counts"][1] != later["counts"][1]
    assert "only at host" not in str(first) and "確認" not in str(first)


def test_unknown_state_unsupported_modalities_and_unexpected_fields_fail_closed():
    d = item()
    d["involved_classes"] = ["Unknown"]
    assert q.assess(d, {}) == {"failure": "unmapped_class"}
    d["other"] = True
    with pytest.raises(q.Stop, match="unexpected_input_fields"):
        q.assess(d, {})
    d = item()
    d["question"][0][0]["content"] = []
    assert q.assess(d, {"message_api": {}}) == {"failure": "unsupported_message"}
    with pytest.raises(q.Stop, match="inventory"):
        q.run({}, {}, lambda: None)
    with pytest.raises(q.Stop, match="incomplete_accounting"):
        q.aggregate([])


def test_static_rejections_and_unattached_state_are_distinct():
    from research.qualification.audit import summary

    tables = {"message_api": {"measure": q.project(declaration())}}
    for change in (dict(excluded_function=["measure"]), dict(function=["other"])):
        assert q.assess({**item(), **change}, tables) == {"failure": "dynamic_function_set"}
    extra = item()
    extra["initial_config"]["not-a-declared-class"] = {}
    row = q.assess(extra, tables)
    assert row["serialization_ok"] and not row["state_bound"]
    data = json.loads((q.DATA / "bfcl-q1.json").read_bytes())
    actual = summary(data)
    assert actual["represented"] == actual["literal"] == 182
    assert actual["turns"] == 672 and actual["state_bound"] == 181
    assert [r["index"] for r in data["records"] if not r.get("state_bound", True)] == [96]
    assert actual["failures"] == {"dynamic_function_set": 18}
    data["records"][1]["index"] = 0
    with pytest.raises(ValueError):
        summary(data)


def test_only_current_task_prefix_is_exposed_and_excessive_tools_refuse():
    d = item()
    doc = declaration()
    doc["description"] = "diagnostic observation " * 4500
    sample = q.assess(d, {"message_api": {"measure": q.project(doc)}})
    assert all(8192 < lo <= total for lo, total, *_ in sample["counts"])
