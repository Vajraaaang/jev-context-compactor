"""Real loop scheduling with barriers, deterministic cancellation and isolated state."""

import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from jev_compactor import Block, Transcript
from research.controls import ScoringUnavailable, compact, word_overlap
from research.controls.views import Candidate


def test_concurrent_tasks_and_customers_reuse_ids_but_never_scores_or_sources():
    async def run():
        gate = asyncio.Event()
        started = asyncio.Event()
        active = set()
        done = []

        async def select(customer, prefix, task):
            async def score(query, candidate):
                key = (customer, query, candidate.id)
                assert customer in candidate.text and key not in active
                active.add(key)
                try:
                    if len(active) == 16:
                        started.set()
                    await gate.wait()
                    if query == "blue":
                        await asyncio.sleep(0)
                    return await word_overlap(query, candidate)
                finally:
                    active.remove(key)
                    done.append(key)

            cap = (await compact([next(iter(prefix))], task, 999)).after
            out = await compact(prefix, task, cap, scorer=score)
            out.verify(prefix, task)
            return out

        sessions = {
            tenant: Transcript(
                Block(f"b{i}", f"{tenant} {word}")
                for i, word in enumerate(("blue", "green", "rose", "grey", "lime"))
            )
            for tenant in ("east", "west")
        }
        jobs = {
            (c, q): asyncio.create_task(select(c, t.snapshot(), q))
            for c, t in sessions.items()
            for q in ("blue", "green")
        }
        async with asyncio.timeout(5):
            await started.wait()
            for t in sessions.values():
                t.append(Block("arrival", "superseding rule", pinned=True))
            gate.set()
            for (c, q), job in jobs.items():
                picked = await job
                assert picked.ids == (("b0",) if q == "blue" else ("b1",))
                assert c.encode() in picked.stdin and b"superseding" not in picked.stdin
                with pytest.raises(ValueError):
                    picked.verify(sessions[c], q)
        assert not active and len(done) == 20 and done[0][1] == "green"

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["caller", "timeout", "self", "mixed"])
def test_mid_batch_cancellation_runs_every_finalizer_and_never_starts_next_batch(mode):
    async def run():
        entered = asyncio.Event()
        starts = []
        ends = []

        async def wait(task, c):
            starts.append(c.id)
            if len(starts) == 4:
                entered.set()
            try:
                await entered.wait()
                if mode == "self" and c.id == "n3":
                    raise asyncio.CancelledError
                if mode == "mixed" and c.id == "n3":
                    raise ScoringUnavailable
                await asyncio.Event().wait()
            finally:
                # A callback owns its cleanup. An await inside a finally block
                # can itself be interrupted, so release resources first.
                ends.append(c.id)
                await asyncio.sleep(0)

        t = Transcript(Block(f"n{i}", "event") for i in range(12))

        async def request():
            async with asyncio.timeout(None) as deadline:
                if mode == "timeout":

                    async def expire():
                        await entered.wait()
                        deadline.reschedule(asyncio.get_running_loop().time())

                    alarm = asyncio.create_task(expire())
                try:
                    return await compact(t, "search", 220, scorer=wait)
                finally:
                    if mode == "timeout":
                        await alarm

        job = asyncio.create_task(request())
        async with asyncio.timeout(5):
            await entered.wait()
            if mode in ("caller", "mixed"):
                job.cancel()
            with pytest.raises(TimeoutError if mode == "timeout" else asyncio.CancelledError):
                await job
        assert len(starts) == 4 and sorted(ends) == sorted(starts)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        assert (await compact(t, "search", 220)).ids

    asyncio.run(run())


def test_private_evidence_never_appears_in_default_snapshot_or_candidate_repr():
    marker = "PRIVATE-CONTENT"
    assert marker not in repr(Transcript([Block("a", marker)]).snapshot())
    assert marker not in repr(Candidate("a", marker))


def test_broken_output_pipe_stops_worker_without_reading_another_request(tmp_path):
    guard = Path(__file__).parent / "guard"
    with subprocess.Popen(
        [sys.executable, "-m", "jev_compactor.cli", "worker"],
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PYTHONPATH": str(guard)},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        proc.stdout.close()
        proc.stdin.write(b"{}\n")
        proc.stdin.flush()
        try:
            assert proc.wait(timeout=5) == 1
            assert proc.stderr.read() == b"offline guard active\n"
        finally:
            if proc.poll() is None:
                proc.kill()
