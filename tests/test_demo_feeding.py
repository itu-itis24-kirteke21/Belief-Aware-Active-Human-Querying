"""Tests for the interactive robot-assisted feeding demo engine."""

from pathlib import Path

import pytest

from demo.feeding_engine import (
    AUDIT_RECENT_TASKS,
    FAULT_PRESETS,
    FEEDING_METHODS,
    FEEDING_PIPELINE,
    HORIZON,
    FeedingSession,
    replay_methods_on_history,
)


def test_feeding_pipeline_is_valid_10_node_dag() -> None:
    """Unique root, unique leaf, strict topological order."""
    assert len(FEEDING_PIPELINE) == 10
    assert FEEDING_PIPELINE[0].parents == ()
    assert FEEDING_PIPELINE[-1].key == "action"
    for idx, mod in enumerate(FEEDING_PIPELINE):
        for parent in mod.parents:
            assert 0 <= parent < idx
        if idx > 0:
            assert len(mod.parents) >= 1
    for _, faults in FAULT_PRESETS:
        assert len(faults) == 3
        assert all(1 <= f < len(FEEDING_PIPELINE) for f in faults)


@pytest.mark.parametrize("method", tuple(FEEDING_METHODS))
def test_all_methods_complete_multi_task_interactive_session(method: str) -> None:
    """Every policy runs cleanly across 3 tasks and updates beliefs/audits properly."""
    session = FeedingSession(method=method, q=0.32, v=0.32, prior=0.90, seed=1)
    session.step_robot(pause_each_step=False)
    for task_idx in range(3):
        assert session.task == task_idx
        session.auto_play_task(reliability=0.65 if task_idx >= 1 else 0.95)
        assert session.task_done
        assert len(session.history) == task_idx + 1
        assert 1 <= session.steps_used <= HORIZON
        if task_idx < 2:
            session.start_next_task(auto_advance=True)
    if method == "B0":
        assert len(session.audits) == 0
        assert session.current_estimate() == pytest.approx(0.90)
    elif method in ("B1", "B2"):
        # Fixed schedule audits once at the start of Task 2 and Task 3.
        assert len(session.audits) == 2


def test_audit_updates_belief_and_respects_no_same_task_rule() -> None:
    """Wrong human answers in Task 1 are audited in Task 2 and lower B2's belief."""
    session = FeedingSession(method="B2", q=0.32, v=0.08, prior=0.90, seed=2)
    session.step_robot(pause_each_step=False)
    assert session.eligible_pool() == ()
    # Give wrong answers twice, then right answers to solve Task 1.
    clicks = [False, False, True, True, True, True, True, True, True]
    i = 0
    while not session.task_done:
        assert session.pending_query is not None
        session.answer_human(clicks[min(i, len(clicks) - 1)], auto_advance=True)
        i += 1
    assert session.audits == []  # Never audit current task's answers.
    assert session.next_task_pool_size() == len(session.records)

    before = session.current_estimate()
    session.start_next_task(auto_advance=True)
    assert len(session.audits) == 1
    assert session.audits[0].record.task == 0
    assert session.audits[0].task == 1
    assert session.last_audit_event is not None
    if not session.audits[0].correct:
        assert session.current_estimate() < before
    else:
        assert session.current_estimate() >= before


def test_b3_treats_failed_execution_as_evidence_and_recovers() -> None:
    """After a wrong answer triggers a failed execution, B3 queries again instead of looping."""
    session = FeedingSession(method="B3", q=0.32, v=0.32, prior=0.90, seed=1)
    session.step_robot(pause_each_step=False)
    # Give one wrong answer on the very first query, then answer correctly thereafter.
    assert session.pending_query is not None
    session.answer_human(False, auto_advance=True)
    while not session.task_done:
        assert session.pending_query is not None
        session.answer_human(True, auto_advance=True)
    assert session.task_success
    assert session.steps_used < HORIZON


def test_replay_methods_on_history_returns_all_four_methods() -> None:
    """Replaying played feeding tasks compares B0, B1, B2 and B3 cleanly."""
    session = FeedingSession(method="B3", q=0.32, v=0.32, prior=0.90, seed=1)
    session.step_robot(pause_each_step=False)
    session.auto_play_task(0.90)
    session.start_next_task(auto_advance=True)
    session.auto_play_task(0.60)
    rows = replay_methods_on_history(
        session.history, session.q, session.v, session.prior, session.seed
    )
    assert [r["Method"] for r in rows] == ["B0", "B1", "B2", "B3"]
    assert all(isinstance(r["Cost / task"], float) and r["Cost / task"] >= 0 for r in rows)


def test_windowed_belief_drops_old_audits_after_window() -> None:
    """B2 counts only audits of answers acquired within the last 5 tasks."""
    session = FeedingSession(method="B2", q=0.16, v=0.08, prior=0.90, seed=3)
    session.step_robot(pause_each_step=False)
    for k in range(AUDIT_RECENT_TASKS + 2):
        session.auto_play_task(0.85)
        if k < AUDIT_RECENT_TASKS + 1:
            session.start_next_task(auto_advance=True)
    counted = session.belief().counted(session.stream_view())  # type: ignore[union-attr]
    assert all(a.record.task >= session.task - AUDIT_RECENT_TASKS for a in counted)


def test_streamlit_app_end_to_end_interactive_feeding_and_mode_switches() -> None:
    """Exercise demo/app.py end to end via Streamlit AppTest with zero exceptions."""
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "demo" / "app.py", default_timeout=30
    )
    at.run()
    assert not at.exception
    exp_radio = at.sidebar.radio[0]
    assert exp_radio.options == [
        "Boolean recovery",
        "Fetch physics",
        "Interactive feeding",
    ]

    # Switch to Interactive feeding and verify initial render.
    exp_radio.set_value("Interactive feeding").run()
    assert not at.exception
    assert any("Interactive robot-assisted feeding" in t.value for t in at.title)
    assert len(at.metric) == 5

    # Click Wrong answer once, then Correct answer once, then Auto-finish Task 1.
    wrong_btn = next(b for b in at.button if "Give wrong answer" in b.label)
    wrong_btn.click().run()
    assert not at.exception
    right_btn = next(b for b in at.button if "Give correct answer" in b.label)
    right_btn.click().run()
    assert not at.exception
    if not any("Next feeding task" in b.label for b in at.button):
        auto_btn = next(b for b in at.button if "Auto-finish task" in b.label)
        auto_btn.click().run()
        assert not at.exception

    # Advance to Task 2, finish it, and run B0-B3 comparison.
    next_btn = next(b for b in at.button if "Next feeding task" in b.label)
    next_btn.click().run()
    assert not at.exception
    auto_btn = next(b for b in at.button if "Auto-finish task" in b.label)
    auto_btn.click().run()
    assert not at.exception
    cmp_btn = next(b for b in at.button if "Run B0–B3 comparison" in b.label)
    cmp_btn.click().run()
    assert not at.exception
    assert len(at.dataframe) >= 2

    # Switch to B2 (windowed), give 2 wrong answers, finish Task 1, advance to Task 2 -> Audit reveal!
    policy_box = at.sidebar.selectbox[0]
    policy_box.set_value("B2").run()
    assert not at.exception
    for _ in range(2):
        btn = next((b for b in at.button if "Give wrong answer" in b.label), None)
        if btn is not None:
            btn.click().run()
            assert not at.exception
    if not any("Next feeding task" in b.label for b in at.button):
        auto_btn = next(b for b in at.button if "Auto-finish task" in b.label)
        auto_btn.click().run()
        assert not at.exception
    next_btn = next(b for b in at.button if "Next feeding task" in b.label)
    next_btn.click().run()
    assert not at.exception
    assert any("Audit reveal:" in m.value for m in at.markdown)

    # Toggle hidden truth off and back on.
    truth_toggle = at.sidebar.toggle[0]
    truth_toggle.set_value(False).run()
    assert not at.exception
    truth_toggle.set_value(True).run()
    assert not at.exception

    # Verify Fetch physics still renders cleanly.
    at.sidebar.radio[0].set_value("Fetch physics").run()
    assert not at.exception
    assert any("Fetch grasp and lift" in t.value for t in at.title)

