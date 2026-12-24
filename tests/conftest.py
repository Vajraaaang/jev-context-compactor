"""Guard process and network boundaries during collection and test execution."""

import sys
from pathlib import Path

from guard.sitecustomize import PROCESS, credential_access, network

HERE = Path(__file__).resolve().parent


def offline(event, args):
    if credential_access(event, args):
        raise AssertionError("credential access is outside the test boundary")
    if network(event, args):
        raise AssertionError(f"offline test attempted {event}")
    if event not in PROCESS:
        return
    if event == "subprocess.Popen":
        exe, command, _, env = args
        if exe == sys.executable and env:
            guarded = env.get("PYTHONPATH") == str(HERE / "guard")
            fake = command[1:3] == ["-I", str(HERE / "fake_codex.py")]
            if guarded or fake:
                return
    raise AssertionError(f"unexpected child process via {event}")


sys.addaudithook(offline)
