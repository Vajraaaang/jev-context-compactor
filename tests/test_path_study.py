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
