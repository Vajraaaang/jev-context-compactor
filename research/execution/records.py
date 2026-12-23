"""Validate a sanitized measurement and reconstruct only its fixed Score envelope."""

from jev_compactor import JevReply, JevRequest
from jev_compactor.jev import LEVELS, MODEL, validate
from jev_compactor.protocol import dumps


def measured_reply(digest, count, stats):
    if (
        set(stats)
        != {
            "input_tokens",
            "output_tokens",
            "answers",
            "attempt_ns",
            "wire_ns",
            "exchange_ns",
            "connected",
            "tls_ns",
        }
        or type(stats["connected"]) is not bool
        or not all(
            type(stats[k]) is int for k in ("attempt_ns", "exchange_ns", "wire_ns", "tls_ns")
        )
        or not 0 < stats["wire_ns"] <= stats["exchange_ns"] <= stats["attempt_ns"]
        or not 0 <= stats["tls_ns"] <= stats["exchange_ns"]
        or stats["connected"] != (stats["tls_ns"] > 0)
        or len(stats["answers"]) != count
    ):
        raise ValueError("invalid measurement")
    answers = {}
    for i, values in enumerate(stats["answers"]):
        score, confidence, *probs = values
        answers[f"q{i}"] = dict(
            type="score",
            score=score,
            confidence=confidence,
            probabilities=dict(enumerate(probs)),
            legend=dict(enumerate(LEVELS)),
        )
    usage = {k: stats[k] for k in ("input_tokens", "output_tokens")}
    reply = JevReply(digest, dumps(dict(model=MODEL, answers=answers, usage=usage)).encode())
    validate(JevRequest(digest, b"", count), reply)
    return reply
