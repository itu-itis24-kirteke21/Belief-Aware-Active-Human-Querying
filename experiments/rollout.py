"""Bounded, cost-aware rollouts for Boolean modular recovery."""

from dataclasses import dataclass, field, replace
from math import prod
from typing import Literal, Sequence, get_args

import numpy as np

from experiments.baselines import BetaBelief, FixedAuditSchedule
from experiments.rollout_state import AUDIT, EXECUTE, Action, GraphView, PlanningView
from experiments.task_stream import AnswerRecord, AuditResult, StreamView
from modular_query.module_graph import combine_expert_answers

# "audit-only" is the fallback (D38): the planner decides only when to audit.
AuditMode = Literal["adaptive", "fixed", "none", "audit-only"]
# The plug-in rules the fallback can simulate (task_runner.VARIANTS).
PlugInRule = Literal["conservative", "balanced-2"]
Context = tuple[int, tuple[tuple[str, bool], ...]]

# Query-Until-Confident executes once 1 - prod(c) is below this
# (ConservativeTerminationCondition(thresh=0.5) in task_runner).
QUC_THRESHOLD = 0.5


@dataclass(frozen=True)
class RolloutSettings:
    samples: int = 16
    tasks: int = 2
    steps_per_task: int = 8
    query_candidates: int = 3
    belief_mode: Literal["sample", "mean"] = "sample"

    def __post_init__(self) -> None:
        if (
            min(self.samples, self.tasks, self.steps_per_task, self.query_candidates)
            < 1
        ):
            raise ValueError("Rollout budgets must be positive.")


def audit_pool(view: StreamView, recent_tasks: int) -> tuple[AnswerRecord, ...]:
    """Exactly the public counterpart of D28's uniform record pool."""
    audited = {audit.record.record_id for audit in view.audits}
    return tuple(
        record
        for record in view.records
        if view.task - recent_tasks <= record.task < view.task
        and record.record_id not in audited
    )


def _combine(answers: list[bool], reliability: float) -> tuple[bool, float]:
    value, confidence = combine_expert_answers(answers, max(0.5, reliability))
    return bool(value), confidence


def _target_given(answers: list[bool], reliability: float, uniform: float) -> bool:
    """The hidden correct bit given answers about it, at fixed reliability,
    for a uniform draw in [0, 1)."""
    if reliability < 0.5:
        answers = [not answer for answer in answers]
    bit, confidence = _combine(answers, max(reliability, 1 - reliability))
    return bit if uniform < confidence else not bit


def _draw_target(
    answers: list[bool], reliability: float, random: np.random.Generator
) -> bool:
    """Draw a hidden correct bit given answers about it, at fixed reliability."""
    return _target_given(answers, reliability, random.random())


_MASK = 2**64 - 1


def _mix(value: int) -> int:
    """SplitMix64's finalizer: a fast 64-bit hash, stable across runs."""
    value = (value + 0x9E3779B97F4A7C15) & _MASK
    value = ((value ^ (value >> 30)) * 0xBF58476D1CE4E5B9) & _MASK
    value = ((value ^ (value >> 27)) * 0x94D049BB133111EB) & _MASK
    return value ^ (value >> 31)


def _keyed_uniform(seed: int, *parts: int) -> float:
    """A uniform draw in [0, 1) fixed by seed and parts, in any draw order."""
    value = seed
    for part in parts:
        value = _mix(value ^ part)
    return (value >> 11) / 2**53


Snapshot = tuple[int, str, tuple[tuple[str, object], ...]]


def _snapshot(record: AnswerRecord) -> Snapshot:
    return (record.task, record.module, record.inputs)


def _snapshot_target(
    key: Snapshot, view: StreamView, reliability: float, random: np.random.Generator
) -> bool:
    """One hidden correct value for every past answer at one input snapshot (D36).

    A real audit of any answer at the snapshot fixes the value. Otherwise it
    is drawn given all answers there, so answers that disagree can never both
    be right.
    """
    for audit in view.audits:
        if _snapshot(audit.record) == key:
            return bool(audit.record.answer) == audit.correct
    answers = [bool(r.answer) for r in view.records if _snapshot(r) == key]
    return _draw_target(answers, reliability, random)


@dataclass
class _World:
    """One sampled task. Opaque bits are consistent for each exact input tuple.

    With keyed set (the fallback), every draw is fixed by the snapshot it is
    about, not by the order of draws: two branches with the same seed see
    the same world even after their decisions differ.
    """

    graph: GraphView
    root: bool
    random: np.random.Generator
    reliability: float
    answers: dict[Context, list[bool]] = field(default_factory=dict)
    raw: dict[Context, bool] = field(default_factory=dict)
    targets: dict[Context, bool] = field(default_factory=dict)
    keyed: int | None = None

    def _uniform(self, key: Context, purpose: int, index: int = 0) -> float:
        """A uniform draw for one purpose (0: hidden value, 1: robot error,
        2: the index-th answer's correctness) at one snapshot."""
        if self.keyed is None:
            return float(self.random.random())
        inputs = 0
        for _, value in key[1]:
            inputs = 2 * inputs + int(value)
        return _keyed_uniform(self.keyed, key[0], inputs, purpose, index)

    def context(self, node: int, outputs: list[bool] | tuple[bool, ...]) -> Context:
        return (
            node,
            tuple(
                sorted(
                    (self.graph.names[p], outputs[p]) for p in self.graph.parents[node]
                )
            ),
        )

    @classmethod
    def from_observation(
        cls, observation: PlanningView, reliability: float, random: np.random.Generator
    ) -> "_World":
        graph, outputs = observation.graph, observation.outputs
        world = cls(graph, outputs[0], random, reliability)
        for record in observation.stream.records:
            if record.task == observation.stream.task:
                key = world.record_key(record)
                world.answers.setdefault(key, []).append(bool(record.answer))
        for node in range(1, len(outputs)):
            key = world.context(node, outputs)
            if key not in world.answers:
                world.raw[key] = outputs[node]
        return world

    def record_key(self, record: AnswerRecord) -> Context:
        """The context of an answer recorded in this task's graph."""
        return (
            self.graph.names.index(record.module),
            tuple((name, bool(value)) for name, value in record.inputs),
        )

    def target(self, key: Context) -> bool:
        if key not in self.targets:
            if key in self.answers:
                # Model the local bit conditional on human observations at
                # fixed rho. These observations do not update the Beta belief.
                # A query draws it before adding its answer, so it is always
                # conditioned on the real answers only.
                self.targets[key] = _target_given(
                    self.answers[key], self.reliability, self._uniform(key, 0)
                )
                return self.targets[key]
            if key in self.raw:
                bit, confidence = self.raw[key], self.graph.confidence[key[0]]
            else:
                bit, confidence = True, 0.5
            self.targets[key] = bit if self._uniform(key, 0) < confidence else not bit
        return self.targets[key]

    def robot_bit(self, key: Context) -> bool:
        if key not in self.raw:
            target = self.target(key)
            self.raw[key] = target ^ bool(
                self._uniform(key, 1) >= self.graph.confidence[key[0]]
            )
        return self.raw[key]

    def forward(self, estimate: float) -> tuple[list[bool], list[float], list[Context]]:
        outputs, confidence, contexts = [self.root], [1.0], []
        for node in range(1, len(self.graph.names)):
            key = self.context(node, outputs)
            answers = self.answers.get(key)
            if answers:
                bit, quality = _combine(answers, estimate)
            else:
                bit, quality = self.robot_bit(key), self.graph.confidence[node]
            outputs.append(bit)
            confidence.append(quality)
            contexts.append(key)
        return outputs, confidence, contexts

    def query(self, key: Context) -> tuple[bool, bool]:
        target = self.target(key)
        index = len(self.answers.get(key, ()))
        right = bool(self._uniform(key, 2, index) < self.reliability)
        answer = target if right else not target
        self.answers.setdefault(key, []).append(answer)
        return answer, right

    def succeeds(self, outputs: list[bool], keys: list[Context]) -> bool:
        # Conservative all-correct event (D18). No true action or gate code.
        return all(
            outputs[node] == self.target(key) for node, key in enumerate(keys, 1)
        )


def _reference(
    graph: GraphView,
    confidence: list[float],
    reliability: float,
    left: int,
    failed_since_query: bool,
    timeout_penalty: float,
) -> tuple[Action, tuple[Action, ...], float]:
    """Rank queries by a priced one-step product-of-confidences approximation."""
    if left == 1:
        return EXECUTE, (), (1 - prod(confidence)) * (1 + timeout_penalty)
    loss = 1 + timeout_penalty / left
    execute_cost = loss * (1 if failed_since_query else 1 - prod(confidence))
    # Prefix/suffix products also work when some module confidences are zero.
    suffix = [1.0] * (len(confidence) + 1)
    for node in range(len(confidence) - 1, 0, -1):
        suffix[node] = confidence[node] * suffix[node + 1]
    prefix = 1.0
    options = []
    for node in range(1, len(confidence)):
        quality = max(confidence[node], reliability)
        expected = prefix * quality * suffix[node + 1]
        options.append((graph.query_costs[node] + loss * (1 - expected), node))
        prefix *= confidence[node]
    options.sort()
    queries = tuple(Action("query", node) for _, node in options)
    best_cost, best = options[0]
    return (
        Action("query", best) if best_cost < execute_cost else EXECUTE,
        queries,
        min(best_cost, execute_cost),
    )


def _observed_confidence(observation: PlanningView, reliability: float) -> list[float]:
    graph = observation.graph
    by_input: dict[tuple[str, tuple], list[bool]] = {}
    for record in observation.stream.records:
        if record.task == observation.stream.task:
            by_input.setdefault((record.module, record.inputs), []).append(
                bool(record.answer)
            )
    confidence = list(graph.confidence)
    for node in range(1, len(graph.names)):
        inputs = tuple(
            sorted(
                (graph.names[p], observation.outputs[p]) for p in graph.parents[node]
            )
        )
        found = by_input.get((graph.names[node], inputs))
        if found:
            confidence[node] = _combine(found, reliability)[1]
    return confidence


def graph_query_pick(graph: GraphView, confidence: Sequence[float]) -> int:
    """The module GraphQuery asks about, on an all-AND graph.

    Reproduces GraphQueryStrategy with workload_eps = 1 (protocol's
    _graph_query). For each forced module, its A* path pays, module by
    module in topological order, the cheaper of the autonomous cost 1 - c
    and the query cost q, but must query the forced module. The cheapest
    such path (the first on ties, with the same float sums) is kept, and its
    first query is asked: the forced module, unless an earlier module's
    query is strictly cheaper than 1 - c.
    """
    nodes = range(1, len(confidence))
    autonomous = [1 - c for c in confidence]
    query = graph.query_costs
    best, best_cost = 1, float("inf")
    for forced in nodes:
        cost = 0.0
        for node in nodes:
            cost += (
                query[node] if node == forced else min(autonomous[node], query[node])
            )
        if cost < best_cost:
            best, best_cost = forced, cost
    return next(n for n in nodes if n == best or query[n] < autonomous[n])


def workload_pick(
    graph: GraphView, confidence: Sequence[float], estimate: float
) -> int | None:
    """The module Query-Until-Confident-Workload-Aware asks about, or None.

    ModularPolicy's balanced-2 variant with skip_unworthy_queries (the
    StreamSettings default): GraphQuery proposes a module; if the gain
    estimate - c is below its query cost, the module counts as certain and
    GraphQuery is asked again, until a module is worth its cost (query it)
    or a refused one comes back (execute).
    """
    masked = list(confidence)
    refused: set[int] = set()
    while True:
        node = graph_query_pick(graph, masked)
        if node in refused:
            return None
        if estimate - confidence[node] >= graph.query_costs[node]:
            return node
        refused.add(node)
        masked[node] = 1.0


def confident(confidence: Sequence[float]) -> bool:
    """Query-Until-Confident's stop test after a query: 1 - prod(c) < 0.5."""
    return 1 - prod(confidence[1:]) < QUC_THRESHOLD


def plug_in_action(
    rule: str,
    graph: GraphView,
    confidence: Sequence[float],
    estimate: float,
    query_next: bool,
) -> Action:
    """The plug-in rule's next action, as run_task takes it for B0-B2.

    rule is one of PlugInRule. estimate is the assumed reliability (the
    belief's clipped mean). Query-Until-Confident asks GraphQuery's module
    while query_next, else executes; query_next is true at a round's start
    (a task's start or a failed execution) and after a query whose answer
    left the stop test false. Workload-Aware queries a module worth its
    cost, else executes.
    """
    if rule == "balanced-2":
        node = workload_pick(graph, confidence, estimate)
        return EXECUTE if node is None else Action("query", node)
    if query_next:
        return Action("query", graph_query_pick(graph, confidence))
    return EXECUTE


def fresh_round(observation: PlanningView) -> bool:
    """Whether Query-Until-Confident must query before it may execute: no
    query yet in this task, or an execution failed after the last one."""
    view = observation.stream
    return observation.failed_since_query or not any(
        record.task == view.task for record in view.records
    )


@dataclass
class RolloutPlanner:
    """The planner accepts only a copied, policy-visible observation."""

    belief: BetaBelief
    future_graphs: tuple[GraphView, ...]
    seed: int
    config: RolloutSettings = RolloutSettings()
    audit_mode: AuditMode = "adaptive"
    fixed: FixedAuditSchedule = FixedAuditSchedule(1)
    # The stream's rule (StreamSettings.rule), one of PlugInRule; only
    # "audit-only" uses it.
    rule: str = "conservative"

    def __post_init__(self) -> None:
        if self.rule not in get_args(PlugInRule):
            raise ValueError(f"The fallback cannot simulate the rule {self.rule!r}.")

    def __call__(self, observation: PlanningView) -> Action:
        if self.audit_mode == "audit-only":
            raise ValueError(
                "An audit-only planner is an audit_planner: pass its wants_audit."
            )
        view = observation.stream
        if view.horizon - view.steps_used == 1:
            return EXECUTE
        if self.audit_mode == "fixed" and view.can_audit and self.fixed(view):
            return AUDIT
        scores = self.scores(observation)
        return min(scores, key=scores.__getitem__)

    def wants_audit(self, observation: PlanningView) -> bool:
        """The fallback (D38): whether to audit now.

        run_task asks before each decision of the plug-in rule while Audit
        is available; the rule then takes the decision itself. The planner
        compares auditing now with not auditing, each followed by the
        plug-in rule, and buys the audit only if it is strictly cheaper.
        """
        if self.audit_mode != "audit-only":
            raise ValueError("wants_audit needs audit_mode='audit-only'.")
        view = observation.stream
        if (
            view.horizon - view.steps_used <= 1
            or not view.can_audit
            or not audit_pool(view, observation.audit_recent_tasks)
        ):
            return False
        scores = self.scores(observation)
        audit = scores.pop(AUDIT)
        return audit < min(scores.values())

    def scores(self, observation: PlanningView) -> dict[Action, float]:
        view = observation.stream
        left = view.horizon - view.steps_used
        estimate = self.belief(view)
        confidence = _observed_confidence(observation, estimate)
        if self.audit_mode == "audit-only":
            # One candidate besides Audit: what the plug-in rule does now.
            actions: tuple[Action, ...] = (
                plug_in_action(
                    self.rule,
                    observation.graph,
                    confidence,
                    estimate,
                    fresh_round(observation) or not confident(confidence),
                ),
            )
        else:
            _, queries, fallback = _reference(
                observation.graph,
                confidence,
                estimate,
                left,
                observation.failed_since_query,
                observation.timeout_penalty,
            )
            if not queries:
                return {EXECUTE: fallback}
            actions = (EXECUTE,) + queries[: self.config.query_candidates]
        if (
            view.can_audit
            and self.audit_mode in ("adaptive", "audit-only")
            and audit_pool(view, observation.audit_recent_tasks)
        ):
            actions += (AUDIT,)
        scores = dict.fromkeys(actions, 0.0)
        seed = np.random.SeedSequence([self.seed, view.task, view.steps_used])
        a, b = self.belief.posterior(view)
        future_count = min(self.config.tasks - 1, observation.tasks_left)
        for sample_seed in seed.spawn(self.config.samples):
            draw = np.random.default_rng(sample_seed)
            rho = (
                float(draw.beta(a, b))
                if self.config.belief_mode == "sample"
                else a / (a + b)
            )
            future = (
                tuple(
                    self.future_graphs[i]
                    for i in draw.integers(len(self.future_graphs), size=future_count)
                )
                if future_count
                else ()
            )
            branch_seed = int(draw.integers(2**63))
            for action in actions:
                scores[action] += self._trajectory(
                    observation, action, rho, future, np.random.default_rng(branch_seed)
                )
        return {action: value / self.config.samples for action, value in scores.items()}

    def _old_label(
        self,
        record: AnswerRecord,
        view: StreamView,
        rho: float,
        random: np.random.Generator,
        by_task: dict[int, float],
        targets: dict[Snapshot, bool] | None = None,
    ) -> bool:
        """Whether a past-task answer was right, in one sampled future.

        The reliability is drawn once per task. All answers at one input
        snapshot share one hidden correct value, cached in `targets` (D36).
        """
        if record.task not in by_task:
            # Stationary joint draw, or a local acquisition-time predictive
            # belief for drift. Only labels already known are eligible.
            if self.belief.window is None:
                by_task[record.task] = rho
            else:
                acquisition_view = replace(
                    view,
                    task=record.task + 1,
                    audits=tuple(
                        a for a in view.audits if a.record.task <= record.task
                    ),
                )
                a, b = self.belief.posterior(acquisition_view)
                by_task[record.task] = (
                    float(random.beta(a, b))
                    if self.config.belief_mode == "sample"
                    else a / (a + b)
                )
        cache = {} if targets is None else targets
        key = _snapshot(record)
        if key not in cache:
            cache[key] = _snapshot_target(key, view, by_task[record.task], random)
        return bool(record.answer) == cache[key]

    def _hidden_label(
        self,
        record: AnswerRecord,
        start: StreamView,
        current: _World,
        rho: float,
        random: np.random.Generator,
        memo: tuple[dict[int, float], dict[Snapshot, bool]],
    ) -> bool:
        """Simulated audit label of a real answer the planner cannot see.

        An answer from the current task is judged against the sampled current
        world, whose outcome the rollout already simulated; older answers use
        their snapshot's hidden value (D36).
        """
        if record.task == start.task:
            return bool(record.answer) == current.target(current.record_key(record))
        return self._old_label(record, start, rho, random, *memo)

    def _trajectory(
        self,
        observation: PlanningView,
        first: Action,
        rho: float,
        future: tuple[GraphView, ...],
        random: np.random.Generator,
    ) -> float:
        start = observation.stream
        world = _World.from_observation(observation, rho, random)
        current = world
        # Preserve outcomes sampled for new records if they become audit-eligible.
        known: dict[int, bool] = {}
        memo: tuple[dict[int, float], dict[Snapshot, bool]] = ({}, {})
        records = list(
            start.records[-1:]
            if self.audit_mode == "none"
            else (
                r
                for r in start.records
                if r.task >= start.task - observation.audit_recent_tasks
            )
        )
        next_id = start.records[-1].record_id + 1 if start.records else 0
        audits = list(start.audits)
        total = 0.0
        # The fallback simulates the plug-in rule instead of _reference.
        plug_in = self.audit_mode == "audit-only"
        fresh = fresh_round(observation)
        # Common random numbers for the fallback's two branches (audit now or
        # not): every task's world is keyed by a seed drawn first, so both
        # branches see the same worlds whatever they decide; random then
        # serves only the audits.
        seeds: list[int | None] = [None] * (1 + len(future))
        if plug_in:
            seeds = [int(random.integers(2**63)) for _ in seeds]
        world.keyed = seeds[0]
        for offset, graph in enumerate((observation.graph,) + future):
            task = start.task + offset
            step = start.steps_used if offset == 0 else 0
            failed = observation.failed_since_query if offset == 0 else False
            # Query-Until-Confident's next move: query (True), execute
            # (False), or None: apply the stop test to the confidences
            # after the last query. Audits leave it unchanged, as in
            # run_task, where the test runs before the audits.
            query_next: bool | None = True if offset or fresh else None
            if offset:
                world = _World(
                    graph, observation.outputs[0], random, rho, keyed=seeds[offset]
                )
            cap = min(start.horizon, step + self.config.steps_per_task)
            solved = False
            while step < cap and not solved:
                pool_view = StreamView(
                    task, step, start.horizon, tuple(records), tuple(audits), False
                )
                pool = (
                    audit_pool(pool_view, observation.audit_recent_tasks)
                    if self.audit_mode != "none"
                    else ()
                )
                made = sum(a.task == task for a in audits)
                can_audit = bool(pool) and (
                    observation.audit_cap is None or made < observation.audit_cap
                )
                view = replace(pool_view, can_audit=can_audit)
                estimate = self.belief(view)
                outputs, confidences, keys = world.forward(estimate)
                if plug_in:
                    if query_next is None:
                        query_next = not confident(confidences)
                    action = plug_in_action(
                        self.rule, graph, confidences, estimate, query_next
                    )
                else:
                    action, _, _ = _reference(
                        graph,
                        confidences,
                        estimate,
                        start.horizon - step,
                        failed,
                        observation.timeout_penalty,
                    )
                if offset == 0 and step == start.steps_used:
                    action = first
                elif (
                    offset
                    and can_audit
                    and step + 1 < start.horizon
                    and self.fixed(view)
                ):
                    action = AUDIT
                if action == AUDIT:
                    record = pool[int(random.integers(len(pool)))]
                    right = known.get(record.record_id)
                    if right is None:
                        right = self._hidden_label(
                            record, start, current, rho, random, memo
                        )
                    audits.append(AuditResult(record, right, task))
                    total += observation.audit_cost
                    if plug_in:
                        # An audit does not shorten the rule's simulated task.
                        cap = min(start.horizon, cap + 1)
                elif action == EXECUTE:
                    solved = world.succeeds(outputs, keys)
                    total += float(not solved)
                    failed = not solved
                    query_next = True
                else:
                    node = action.module
                    assert node is not None
                    key = keys[node - 1]
                    answer, right = world.query(key)
                    records.append(
                        AnswerRecord(next_id, task, graph.names[node], key[1], answer)
                    )
                    known[next_id] = right
                    next_id += 1
                    total += graph.query_costs[node]
                    failed = False
                    query_next = None
                step += 1
            if not solved:
                if step == start.horizon:
                    total += observation.timeout_penalty
                else:
                    # Charge a priced terminal approximation at the truncated search boundary.
                    estimate = self.belief(
                        StreamView(
                            task,
                            step,
                            start.horizon,
                            tuple(records),
                            tuple(audits),
                            False,
                        )
                    )
                    _, confidences, _ = world.forward(estimate)
                    total += _reference(
                        graph,
                        confidences,
                        estimate,
                        start.horizon - step,
                        failed,
                        observation.timeout_penalty,
                    )[2]
        return total
