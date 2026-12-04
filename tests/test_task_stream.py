"""Validation scenarios for the step 02 simulator rules.

Each test is one scenario (V1-V12) of docs/simulator_rules/README.md.
"""

from dataclasses import fields
from typing import Any, Sequence, cast

import numpy as np
import pytest

from experiments.task_runner import TaskOutcome, make_task_graph, run_task
from experiments.task_stream import (
    AnswerRecord,
    AuditResult,
    StreamView,
    TaskStream,
    abrupt_change,
    linear_drift,
)
from modular_query.modular_policy import ModularPolicy
from modular_query.module_graph import ModuleGraph
from modular_query.module_utils import create_module, task_cost_proxy
from modular_query.modules import ActionModule, Module, StateModule
from modular_query.query_strategies.base import QueryStrategy
from modular_query.query_strategies.graph_query import GraphQueryStrategy

QUERY_COST = 0.32
AUDIT_COST = 0.5
PENALTY = 10.0
RIGHT = 0.1  # an expert-noise draw that gives a right answer at accuracy 0.9
WRONG = 0.95  # one that gives a wrong answer at accuracy 0.9


def _and(inputs: dict[str, Any]) -> bool:
    return all(inputs.values())


def chain_graph(assumed: float = 0.9) -> ModuleGraph:
    """state -> A -> B -> action, all AND gates.

    A is wrong (always False, robot confidence 0.1); B and action are
    right (robot confidence 1.0). The correct action is True.
    """
    state = StateModule()
    state.set_state(True)
    a = create_module("A", lambda _inputs: (False, 0.1), QUERY_COST, _and)
    b = create_module("B", lambda inputs: (_and(inputs), 1.0), QUERY_COST, _and)
    action = create_module(
        "action",
        lambda inputs: (_and(inputs), 1.0),
        QUERY_COST,
        _and,
        ActionModule,  # type: ignore[type-abstract]
    )
    return ModuleGraph(
        {state: [], a: [state], b: [a], action: [b]},
        expert_query_confidence=assumed,
    )


class ScriptedStrategy(QueryStrategy):
    """Proposes the given modules in order, then nothing."""

    def __init__(self, order: Sequence[str]) -> None:
        super().__init__(correct_answer_cost=0.0, incorrect_answer_cost=1.0)
        self.order = list(order)

    def get_expert_query_module(
        self,
        module_graph: ModuleGraph,
        computed_values: dict[Module, Any],
        computed_confidences: dict[Module, float],
    ) -> tuple[str | None, dict[str, float] | None, dict[str, Any]]:
        return (self.order.pop(0) if self.order else None), {}, {}


class ScriptedDraws:
    """Stands in for the expert-noise generator.

    An answer is right when its draw is below the true accuracy.
    """

    def __init__(self, draws: Sequence[float]) -> None:
        self._draws = list(draws)

    def random(self) -> float:
        """The next draw."""
        return self._draws.pop(0)


def scripted_rng(draws: Sequence[float]) -> np.random.Generator:
    """Expert noise with the given draws."""
    return cast(np.random.Generator, ScriptedDraws(draws))


def ask(
    graph: ModuleGraph,
    module: str,
    history: dict[str, list[tuple[Any, Any]]] | None = None,
) -> None:
    """Ask the expert about one module directly, outside a policy."""
    graph.compute_values({module}, {}, expert_answer_history=history)


def outputs(policy: ModularPolicy) -> dict[str, tuple[Any, float]]:
    """Each module's value and confidence in the policy's next pass."""
    _, values, confidences = policy.forward_pass_only(True)
    return {
        m.get_name(): (values[m], round(confidences[m], 6))
        for m in values
        if m.get_name() != "state"
    }


def strategy() -> GraphQueryStrategy:
    """GraphQuery as in the pilots."""
    return GraphQueryStrategy(0.0, 1.0, workload_eps=1.0)


# V1. Empty pool.
def test_v1_no_audit_in_the_first_task() -> None:
    """In the first task the pool is empty: the auditor is never offered
    Audit, nothing is charged, and audit() refuses."""
    stream = TaskStream([0.9, 0.9], audit_cost=AUDIT_COST)
    offered: list[StreamView] = []

    def auditor(view: StreamView) -> bool:
        offered.append(view)
        return True

    outcome = run_task(
        make_task_graph(np.random.default_rng([1, 0]), expert_confidence=0.9),
        "conservative",
        strategy(),
        horizon=40,
        expert_rng=np.random.default_rng([1, 0, 1]),
        combine_answers=True,
        stream=stream,
        auditor=auditor,
    )
    assert outcome.n_queries > 0
    assert not offered
    assert (outcome.n_audits, outcome.audit_cost) == (0, 0.0)
    assert outcome.timesteps == outcome.n_queries + outcome.n_executions
    with pytest.raises(RuntimeError):
        stream.audit()


# V2. Eligibility, order, once per record, audit cap.
def test_v2_records_become_eligible_after_their_task() -> None:
    """Answers are auditable from the next task on, most recent first, once."""
    stream = TaskStream([1.0, 1.0, 1.0], audit_cost=AUDIT_COST, max_audits_per_task=1)
    graph = chain_graph()
    stream.start_task(graph)
    ask(graph, "A")
    ask(graph, "B")
    assert [r.record_id for r in stream.view(2, 40).records] == [0, 1]
    assert not stream.can_audit()
    stream.end_task()

    stream.start_task(chain_graph())
    assert [r.record_id for r in stream.eligible_records()] == [0, 1]
    assert stream.audit().record.record_id == 1
    assert not stream.can_audit()  # cap of one audit per task
    stream.end_task()

    stream.start_task(chain_graph())
    assert stream.audit().record.record_id == 0
    assert not stream.can_audit()  # every record audited once
    stream.end_task()


# V3. Upstream correction, combined answers (main mechanism).
def test_v3_upstream_correction_with_combined_answers() -> None:
    """A -> B: B's answer counts only while B's inputs match its saved ones."""
    graph = chain_graph(assumed=0.9)
    graph.expert_true_accuracy = 0.9
    graph.reset_expert_value_rng(scripted_rng([RIGHT, RIGHT, WRONG]))
    policy = ModularPolicy(
        graph, ScriptedStrategy(["B", "A", "A"]), combine_answers=True
    )
    assert outputs(policy) == {
        "A": (False, 0.1),
        "B": (False, 1.0),
        "action": (False, 1.0),
    }
    policy.get_action(True)  # B, given A = False: False (right for its inputs)
    assert outputs(policy)["B"] == (False, 0.9)
    policy.get_action(True)  # A: True (right); B's inputs change
    assert outputs(policy) == {
        "A": (True, 0.9),
        "B": (True, 1.0),
        "action": (True, 1.0),
    }
    assert policy.expert_answer_history is not None
    assert policy.expert_answer_history["B"] == [((("A", False),), False)]
    policy.get_action(True)  # A: False (wrong); a tie keeps the latest answer
    assert outputs(policy) == {
        "A": (False, 0.5),
        "B": (False, 0.9),
        "action": (False, 1.0),
    }


# V4. Upstream correction, original mechanism (B0's source protocol).
@pytest.mark.parametrize(
    "combine, expected_b",
    [(True, (False, 0.9)), (False, (False, 1.0))],
)
def test_v4_asking_upstream_without_changing_it(
    combine: bool, expected_b: tuple[bool, float]
) -> None:
    """A's answer leaves A's value unchanged. Combined answers keep B's
    answer; the original mechanism drops it because A was asked."""
    graph = chain_graph(assumed=0.9)
    graph.expert_true_accuracy = 0.9
    graph.reset_expert_value_rng(scripted_rng([RIGHT, WRONG]))
    policy = ModularPolicy(graph, ScriptedStrategy(["B", "A"]), combine_answers=combine)
    policy.get_action(True)  # B: False (right for A = False)
    policy.get_action(True)  # A: False (wrong), same as A's own value
    assert outputs(policy)["A"] == (False, 0.9)
    assert outputs(policy)["B"] == expected_b


def test_v4_original_mechanism_forgets_a_module_asked_twice() -> None:
    """Original mechanism: after a module is asked a second time, its answers
    are dropped from the next step on, even when both were right."""
    graph = chain_graph(assumed=0.9)
    graph.expert_true_accuracy = 0.9
    graph.reset_expert_value_rng(scripted_rng([RIGHT, RIGHT]))
    policy = ModularPolicy(graph, ScriptedStrategy(["A", "A"]))
    policy.get_action(True)
    assert outputs(policy)["A"] == (True, 0.9)
    action, *_ = policy.get_action(True)
    assert action is True  # this step still uses the answer
    assert outputs(policy)["A"] == (False, 0.1)

    graph = chain_graph(assumed=0.9)
    graph.expert_true_accuracy = 0.9
    graph.reset_expert_value_rng(scripted_rng([RIGHT, RIGHT]))
    policy = ModularPolicy(graph, ScriptedStrategy(["A", "A"]), combine_answers=True)
    policy.get_action(True)
    policy.get_action(True)
    assert outputs(policy)["A"] == (True, round(0.81 / 0.82, 6))


# V5. Audit of a superseded record.
def test_v5_label_is_for_the_saved_inputs() -> None:
    """B's wrong answer True, given A = False, audits as wrong although True
    is B's value in the solved task; A's later correction does not matter."""
    stream = TaskStream([0.9, 0.9], audit_cost=AUDIT_COST)
    graph = chain_graph()
    stream.start_task(graph)
    graph.reset_expert_value_rng(scripted_rng([WRONG, RIGHT]))
    history: dict[str, list[tuple[Any, Any]]] = {}
    ask(graph, "B", history)  # True, given A = False: wrong
    ask(graph, "A", history)  # True: right; B's answer no longer applies
    stream.end_task()

    stream.start_task(chain_graph())
    audits = [stream.audit(), stream.audit()]
    stream.end_task()
    assert [(r.record.module, r.correct) for r in audits] == [("A", True), ("B", False)]
    assert audits[1].record.inputs == (("A", False),)
    assert audits[1].record.answer is True


# V6. Delayed audit: the label was fixed when the answer was given.
def test_v6_delayed_audit_reports_the_old_regime() -> None:
    """Right answers from a reliable task stay right when audited after
    reliability has dropped; each audit carries its acquisition task."""
    stream = TaskStream(abrupt_change(1.0, 0.0, 1, 4), audit_cost=AUDIT_COST)
    for task in range(3):
        graph = chain_graph()
        stream.start_task(graph)
        graph.reset_expert_value_rng(np.random.default_rng(task))
        ask(graph, "A")
        stream.end_task()

    stream.start_task(chain_graph())
    audits = [stream.audit() for _ in range(3)]
    stream.end_task()
    assert [(r.record.task, r.correct) for r in audits] == [
        (2, False),
        (1, False),
        (0, True),
    ]
    assert {r.task for r in audits} == {3}
    assert [r.reliability for r in stream.evaluator_records()] == [1.0, 0.0, 0.0]


# V7. Timeout and costs.
def test_v7_timeout_during_queries() -> None:
    """The cap reached by a query: query cost plus the penalty."""
    outcome = run_task(
        chain_graph(),
        "balanced",
        ScriptedStrategy(["A"]),
        horizon=1,
        expert_rng=np.random.default_rng(0),
    )
    assert (outcome.timed_out, outcome.n_executions) == (True, 0)
    assert outcome.cost(PENALTY) == pytest.approx(QUERY_COST + PENALTY)


def test_v7_timeout_after_a_failed_execution() -> None:
    """The cap reached by a failed execution: both are charged (D17)."""
    outcome = run_task(
        chain_graph(),
        "greedy",
        ScriptedStrategy([]),
        horizon=1,
        expert_rng=np.random.default_rng(0),
    )
    assert outcome.decisions == ("E",)
    assert outcome.timed_out
    assert outcome.cost(PENALTY) == pytest.approx(1.0 + PENALTY)


def test_v7_audits_use_the_step_cap() -> None:
    """Audits cost money and steps: an auditor can run a task out of steps."""
    stream = TaskStream([1.0, 1.0], audit_cost=AUDIT_COST)
    graph = chain_graph()
    stream.start_task(graph)
    for module in ("A", "B", "action"):
        ask(graph, module)
    stream.end_task()

    outcome = run_task(
        chain_graph(),
        "balanced",
        ScriptedStrategy(["A"]),
        horizon=2,
        expert_rng=np.random.default_rng(0),
        stream=stream,
        auditor=lambda view: True,
    )
    assert outcome.decisions == ("A:2", "A:1")
    assert outcome.timed_out
    assert outcome.cost(PENALTY) == pytest.approx(2 * AUDIT_COST + PENALTY)


def test_v7_success_has_no_penalty() -> None:
    """A task solved within the cap pays only its queries and failures."""
    graph = chain_graph()
    graph.expert_true_accuracy = 1.0
    outcome = run_task(
        graph,
        "balanced",
        ScriptedStrategy(["A"]),
        horizon=40,
        expert_rng=np.random.default_rng(0),
    )
    assert outcome.decisions == ("Q:A", "E")
    assert outcome.success
    assert outcome.cost(PENALTY) == pytest.approx(QUERY_COST)


# V8. Policies cannot see the reliability or when it changes.
def _draws_outside(low: float, high: float, seed: list[int]) -> list[float]:
    """Noise draws that never fall in [low, high), so that every accuracy
    in [low, high] gives the same right and wrong answers."""
    draws = np.random.default_rng(seed).uniform(size=500)
    return [float(u - low) if low <= u < high else float(u) for u in draws]


def _run_stream(schedule: Sequence[float]) -> tuple[list[TaskOutcome], TaskStream]:
    stream = TaskStream(schedule, audit_cost=AUDIT_COST, max_audits_per_task=1)
    outcomes = []
    for task in range(len(schedule)):
        outcomes.append(
            run_task(
                make_task_graph(
                    np.random.default_rng([11, task]), expert_confidence=0.8
                ),
                "conservative",
                strategy(),
                horizon=40,
                expert_rng=scripted_rng(_draws_outside(0.6, 0.9, [11, task, 1])),
                combine_answers=True,
                stream=stream,
                auditor=lambda view: True,
            )
        )
    return outcomes, stream


def test_v8_decisions_do_not_depend_on_hidden_reliability() -> None:
    """Same answers under four hidden schedules (levels and change times
    differ): the same decisions, records and audit results."""
    schedules = [
        (0.9,) * 4,
        abrupt_change(0.9, 0.6, 1, 4),
        abrupt_change(0.9, 0.6, 3, 4),
        linear_drift(0.9, 0.6, 0, 3, 4),
    ]
    runs = [_run_stream(schedule) for schedule in schedules]
    reference_outcomes, reference_stream = runs[0]
    reference_view = reference_stream.view(0, 40)
    assert any(not r.correct for r in reference_stream.evaluator_records())
    assert reference_view.audits
    for (outcomes, stream), schedule in zip(runs, schedules):
        assert stream.evaluator_schedule() == tuple(schedule)
        assert outcomes == reference_outcomes
        assert stream.view(0, 40) == reference_view


# V9. Policies cannot see correctness before an audit.
def test_v9_labels_visible_only_after_audit() -> None:
    """Records carry no correctness; a view shows labels of audited records
    only."""
    assert {f.name for f in fields(AnswerRecord)} == {
        "record_id",
        "task",
        "module",
        "inputs",
        "answer",
    }
    assert {f.name for f in fields(StreamView)} == {
        "task",
        "steps_used",
        "horizon",
        "records",
        "audits",
        "can_audit",
    }
    stream = TaskStream([0.0, 0.0], audit_cost=AUDIT_COST)
    graph = chain_graph()
    stream.start_task(graph)
    ask(graph, "A")
    ask(graph, "B")
    stream.end_task()
    stream.start_task(chain_graph())
    assert not stream.view(0, 40).audits
    result = stream.audit()
    assert stream.view(1, 40).audits == (result,)
    assert isinstance(result, AuditResult) and result.correct is False
    stream.end_task()


# V10. The simulated human is right at the scheduled rate.
def test_v10_answers_are_right_at_the_scheduled_rate() -> None:
    """2000 answers per regime: the share of right answers is within 0.03
    of the reliability in force."""
    schedule = abrupt_change(0.9, 0.6, 1, 2)
    stream = TaskStream(schedule, audit_cost=AUDIT_COST)
    for task in range(2):
        graph = chain_graph()
        stream.start_task(graph)
        graph.reset_expert_value_rng(np.random.default_rng([5, task]))
        for _ in range(2000):
            ask(graph, "A")
        stream.end_task()
    records = stream.evaluator_records()
    for task, reliability in enumerate(schedule):
        right = [r.correct for r in records if r.record.task == task]
        assert len(right) == 2000
        assert abs(float(np.mean(right)) - reliability) < 0.03


# V11. A stream records but does not change the task.
def test_v11_stream_without_auditor_changes_nothing() -> None:
    """Same graphs and noise with and without a stream give the same
    outcomes; every paid query is one record, the ground-truth pass none."""
    stream = TaskStream((0.7,) * 3, audit_cost=AUDIT_COST)
    with_stream = []
    for task in range(3):
        graph = make_task_graph(np.random.default_rng([3, task]), expert_confidence=0.8)
        graph.expert_true_accuracy = 0.7
        without = run_task(
            graph,
            "conservative",
            strategy(),
            horizon=40,
            expert_rng=np.random.default_rng([3, task, 1]),
            combine_answers=True,
        )
        graph = make_task_graph(np.random.default_rng([3, task]), expert_confidence=0.8)
        with_stream.append(
            run_task(
                graph,
                "conservative",
                strategy(),
                horizon=40,
                expert_rng=np.random.default_rng([3, task, 1]),
                combine_answers=True,
                stream=stream,
            )
        )
        assert with_stream[-1] == without
    assert len(stream.evaluator_records()) == sum(o.n_queries for o in with_stream)


# V12. Task success probability from module confidences.
def test_v12_success_probability_and_cancelling_errors() -> None:
    """The estimate is the product of confidences. Two errors can cancel:
    a wrong answer about B makes the action right while the estimate is
    0.09."""
    graph = chain_graph(assumed=0.9)
    graph.expert_true_accuracy = 0.9
    graph.reset_expert_value_rng(scripted_rng([WRONG]))
    policy = ModularPolicy(graph, ScriptedStrategy(["B"]), combine_answers=True)
    name_to_module = graph.get_module_str_to_module()
    modules = {"A", "B", "action"}

    _, _, confidences = policy.forward_pass_only(True)
    assert 1 - task_cost_proxy(
        confidences, name_to_module, modules, set()
    ) == pytest.approx(0.1)

    action, *_ = policy.get_action(True)  # B: True, given A = False (wrong)
    _, _, confidences = policy.forward_pass_only(True)
    assert action is True
    assert 1 - task_cost_proxy(
        confidences, name_to_module, modules, set()
    ) == pytest.approx(0.1 * 0.9 * 1.0)
