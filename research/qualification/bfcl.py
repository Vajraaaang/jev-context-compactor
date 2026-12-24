"""Q1 static input qualification. No fetch, execution, action, judge or answer access."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from jev_compactor import Block, BudgetError, Transcript, count_tokens, plan
from jev_compactor.protocol import SCHEMA, dumps, envelope, load_object

DATA = Path(__file__).resolve().parents[2] / "evidence"
CAPS = (8192, 16384)
TOTAL = 200
SOURCE = "BFCL_v4_multi_turn_long_context.json"
# Published simulator domains. Identifiers only, never import an upstream class.
DOMAINS = {
    "GorillaFileSystem": "gorilla_file_system",
    "VehicleControlAPI": "vehicle_control",
    "VehicleControl": "vehicle_control",
    "TradingBot": "trading_bot",
    "TravelBooking": "travel_booking",
    "TravelBookingAPI": "travel_booking",
    "TravelAPI": "travel_booking",
    "MathAPI": "math_api",
    "MessageAPI": "message_api",
    "TwitterAPI": "posting_api",
    "PostingAPI": "posting_api",
    "TicketAPI": "ticket_api",
}
ALIASES = {"dict": "object", "float": "number"}
TOP = {
    "id",
    "question",
    "initial_config",
    "involved_classes",
    "function",
    "excluded_function",
    "path",
}
SECRET = re.compile(
    rb"-----BEGIN [^\r\n]{0,16}PRIVATE KEY|(?:ghp_|github_pat_|sk-proj-|AKIA)[a-zA-Z0-9_-]{16,}|Bearer [A-Za-z0-9._-]{20,}",
    re.I,
)


class Stop(ValueError):
    """A fixed reason only. Never echo untrusted values or parser diagnostics."""


def require(value, reason):
    if not value:
        raise Stop(reason)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def translate(schema, aliases):
    """Change type keywords only in schema positions. Preserve defaults and annotations."""
    require(
        isinstance(schema, dict) and not any(k.startswith("$") for k in schema),
        "unsupported_schema",
    )
    result = dict(schema)
    name = result["type"]
    require(isinstance(name, str) and name not in aliases.values(), "ambiguous_type")
    result["type"] = aliases.get(name, name)
    if "properties" in result:
        props = result["properties"]
        require(set(result.get("required", [])) <= props.keys(), "undeclared_required")
        result["properties"] = {k: translate(v, aliases) for k, v in props.items()}
    if "items" in result:
        result["items"] = translate(result["items"], aliases)
    return result


def project(document):
    require(set(document) == {"name", "parameters", "description", "response"}, "declaration_keys")
    args = translate(document["parameters"], ALIASES)
    require("description" not in args and "x-bfcl-response" not in args, "conflicting_annotations")
    args["description"] = document["description"]
    args["x-bfcl-response"] = document["response"]
    try:
        Draft202012Validator.check_schema(args)
    except SchemaError:
        raise Stop("nonstandard_schema") from None
    return args


def recover(name, schema):
    args = dict(schema)
    desc = args.pop("description")
    response = args.pop("x-bfcl-response")
    return dict(
        name=name,
        description=desc,
        parameters=translate(args, {v: k for k, v in ALIASES.items()}),
        response=response,
    )


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def declarations(objects):
    tables = {}
    native = 0
    names = set()
    for stem in sorted(set(DOMAINS.values())):
        table = {}
        for raw in objects[stem + ".json"].splitlines():
            require(0 < len(raw) <= 65536 and not SECRET.search(raw), "unexpected_declaration")
            doc = load_object(raw.decode())
            name = doc["name"]
            require(name not in names, "duplicate_tool")
            names.add(name)
            try:
                envelope("", {name: doc["parameters"]}, "validate")
            except ValueError:
                # Native dialect outcome is counted independently of conversion.
                native += 1
            schema = project(doc)
            recovered = recover(name, schema)
            require(canonical(recovered) == canonical(doc), "tool_round_trip")
            table[name] = schema
        require(table, "empty_class")
        tables[stem] = table
    return tables, dict(total=len(names), native_rejections=native, round_trips=len(names))


def round_trip(messages, tools):
    """Use only arrived user turns. The simulator configuration never enters a prompt."""
    source = Transcript()
    sizes = []
    reconstructed = []
    for i, text in enumerate(messages):
        snap = source.snapshot()
        p = plan(snap, text, 1 << 26, tools=tools)
        require(not p.requests and p.before < 1 << 26, "unexpected_pressure")
        out = p.resolve()
        out.verify(snap, text, tools=tools)
        require(out.policy == "full" and out.schema == SCHEMA, "schema_changed")
        lines = out.stdin.decode().removesuffix("\n").split("\n")
        header = load_object(lines[0])
        task = load_object(lines[-1])
        history = [load_object(r) for r in lines[1:-1]]
        require(canonical(header["tools"]) == canonical(tools), "tool_wire")
        for k, v in header["tools"].items():
            require(canonical(project(recover(k, v))) == canonical(v), "tool_reverse")
        require(task == {"task": text} and len(history) == i, "prefix_length")
        require(
            all(
                entry == dict(id=f"q{j}", role="user", text=messages[j])
                for j, entry in enumerate(history)
            ),
            "turn_order",
        )
        rebuilt = "\n".join(dumps(v) for v in [header, *history, task]) + "\n"
        require(rebuilt.encode() == out.stdin, "wire_bytes")
        overhead = count_tokens(SCHEMA.decode())
        floor = count_tokens(lines[0] + "\n" + lines[-1] + "\n") + overhead
        total = count_tokens(rebuilt) + overhead
        require((floor, total) == (p.minimum, out.after), "token_count")
        protected = source.snapshot(required_ids=[b.id for b in snap])
        for cap in CAPS:
            try:
                locked = plan(protected, text, cap, tools=tools)
            except BudgetError as exc:
                require(total > cap and exc.required == total, "wrong_refusal")
            else:
                require(
                    total <= cap and not locked.requests and locked.resolve().stdin == out.stdin,
                    "protection_changed",
                )
        sizes.append([floor, total, len(out.stdin), digest(out.stdin)])
        reconstructed.append(task["task"])
        source.append(Block(f"q{i}", text))
    return sizes, reconstructed


def assess(obj, tables, raw=None):
    require(
        set(obj) <= TOP and {"id", "question", "involved_classes"} <= set(obj),
        "unexpected_input_fields",
    )
    classes = obj["involved_classes"]
    require(isinstance(classes, list) and all(isinstance(x, str) for x in classes), "class_format")
    require(len(set(classes)) == len(classes) > 0, "ambiguous_class")
    stems = [DOMAINS.get(t) for t in classes]
    if None in stems or len(set(stems)) != len(stems):
        return {"failure": "unmapped_class"}
    tools = {key: spec for stem in stems for key, spec in tables[stem].items()}
    declared = obj.get("function")
    if obj.get("excluded_function") or (
        declared and declared != [recover(k, v) for k, v in tools.items()]
    ):
        return {"failure": "dynamic_function_set"}
    turns = obj["question"]
    require(isinstance(turns, list) and 0 < len(turns) <= 64, "unexpected_turn_count")
    if not all(
        isinstance(t, list)
        and 1 <= len(t) <= 8
        and all(
            isinstance(msg, dict)
            and set(msg) == {"role", "content"}
            and msg["role"] == "user"
            and isinstance(msg["content"], str)
            and msg["content"].strip()
            for msg in t
        )
        for t in turns
    ):
        return {"failure": "unsupported_message"}
    # Preserve order and nested types including empty state. No invocation, path access or dereference.
    host = dumps({k: v for k, v in obj.items() if k != "question"})
    sidecar = load_object(host)
    config = sidecar.get("initial_config", {})
    if config is not None and not isinstance(config, dict):
        return {"failure": "non_object_state"}
    state_keys = set(config or {})
    sizes, decoded = round_trip([m["content"] for t in turns for m in t], tools)
    values = iter(decoded)
    sidecar["question"] = [
        [{k: "user" if k == "role" else next(values) for k in m} for m in t] for t in turns
    ]
    sidecar = {k: sidecar[k] for k in obj}
    require(canonical(sidecar) == canonical(obj), "lossy_document")
    # Test literal line bytes separately from the application's exact JSONL wire.
    literal = raw is not None and any(
        json.dumps(sidecar, ensure_ascii=ascii_only, separators=sep, allow_nan=False).encode()
        == raw
        for ascii_only in (False, True)
        for sep in (None, (",", ":"))
    )
    return dict(
        classes=len(stems),
        tools=len(tools),
        turns=len(sizes),
        boundaries=list(map(len, turns)),
        literal=literal,
        counts=sizes,
        state_count=len(state_keys),
        state_hash=digest(host.encode()),
        state_bound=state_keys <= set(classes),
        tools_hash=digest(canonical(tools)),
        source_hash=digest(canonical(obj)),
        serialization_ok=True,
        needs_upstream_simulator=True,
    )


def run(objects, hashes, checkpoint):
    require(
        set(objects) == set(hashes) == {SOURCE, *(s + ".json" for s in DOMAINS.values())},
        "inventory",
    )
    require(all(digest(raw) == hashes[k] for k, raw in objects.items()), "object_changed")
    checkpoint()
    tables, stats = declarations(objects)
    require(stats["total"] == 128, "schema_count")
    rows = objects[SOURCE].splitlines()
    require(len(rows) == TOTAL, "wrong_population")
    seen = set()
    for i, raw in enumerate(rows):
        require(0 < len(raw) <= 65536 and not SECRET.search(raw), "unexpected_content")
        doc = load_object(raw.decode())
        require(isinstance(doc.get("id"), str) and doc["id"] not in seen, "duplicate_case")
        seen.add(doc["id"])
        result = assess(doc, tables, raw)
        checkpoint(dict(index=i, sha256=digest(raw), **result))
    return stats


def aggregate(rows):
    require(
        len(rows) == TOTAL and [r["index"] for r in rows] == list(range(TOTAL)),
        "incomplete_accounting",
    )
    good = [r for r in rows if r.get("serialization_ok") is True]
    counts = [x for r in good for x in r["counts"]]
    return dict(
        assigned=TOTAL,
        represented=len(good),
        literal=sum(r["literal"] for r in good),
        turns=len(counts),
        failures=dict(Counter(r["failure"] for r in rows if "failure" in r)),
        simulator_required=sum(r["needs_upstream_simulator"] for r in good),
        multiple_classes=sum(r["classes"] > 1 for r in good),
        state_bound=sum(r["state_bound"] for r in good),
        budget={
            str(cap): dict(
                mandatory_exceeds=sum(any(x[0] > cap for x in r["counts"]) for r in good),
                prefix_exceeds=sum(any(x[1] > cap for x in r["counts"]) for r in good),
                turns_exceed=sum(x[1] > cap for x in counts),
            )
            for cap in CAPS
        },
        highest_floor=max((x[0] for x in counts), default=None),
        highest_full=max((x[1] for x in counts), default=None),
    )
