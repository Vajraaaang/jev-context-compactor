"""Offline test runner for the disposable catalog project."""

import io
import unittest
from pathlib import Path


def run(root: Path, *, compatibility: bool, latest: bool, count: int):
    # Only these two repository-owned modules and fixed local patch variants execute.
    def load(name):
        values = {}
        exec(compile((root / name).read_text(encoding="utf8"), name, "exec"), values)
        return values

    index, key = load("merge.py")["index"], load("keys.py")["key"]
    events = []

    class Case(unittest.TestCase):
        def __init__(self, label, values, expected):
            super().__init__()
            self.label = label
            self.values = values
            self.expected = expected

        def runTest(self):
            self.assertEqual(index(self.values, key), self.expected)

    class Log(unittest.TextTestResult):
        def addFailure(self, test, err):
            super().addFailure(test, err)
            events.append(f"FAIL {test.label} | {err[1]}")

        def addSuccess(self, test):
            super().addSuccess(test)
            events.append(f"PASS {test.label}")

    suite = unittest.TestSuite()
    for i in range(count):
        name = f"Rack {i:04d}"
        suite.addTest(
            Case(
                f"stock/{i:04d} import and read back", [(name, i, "ok")], {name.lower(): (i, "ok")}
            )
        )
        if i == count // 2:
            suite.addTest(Case("composed", [("E\u0301", 4, "a")], {"é": (4, "a")}))
            suite.addTest(Case("casefold", [("Straße", 1, "b")], {"strasse": (1, "b")}))
            suite.addTest(
                Case(
                    "width", [("\uff26", 3, "c")], {("f" if compatibility else "\uff46"): (3, "c")}
                )
            )
            for a, b in [(2, 9), (9, 2)]:
                wanted = (9, "new") if latest else (2, "old")
                rows = [("sample", n, "new" if n == 9 else "old") for n in (a, b)]
                suite.addTest(Case(f"reordered {a} then {b}", rows, {"sample": wanted}))
    result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=Log, verbosity=0).run(suite)
    if result.errors or result.testsRun != count + 5 or len(events) != result.testsRun:
        raise RuntimeError("invalid test run")
    events.append(f"Ran {result.testsRun} tests. Failures {len(result.failures)}.")
    return len(result.failures), "\n".join(events)
