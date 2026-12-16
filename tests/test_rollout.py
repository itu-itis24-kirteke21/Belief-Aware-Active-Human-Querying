"""Roadmap 04 regression and integration checks."""

# These tests check the planner's private sampling helpers directly.
# pylint: disable=protected-access

from dataclasses import replace

import numpy as np
import pytest

from experiments.baselines import Baseline, BetaBelief, FixedAuditSchedule, FixedBelief
from experiments.protocol import (
    DEVELOPMENT,
    StreamSettings,
    _graph_query,
    abrupt,
    run_stream,
    stationary,
)
from experiments.rollout import (
    RolloutPlanner,
    RolloutSettings,
    _observed_confidence,
    _reference,
    _World,
    after_failure,
    audit_pool,
    confident,
    fresh_round,
    graph_query_pick,
    plug_in_action,
)
from experiments.rollout_state import AUDIT, EXECUTE, Action, GraphView, PlanningView
from experiments.task_runner import make_task_graph, run_task
from experiments.task_stream import AnswerRecord, AuditResult, StreamView, TaskStream


def graph(confidence: float = 0.55, query_cost: float = 0.01) -> GraphView:
    """A one-module graph: state -> action."""
    return GraphView(
        ("state", "action"), ((), (0,)), (1.0, confidence), (0.0, query_cost)
    )


def observation(graph_view: GraphView | None = None) -> PlanningView:
    """A decision step of task 1 with one answer from task 0 to audit."""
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
    """A label changes the belief, and with it the planner's next query."""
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
    """Audit is scored only when the pool has records, and a high price
    makes it worse."""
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
    """The pool is D28's: unaudited records of the last five tasks."""
    current = observation().stream.records[0]
    records = tuple(replace(current, record_id=i, task=i) for i in range(8))
    view = StreamView(7, 0, 4, records, (AuditResult(records[5], False, 6),), True)
    assert [r.record_id for r in audit_pool(view, 3)] == [4, 6]


def test_world_keeps_answers_anchored_to_their_input_context():
    """An answer applies to its own input snapshot only."""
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
    """A simulated query can be audited at the next task."""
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
    future = (graph(),)
    start = planner._branch_start(state, 0.8, future, np.random.default_rng(7))
    planner._trajectory(state, Action("query", 1), 0.8, future, *start)
    assert len(seen) == 1 and seen[0].task == state.stream.task


def test_old_label_uses_acquisition_history_for_windowed_planning():
    """A windowed belief draws an old record's label from the window that
    ended at its acquisition."""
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
    """A planner with a stationary belief."""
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
    """The real runner takes the controller's actions and charges audits."""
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
    """Same public history, same decisions, whatever the reliability (V8)."""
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


# B3's repair after the development run (TASKS.md, I1-I2; D39): the rollout
# knows where this task's executions failed.


def chain(c_a: float = 0.9, c_action: float = 0.6) -> GraphView:
    """state -> A -> action."""
    return GraphView(
        ("state", "A", "action"),
        ((), (0,), (1,)),
        (1.0, c_a, c_action),
        (0.0, 0.1, 0.1),
    )


def failed_at(
    view: GraphView, outputs: tuple[bool, ...], failed: tuple[tuple[bool, ...], ...]
) -> PlanningView:
    """A decision step of the chain graph after the given failures."""
    return PlanningView(
        view,
        outputs,
        StreamView(0, len(failed), 10, (), (), False),
        0,
        0.1,
        5,
        3,
        10.0,
        bool(failed),
        failed,
    )


def executions_only(seed: int) -> tuple[bool, list[PlanningView]]:
    """Run one task that only executes; its success and the views it saw."""
    views: list[PlanningView] = []

    def controller(view: PlanningView) -> Action:
        views.append(view)
        return EXECUTE

    run = run_stream(
        Baseline("execute", BetaBelief(3.0, 1.0), None),
        stationary(0, "test", 0.9, 1),
        StreamSettings(num_modules=5, num_failures=2, horizon=4),
        DEVELOPMENT,
        seed,
        controller=controller,
    )
    return run.rows[0]["success"], views


def test_runner_reports_the_outputs_of_failed_executions():
    """After each failed execution the planner sees the outputs it failed
    at; without queries they stay the same, so they repeat."""
    failing = 0
    for seed in range(6):
        success, views = executions_only(seed)
        if success:
            continue
        failing += 1
        assert [view.failed_outputs for view in views] == [
            (views[0].outputs,) * index for index in range(len(views))
        ]
    assert failing


def test_failed_execution_fixes_the_world_draw():
    """A failed output vector never succeeds again, and the hidden values
    follow the exact conditional, P(A wrong | failure) = (1 - p_A) /
    (1 - p_A p_action), with or without keyed draws."""
    view = chain(0.9, 0.6)
    outputs = (True, True, True)
    state = failed_at(view, outputs, (outputs,))
    draws = 3000
    for keyed in (False, True):
        wrong = 0
        for seed in range(draws):
            world = _World.from_observation(
                state,
                0.9,
                np.random.default_rng(seed),
                keyed=seed if keyed else None,
            )
            simulated, _, keys = world.forward(0.9)
            assert tuple(simulated) == outputs
            assert not world.succeeds(simulated, keys)
            assert any(world.target(key) != bit for key, bit in zip(keys, outputs[1:]))
            wrong += world.target(keys[0]) != outputs[1]
        assert wrong / draws == pytest.approx(0.1 / (1 - 0.9 * 0.6), abs=0.03)


def test_every_failed_vector_gets_a_wrong_output():
    """With two failed vectors, each has a wrong output in every draw."""
    view = chain(0.99, 0.99)
    first, second = (True, False, True), (True, True, True)
    state = failed_at(view, second, (first, second))
    for seed in range(200):
        world = _World.from_observation(state, 0.95, np.random.default_rng(seed))
        for vector in (first, second):
            keys = [world.context(node, vector) for node in (1, 2)]
            assert any(world.target(k) != vector[n] for k, n in zip(keys, (1, 2)))


def test_planner_does_not_execute_again_where_execution_failed():
    """Executing again at failed outputs costs at least a failure."""
    view = chain(0.9, 0.95)
    outputs = (True, True, True)
    planner = RolloutPlanner(
        BetaBelief(9.0, 1.0),
        (view,),
        5,
        RolloutSettings(samples=32),
        audit_mode="none",
    )
    assert planner.scores(failed_at(view, outputs, ()))[EXECUTE] < 1.0
    stuck = failed_at(view, outputs, (outputs,))
    assert planner.scores(stuck)[EXECUTE] >= 1.0
    assert planner(stuck) != EXECUTE


def test_confidences_after_a_failure():
    """A failure makes the doubtful modules more doubtful; sure ones stay."""
    confidence = after_failure([1.0, 1.0, 0.9, 0.5])
    assert confidence[:2] == [1.0, 1.0]
    assert confidence[2] == pytest.approx((0.9 - 0.45) / 0.55)
    assert confidence[3] == pytest.approx((0.5 - 0.45) / 0.55)
    assert after_failure([1.0, 1.0, 1.0]) == [1.0, 1.0, 1.0]


def test_reference_does_not_ask_about_a_module_the_robot_is_sure_of():
    """A first answer replaces the robot's output, so it is right with the
    assumed reliability; equal costs go to the less confident module."""
    view = GraphView(
        ("state", "A", "B", "action"),
        ((), (0,), (0,), (1, 2)),
        (1.0, 1.0, 0.9, 0.9),
        (0.0, 0.1, 0.1, 0.1),
    )
    confidence = [1.0, 1.0, 0.95, 0.92]
    answered = [False, False, True, True]
    _, queries, _ = _reference(view, confidence, 0.9, 10, False, 10.0, answered)
    assert queries == (Action("query", 3), Action("query", 2), Action("query", 1))
    # Without the answered flags, every module counts as answered (the
    # earlier rule) and A ties with the others.
    _, queries, _ = _reference(view, confidence, 0.9, 10, False, 10.0)
    assert queries[0] == Action("query", 3)


# The fallback (D38): B3 decides only when to audit; the plug-in rule
# (GraphQuery with Query-Until-Confident or its Workload-Aware variant)
# makes every query and execution, in the real task and in the rollouts.


def test_graph_query_pick_matches_graph_query_strategy():
    """The rollouts' GraphQuery picks the real strategy's module, ties included."""
    rng = np.random.default_rng(5)
    for trial in range(40):
        task_graph = make_task_graph(
            np.random.default_rng(trial),
            num_modules=6,
            query_cost=float(rng.choice([0.08, 0.32])),
        )
        task_graph.root.set_state(True)
        view = GraphView.observe(task_graph)
        # Repeated levels give ties; 0.68 and 0.92 put 1 - c next to q.
        levels = [0.1, 0.5, 0.68, 0.9, 0.92, 1.0] if trial % 2 else [rng.random()]
        confidence = [1.0] + [float(rng.choice(levels)) for _ in view.names[1:]]
        name, _, _ = _graph_query().get_expert_query_module(
            task_graph, {}, dict(zip(task_graph.topo_order, confidence))
        )
        assert name == view.names[graph_query_pick(view, confidence)]


def plug_in_controller(rule, estimate):
    """A controller that takes the rollouts' plug-in action at every step."""

    def control(view: PlanningView) -> Action:
        confidence = _observed_confidence(view, estimate)
        query_next = fresh_round(view) or not confident(confidence)
        return plug_in_action(rule, view.graph, confidence, estimate, query_next)

    return control


def without_method(rows):
    """Rows without the method name and CPU time."""
    return [{k: v for k, v in r.items() if k not in ("method", "cpu_s")} for r in rows]


@pytest.mark.parametrize("rule", ["conservative", "balanced-2"])
def test_simulated_plug_in_rule_takes_the_real_rules_decisions(rule):
    """The rule the fallback simulates asks the same modules and executes at
    the same steps as run_task's rule, so the answers and costs match."""
    for query_cost, estimate in ((0.08, 0.6), (0.32, 0.9), (0.32, 0.6)):
        settings = StreamSettings(rule=rule, query_cost=query_cost, horizon=20)
        for seed in range(2):
            method = Baseline("plug-in", FixedBelief(estimate), None)
            scenario = stationary(0, "test", 0.7, 4)
            real = run_stream(method, scenario, settings, DEVELOPMENT, seed)
            simulated = run_stream(
                method,
                scenario,
                settings,
                DEVELOPMENT,
                seed,
                controller=plug_in_controller(rule, estimate),
            )
            assert without_method(real.rows) == without_method(simulated.rows)
            assert real.records == simulated.records


@pytest.mark.parametrize("rule", ["conservative", "balanced-2"])
def test_audit_planner_with_b2s_schedule_reproduces_b2(rule):
    """With the same audits, an audit planner leaves B2's queries and
    executions unchanged: same state and belief, same decisions."""
    schedule = FixedAuditSchedule(1)
    belief = BetaBelief.from_mean(0.9, 10, window=5)
    scenario = abrupt(4, "drop", 0.9, 0.6, 3, 6)
    settings = StreamSettings(rule=rule, query_cost=0.16, audit_cost=0.08)
    b2 = run_stream(
        Baseline("B2", belief, schedule), scenario, settings, DEVELOPMENT, 3
    )
    planned = run_stream(
        Baseline("B3-audit-only", belief, None),
        scenario,
        settings,
        DEVELOPMENT,
        3,
        audit_planner=lambda view: schedule(view.stream),
    )
    assert b2.audits and b2.audits == planned.audits
    assert without_method(b2.rows) == without_method(planned.rows)
    assert b2.records == planned.records


def audit_only_planner(belief: BetaBelief | None = None) -> RolloutPlanner:
    """A fallback planner on the one-module graph."""
    return RolloutPlanner(
        belief or BetaBelief(1.0, 1.0),
        (graph(),),
        31,
        RolloutSettings(samples=64),
        audit_mode="audit-only",
        fixed=FixedAuditSchedule(0),
    )


def test_audit_only_buys_an_audit_that_unblocks_the_rule():
    """At the belief floor (0.5) one answer never makes Query-Until-Confident
    confident, so the task times out; a right label lets the rule execute."""
    assert audit_only_planner().wants_audit(observation())


def test_audit_only_declines_an_expensive_audit():
    """An audit worth less than its price is not bought."""
    planner = audit_only_planner()
    assert not planner.wants_audit(replace(observation(), audit_cost=100.0))


def test_audit_only_never_audits_with_an_empty_pool():
    """No audit without a record to audit or a step to spare."""
    planner = audit_only_planner()
    state = observation()
    closed = replace(state, stream=replace(state.stream, records=(), can_audit=False))
    assert not planner.wants_audit(closed)
    # Only answers of the current task: Audit is offered but the pool is empty.
    current = replace(state.stream.records[0], task=state.stream.task)
    early = replace(state, stream=replace(state.stream, records=(current,)))
    assert not planner.wants_audit(early)
    # The last step is left for an execution.
    last = replace(state, stream=replace(state.stream, steps_used=2))
    assert not planner.wants_audit(last)


def test_audit_only_mode_is_used_only_as_an_audit_planner():
    """The fallback planner decides audits only."""
    planner = audit_only_planner()
    with pytest.raises(ValueError):
        planner(observation())
    with pytest.raises(ValueError):
        replace(planner, audit_mode="adaptive").wants_audit(observation())
    with pytest.raises(ValueError):
        replace(planner, rule="greedy")
    with pytest.raises(ValueError):
        run_stream(
            Baseline("B3-audit-only", planner.belief, None),
            stationary(0, "test", 0.9, 2),
            StreamSettings(num_modules=4, num_failures=1, horizon=4),
            DEVELOPMENT,
            0,
            replay=None,
            controller=lambda view: EXECUTE,
            audit_planner=planner.wants_audit,
        )


def test_audit_only_planner_runs_a_stream():
    """The fallback planner runs a stream within the caps."""
    settings = StreamSettings(num_modules=5, num_failures=2, horizon=8)
    belief = BetaBelief.from_mean(0.9, 2, window=3)
    planner = RolloutPlanner(
        belief,
        (graph(),),
        7,
        RolloutSettings(samples=2, steps_per_task=3),
        audit_mode="audit-only",
    )
    run = run_stream(
        Baseline("B3-audit-only", belief, None),
        abrupt(4, "drop", 0.9, 0.6, 2, 4),
        settings,
        DEVELOPMENT,
        0,
        audit_planner=planner.wants_audit,
    )
    assert len(run.rows) == 4
    assert run.rows[0]["n_audits"] == 0
    assert all(
        row["n_audits"] <= (settings.max_audits_per_task or 0) for row in run.rows
    )
    assert all(row["timesteps"] <= settings.horizon for row in run.rows)


def test_keyed_world_draws_do_not_depend_on_their_order():
    """The fallback's two branches see one world whatever they ask first."""
    structure = GraphView(
        ("state", "A", "action"),
        ((), (0,), (1,)),
        (1.0, 0.6, 0.6),
        (0.0, 0.1, 0.1),
    )
    keys = [(1, (("state", True),)), (2, (("A", False),)), (2, (("A", True),))]

    def draws(order):
        world = _World(structure, True, np.random.default_rng(0), 0.7, keyed=99)
        for key in order:
            world.robot_bit(key)
            world.query(key)
            world.query(key)
        return {k: (world.targets[k], world.raw[k], world.answers[k]) for k in keys}

    assert draws(keys) == draws(keys[::-1])
