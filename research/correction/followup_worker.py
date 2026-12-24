"""No assignments, acting client or grader are imported before admission."""

import json
import resource
import sys
import tempfile
import time
from pathlib import Path

from ..qualification import preflight as gate


def analyze():
    pins = gate.claim(analyze)
    guard = sys.modules.get("sitecustomize")
    if (
        not guard
        or Path(guard.__file__).resolve() != gate.ROOT / "tests/guard/sitecustomize.py"
        or not sys.dont_write_bytecode
    ):
        raise gate.Rejected("offline guard required")
    from .followup import jobs, policy, released

    started = time.monotonic_ns()
    version = pins["version"]
    if released(version):
        raise gate.Rejected("closed study")
    contract = policy(version)
    job = sys.argv[-1]
    if pins["id"] != contract["id"] or job not in jobs(version, contract):
        raise gate.Rejected("wrong worker or operation")
    if version == 65:
        from ..continuation.boundary import validate_submission

        if job == "act":
            if "research.continuation.grading" in sys.modules:
                raise gate.Rejected("grading code in client")
            from ..continuation.projects import attempts

            result, candidates = attempts(Path(tempfile.gettempdir()), contract)
            validate_submission(candidates, 8)
            if "research.continuation.grading" in sys.modules:
                raise gate.Rejected("grading code imported by actor")
            payload = dict(rows=result, submissions=candidates)
        else:
            from ..continuation.grading import grade

            if "research.continuation.actor" in sys.modules:
                raise gate.Rejected("actor in grader")
            raw = sys.stdin.buffer.read(65537)
            if len(raw) > 65536 or gate.digest(raw) != sys.argv[-2]:
                raise gate.Rejected("corrupt submission handoff")
            candidates = json.loads(raw)
            validate_submission(candidates, 8)
            payload = [
                dict(
                    index=i,
                    digest=v["digest"],
                    total=129,
                    failures=grade(
                        contract["units"][i // 2], v["source"], contract["grader_seed"] + i // 2
                    ),
                )
                for i, v in enumerate(candidates)
            ]
    elif version == 67:
        from .fill import trial

        payload = trial(job, contract)
    else:
        from .volume import band, graphs

        payload = (
            graphs(Path(__file__).with_name("issues.tsv").read_bytes())
            if job == "positions"
            else band(contract, int(job))
        )
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )
    if peak >= contract["limits"]["rss_bytes"]:
        raise gate.Rejected("memory ceiling exceeded")
    return dict(job=job, peak=peak, elapsed_ns=time.monotonic_ns() - started, payload=payload)
