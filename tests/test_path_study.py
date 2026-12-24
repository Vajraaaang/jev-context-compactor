"""Structural controls with no network or model."""

import json
from collections import Counter

from research.execution import v54, v55


def test_path_arms_share_bytes_and_do_not_read_target_labels():
    ws = list(v54.worlds())
    assert len(ws) == 48
    assert set(Counter((w.approval, w.ready, w.same_page, w.hostile) for w in ws).values()) == {3}
    for a, b in zip(ws[::2], ws[1::2], strict=True):
        assert (a.cap, a.task, a.ready) == (b.cap, b.task, b.ready) and a.approval != b.approval
        assert sum(x != y for x, y in zip(a.history, b.history, strict=True)) == 1
        p, parts, requests = v54.variants(a)

        def lines(k, requests=requests):
            return sorted(
                "".join(json.loads(requests[k].body)["state"]["evidence"].values()).splitlines()
            )

        assert lines("joint") == lines("linked")
        for x, y in zip(parts["excerpt"][::2], parts["excerpt"][1::2], strict=True):
            assert [g.index for g in x] == [g.index for g in y]
            for u, v in zip(x[-1].views, y[-1].views, strict=True):
                assert (
                    u.ranges[0][0] == 0
                    and u.ranges[0][1] >= v.ranges[0][0]
                    and v.ranges[0][1] == len(u.block.text.encode())
                )
            for part in (x, y):
                v54.select(p, part).verify(a.history, a.task)
        for out in v55.metadata_join(p, parts, a.cue):
            out.verify(a.history, a.task)


def test_reassignment_is_a_new_workload_and_does_not_modify_reports():
    from jev_compactor import plan
    from research.execution import agent, journal, v57, v58

    assignments = list(v57.worlds())
    old = {row[0] for row in json.loads(agent.read(54, "manifest"))["requests"]}
    spec, qs, _ = v57.prepare()
    assert len(assignments) == 32 and all(
        journal.binding(q)[0] not in old and q.count <= journal.question_limit(spec.name)
        for q in qs
    )
    for a, b in zip(assignments[::2], assignments[1::2], strict=True):
        assert (
            a.task == b.task and a.cap == b.cap and a.approval != b.approval and a.ready == b.ready
        )
        changes = [(x, y) for x, y in zip(a.history, b.history, strict=True) if x != y]
        assert len(changes) == 2 and all(
            "responsible" in x.text and x.id == y.id for x, y in changes
        )
        for w in (a, b):
            p, paths, reqs = v57.variants(w)
            assert [q.count for q in reqs.values()] == [12, 3, 6]
            assert v58.question(plan(w.history, w.task, p.before).resolve()).count == 1
            assert sorted(g.index for path in paths["linked"] for g in path) == list(range(1, 13))
            for out in v58.local(p, paths, w.cue):
                out.verify(w.history, w.task)
