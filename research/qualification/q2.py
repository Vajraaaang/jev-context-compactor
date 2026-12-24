"""Static loader reconstruction from sealed inputs. Never import upstream code."""

import ast
import json
from collections import Counter

from jev_compactor.protocol import dumps, load_object

from . import bfcl as b
from .bfcl import canonical, digest, require


def registry(config, loader):
    """Read only literal declarations and the default language hint."""
    cfg = {
        node.targets[0].id: node.value
        for node in ast.parse(config).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    files = ast.literal_eval(cfg["MULTI_TURN_FUNC_DOC_FILE_MAPPING"])
    registered = {k.value for k in cfg["CLASS_FILE_PATH_MAPPING"].keys}
    mapping = {k: v.removesuffix(".json") for k, v in files.items() if k in b.DOMAINS}
    require(
        set(mapping) <= registered
        and set(mapping.values()) == set(b.DOMAINS.values())
        and len(mapping) == 8,
        "registry_mismatch",
    )
    stateless = set(ast.literal_eval(cfg["STATELESS_CLASSES"]))
    funcs = {x.name: x for x in ast.parse(loader).body if isinstance(x, ast.FunctionDef)}
    branch = funcs["_get_language_specific_hint"].body[-1]
    hint = ast.literal_eval(branch.orelse[0].orelse[0].value)
    require(isinstance(hint, str) and "Python 3" in hint, "language_hint")
    return mapping, stateless, hint


def compare(declared, docs):
    if declared is None:
        return "absent"
    if not isinstance(declared, list):
        return "type"
    if not declared:
        return "empty"
    if not all(isinstance(t, dict) and isinstance(t.get("name"), str) for t in declared):
        return "nondeclaration"
    index = {doc["name"]: canonical(doc) for doc in docs}
    names = [d["name"] for d in declared]
    if len(set(names)) != len(names):
        return "duplicate"
    if not set(names) <= index.keys():
        return "unknown"
    if any(index[d["name"]] != canonical(d) for d in declared):
        return "content"
    if len(names) < len(index):
        return "subset"
    return "equal" if list(index) == names else "order"


def inspect(obj, raw, tables, mapping, stateless, hint):
    require(
        set(obj) <= b.TOP and set(obj) >= {"id", "involved_classes", "question"}, "unexpected_field"
    )
    classes = obj["involved_classes"]
    require(isinstance(classes, list) and len(set(classes)) == len(classes) > 0, "invalid_class")
    if not set(classes) <= mapping.keys():
        return {"failure": "unregistered_class"}
    names = [name for c in classes for name in tables[mapping[c]]]
    require(len(set(names)) == len(names), "ambiguous_service")
    docs = [b.recover(n, s) for c in classes for n, s in tables[mapping[c]].items()]
    decl = obj.get("function")
    excluded = obj.get("excluded_function")
    status = compare(decl, docs)
    keys = set(obj.get("initial_config") or {})
    off = keys - set(classes)
    # Upstream overwrites function, concatenates registered declarations and applies
    # the language hint. Only missed_function has removal semantics in this loader.
    local_tables = {
        mapping[c]: {
            n: {**s, "description": s["description"] + hint} for n, s in tables[mapping[c]].items()
        }
        for c in classes
    }
    native = [{**d, "description": d["description"] + hint} for d in docs]
    rebuilt = [b.recover(n, s) for c in classes for n, s in local_tables[mapping[c]].items()]
    require(canonical(native) == canonical(rebuilt), "loader_roundtrip")
    derived = {**obj, "function": native}
    derived.pop("excluded_function", None)
    result = b.assess(derived, local_tables)
    if not result.get("serialization_ok"):
        return result
    # Reconstitute the separate raw fields, including original key order. Do not put
    # the raw declarations, exclusions or initial state into the wire.
    extra = load_object(
        dumps({k: v for k, v in obj.items() if k in ("function", "excluded_function")})
    )
    original = {k: extra[k] if k in extra else derived[k] for k in obj}
    require(canonical(original) == canonical(obj), "document_roundtrip")
    literal = any(
        json.dumps(original, ensure_ascii=asc, separators=sep, allow_nan=False).encode() == raw
        for asc in (True, False)
        for sep in (None, (",", ":"))
    )
    allowed_excluded = isinstance(excluded, list) and all(isinstance(x, str) for x in excluded)
    declared_names = (
        {d["name"] for d in decl} if status in {"subset", "equal", "order", "content"} else set()
    )
    return dict(
        **{k: v for k, v in result.items() if k not in {"literal", "source_hash"}},
        raw_exact=literal,
        raw_semantic=True,
        candidate_exact=True,
        candidate_hash=digest(canonical(derived)),
        original_hash=digest(canonical(original)),
        discrepancy=status,
        exclusion=bool(excluded),
        excluded_count=len(excluded) if allowed_excluded else None,
        known_exclusions=len(set(excluded) & set(names)) if allowed_excluded else None,
        complement=allowed_excluded and set(names) - declared_names == set(excluded),
        supplied_count=len(decl) if isinstance(decl, list) else None,
        q1_refusal=bool(excluded or (decl and decl != docs)),
        unregistered_state=len(off - set(mapping)),
        foreign_state=len(off & set(mapping)),
        missing_stateful=len(set(classes) - keys - stateless),
        state_stateless=len(keys & stateless),
        prefix_tools=[len(names)] * result["turns"],
    )


def run(objects, pins, checkpoint):
    require(
        set(objects) == set(pins) and all(digest(v) == pins[k] for k, v in objects.items()),
        "source_hash",
    )
    mapping, stateless, hint = registry(
        objects["executable_backend_config.py"], objects["utils.py"]
    )
    tables, stats = b.declarations(objects)
    require(stats["total"] == 128, "declaration_count")
    lines = objects[b.SOURCE].splitlines()
    require(len(lines) == 200, "population")
    seen = set()
    for i, raw in enumerate(lines):
        require(0 < len(raw) <= 65536 and not b.SECRET.search(raw), "content")
        obj = load_object(raw.decode())
        require(isinstance(obj.get("id"), str) and obj["id"] not in seen, "duplicate_case")
        seen.add(obj["id"])
        checkpoint(
            dict(index=i, sha256=digest(raw), **inspect(obj, raw, tables, mapping, stateless, hint))
        )
    return stats


def aggregate(rows):
    require([r["index"] for r in rows] == list(range(200)), "incomplete")
    good = [r for r in rows if r.get("serialization_ok")]
    counts = [c for r in good for c in r["counts"]]
    return dict(
        assigned=len(rows),
        represented=len(good),
        prefixes=len(counts),
        supplied=dict(Counter(r["discrepancy"] for r in good)),
        failures=dict(Counter(r["failure"] for r in rows if "failure" in r)),
        totals={
            k: sum(r[k] for r in good)
            for k in (
                "q1_refusal",
                "raw_exact",
                "candidate_exact",
                "state_bound",
                "exclusion",
                "complement",
                "foreign_state",
                "unregistered_state",
                "missing_stateful",
                "state_stateless",
            )
        },
        unbound=[r["index"] for r in good if not r["state_bound"]],
        highest_floor=max(c[0] for c in counts),
        highest_full=max(c[1] for c in counts),
        tools=[min(r["tools"] for r in good), max(r["tools"] for r in good)],
        budget={
            str(cap): dict(
                floor_over=sum(c[0] > cap for c in counts),
                prefix_over=sum(c[1] > cap for c in counts),
            )
            for cap in b.CAPS
        },
    )
