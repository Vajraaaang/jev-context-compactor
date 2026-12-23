"""Bounded numeric diagnostics. No provider-supplied strings are emitted."""

import math

from jev_compactor import JevError
from jev_compactor.jev import LEVELS, MODEL, validate
from jev_compactor.protocol import load_object


def number(x):
    return type(x) in (int, float) and -100 <= x <= 100 and math.isfinite(x)


def inspect(req, reply):
    raw = load_object(reply.body.decode("utf-8"))
    result = {
        "model_match": raw.get("model") == MODEL,
        "fields_match": set(raw) == {"model", "usage", "answers"},
    }
    usage = raw.get("usage")
    result["usage_valid"] = (
        isinstance(usage, dict)
        and set(usage) == {"input_tokens", "output_tokens"}
        and all(type(v) is int for v in usage.values())
        and 1 <= usage["input_tokens"] <= 65536
        and 0 <= usage["output_tokens"] <= 2**63 - 1
    )
    try:
        validate(req, reply)
    except JevError as e:
        result["stage"] = {
            "unexpected Jev envelope": "envelope",
            "invalid Jev usage": "usage",
            "missing or extra Jev answers": "keys",
            "invalid Jev score": "score",
            "invalid Jev probability distribution": "distribution",
        }.get(str(e), "other")
    else:
        result["stage"] = "accepted"
    answers = raw.get("answers")
    if not isinstance(answers, dict):
        answers = {}
    result["keys_match"] = set(answers) == {f"q{i}" for i in range(req.count)}
    result["count"] = len(answers)
    cells = []
    expected = {str(k): v for k, v in enumerate(LEVELS)}
    for i in range(req.count):
        a = answers.get(f"q{i}")
        if not isinstance(a, dict):
            cells.append({"present": False})
            continue
        p = a.get("probabilities")
        score = a.get("score")
        confidence = a.get("confidence")
        cell = dict(
            present=True,
            fields=set(a) == {"score", "type", "legend", "probabilities", "confidence"},
            kind=a.get("type") == "score",
            legend=a.get("legend") == expected,
            score=score if number(score) else None,
            confidence=confidence if number(confidence) else None,
            probability_keys=isinstance(p, dict) and p.keys() == expected.keys(),
        )
        if cell["probability_keys"] and all(number(v) for v in p.values()):
            values = [p[str(i)] for i in range(4)]
            mean = sum(i * v for i, v in enumerate(values))
            cell.update(
                probabilities=values,
                mass_error=sum(values) - 1,
                mean_error=mean - score if number(score) else None,
            )
        cells.append(cell)
    result["cells"] = cells
    return result
