"""Traced streams for the live demo (demo/app.py).

run_traced runs one method on one stream exactly as
experiments.protocol.run_stream does, with the same seeds and calls, and
keeps what run_stream drops: every decision of every task, whether the
answer behind each query and audit was right, the method's Beta belief and
the task graph. build makes each method as experiments.final_evaluation's
evaluate does, from the final run's frozen choices.
tests/test_demo_trace.py checks both against evaluate.

The demo runs the development split only: the test seeds 20-39 were used
once, by the final run (D44, D48). Experiment code is not changed.

B3 takes about a minute per stream, so traces are kept in demo/.cache.
``python -m demo`` computes the presets' traces ahead of a talk.
"""

import json
import pickle
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from statistics import mean

import numpy as np

from experiments.baselines import (
    Baseline,
    BetaBelief,
    FixedAuditSchedule,
    b0,
    oracle,
)
from experiments.final_evaluation import (
    REGIMES,
    Frozen,
    Regime,
    RunConfig,
    c7_belief,
    settings_for,
)
from experiments.pilot_baselines import SCENARIOS
from experiments.pilot_rollout import future_graph_bank
from experiments.protocol import (
    _AUDIT_SELECTION,
    _GRAPH,
    _NOISE,
    DEVELOPMENT,
    PROJECT_SEED,
    Scenario,
    StreamSettings,
    _graph_query,
    _Tracked,
    task_seed,
)
from experiments.rollout import AuditMode, RolloutPlanner
from experiments.rollout_state import Controller, GraphView
from experiments.task_runner import TaskOutcome, make_task_graph, run_task
from experiments.task_stream import AuditResult, EvaluatorRecord, TaskStream

CACHE = Path(__file__).resolve().parent / ".cache"
MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "final_evaluation"
    / "final"
    / "manifest.json"
)

# The methods of the end-to-end runs, by their names in the results.
METHODS = (
    "B0-tuned",
    "B0-best",
    "B0(1)",
    "B0(0.9)",
    "B0(0.8)",
    "B0(0.7)",
    "B0(0.6)",
    "oracle",
    "B1",
    "B2",
    "B2-adaptive",
    "B3-adaptive",
    "B3-fixed",
)
LABELS = {
    "B0-tuned": "B0 · tuned c",
    "B0-best": "B0 · best c",
    "B0(1)": "B0 · c = 1",
    "B0(0.9)": "B0 · c = .9",
    "B0(0.8)": "B0 · c = .8",
    "B0(0.7)": "B0 · c = .7",
    "B0(0.6)": "B0 · c = .6",
    "oracle": "Oracle · true ρ",
    "B1": "B1 · all audits",
    "B2": "B2 · last 5 tasks",
    "B2-adaptive": "B2 · fast",
    "B3-adaptive": "B3 · adaptive audits",
    "B3-fixed": "B3 · fixed schedule",
}
_B3_MODES: dict[str, AuditMode] = {"B3-adaptive": "adaptive", "B3-fixed": "fixed"}


@dataclass(frozen=True)
class Step:
    """One decision step.

    ok: for a query, whether the person's answer was right; for an audit,
    whether the audited answer was right; for an execution, whether it
    completed the task. source_task is the task in which an audited answer
    was given.
    """

    kind: str
    ok: bool
    module: str = ""
    source_task: int = -1


@dataclass(frozen=True)
class TaskTrace:
    """One task of a traced stream."""

    task: int
    reliability: float
    assumed: float
    posterior: tuple[float, float] | None
    steps: tuple[Step, ...]
    success: bool
    query_cost: float
    audit_cost: float
    failed_executions: int
    cost: float
    graph: GraphView

    @property
    def timed_out(self) -> bool:
        """Whether the task reached the step cap without success."""
        return not self.success

    def count(self, kind: str) -> int:
        """Number of steps of this kind."""
        return sum(step.kind == kind for step in self.steps)


@dataclass(frozen=True)
class StreamTrace:
    """One method on one stream, task by task."""

    method: str
    scenario: Scenario
    regime: Regime
    seed: int
    horizon: int
    tasks: tuple[TaskTrace, ...]

    def summary(self) -> dict[str, float]:
        """Per-task means, as in the results tables."""
        tasks = self.tasks
        return {
            "cost": mean(t.cost for t in tasks),
            "success": mean(float(t.success) for t in tasks),
            "timeouts": mean(float(t.timed_out) for t in tasks),
            "failed executions": mean(t.failed_executions for t in tasks),
            "queries": mean(t.count("query") for t in tasks),
            "audits": mean(t.count("audit") for t in tasks),
        }


def frozen_choices(path: Path = MANIFEST) -> dict[Regime, Frozen]:
    """The final run's tuned B0-B2 choices per price setting (D44)."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    choices = {}
    for settings, choice in zip(manifest["settings"], manifest["choices"]):
        regime = (float(settings["query_cost"]), float(settings["audit_cost"]))
        choices[regime] = Frozen(
            float(choice["c"]),
            float(choice["prior_mean"]),
            float(choice["strength"]),
            int(choice["audits"]),
            int(choice["window"]),
            {int(k): float(v) for k, v in choice["best_fixed"].items()},
        )
    assert set(choices) == set(REGIMES)
    return choices


def build(
    name: str,
    scenario: Scenario,
    regime: Regime,
    seed: int,
    frozen: Frozen,
    config: RunConfig,
) -> tuple[Baseline, Controller | None]:
    """The method called name, made as evaluate makes it, and B3's controller."""
    schedule = FixedAuditSchedule(frozen.audits)
    stationary = BetaBelief.from_mean(frozen.prior_mean, frozen.strength)
    fixed_values = {f"B0({c:g})": c for c in (1.0, 0.9, 0.8, 0.7, 0.6)}
    if name == "B0-tuned":
        return b0(frozen.c, name), None
    if name == "B0-best":
        return b0(frozen.best_fixed[scenario.index], name), None
    if name in fixed_values:
        return b0(fixed_values[name]), None
    if name == "oracle":
        return oracle(scenario.schedule), None
    if name == "B1":
        return Baseline(name, stationary, schedule), None
    if name == "B2":
        return Baseline(name, replace(stationary, window=frozen.window), schedule), None
    if name == "B2-adaptive":
        adaptive = BetaBelief.from_mean(frozen.prior_mean, 2, window=10)
        return Baseline(name, adaptive, schedule), None
    if name in _B3_MODES:
        settings = settings_for(regime, config)
        belief = c7_belief(frozen, config)
        plan_seed = (
            406_000_000 + config.split * 1_000_000 + scenario.index * 1000 + seed
        )
        planner = RolloutPlanner(
            belief,
            future_graph_bank(settings, plan_seed),
            plan_seed,
            config.rollout,
            fixed=schedule,
            rule=settings.rule,
        )
        return Baseline(name, belief, None), replace(
            planner, audit_mode=_B3_MODES[name]
        )
    raise ValueError(f"Unknown method {name}")


def steps_of(
    outcome: TaskOutcome,
    answers: list[EvaluatorRecord],
    audits: list[AuditResult],
) -> tuple[Step, ...]:
    """The task's decisions with the hidden truth behind each.

    answers are the records the task created, in order: one per paid query.
    """
    remaining = iter(answers)
    labels = {audit.record.record_id: audit for audit in audits}
    executions = 0
    steps = []
    for decision in outcome.decisions:
        if decision == "E":
            executions += 1
            done = outcome.success and executions == outcome.n_executions
            steps.append(Step("execute", done))
        elif decision.startswith("Q:"):
            answer = next(remaining)
            assert answer.record.module == decision[2:], "Answers out of order."
            steps.append(Step("query", answer.correct, module=decision[2:]))
        else:
            audit = labels[int(decision[2:])]
            steps.append(Step("audit", audit.correct, source_task=audit.record.task))
    assert next(remaining, None) is None, "An answer without a paid query."
    return tuple(steps)


def run_traced(
    method: Baseline,
    scenario: Scenario,
    settings: StreamSettings,
    split: int,
    master_seed: int,
    controller: Controller | None = None,
) -> list[TaskTrace]:
    """run_stream's end-to-end run (stream 0), traced."""
    stream = TaskStream(
        scenario.schedule,
        audit_cost=settings.audit_cost,
        max_audits_per_task=settings.max_audits_per_task,
        selection=settings.audit_selection,
        recent_tasks=settings.audit_recent_tasks,
        selection_rng=_selection_rng(split, master_seed, scenario.index),
    )
    traces = []
    for task in range(scenario.num_tasks):
        graph = make_task_graph(
            task_seed(split, master_seed, scenario.index, 0, task, _GRAPH),
            num_modules=settings.num_modules,
            num_failures=settings.num_failures,
            module_confidences=settings.module_confidences,
            query_cost=settings.query_cost,
        )
        tracked = _Tracked(method.belief)
        answers_before = len(stream.evaluator_records())
        audits_before = len(stream.view(0, settings.horizon).audits)
        outcome = run_task(
            graph,
            settings.rule,
            _graph_query(),
            settings.horizon,
            task_seed(split, master_seed, scenario.index, 0, task, _NOISE),
            combine_answers=settings.combine_answers,
            skip_unworthy_queries=settings.skip_unworthy_queries,
            stream=stream,
            auditor=method.auditor if controller is None else None,
            belief=tracked,
            controller=controller,
            timeout_penalty=settings.timeout_penalty,
        )
        view = stream.view(outcome.timesteps, settings.horizon)
        belief = method.belief
        traces.append(
            TaskTrace(
                task=task,
                reliability=scenario.schedule[task],
                assumed=tracked.values[0] if tracked.values else float("nan"),
                posterior=(
                    belief.posterior(view) if isinstance(belief, BetaBelief) else None
                ),
                steps=steps_of(
                    outcome,
                    stream.evaluator_records()[answers_before:],
                    list(view.audits[audits_before:]),
                ),
                success=outcome.success,
                query_cost=outcome.query_cost,
                audit_cost=outcome.audit_cost,
                failed_executions=outcome.failed_executions,
                cost=outcome.cost(settings.timeout_penalty),
                graph=GraphView.observe(graph),
            )
        )
    return traces


def _selection_rng(split: int, master_seed: int, scenario: int) -> np.random.Generator:
    """The stream's audit-selection generator, as run_stream seeds it."""
    return np.random.default_rng(
        [PROJECT_SEED, split, master_seed, scenario, 0, _AUDIT_SELECTION]
    )


def trace(
    name: str,
    scenario_index: int,
    regime: Regime,
    seed: int,
    split: int = DEVELOPMENT,
) -> StreamTrace:
    """One method of the final evaluation on one development stream."""
    scenario = SCENARIOS[scenario_index]
    config = RunConfig(split=split)
    method, controller = build(
        name, scenario, regime, seed, frozen_choices()[regime], config
    )
    settings = settings_for(regime, config)
    tasks = run_traced(method, scenario, settings, split, seed, controller)
    return StreamTrace(name, scenario, regime, seed, settings.horizon, tuple(tasks))


def cached_trace(
    name: str, scenario_index: int, regime: Regime, seed: int
) -> StreamTrace:
    """trace, read from demo/.cache when it was computed before."""
    key = f"{name}_{scenario_index}_{regime[0]:g}_{regime[1]:g}_{seed}.pkl"
    path = CACHE / key
    if path.exists():
        result = pickle.loads(path.read_bytes())
        assert isinstance(result, StreamTrace)
        return result
    result = trace(name, scenario_index, regime, seed)
    CACHE.mkdir(exist_ok=True)
    path.write_bytes(pickle.dumps(result))
    return result


@dataclass(frozen=True)
class Preset:
    """A prepared comparison for the talk: two methods on one stream, and
    the task to open first."""

    title: str
    scenario: int
    regime: Regime
    seed: int
    methods: tuple[str, str]
    task: int
    story: str


# Development streams chosen, after looking at seeds 0-9, to show each
# mechanism clearly but not at its most extreme (D48). One stream is an
# example, not evidence: the final run's numbers are in the report.
PRESETS = (
    Preset(
        "1 · Execution loop",
        4,
        (0.32, 0.32),
        1,
        ("B0-tuned", "B3-adaptive"),
        41,
        "Task 41: B0 trusts a wrong answer and executes again and again until"
        " the step limit. B3 treats each failed execution as evidence and asks"
        " again. This stream: 5.55 against 3.84 per task (final test, all"
        " scenarios: 6.14 against 4.07).",
    ),
    Preset(
        "2 · Tracking a drop",
        2,
        (0.16, 0.08),
        4,
        ("B1", "B2"),
        38,
        "After the drop from .9 to .7 at task 30, B2, which counts only answers"
        " from the last 5 tasks, is back within .1 of the truth after 3 tasks;"
        " B1, which counts every audit, never is. Task 38: B1 still assumes .88"
        " and fails 9 executions; B2 assumes .77 and asks until it is right.",
    ),
    Preset(
        "3 · Cheap audits",
        4,
        (0.32, 0.08),
        1,
        ("B3-adaptive", "B3-fixed"),
        51,
        "When an audit costs .08, adaptive B3 buys 2.5 audits per task and"
        " costs 0.48 more per task than the fixed schedule (final test: +0.45)."
        " Task 51: its recent audits have pulled its belief down to .5, so it"
        " keeps asking and runs out of steps.",
    ),
    Preset(
        "3 · Dear audits",
        4,
        (0.32, 0.32),
        1,
        ("B3-adaptive", "B3-fixed"),
        30,
        "When an audit costs .32, adaptive B3 buys 0.35 audits per task and"
        " costs 1.34 less per task than the fixed schedule on this stream; the"
        " final test, H3's setting, found 0.23 less. Task 30: it skips the audit"
        " the fixed schedule pays for.",
    ),
)


def _warm(job: tuple[str, int, Regime, int]) -> str:
    cached_trace(*job)
    return job[0]


def warm(workers: int = 4) -> None:
    """Compute every preset's traces into demo/.cache, in parallel."""
    jobs = sorted(
        {(name, p.scenario, p.regime, p.seed) for p in PRESETS for name in p.methods}
    )
    with ProcessPoolExecutor(workers) as pool:
        for job, name in zip(jobs, pool.map(_warm, jobs)):
            print("cached", name, LABELS[name], job[1:])
