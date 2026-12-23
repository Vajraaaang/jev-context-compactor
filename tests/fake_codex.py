"""An inert process that audits its own stdin and returns a synthetic decision."""

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

flags = [
    "exec",
    "--ephemeral",
    "--json",
    "--sandbox",
    "read-only",
    "--skip-git-repo-check",
    "--output-schema",
]
assert sys.argv[1:8] == flags and len(sys.argv) == 10 and sys.argv[-1] == "-"
# Some macOS Python builds synthesize locale metadata even with an empty environment.
if sys.platform == "darwin" and "__CF_USER_TEXT_ENCODING" in os.environ:
    assert re.fullmatch(
        r"0x[0-9a-fA-F]+(:0x[0-9a-fA-F]+){2}", os.environ.pop("__CF_USER_TEXT_ENCODING")
    )
assert not set(os.environ) - {"LC_CTYPE", "LANG", "PATH", "TERM"}
schema = Path(sys.argv[8]).read_bytes()
payload = sys.stdin.buffer.read()
assert not payload.startswith(b"\xef\xbb\xbf")
task = json.loads(payload.splitlines()[-1])["task"]
if task == "timeout":
    time.sleep(60)
if task == "quota":
    print(json.dumps({"type": "error", "message": "quota exhausted"}))
    raise SystemExit(1)
digest = hashlib.sha256(payload + schema).hexdigest()
answer = {"kind": "final", "actions": [], "final": digest}
for event in (
    {"type": "thread.started", "thread_id": "fake"},
    {"type": "turn.started"},
    {
        "type": "item.completed",
        "item": {"id": "m1", "type": "agent_message", "text": json.dumps(answer)},
    },
    {
        "type": "turn.completed",
        "usage": {
            "input_tokens": 100,
            "cached_input_tokens": 80,
            "output_tokens": 10,
            "reasoning_output_tokens": 2,
        },
    },
):
    print(json.dumps(event))
