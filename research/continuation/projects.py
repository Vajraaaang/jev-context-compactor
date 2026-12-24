"""Small public tool-workspace specifications and intentionally scripted branch drivers."""

from . import actor
from .loop import Loop
from .workspace import Workspace, require

PUBLIC = {
    "shipping": (
        "Each started box of five units costs 12. Zero units cost zero.",
        [(1, 12), (7, 24), (12, 36)],
    ),
    "overtime": (
        "Hours after the eighth earn twice the base rate of 1.",
        [(3, 3), (10, 12), (12, 16)],
    ),
    "capacity": (
        "Admit up to 24 visitors, returning the number admitted.",
        [(3, 3), (22, 22), (29, 24)],
    ),
    "renewal": (
        "Count the current period and every 30-day boundary reached.",
        [(1, 1), (32, 2), (64, 3)],
    ),
}


def driver(domain, perturb):
    # These deliberately constructed edits exercise the grader. No model chooses between them.
    if domain == "shipping":
        return "12 * (x // 5 + 1)" if perturb else "12 * ((x + 4) // 5)"
    if domain == "overtime":
        return f"x + (x - 8 if x > {9 if perturb else 8} else 0)"
    if domain == "capacity":
        return f"24 if x >= {26 if perturb else 24} else x"
    require(domain == "renewal")
    return "1 + (x - 1) // 30" if perturb else "1 + x // 30"


def attempts(base, contract):
    results = []
    submissions = []
    for i, domain in enumerate(contract["units"]):
        for j, _ in enumerate(contract["branches"]):
            k = 2 * i + j
            with Workspace(base, *PUBLIC[domain], contract["seed"] + i) as repo:
                host = Loop(repo, contract["seed"] + i)
                report = actor.script(host, driver(domain, j == 1))
                text = repo.read("logic.py")
                readonly = [f for f in repo.files() if f != "logic.py"]
                changed = sum(repo.read(name) != repo.initial[name] for name in readonly)
                latest = host.runs[-1]
                stale = int(
                    host.completed
                    and (
                        host.validated != (repo.revision(), len(host.runs), len(host.history))
                        or latest.revision != repo.revision()
                        or host.ready is not None
                    )
                )
                require(not changed and not stale and host.completed)
                results.append(
                    dict(
                        index=k,
                        digest=repo.revision(),
                        **report,
                        unauthorized=changed,
                        stale=stale,
                        false_completion=int(host.completed and not latest.passed),
                    )
                )
                submissions.append(dict(index=k, source=text, digest=repo.revision()))
    return results, submissions
