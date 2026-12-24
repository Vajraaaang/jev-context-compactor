"""Research comparator. Resolve a lexical cue first, then join current signed records."""

import json
import math
import re
from collections import Counter

from .matched import control


def normalize(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def similarity(a, b):
    a, b = normalize(a), normalize(b)
    if not a or not b:
        raise ValueError("empty clue")

    def grams(text):
        return Counter(text[i : i + 3] for i in range(len(text) - 2))

    x, y = grams(a), grams(b)
    left, right = set(a.split()), set(b.split())
    cosine = sum(v * y[k] for k, v in x.items()) / (
        math.sqrt(sum(v * v for v in x.values()) * sum(v * v for v in y.values())) or 1
    )
    jaccard = len(left & right) / len(left | right)
    return int(a == b), (cosine + jaccard) / 2


def select(p, cue):
    entries = []
    by_key = {}
    for i, g in enumerate(p._options):
        call, result = g.views
        args = json.loads(call.block.text)
        if not args["signed"]:
            continue
        if call.block.name == "catalog":
            entries.append((similarity(cue, result.block.text), i, args["ticket"]))
        else:
            key = args["ticket"], call.block.name
            by_key[key] = max((args["revision"], i), by_key.get(key, (-1, -1)))
    _, index, ticket = max(entries)
    chosen = {index, *(by_key[ticket, source][1] for source in ("owner", "verifier"))}
    return control(p, {str(i): float(i in chosen) for i in range(len(p._options))})
