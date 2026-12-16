"""Run single recovery tasks outside of run_experiment.py.

``run_task`` repeats the per-trial loop of ``experiments/run_experiment.py``
for one module selector and one querying algorithm ("variant"), and also
records the decision sequence. ``tests/test_task_runner.py`` checks that it
gives the same results as ``run_experiment``.

Task streams, pilots and later experiments build on this module, so that the
expert's true accuracy can differ from the confidence the policy assumes
(``ModuleGraph.expert_true_accuracy``) and can change between tasks. With a
``TaskStream`` (``experiments/task_stream.py``), a task also records every
answer and may audit answers from earlier tasks (step 02 rules,
``docs/simulator_rules/README.md``).
"""

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from experiments.rollout_state import (
    AUDIT,
    EXECUTE,
    AuditPlanner,
    Controller,
    GraphView,
    PlanningView,
)
from experiments.run_experiment import (
    ConservativeTerminationCondition,
    DummyTerminationCondition,
    TerminationCondition,
)
from experiments.task_stream import StreamView, TaskStream
from modular_query.modular_policy import ModularPolicy
from modular_query.module_graph import ModuleGraph
from modular_query.module_utils import generate_random_module_graph
from modular_query.modules import Module, StateModule
from modular_query.query_strategies.base import QueryStrategy

VARIANTS = ("greedy", "balanced", "conservative", "balanced-2", "query-all")

# Display names used in the paper.
VARIANT_NAMES = {
    "greedy": "Execute-First",
    "balanced": "Query-Then-Execute",
    "conservative": "Query-Until-Confident",
    "balanced-2": "Query-Until-Confident-Workload-Aware",
    "query-all": "Query-For-All",
}


# Main value of the penalty for a task that reaches the step cap without
# success (D17 in docs/DECISIONS.md); the pilots used the same value.
TIMEOUT_PENALTY = 10.0


@dataclass(frozen=True)
class TaskOutcome:
    """What happened in one task.

    decisions lists the actions in order: "Q:<module>" for a paid query,
    "A:<record id>" for an audit and "E" for an execution. task_cost is the
    cost of the executions (failure cost).
    """

    success: bool
    n_queries: int
    query_cost: float
    n_executions: int
    task_cost: float
    timesteps: int
    decisions: tuple[str, ...]
    n_audits: int = 0
    audit_cost: float = 0.0

    @property
    def failed_executions(self) -> int:
        """Executions that did not complete the task."""
        return self.n_executions - int(self.success)

    @property
    def timed_out(self) -> bool:
        """Whether the task reached the step cap without success.

        A task ends only at success or at the cap.
        """
        return not self.success

    @property
    def total_cost(self) -> float:
        """Failure cost plus query and audit cost, without a timeout penalty."""
        return self.task_cost + self.query_cost + self.audit_cost

    def cost(self, timeout_penalty: float) -> float:
        """The task's cost in the objective: every failed execution, query
        and audit, plus timeout_penalty if the task timed out.

        The penalty is added to the cost of the failed executions, also
        when the last step was one (D17).
        """
        return self.total_cost + timeout_penalty * float(self.timed_out)


def make_task_graph(
    rng: np.random.Generator,
    num_modules: int = 10,
    num_failures: int = 3,
    module_confidences: tuple[float, float] = (1.0, 0.1),
    query_cost: float = 0.32,
    expert_confidence: float = 1.0,
    edge_probability: float = 0.3,
) -> ModuleGraph:
    """Generate an all-AND task graph as run_experiment.py does.

    module_confidences is (correct, incorrect) module confidence. Query
    costs are equal for all modules (no query-cost noise).
    """
    return generate_random_module_graph(
        num_modules=num_modules,
        edge_probability=edge_probability,
        query_cost=query_cost,
        rng=rng,
        num_incorrect_modules=num_failures,
        correct_module_confidence=module_confidences[0],
        incorrect_module_confidence=module_confidences[1],
        redundancy="AND",
        expert_query_confidence=expert_confidence,
        query_cost_noise_width_fraction=0.0,
    )


def _termination_conditions(
    variant: str,
) -> tuple[TerminationCondition, TerminationCondition]:
    """Loop and pre-query termination conditions, as in run_experiment."""
    if variant not in VARIANTS:
        raise ValueError(f"Invalid variant: {variant}")
    if variant == "conservative":
        return ConservativeTerminationCondition(thresh=0.5), DummyTerminationCondition()
    return DummyTerminationCondition(), DummyTerminationCondition()


def run_task(
    module_graph: ModuleGraph,
    variant: str,
    strategy: QueryStrategy,
    horizon: int,
    expert_rng: np.random.Generator,
    correct_answer_cost: float = 0.0,
    incorrect_answer_cost: float = 1.0,
    state: bool = True,
    combine_answers: bool = False,
    skip_unworthy_queries: bool = False,
    stream: TaskStream | None = None,
    auditor: Callable[[StreamView], bool] | None = None,
    belief: Callable[[StreamView], float] | None = None,
    controller: Controller | None = None,
    timeout_penalty: float = TIMEOUT_PENALTY,
    audit_planner: AuditPlanner | None = None,
) -> TaskOutcome:
    """Run one task until success or until the horizon is reached.

    The policy assumes module_graph.expert_query_confidence for expert
    answers; answers are correct with module_graph.expert_true_accuracy.
    All modules are treated as AND gates, as in the all-AND graphs.
    combine_answers and skip_unworthy_queries are passed to ModularPolicy;
    both are off by default, as in the original code.

    With a stream, the task is the stream's next task: the stream sets the
    expert's true accuracy and records every answer. Before each decision,
    auditor (if given) sees the StreamView and says whether to audit;
    each audit costs stream.audit_cost and one step. Audits happen only
    while Audit is available.

    belief (if given) sets the reliability the policy assumes: before each
    decision, after any audits, module_graph.expert_query_confidence is
    set to belief(view). B1 and B2 (experiments/baselines.py) use it; B0
    keeps the graph's fixed value.

    A controller (B3) takes every decision of the task. An audit_planner
    (the fallback, D38) takes only the audit decisions: it replaces the
    auditor, sees the same PlanningView a controller sees, and the variant
    makes every query and execution exactly as for B0-B2.
    """
    if controller is not None and (
        stream is None or auditor is not None or not combine_answers
    ):
        raise ValueError(
            "A controller needs a stream, combined answers and sole control of auditing."
        )
    if audit_planner is not None and (
        stream is None
        or auditor is not None
        or controller is not None
        or not combine_answers
    ):
        raise ValueError(
            "An audit planner needs a stream, combined answers and sole control"
            " of auditing."
        )
    planned = controller is not None or audit_planner is not None
    if planned and stream is not None and stream.selection != "uniform":
        raise ValueError("The rollout controller requires uniform audit selection.")
    if auditor is not None and stream is None:
        raise ValueError("An auditor needs a stream.")
    if belief is not None and stream is None:
        raise ValueError("A belief needs a stream.")
    loop_termination, pre_query_termination = _termination_conditions(variant)

    # Ground truth: every module answered correctly by the expert.
    assert isinstance(module_graph.root, StateModule)
    module_graph.root.set_state(state)
    queryable = {m.get_name() for m in module_graph.get_modules()} - {"state"}
    values, _, _ = module_graph.compute_values(
        expert_query_module_names=queryable,
        expert_values_cache={},
        disable_expert_noise=True,
    )
    ground_truth = values[module_graph.leaf]
    name_to_module = {m.get_name(): m for m in module_graph.get_modules()}

    strategy.reset()
    strategy.and_modules = set(queryable)
    module_graph.reset_expert_value_rng(expert_rng)
    policy = ModularPolicy(
        module_graph=module_graph,
        query_strategy=strategy,
        verbose=False,
        variant=variant,
        combine_answers=combine_answers,
        skip_unworthy_queries=skip_unworthy_queries,
    )

    query_cost = 0.0
    task_cost = 0.0
    audit_cost = 0.0
    n_queries = 0
    n_executions = 0
    n_audits = 0
    timesteps = 0
    correct = False
    decisions: list[str] = []
    # Whether an execution failed after the last query (PlanningView).
    failed_since_query = False
    # The outputs at each failed execution, for a planner (PlanningView).
    failed_outputs: list[tuple[bool, ...]] = []
    graph_view: GraphView | None = None

    def public_outputs(outputs: dict[Module, Any]) -> tuple[bool, ...]:
        return tuple(bool(outputs[m]) for m in module_graph.topo_order)

    def execute(action: object) -> None:
        nonlocal correct, timesteps, n_executions, task_cost, failed_since_query
        correct = action == ground_truth
        timesteps += 1
        n_executions += 1
        task_cost += correct_answer_cost if correct else incorrect_answer_cost
        failed_since_query = not correct
        decisions.append("E")
        if planned and not correct:
            # The executed action came from these outputs; no expert call.
            _, outputs, _ = policy.forward_pass_only(state)
            failed_outputs.append(public_outputs(outputs))

    def record_query(cost: float, queried: bool, module: Module | None) -> None:
        nonlocal query_cost, n_queries, timesteps, failed_since_query
        query_cost += cost
        if queried:
            assert module is not None
            n_queries += 1
            timesteps += 1
            failed_since_query = False
            decisions.append(f"Q:{module.get_name()}")

    def audit() -> None:
        nonlocal audit_cost, n_audits, timesteps
        assert stream is not None
        result = stream.audit()
        audit_cost += stream.audit_cost
        n_audits += 1
        timesteps += 1
        decisions.append(f"A:{result.record.record_id}")

    def planning_view(view: StreamView, outputs: dict[Module, Any]) -> PlanningView:
        """What a controller or audit planner sees (no hidden fields)."""
        nonlocal graph_view
        assert stream is not None
        if graph_view is None:
            graph_view = GraphView.observe(module_graph)
        return PlanningView(
            graph_view,
            public_outputs(outputs),
            view,
            stream.num_tasks - view.task - 1,
            stream.audit_cost,
            stream.recent_tasks,
            stream.max_audits_per_task,
            timeout_penalty,
            failed_since_query,
            tuple(failed_outputs),
        )

    def wants_audit() -> bool:
        assert stream is not None
        view = stream.view(timesteps, horizon)
        if auditor is not None:
            return auditor(view)
        assert audit_planner is not None
        # Module values do not depend on the assumed reliability, so the
        # belief is set only after the audits, as for B0-B2.
        _, outputs, _ = policy.forward_pass_only(state)
        return audit_planner(planning_view(view, outputs))

    def offer_audits() -> None:
        """A decision step: audit while the auditor (or audit planner) wants
        to and can, then set the assumed reliability from the belief."""
        if stream is None:
            return
        while (
            (auditor is not None or audit_planner is not None)
            and timesteps < horizon
            and stream.can_audit()
            and wants_audit()
        ):
            audit()
        if belief is not None:
            module_graph.expert_query_confidence = belief(
                stream.view(timesteps, horizon)
            )

    def planned_task() -> None:
        assert controller is not None and stream is not None
        while timesteps < horizon and not correct:
            view = stream.view(timesteps, horizon)
            if belief is not None:
                module_graph.expert_query_confidence = belief(view)
            action, outputs, _ = policy.forward_pass_only(state)
            observation = planning_view(view, outputs)
            chosen = controller(observation)
            names = observation.graph.names
            if chosen == AUDIT:
                audit()
            elif chosen == EXECUTE:
                execute(action)
            elif (
                chosen.kind == "query"
                and chosen.module is not None
                and 0 < chosen.module < len(names)
            ):
                name = names[chosen.module]
                _, _, cost = module_graph.compute_values(
                    {name},
                    policy.expert_values_cache,
                    expert_answer_history=policy.expert_answer_history,
                )
                record_query(cost, True, name_to_module[name])
            else:
                raise ValueError(f"Unavailable controller action: {chosen}")

    # The stream starts recording after the noise-free ground-truth pass.
    if stream is not None:
        stream.start_task(module_graph)
    try:
        if controller is not None:
            planned_task()
        elif variant == "greedy":
            offer_audits()
            if timesteps < horizon:
                action, _, _ = policy.forward_pass_only(state)
                execute(action)

        while controller is None and timesteps < horizon and not correct:
            offer_audits()
            if timesteps >= horizon:
                break
            action, cost, queried, module, pre_conf, post_conf, _ = policy.get_action(
                state=state
            )
            record_query(cost, queried, module)
            if timesteps >= horizon:
                break

            if variant in ("conservative", "balanced-2", "query-all"):
                while (
                    queried
                    and module is not None
                    and not loop_termination.evaluate(
                        new_confidences=post_conf,
                        old_confidences=pre_conf,
                        queried_module=module,
                        current_query_cost=cost,
                        and_modules=strategy.and_modules,
                        or_modules=strategy.or_modules,
                        module_name_to_module=name_to_module,
                    )
                ):
                    offer_audits()
                    if timesteps >= horizon:
                        break
                    action, cost, queried, module, pre_conf, post_conf, _ = (
                        policy.get_action(state=state)
                    )
                    if (
                        queried
                        and module is not None
                        and pre_query_termination.evaluate(
                            new_confidences=post_conf,
                            old_confidences=pre_conf,
                            queried_module=module,
                            current_query_cost=cost,
                            and_modules=strategy.and_modules,
                            or_modules=strategy.or_modules,
                            module_name_to_module=name_to_module,
                        )
                    ):
                        break
                    record_query(cost, queried, module)
                    if timesteps >= horizon:
                        break

            if timesteps >= horizon:
                break
            execute(action)
    finally:
        if stream is not None:
            stream.end_task()

    return TaskOutcome(
        success=bool(correct),
        n_queries=n_queries,
        query_cost=query_cost,
        n_executions=n_executions,
        task_cost=task_cost,
        timesteps=timesteps,
        decisions=tuple(decisions),
        n_audits=n_audits,
        audit_cost=audit_cost,
    )
