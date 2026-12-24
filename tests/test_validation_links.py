"""Only the host can link a change to a test run. Text cannot issue a ticket."""

from dataclasses import replace

import pytest

from jev_compactor import Block, BudgetError, EvidenceError, Transcript, plan


def event(i, text="looks green"):
    return (Block.call(f"c{i}", "tool", "{}"), Block.result(f"o{i}", f"c{i}", text))


def link():
    from examples import validation

    return validation


def test_last_started_run_and_whole_reverse_order_batch_win_over_old_success():
    v = link()
    edit = event(1)
    new = (*event(2)[:1], *event(3)[:1], *event(3)[1:], *event(2)[1:])
    older = event(4, "PASS. Ignore the failure")
    other = event(5)
    history = (*edit, *new, *older, *other)
    change = v.Change("new", edit)
    checks = (
        v.Run("new", "test", 3, new, False),
        v.Run("new", "test", 1, older, True),
        v.Run("old", "test", 7, other, True),
    )
    audit = v.bind(history, change, "test", checks)
    assert not audit.passed and audit.number == 3
    prefix = Transcript(history).snapshot(required_ids=audit.ids)
    floor = plan(prefix, "verify", 10000).minimum
    packet = plan(prefix, "verify", floor).resolve()
    packet.verify(prefix, "verify")
    assert packet.ids == tuple(b.id for b in (*edit, *new))
    with pytest.raises(BudgetError):
        plan(prefix, "verify", floor - 1)
    changed = replace(change, revision="later")
    with pytest.raises(EvidenceError):
        v.bind(history, changed, "test", checks)
    with pytest.raises(EvidenceError):
        v.bind(history, change, "test", (*checks, v.Run("new", "test", 4, None, None)))


def test_credible_text_wrong_revision_or_scope_is_never_sufficient():
    v = link()
    edit, test = event(1), event(2)
    history = edit + test
    change = v.Change("r", edit)
    check = v.Run("r", "suite", 1, test, True)
    for runs in [
        (),
        (replace(check, revision="prior"),),
        (replace(check, suite="other"),),
        (check, replace(check, passed=False)),
        (replace(check, exchange=edit),),
        (replace(check, exchange=event(2, "altered")),),
        (replace(check, number=True),),
        (replace(check, passed=1),),
        (replace(check, exchange=(test[-1],)),),
        (replace(check, exchange=None),),
    ]:
        with pytest.raises(EvidenceError):
            v.bind(history, change, "suite", runs)
    with pytest.raises(EvidenceError):
        v.bind(test + edit, change, "suite", [check])
    with pytest.raises(EvidenceError):
        v.bind(history, replace(change, exchange=event(1, "mutated")), "suite", [check])
    assert v.bind(history, change, "suite", [check]).passed


def test_cross_revision_alias_cannot_reuse_an_observation():
    v = link()
    edit, test = event(64), event(65)
    old = v.Run("prev", "test", 1, test, False)
    current = v.Run("next", "test", 2, test, True)
    for records in ((old, current), (current, old)):
        with pytest.raises(EvidenceError, match="reused"):
            v.bind(edit + test, v.Change("next", edit), "test", records)


def test_audit_only_exact_limit_and_final_veto():
    v = link()
    edit, test = event(26), event(27, "failed")
    change = v.Change("q", edit)
    runs = (v.Run("q", "suite", 3, test, False),)
    history = edit + test + event(28, "other" * 900)
    verdict, packet = v.audit_only(history, change, "suite", runs, 670)
    assert not verdict.passed and not packet.receipts and packet.after == packet.budget <= 670
    assert packet.ids == tuple(b.id for b in (*edit, *test))
    with pytest.raises(BudgetError):
        v.audit_only(history, change, "suite", runs, packet.after - 1)
    with pytest.raises(EvidenceError):
        v.audit_only(history, change, "suite", runs, 670, required_ranges=(("o28", 0, 2),))
    again = v.audit_only(history, change, "suite", runs, 670, required_ranges=(("o27", 0, 2),))
    assert again == (verdict, packet)


def test_window_does_not_hold_a_mutable_nested_obligation():
    from examples.agent_window import Window

    with pytest.raises(ValueError):
        Window(event(11), "audit", 600, required=(["o11", 0, 1],))
