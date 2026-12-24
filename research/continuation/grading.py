"""Grade a submitted function in a separate process, after the final turn."""

import random

from .workspace import function, require


def independent(text, cases):
    candidate = function(text)
    failed = 0
    for x, y in cases:
        try:
            value = candidate(x)
        except ArithmeticError:
            failed += 1
        else:
            failed += int(type(value) is not int or value != y)
    return failed


def grade(domain, text, seed):
    rng = random.Random(seed)

    def expected(n):
        if domain == "shipping":
            return 12 * len(range(0, n, 5))
        if domain == "overtime":
            return sum(2 if h >= 8 else 1 for h in range(n))
        if domain == "capacity":
            return len(list(range(n))[:24])
        require(domain == "renewal")
        return 1 + sum(1 for _ in range(30, n + 1, 30))

    # Every small value, including boundaries, then independent larger inputs.
    values = list(range(65)) + rng.sample(range(65, 400), 64)
    return independent(text, [(x, expected(x)) for x in values])
