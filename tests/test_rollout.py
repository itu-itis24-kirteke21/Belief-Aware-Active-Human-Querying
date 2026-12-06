"""Roadmap 04 regression and integration checks."""

# These tests check the planner's private sampling helpers directly.
# pylint: disable=protected-access

from dataclasses import replace

import numpy as np
import pytest

from experiments.baselines import Baseline, BetaBelief, FixedAuditSchedule
from experiments.protocol import DEVELOPMENT, StreamSettings, run_stream, stationary
from experiments.rollout import (
    RolloutPlanner,
    RolloutSettings,
    _reference,
    _World,
    audit_pool,
)
from experiments.rollout_state import AUDIT, EXECUTE, Action, GraphView, PlanningView
from experiments.task_stream import AnswerRecord, AuditResult, StreamView


def graph(confidence: float = 0.55, query_cost: float = 0.01) -> GraphView:
    return GraphView(
        ("state", "action"), ((), (0,)), (1.0, confidence), (0.0, query_cost)
    )


def observation(graph_view: GraphView | None = None) -> PlanningView:
    record = AnswerRecord(0, 0, "action", (("state", True),), True)
    return PlanningView(
        graph_view or graph(),
        (True, True),
        StreamView(1, 0, 3, (record,), (), True),
        1,
        0.01,
        5,
        1,
        1.0,
    )


def test_audit_can_change_the_next_query():
    view = observation(graph(0.70, 0.08)).stream
    belief = BetaBelief(3.0, 1.0)
    next_view = replace(view, task=2)
    labelled = [
        replace(next_view, audits=(AuditResult(view.records[0], right, 1),))
        for right in (True, False)
    ]
    actions = [
        _reference(graph(0.70, 0.08), [1.0, 0.70], belief(v), 3, False, 1.0)[0]
        for v in labelled
    ]
    assert actions == [Action("query", 1), EXECUTE]


def test_audit_decision_responds_to_price_and_empty_pool():
    state = observation()
    planner = RolloutPlanner(
        BetaBelief(3.0, 1.0),
        (graph(),),
        31,
        RolloutSettings(samples=128),
        fixed=FixedAuditSchedule(0),
    )
    assert planner(state) == AUDIT
    assert planner(replace(state, audit_cost=1.0)) != AUDIT
    empty = replace(state, stream=replace(state.stream, records=(), can_audit=False))
    assert AUDIT not in planner.scores(empty)
    assert planner.scores(state) == planner.scores(state)


def test_public_audit_pool_excludes_current_expired_and_audited_records():
    current = observation().stream.records[0]
    records = tuple(replace(current, record_id=i, task=i) for i in range(8))
    view = StreamView(7, 0, 4, records, (AuditResult(records[5], False, 6),), True)
    assert [r.record_id for r in audit_pool(view, 3)] == [4, 6]


def test_world_keeps_answers_anchored_to_their_input_context():
    structure = GraphView(
        ("state", "A", "action"),
        ((), (0,), (1,)),
        (1.0, 0.6, 0.6),
        (0.0, 0.1, 0.1),
    )
    old = AnswerRecord(0, 1, "action", (("A", False),), True)
    obs = PlanningView(
        structure,
        (True, False, True),
        StreamView(1, 1, 4, (old,), (), False),
        0,
        0.1,
        5,
        1,
        10.0,
    )
    world = _World.from_observation(obs, 0.8, np.random.default_rng(4))
    assert world.forward(0.8)[0] == [True, False, True]
    world.answers[(1, (("state", True),))] = [True]
    assert world.forward(0.8)[2][-1] == (2, (("A", True),))
    world.answers[(1, (("state", True),))] = [False]
    assert world.forward(0.8)[0] == [True, False, True]


def test_query_creates_a_future_audit_opportunity_when_pool_starts_empty(monkeypatch):
    state = observation()
    state = replace(state, stream=replace(state.stream, records=(), can_audit=False))
    planner = RolloutPlanner(
        BetaBelief(3.0, 1.0),
        (graph(),),
        31,
        RolloutSettings(samples=1, steps_per_task=1),
    )
    seen = []
    original = FixedAuditSchedule.__call__

    def capture(self, view):
        seen.extend(audit_pool(view, 5))
        return original(self, view)

    monkeypatch.setattr(FixedAuditSchedule, "__call__", capture)
    planner._trajectory(
        state, Action("query", 1), 0.8, (graph(),), np.random.default_rng(7)
    )
    assert len(seen) == 1 and seen[0].task == state.stream.task


def test_old_label_uses_acquisition_history_for_windowed_planning():
    record = replace(observation().stream.records[0], task=1)
    known_old = AuditResult(replace(record, record_id=1, task=0), False, 2)
    known_new = AuditResult(replace(record, record_id=2, task=5), True, 6)
    view = StreamView(7, 0, 3, (record,), (known_old, known_new), True)
    planner = RolloutPlanner(
        BetaBelief(2.0, 2.0, window=3),
        (graph(),),
        31,
        RolloutSettings(belief_mode="mean"),
    )
    history = {}
    planner._old_label(record, view, 0.9, np.random.default_rng(0), history)
    assert history[record.task] == pytest.approx(0.4)


def stationary_planner() -> RolloutPlanner:
    return RolloutPlanner(BetaBelief(9.0, 1.0), (graph(),), 3, RolloutSettings())


def test_disagreeing_answers_at_one_snapshot_are_never_both_right():
    """D36: past answers at one input snapshot share one hidden correct value."""
    said_yes = AnswerRecord(0, 0, "action", (("state", True),), True)
    said_no = replace(said_yes, record_id=1, answer=False)
    view = StreamView(1, 0, 3, (said_yes, said_no), (), True)
    planner = stationary_planner()
    for seed in range(50):
        random = np.random.default_rng(seed)
        memo: tuple[dict, dict] = ({}, {})
        labels = [
            planner._old_label(record, view, 0.9, random, *memo)
            for record in (said_yes, said_no)
        ]
        assert labels.count(True) == 1


def test_real_audit_fixes_the_snapshot_value():
    """An audit result at the snapshot determines every other label there."""
    wrong_yes = AnswerRecord(0, 0, "action", (("state", True),), True)
    said_no = replace(wrong_yes, record_id=1, answer=False)
    view = StreamView(
        2, 0, 3, (wrong_yes, said_no), (AuditResult(wrong_yes, False, 1),), True
    )
    planner = stationary_planner()
    for seed in range(20):
        label = planner._old_label(
            said_no, view, 0.9, np.random.default_rng(seed), {}, {}
        )
        assert label


def test_current_task_answer_is_judged_against_the_sampled_world():
    """An answer from the current task agrees with the world the rollout ran."""
    state = observation()
    record = replace(state.stream.records[0], task=state.stream.task)
    state = replace(state, stream=replace(state.stream, records=(record,)))
    planner = stationary_planner()
    for seed in range(20):
        world = _World.from_observation(state, 0.7, np.random.default_rng(seed))
        label = planner._hidden_label(
            record, state.stream, world, 0.7, np.random.default_rng(seed), ({}, {})
        )
        assert label == (record.answer == world.targets[world.record_key(record)])


def test_real_runner_exposes_public_actions_and_charges_uniform_audit():
    policy_views = []

    def controller(view: PlanningView) -> Action:
        policy_views.append(view)
        if view.stream.can_audit:
            return AUDIT
        if view.stream.steps_used == 0:
            return Action("query", 1)
        return EXECUTE

    settings = StreamSettings(
        num_modules=5, num_failures=2, horizon=3, max_audits_per_task=1
    )
    belief = BetaBelief(3.0, 1.0)
    outcome = run_stream(
        Baseline("integration", belief, None),
        stationary(1, "test", 0.8, 2),
        settings,
        DEVELOPMENT,
        0,
        controller=controller,
    )
    assert outcome.rows[0]["n_queries"] == 1
    assert outcome.rows[0]["n_audits"] == 0
    assert outcome.rows[1]["n_audits"] == 1
    assert outcome.rows[1]["audit_cost"] == settings.audit_cost
    assert outcome.audits[0].record.task == 0
    assert not hasattr(policy_views[0], "expert_true_accuracy")
    assert all(row["timesteps"] <= settings.horizon for row in outcome.rows)


def test_equal_public_observations_do_not_reveal_the_hidden_schedule():
    from experiments.protocol import _graph_query
    from experiments.task_runner import make_task_graph, run_task
    from experiments.task_stream import TaskStream

    planner = RolloutPlanner(
        BetaBelief(3.0, 1.0), (graph(),), 123, RolloutSettings(samples=4)
    )

    def observe(reliability: float):
        stream = TaskStream(
            (reliability,) * 2,
            0.08,
            selection="uniform",
            selection_rng=np.random.default_rng(15),
        )
        public = []

        def controller(view: PlanningView) -> Action:
            public.append(view)
            return planner(view)

        for i in range(2):
            task_graph = make_task_graph(np.random.default_rng(12 + i), num_modules=5)
            # Both inquiry draws in a 3-step task are below 0.6.
            run_task(
                task_graph,
                "conservative",
                _graph_query(),
                3,
                np.random.default_rng(3),
                combine_answers=True,
                stream=stream,
                controller=controller,
                belief=planner.belief,
            )
        return public

    assert observe(0.6) == observe(0.9)
