"""A scripted development client. It receives only the verified input and public tool results."""

import json

from jev_compactor.protocol import dumps

from .workspace import require


def operations(*items):
    return dumps(
        dict(
            kind="actions",
            actions=[dict(name=k, arguments_json=dumps(v)) for k, v in items],
            final=None,
        )
    )


def observed(stdin):
    rows = [json.loads(line) for line in stdin.decode().split("\n") if line]
    calls = {r["id"]: r for r in rows if r.get("role") == "call"}
    for row in reversed(rows):
        if row.get("role") != "result" or "text" not in row:
            continue
        call = calls[row["call_id"]]
        if call["name"] == "read" and json.loads(call["text"])["path"] == "build.log":
            continue
        yield call["name"], json.loads(call["text"]), json.loads(row["text"])


def respond(turn, stdin, expression):
    if turn == 0:
        return operations(("list", {}))
    latest = iter(observed(stdin))
    if turn in (1, 5):
        name, _, value = next(latest)
        if turn == 1:
            require(name == "list" and {"logic.py", "policy.md"} <= set(value))
        else:
            require(name == "run" and value["failures"] > 0)
        return operations(("read", {"path": "logic.py"}), ("read", {"path": "policy.md"}))
    if turn in (2, 4, 7):
        return operations(("run", {}))
    if turn in (3, 6):
        name, params, value = next(latest)
        if turn == 3:
            require(name == "run" and value["failures"] > 0)
        else:
            require(
                name == "read" and params["path"] == "logic.py" and "return 0" in value["content"]
            )
            _, other, policy = next(latest)
            require(other["path"] == "policy.md" and policy["content"])
        code = "def compute(x):\n    return " + ("0" if turn == 3 else expression) + "\n"
        return operations(("edit", dict(path="logic.py", expected=value["revision"], text=code)))
    name, _, value = next(latest)
    require(turn == 8 and name == "run" and value["failures"] == 0)
    return dumps(dict(kind="final", actions=[], final="The latest visible checks passed."))


def script(loop, expression):
    for turn in range(9):
        frame = loop.prompt()
        raw = respond(turn, frame.stdin, expression)
        loop.accept(frame, raw)
    return dict(
        completed=loop.completed,
        audits=loop.audits,
        steps=loop.steps,
        pressured=sum(step["before"] > 1050 for step in loop.steps),
        recovered=loop.steps[2]["policy_visible"]
        and not loop.audits[0]["policy_visible"]
        and loop.steps[6]["policy_visible"],
    )
