"""Bounded, cost-aware rollouts for Boolean modular recovery."""

from copy import deepcopy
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
# Rejection-sampling attempts for hidden values that agree with the task's
# failed executions (_World.condition).
_REDRAWS = 64


@dataclass(frozen=True)
class RolloutSettings:
    """Budgets of the rollout: samples, horizon in tasks, simulated decisions
    per task, query candidates, and how reliability enters (sampled or mean).

    The horizon is the current task only (D40): on development seeds a
    one-task horizon cost no more than two or four tasks, at half the CPU of
    two."""

    samples: int = 16
    tasks: int = 1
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
    # Output vectors at which an execution failed in this task, real or
    # simulated. Executing at one of them fails again.
    failed: set[tuple[bool, ...]] = field(default_factory=set)
    # How often a hidden value was redrawn to agree with a failure (keyed
    # draws use it as their index).
    redraws: dict[Context, int] = field(default_factory=dict)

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
        """The snapshot of a module: its index and its parents' outputs by name."""
        names = self.graph.names
        return (
            node,
            tuple((names[p], outputs[p]) for p in self.graph.sorted_parents[node]),
        )

    @classmethod
    def from_observation(
        cls,
        observation: PlanningView,
        reliability: float,
        random: np.random.Generator,
        keyed: int | None = None,
    ) -> "_World":
        """The current task's world, drawn given the task's answers and failed
        executions."""
        graph, outputs = observation.graph, observation.outputs
        world = cls(graph, outputs[0], random, reliability, keyed=keyed)
        for record in observation.stream.records:
            if record.task == observation.stream.task:
                key = world.record_key(record)
                world.answers.setdefault(key, []).append(bool(record.answer))
        for vector in (outputs,) + observation.failed_outputs:
            # Answers at a snapshot only accumulate: an output at a snapshot
            # without answers now was the robot's own output then.
            for node in range(1, len(vector)):
                key = world.context(node, vector)
                if key not in world.answers:
                    world.raw.setdefault(key, vector[node])
        world.condition(observation.failed_outputs)
        return world

    def fork(self) -> "_World":
        """An independent copy, random generator included."""
        return replace(
            self,
            random=deepcopy(self.random),
            answers={key: list(found) for key, found in self.answers.items()},
            raw=dict(self.raw),
            targets=dict(self.targets),
            failed=set(self.failed),
            redraws=dict(self.redraws),
        )

    def condition(self, vectors: Sequence[tuple[bool, ...]]) -> None:
        """Draw the hidden values given the task's failed executions.

        An execution fails only if some active output is wrong (D18's
        all-correct event; errors may also cancel, so success does not
        prove the outputs right). The hidden values at the latest failed
        vector are drawn given that one of them is wrong (exactly, by
        _draw_failure); earlier failed vectors are enforced by rejection,
        which keeps the draw exact. If no draw agrees, the output most
        likely to be wrong is taken as wrong.
        """
        vectors = list(dict.fromkeys(vectors))
        self.failed.update(vectors)
        if not vectors:
            return
        constraints = [
            [
                (self.context(node, vector), vector[node])
                for node in range(1, len(vector))
            ]
            for vector in vectors
        ]
        *earlier, latest = constraints
        keys = {key for constraint in constraints for key, _ in constraint}
        for attempt in range(_REDRAWS):
            if attempt:
                for key in keys:
                    self.targets.pop(key, None)
                    self.redraws[key] = attempt
            self._draw_failure(latest)
            if all(
                any(self.target(key) != bit for key, bit in constraint)
                for constraint in earlier
            ):
                return
        for constraint in earlier:
            if all(self.target(key) == bit for key, bit in constraint):
                key, bit = max(
                    constraint, key=lambda pair: self._wrong(pair[0], pair[1])
                )
                self.targets[key] = not bit

    def _draw_failure(self, constraint: list[tuple[Context, bool]]) -> None:
        """Draw the hidden values at one failed vector given that some
        output there is wrong.

        Output i is right with probability p_i. Going through the outputs
        in order, while all earlier ones were right, output i is right with
        probability p_i (1 - T_{i+1}) / (1 - T_i), where T_i is the product
        of p_j for j >= i; after a wrong one, with p_i.
        """
        right = [1 - self._wrong(key, bit) for key, bit in constraint]
        tail = [1.0] * (len(right) + 1)
        for index in range(len(right) - 1, -1, -1):
            tail[index] = right[index] * tail[index + 1]
        if tail[0] >= 1.0:
            # The model says no output can be wrong; take the likeliest.
            key, bit = max(constraint, key=lambda pair: self._wrong(pair[0], pair[1]))
            self.targets[key] = not bit
            return
        wrong_seen = False
        for index, (key, bit) in enumerate(constraint):
            if key in self.targets:
                is_right = self.targets[key] == bit
            else:
                chance = right[index]
                if not wrong_seen:
                    chance *= (1 - tail[index + 1]) / (1 - tail[index])
                uniform = self._uniform(key, 0, self.redraws.get(key, 0))
                is_right = uniform < chance
                self.targets[key] = bit if is_right else not bit
            wrong_seen = wrong_seen or not is_right

    def _wrong(self, key: Context, bit: bool) -> float:
        """The probability, before any failure, that the hidden value at key
        is not bit."""
        if key in self.answers:
            answers, reliability = self.answers[key], self.reliability
            if reliability < 0.5:
                answers = [not answer for answer in answers]
            value, confidence = _combine(answers, max(reliability, 1 - reliability))
        elif key in self.raw:
            value, confidence = self.raw[key], self.graph.confidence[key[0]]
        else:
            value, confidence = True, 0.5
        return 1 - confidence if value == bit else confidence

    def record_key(self, record: AnswerRecord) -> Context:
        """The context of an answer recorded in this task's graph."""
        return (
            self.graph.names.index(record.module),
            tuple((name, bool(value)) for name, value in record.inputs),
        )

    def target(self, key: Context) -> bool:
        """The hidden correct value at a snapshot, drawn once."""
        if key not in self.targets:
            uniform = self._uniform(key, 0, self.redraws.get(key, 0))
            if key in self.answers:
                # Model the local bit conditional on human observations at
                # fixed rho. These observations do not update the Beta belief.
                # A query draws it before adding its answer, so it is always
                # conditioned on the real answers only.
                self.targets[key] = _target_given(
                    self.answers[key], self.reliability, uniform
                )
                return self.targets[key]
            if key in self.raw:
                bit, confidence = self.raw[key], self.graph.confidence[key[0]]
            else:
                bit, confidence = True, 0.5
            self.targets[key] = bit if uniform < confidence else not bit
        return self.targets[key]

    def robot_bit(self, key: Context) -> bool:
        """The robot's output at a snapshot, drawn once at its confidence."""
        if key not in self.raw:
            target = self.target(key)
            self.raw[key] = target ^ bool(
                self._uniform(key, 1) >= self.graph.confidence[key[0]]
            )
        return self.raw[key]

    def forward(self, estimate: float) -> tuple[list[bool], list[float], list[Context]]:
        """Outputs, confidences and snapshots of a forward pass, with combined
        answers at the assumed reliability."""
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

    def answered(self, keys: Sequence[Context]) -> list[bool]:
        """Whether each module (root first) has answers at its context."""
        return [False] + [key in self.answers for key in keys]

    def query(self, key: Context) -> tuple[bool, bool]:
        """A simulated answer at a snapshot and whether it is right."""
        target = self.target(key)
        index = len(self.answers.get(key, ()))
        right = bool(self._uniform(key, 2, index) < self.reliability)
        answer = target if right else not target
        self.answers.setdefault(key, []).append(answer)
        return answer, right

    def succeeds(self, outputs: list[bool], keys: list[Context]) -> bool:
        """Whether executing at these outputs succeeds in this world."""
        # Conservative all-correct event (D18). No true action or gate code.
        # The same outputs give the same action, so a failed vector fails
        # again; condition() makes the hidden values agree with that.
        vector = tuple(outputs)
        solved = vector not in self.failed and all(
            outputs[node] == self.target(key) for node, key in enumerate(keys, 1)
        )
        if not solved:
            self.failed.add(vector)
        return solved


def _reference(
    graph: GraphView,
    confidence: list[float],
    reliability: float,
    left: int,
    failed_since_query: bool,
    timeout_penalty: float,
    answered: Sequence[bool] = (),
) -> tuple[Action, tuple[Action, ...], float]:
    """Rank queries by a priced one-step product-of-confidences approximation.

    failed_since_query: executing now fails for sure (the outputs already
    failed). answered[i] says whether module i has answers at its current
    inputs. An answer replaces the robot's output, so a first answer leaves
    the module right with probability reliability, even when the robot was
    surer; another answer is taken to give max(c_i, reliability). Without
    answered, every module counts as answered. Equal costs go to the less
    confident module.
    """
    if left == 1:
        fail = 1.0 if failed_since_query else 1 - prod(confidence)
        return EXECUTE, (), fail * (1 + timeout_penalty)
    loss = 1 + timeout_penalty / left
    execute_cost = loss * (1 if failed_since_query else 1 - prod(confidence))
    # Prefix/suffix products also work when some module confidences are zero.
    suffix = [1.0] * (len(confidence) + 1)
    for node in range(len(confidence) - 1, 0, -1):
        suffix[node] = confidence[node] * suffix[node + 1]
    prefix = 1.0
    options = []
    for node in range(1, len(confidence)):
        if answered and not answered[node]:
            quality = reliability
        else:
            quality = max(confidence[node], reliability)
        expected = prefix * quality * suffix[node + 1]
        options.append(
            (graph.query_costs[node] + loss * (1 - expected), confidence[node], node)
        )
        prefix *= confidence[node]
    options.sort()
    queries = tuple(Action("query", node) for _, _, node in options)
    best_cost, _, best = options[0]
    return (
        Action("query", best) if best_cost < execute_cost else EXECUTE,
        queries,
        min(best_cost, execute_cost),
    )


def after_failure(confidence: Sequence[float]) -> list[float]:
    """Module confidences given that executing at these outputs failed.

    A failure means some active output is wrong, so with P = prod(c) a
    module is right with probability (c_i - P) / (1 - P). Modules the robot
    is sure about stay sure; the doubtful ones become more doubtful, and
    the product, the estimated success of executing again, becomes 0.
    """
    product = prod(confidence[1:])
    if product >= 1.0:
        # No output can be wrong under these confidences; keep them.
        return list(confidence)
    return [confidence[0]] + [
        max(0.0, (c - product) / (1 - product)) for c in confidence[1:]
    ]


def _current_answers(observation: PlanningView) -> list[list[bool]]:
    """This task's answers about each module at its current inputs (the
    root's list is empty)."""
    graph = observation.graph
    by_input: dict[tuple[str, tuple], list[bool]] = {}
    for record in observation.stream.records:
        if record.task == observation.stream.task:
            by_input.setdefault((record.module, record.inputs), []).append(
                bool(record.answer)
            )
    found: list[list[bool]] = [[]]
    for node in range(1, len(graph.names)):
        inputs = tuple(
            sorted(
                (graph.names[p], observation.outputs[p]) for p in graph.parents[node]
            )
        )
        found.append(by_input.get((graph.names[node], inputs), []))
    return found


def _observed_confidence(observation: PlanningView, reliability: float) -> list[float]:
    confidence = list(observation.graph.confidence)
    for node, found in enumerate(_current_answers(observation)):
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
        """Each candidate action's mean simulated cost over the samples."""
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
            # Executing at outputs that already failed fails again.
            stuck = observation.outputs in observation.failed_outputs
            _, queries, fallback = _reference(
                observation.graph,
                after_failure(confidence) if stuck else confidence,
                estimate,
                left,
                stuck,
                observation.timeout_penalty,
                [bool(found) for found in _current_answers(observation)],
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
            branch = self._branch_start(
                observation, rho, future, np.random.default_rng(draw.integers(2**63))
            )
            for action in actions:
                scores[action] += self._trajectory(
                    observation, action, rho, future, *branch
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

    def _branch_start(
        self,
        observation: PlanningView,
        rho: float,
        future: tuple[GraphView, ...],
        random: np.random.Generator,
    ) -> tuple[_World, list[int | None]]:
        """What every action of one sample starts from: the current task's
        world, drawn given its failed executions, and the worlds' seeds.

        Common random numbers for the fallback's two branches (audit now or
        not): every task's world is keyed by a seed drawn first, so both
        branches see the same worlds whatever they decide; random then
        serves only the audits.
        """
        seeds: list[int | None] = [None] * (1 + len(future))
        if self.audit_mode == "audit-only":
            seeds = [int(random.integers(2**63)) for _ in seeds]
        world = _World.from_observation(observation, rho, random, keyed=seeds[0])
        return world, seeds

    def _trajectory(
        self,
        observation: PlanningView,
        first: Action,
        rho: float,
        future: tuple[GraphView, ...],
        start_world: _World,
        seeds: list[int | None],
    ) -> float:
        start = observation.stream
        # Each action starts from its own copy of the same sampled world.
        world = start_world.fork()
        random = world.random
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
        for offset, graph in enumerate((observation.graph,) + future):
            task = start.task + offset
            step = start.steps_used if offset == 0 else 0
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
                    stuck = tuple(outputs) in world.failed
                    action, _, _ = _reference(
                        graph,
                        after_failure(confidences) if stuck else confidences,
                        estimate,
                        start.horizon - step,
                        stuck,
                        observation.timeout_penalty,
                        world.answered(keys),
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
                    query_next = None
                step += 1
            if not solved:
                if step == start.horizon:
                    total += observation.timeout_penalty
                else:
                    # Charge a priced terminal approximation at the truncated
                    # search boundary.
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
                    outputs, confidences, keys = world.forward(estimate)
                    stuck = tuple(outputs) in world.failed
                    total += _reference(
                        graph,
                        after_failure(confidences) if stuck else confidences,
                        estimate,
                        start.horizon - step,
                        stuck,
                        observation.timeout_penalty,
                        world.answered(keys),
                    )[2]
        return total
