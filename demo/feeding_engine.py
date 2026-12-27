"""Step-by-step interactive engine for the robot-assisted feeding demo.

Reuses the project's real belief, audit-pool, plug-in recovery and rollout
planner code (experiments.baselines, experiments.rollout) on a fixed 10-node
all-AND feeding pipeline so a live presenter or audience member can act as the
human operator and watch B0, B1, B2 and B3 respond in real time.
"""

from dataclasses import dataclass, field
from math import prod

import numpy as np

from experiments.baselines import BetaBelief, FixedAuditSchedule, FixedBelief
from experiments.rollout import (
    RolloutPlanner,
    RolloutSettings,
    audit_pool,
    confident,
    plug_in_action,
)
from experiments.rollout_state import AUDIT, EXECUTE, Action, GraphView, PlanningView
from experiments.task_stream import AnswerRecord, AuditResult, StreamView
from modular_query.module_graph import combine_expert_answers

HORIZON = 40
AUDIT_RECENT_TASKS = 5
AUDIT_CAP = 3
TIMEOUT_PENALTY = 10.0

FEEDING_METHODS: dict[str, str] = {
    "B3": "B3 · rollout planner (chooses audits)",
    "B2": "B2 · last 5 tasks (windowed audits)",
    "B1": "B1 · all audits (cumulative)",
    "B0": "B0 · fixed reliability (no audits)",
}


@dataclass(frozen=True)
class FeedingModule:
    """One module in the 10-node robot-assisted feeding DAG."""

    key: str
    label: str
    short: str
    parents: tuple[int, ...]
    question: str
    layer: int
    row: float


FEEDING_PIPELINE: tuple[FeedingModule, ...] = (
    FeedingModule(
        "state",
        "RGB-D Scene",
        "RGB-D",
        (),
        "Camera observation of plate, food items and user.",
        0,
        0.0,
    ),
    FeedingModule(
        "plate",
        "Plate detection",
        "Plate",
        (0,),
        "Are the plate boundaries detected accurately?",
        1,
        1.0,
    ),
    FeedingModule(
        "obstacle",
        "Obstacle check",
        "Obstacle",
        (0,),
        "Is the arm corridor clear of cups and utensils?",
        1,
        0.0,
    ),
    FeedingModule(
        "mouth_align",
        "Mouth alignment",
        "Mouth",
        (0,),
        "Is the user's mouth pose detected at a safe approach angle?",
        1,
        -1.0,
    ),
    FeedingModule(
        "food_seg",
        "Food segmentation",
        "Food seg.",
        (1,),
        "Is the target bite cleanly separated from neighboring food?",
        2,
        1.0,
    ),
    FeedingModule(
        "pose_3d",
        "3D bite pose",
        "3D pose",
        (4,),
        "Is the estimated 3D location of the target bite accurate?",
        3,
        1.0,
    ),
    FeedingModule(
        "fork_grasp",
        "Fork grasp point",
        "Fork grasp",
        (5, 2),
        "Is the proposed fork skewering angle and entry point valid?",
        4,
        0.5,
    ),
    FeedingModule(
        "ik",
        "Inverse kinematics",
        "IK",
        (6, 3),
        "Are the joint angles valid to reach from bite to mouth?",
        5,
        -0.25,
    ),
    FeedingModule(
        "trajectory",
        "Trajectory plan",
        "Trajectory",
        (7, 2),
        "Is the transfer path smooth and collision-free?",
        6,
        0.0,
    ),
    FeedingModule(
        "action",
        "Feeding motion",
        "Action",
        (8,),
        "Is the final feeding motion command safe to execute?",
        7,
        0.0,
    ),
)

# Curated realistic 3-fault patterns cycled across tasks (plus deterministic fallback).
FAULT_PRESETS: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("Skewering a slippery bite", (4, 5, 8)),  # Food seg, 3D pose, Trajectory
    ("Cluttered table near cup", (2, 6, 8)),  # Obstacle, Fork grasp, Trajectory
    ("User shifted head slightly", (3, 6, 7)),  # Mouth align, Fork grasp, IK
    ("Low-contrast food on plate", (1, 4, 6)),  # Plate, Food seg, Fork grasp
    ("Tight reach over bowl rim", (5, 7, 8)),  # 3D pose, IK, Trajectory
)


@dataclass(frozen=True)
class FeedingStep:
    """One decision taken inside an interactive feeding task."""

    kind: str  # "query", "audit", "execute"
    ok: bool
    module_idx: int | None = None
    source_task: int | None = None
    source_module_idx: int | None = None
    assumed_before: float = 0.9
    assumed_after: float = 0.9
    note: str = ""


@dataclass(frozen=True)
class CompletedTask:
    """Summary of one finished feeding task."""

    task: int
    scene_name: str
    faults: tuple[int, ...]
    steps: tuple[FeedingStep, ...]
    success: bool
    cost: float
    queries: int
    audits: int
    failed_executions: int
    assumed_start: float
    assumed_end: float
    human_right: int
    human_total: int
    human_flags: tuple[bool, ...]


@dataclass
class FeedingSession:
    """Interactive multi-task session running one real policy step by step."""

    method: str = "B3"
    q: float = 0.32
    v: float = 0.32
    prior: float = 0.90
    seed: int = 1
    task: int = 0
    steps_used: int = 0
    faults: tuple[int, ...] = field(default_factory=lambda: FAULT_PRESETS[0][1])
    scene_name: str = FAULT_PRESETS[0][0]
    records: list[AnswerRecord] = field(default_factory=list)
    truth: dict[int, bool] = field(default_factory=dict)
    audits: list[AuditResult] = field(default_factory=list)
    current_answers: dict[tuple[int, tuple[tuple[str, bool], ...]], list[bool]] = field(
        default_factory=dict
    )
    failed_outputs: list[tuple[bool, ...]] = field(default_factory=list)
    failed_since_query: bool = False
    query_next: bool | None = True
    steps: list[FeedingStep] = field(default_factory=list)
    pending_query: int | None = None
    task_done: bool = False
    task_success: bool = False
    assumed_start: float = 0.90
    human_flags: list[bool] = field(default_factory=list)
    history: list[CompletedTask] = field(default_factory=list)
    last_audit_event: FeedingStep | None = None
    _audit_rng_calls: int = 0
    _planner_calls: int = 0

    def __post_init__(self) -> None:
        if self.method not in FEEDING_METHODS:
            raise ValueError(f"Unknown method: {self.method}")
        self.assumed_start = self.current_estimate()

    def graph_view(self) -> GraphView:
        """Public GraphView of the active feeding task."""
        names = tuple(m.key for m in FEEDING_PIPELINE)
        parents = tuple(m.parents for m in FEEDING_PIPELINE)
        confidences = tuple(
            1.0 if (i == 0 or i not in self.faults) else 0.1
            for i in range(len(FEEDING_PIPELINE))
        )
        query_costs = (0.0,) + (self.q,) * (len(FEEDING_PIPELINE) - 1)
        return GraphView(names, parents, confidences, query_costs)

    def belief(self) -> BetaBelief | FixedBelief:
        """The exact belief object for the selected method (D40/D52)."""
        if self.method == "B0":
            return FixedBelief(self.prior)
        if self.method == "B1":
            return BetaBelief.from_mean(self.prior, 10.0, window=None, floor=0.5)
        if self.method == "B2":
            return BetaBelief.from_mean(self.prior, 10.0, window=5, floor=0.5)
        return BetaBelief.from_mean(self.prior, 2.0, window=5, floor=0.5)

    def stream_view(self) -> StreamView:
        """Public StreamView matching experiments.task_stream."""
        base = StreamView(
            self.task,
            self.steps_used,
            HORIZON,
            tuple(self.records),
            tuple(self.audits),
            False,
        )
        pool = audit_pool(base, AUDIT_RECENT_TASKS)
        made = sum(a.task == self.task for a in self.audits)
        can_audit = bool(pool) and made < AUDIT_CAP
        return StreamView(
            self.task,
            self.steps_used,
            HORIZON,
            tuple(self.records),
            tuple(self.audits),
            can_audit,
        )

    def current_estimate(self) -> float:
        """Reliability assumed by the policy right now."""
        return float(self.belief()(self.stream_view()))

    def posterior(self) -> tuple[float, float] | None:
        """Beta (alpha, beta) parameters, or None for fixed B0."""
        b = self.belief()
        if isinstance(b, BetaBelief):
            return b.posterior(self.stream_view())
        return None

    def eligible_pool(self) -> tuple[AnswerRecord, ...]:
        """Unaudited past answers eligible for auditing right now (D28)."""
        return audit_pool(self.stream_view(), AUDIT_RECENT_TASKS)

    def next_task_pool_size(self) -> int:
        """How many unaudited answers will be audit-eligible on the next task."""
        next_view = StreamView(
            self.task + 1,
            0,
            HORIZON,
            tuple(self.records),
            tuple(self.audits),
            False,
        )
        return len(audit_pool(next_view, AUDIT_RECENT_TASKS))

    def forward(
        self, estimate: float | None = None
    ) -> tuple[
        list[bool], list[float], list[tuple[int, tuple[tuple[str, bool], ...]]]
    ]:
        """Forward pass of the 10-node all-AND feeding graph.

        Applies combined human answers at matching input snapshots (D12/V3).
        """
        est = self.current_estimate() if estimate is None else estimate
        outputs = [True]
        confidences = [1.0]
        keys: list[tuple[int, tuple[tuple[str, bool], ...]]] = [(0, ())]
        for idx in range(1, len(FEEDING_PIPELINE)):
            mod = FEEDING_PIPELINE[idx]
            snapshot = tuple(
                sorted((FEEDING_PIPELINE[p].key, outputs[p]) for p in mod.parents)
            )
            key = (idx, snapshot)
            keys.append(key)
            found = self.current_answers.get(key)
            if found:
                val, conf = combine_expert_answers(found, max(0.5, est))
                outputs.append(bool(val))
                confidences.append(float(conf))
            else:
                true_out = all(outputs[p] for p in mod.parents)
                if idx in self.faults:
                    outputs.append(not true_out)
                    confidences.append(0.1)
                else:
                    outputs.append(true_out)
                    confidences.append(1.0)
        return outputs, confidences, keys

    def _module_index(self, name: str) -> int:
        for i, m in enumerate(FEEDING_PIPELINE):
            if m.key == name:
                return i
        raise KeyError(name)

    def choose_action(self) -> Action:
        """Choose the robot's next action using the exact project rules."""
        if self.steps_used >= HORIZON - 1:
            return EXECUTE
        view = self.stream_view()
        graph = self.graph_view()
        est = self.current_estimate()
        outputs, confidences, _ = self.forward(est)
        if self.method == "B3":
            b = self.belief()
            assert isinstance(b, BetaBelief)
            planner = RolloutPlanner(
                belief=b,
                future_graphs=(),
                seed=7000 + 100 * self.seed + 37 * self.task + self._planner_calls,
                config=RolloutSettings(),
                audit_mode="adaptive",
            )
            self._planner_calls += 1
            planning_view = PlanningView(
                graph=graph,
                outputs=tuple(outputs),
                stream=view,
                tasks_left=max(1, 10 - self.task),
                audit_cost=self.v,
                audit_recent_tasks=AUDIT_RECENT_TASKS,
                audit_cap=AUDIT_CAP,
                timeout_penalty=TIMEOUT_PENALTY,
                failed_since_query=self.failed_since_query,
                failed_outputs=tuple(self.failed_outputs),
            )
            return planner(planning_view)
        if self.method in ("B1", "B2") and view.can_audit:
            if FixedAuditSchedule(per_task=1, every=1)(view):
                return AUDIT
        q_next = self.query_next
        if q_next is None:
            q_next = not confident(confidences)
        return plug_in_action("conservative", graph, confidences, est, q_next)

    def _apply_audit(self) -> FeedingStep:
        pool = self.eligible_pool()
        assert pool, "Audit chosen with empty pool."
        before = self.current_estimate()
        rng = np.random.default_rng(
            [9101, self.seed, self.task, self._audit_rng_calls]
        )
        self._audit_rng_calls += 1
        record = pool[int(rng.integers(len(pool)))]
        right = self.truth[record.record_id]
        self.audits.append(AuditResult(record, right, self.task))
        self.steps_used += 1
        after = self.current_estimate()
        src_idx = self._module_index(record.module)
        src_label = FEEDING_PIPELINE[src_idx].label
        verdict = "correct" if right else "WRONG"
        step = FeedingStep(
            kind="audit",
            ok=right,
            source_task=record.task,
            source_module_idx=src_idx,
            assumed_before=before,
            assumed_after=after,
            note=(
                f"Audited Task {record.task + 1} ({src_label}): earlier human "
                f"answer was {verdict}. Assumed ρ moved {before:.2f} → {after:.2f}."
            ),
        )
        self.steps.append(step)
        self.last_audit_event = step
        if self.steps_used >= HORIZON:
            self._finish_task(False)
        return step

    def _apply_execute(self) -> FeedingStep:
        est = self.current_estimate()
        outputs, _, _ = self.forward(est)
        # All active modules must match their true all-AND target (D18).
        solved = all(outputs[i] for i in range(1, len(FEEDING_PIPELINE)))
        self.steps_used += 1
        if solved:
            step = FeedingStep(
                kind="execute",
                ok=True,
                assumed_before=est,
                assumed_after=est,
                note="Feeding motion succeeded — bite delivered safely!",
            )
            self.steps.append(step)
            self._finish_task(True)
            return step
        self.failed_outputs.append(tuple(outputs))
        self.failed_since_query = True
        self.query_next = True
        wrong_names = [
            FEEDING_PIPELINE[i].short
            for i in range(1, len(FEEDING_PIPELINE))
            if not outputs[i]
        ]
        step = FeedingStep(
            kind="execute",
            ok=False,
            assumed_before=est,
            assumed_after=est,
            note=f"Execution failed (error in {', '.join(wrong_names[:3])}).",
        )
        self.steps.append(step)
        if self.steps_used >= HORIZON:
            self._finish_task(False)
        return step

    def step_robot(self, pause_each_step: bool = False) -> list[FeedingStep]:
        """Advance the robot until it needs a human query, finishes the task,
        or (if pause_each_step) completes one Audit/Execute step."""
        emitted: list[FeedingStep] = []
        while not self.task_done and self.pending_query is None:
            action = self.choose_action()
            if action == AUDIT:
                emitted.append(self._apply_audit())
                if pause_each_step:
                    break
            elif action == EXECUTE:
                emitted.append(self._apply_execute())
                if pause_each_step:
                    break
            else:
                assert action.module is not None
                self.pending_query = action.module
                break
        return emitted

    def answer_human(
        self, correct: bool, auto_advance: bool = True
    ) -> list[FeedingStep]:
        """Record the live human operator's answer to the pending query."""
        assert self.pending_query is not None and not self.task_done
        idx = self.pending_query
        est = self.current_estimate()
        outputs, _, keys = self.forward(est)
        mod = FEEDING_PIPELINE[idx]
        true_val = all(outputs[p] for p in mod.parents)
        answer = true_val if correct else (not true_val)
        key = keys[idx]
        self.current_answers.setdefault(key, []).append(answer)
        record_id = len(self.records)
        rec = AnswerRecord(record_id, self.task, mod.key, key[1], answer)
        self.records.append(rec)
        self.truth[record_id] = correct
        self.human_flags.append(correct)
        self.steps_used += 1
        self.failed_since_query = False
        self.pending_query = None
        _, new_conf, _ = self.forward(est)
        self.query_next = not confident(new_conf)
        step = FeedingStep(
            kind="query",
            ok=correct,
            module_idx=idx,
            assumed_before=est,
            assumed_after=est,
            note=(
                f"Asked human about {mod.label} — human answered "
                f"{'correctly' if correct else 'incorrectly'} (hidden from robot)."
            ),
        )
        self.steps.append(step)
        emitted = [step]
        if self.steps_used >= HORIZON:
            self._finish_task(False)
            return emitted
        if auto_advance:
            emitted.extend(self.step_robot(pause_each_step=False))
        return emitted

    def auto_play_task(self, reliability: float) -> list[FeedingStep]:
        """Finish the current task with a simulated human of accuracy `reliability`."""
        rng = np.random.default_rng(
            [4242, self.seed, self.task, self.steps_used, round(reliability * 1000)]
        )
        emitted: list[FeedingStep] = []
        emitted.extend(self.step_robot(pause_each_step=False))
        while not self.task_done:
            if self.pending_query is not None:
                is_right = bool(rng.random() < reliability)
                emitted.extend(self.answer_human(is_right, auto_advance=True))
            else:
                emitted.extend(self.step_robot(pause_each_step=False))
        return emitted

    def current_cost(self) -> float:
        """Cost accumulated in the current task so far."""
        queries = sum(s.kind == "query" for s in self.steps)
        audits = sum(s.kind == "audit" for s in self.steps)
        failures = sum(s.kind == "execute" and not s.ok for s in self.steps)
        timeout = TIMEOUT_PENALTY if (self.task_done and not self.task_success) else 0.0
        return queries * self.q + audits * self.v + failures * 1.0 + timeout

    def _finish_task(self, success: bool) -> None:
        self.task_done = True
        self.task_success = success
        self.pending_query = None
        queries = sum(s.kind == "query" for s in self.steps)
        audits = sum(s.kind == "audit" for s in self.steps)
        failures = sum(s.kind == "execute" and not s.ok for s in self.steps)
        cost = self.current_cost()
        self.history.append(
            CompletedTask(
                task=self.task,
                scene_name=self.scene_name,
                faults=self.faults,
                steps=tuple(self.steps),
                success=success,
                cost=cost,
                queries=queries,
                audits=audits,
                failed_executions=failures,
                assumed_start=self.assumed_start,
                assumed_end=self.current_estimate(),
                human_right=sum(self.human_flags),
                human_total=len(self.human_flags),
                human_flags=tuple(self.human_flags),
            )
        )

    def start_next_task(self, auto_advance: bool = True) -> list[FeedingStep]:
        """Move to the next feeding task, preserving records and audit history."""
        assert self.task_done, "Finish the current task before starting the next."
        self.task += 1
        preset = FAULT_PRESETS[self.task % len(FAULT_PRESETS)]
        self.scene_name, self.faults = preset
        self.steps_used = 0
        self.current_answers = {}
        self.failed_outputs = []
        self.failed_since_query = False
        self.query_next = True
        self.steps = []
        self.pending_query = None
        self.task_done = False
        self.task_success = False
        self.human_flags = []
        self.last_audit_event = None
        self.assumed_start = self.current_estimate()
        if auto_advance:
            return self.step_robot(pause_each_step=False)
        return []

    def empirical_accuracy(self) -> float | None:
        """True empirical accuracy of all human answers given so far."""
        if not self.truth:
            return None
        return sum(self.truth.values()) / len(self.truth)


def replay_methods_on_history(
    completed: list[CompletedTask],
    q: float,
    v: float,
    prior: float,
    seed: int,
) -> list[dict[str, object]]:
    """Replay all 4 methods on the exact played tasks and human correctness sequence.

    If a replayed method asks more questions in a task than the live operator
    clicked, additional answers are drawn deterministically at the empirical
    accuracy of that task (or 0.8 if no answers were clicked).
    """
    if not completed:
        return []
    rows: list[dict[str, object]] = []
    for method in ("B0", "B1", "B2", "B3"):
        sim = FeedingSession(method=method, q=q, v=v, prior=prior, seed=seed)
        for idx, item in enumerate(completed):
            if idx > 0:
                sim.start_next_task(auto_advance=False)
            sim.scene_name = item.scene_name
            sim.faults = item.faults
            sim.assumed_start = sim.current_estimate()
            fallback_p = (
                item.human_right / item.human_total if item.human_total else 0.8
            )
            extra_rng = np.random.default_rng([8800, seed, idx])
            sim.step_robot(pause_each_step=False)
            q_idx = 0
            while not sim.task_done:
                if sim.pending_query is not None:
                    if q_idx < len(item.human_flags):
                        ok = item.human_flags[q_idx]
                    else:
                        ok = bool(extra_rng.random() < fallback_p)
                    q_idx += 1
                    sim.answer_human(ok, auto_advance=True)
                else:
                    sim.step_robot(pause_each_step=False)
        n = len(sim.history)
        rows.append(
            {
                "Method": method,
                "Cost / task": round(sum(t.cost for t in sim.history) / n, 2),
                "Success": f"{sum(t.success for t in sim.history) / n:.0%}",
                "Failed exec / task": round(
                    sum(t.failed_executions for t in sim.history) / n, 2
                ),
                "Queries / task": round(sum(t.queries for t in sim.history) / n, 2),
                "Audits / task": round(sum(t.audits for t in sim.history) / n, 2),
                "Final ρ̂": round(sim.current_estimate(), 2),
            }
        )
    return rows
