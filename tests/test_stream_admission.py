"""Structural dry run only. No provider, usage or quality result."""

import asyncio

from test_jev_product import reply

from research.execution import journal, v56


def test_full_schedule_and_second_wave_refusal(monkeypatch):
    spec, requests, run = v56.prepare()
    assert all(q.count <= journal.question_limit(spec.name) for q in requests)
    calls = set()
    notes = []

    class Offline:
        async def __call__(self, q):
            assert q.digest not in calls
            calls.add(q.digest)
            return reply(q)

        def note(self, *values):
            notes.append(values)

    ticks = iter(range(1_000_000_000, 10**18, 200_000_000))
    monkeypatch.setattr(v56, "now", lambda: next(ticks))
    # Keep admission scheduling genuine. Align observation clocks in the injected test.
    from jev_compactor import JevSession

    original = v56.ObservedSession

    class Clocked(original):
        async def _resolve(self, reqs, deadline):
            self.enter = v56.now()
            try:
                return await JevSession._resolve(self, reqs, deadline)
            finally:
                self.returned = v56.now()

    monkeypatch.setattr(v56, "ObservedSession", Clocked)
    asyncio.run(run(Offline()))
    assert len(calls) == 514 and len(notes) == 520 and notes[-1][0:2] == (2, 5)
    assert all(all(type(v) is int and v >= 0 for v in row) for row in notes)
