"""Evaluation protocol for B0-B2 (and later B3): streams, seeds, runs and
paired statistics.

Roadmap step 03; see ``docs/baselines/README.md``.

- **Seeds.** Every random draw comes from
  ``(PROJECT_SEED, split, master_seed, scenario, stream, task, purpose)``.
  The development split (0) is for tuning and pilots, the test split (1)
  for the frozen evaluation only. Graphs and expert noise do not depend on
  the method, so all methods of one master seed meet the same tasks
  (common random numbers).
- **End-to-end run.** Each method runs the stream itself: it buys its own
  audits (B1, B2) and its beliefs come from its own records.
- **Controlled run.** A collector runs the stream first. Every method then
  runs the same stream, but its belief reads the collector's audit
  results, at the tasks the collector made them. Methods do not audit,
  so they pay no audit cost; the collector's audit cost is the same for
  all of them and is reported separately.
- **Statistics.** The independent unit is the master seed. A paired
  cluster bootstrap resamples master seeds and keeps every method's
  results of a seed together.
"""

import time
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np
import pandas as pd

from experiments.baselines import Baseline, Belief, ReplayedAudits
from experiments.rollout_state import AuditPlanner, Controller
from experiments.task_runner import TIMEOUT_PENALTY, make_task_graph, run_task
from experiments.task_stream import (
    AuditResult,
    EvaluatorRecord,
    StreamView,
    TaskStream,
    abrupt_change,
)
from modular_query.query_strategies.graph_query import GraphQueryStrategy

PROJECT_SEED = 406
DEVELOPMENT, TEST = 0, 1
SPLITS = {"development": DEVELOPMENT, "test": TEST}

# Purposes within a task's seed.
_GRAPH, _NOISE = 0, 1
# Purpose of the stream-level generator that picks audited records.
_AUDIT_SELECTION = 2


@dataclass(frozen=True)
class Scenario:
    """A hidden reliability schedule, identified by a stable index."""

    index: int
    name: str
    schedule: tuple[float, ...]

    @property
    def num_tasks(self) -> int:
        """Stream length."""
        return len(self.schedule)


def stationary(index: int, name: str, value: float, num_tasks: int) -> Scenario:
    """Constant reliability."""
    return Scenario(index, name, (value,) * num_tasks)


def abrupt(
    index: int, name: str, before: float, after: float, change: int, num_tasks: int
) -> Scenario:
    """One abrupt change before task `change`."""
    return Scenario(index, name, abrupt_change(before, after, change, num_tasks))


@dataclass(frozen=True)
class StreamSettings:
    """Everything about a stream except the reliability schedule and the
    method. Defaults are the step 01/02 main setting (D12, D17)."""

    rule: str = "conservative"
    combine_answers: bool = True
    skip_unworthy_queries: bool = True
    horizon: int = 40
    num_modules: int = 10
    num_failures: int = 3
    module_confidences: tuple[float, float] = (1.0, 0.1)
    query_cost: float = 0.32
    audit_cost: float = 0.16
    max_audits_per_task: int | None = 3
    audit_selection: str = "uniform"  # D28; "recent" is D16's rule
    audit_recent_tasks: int = 5
    timeout_penalty: float = TIMEOUT_PENALTY


def task_seed(
    split: int, master_seed: int, scenario: int, stream: int, task: int, purpose: int
) -> np.random.Generator:
    """The generator for one purpose of one task."""
    return np.random.default_rng(
        [PROJECT_SEED, split, master_seed, scenario, stream, task, purpose]
    )


def _graph_query() -> GraphQueryStrategy:
    return GraphQueryStrategy(0.0, 1.0, workload_eps=1.0)


class _Tracked:
    """A belief that remembers the values it returned."""

    def __init__(self, belief: Belief) -> None:
        self.belief = belief
        self.values: list[float] = []

    def __call__(self, view: StreamView) -> float:
        value = self.belief(view)
        self.values.append(value)
        return value


@dataclass(frozen=True)
class StreamRun:
    """One method on one stream: per-task rows, the audits its belief saw,
    and (evaluation only) every answer it collected with hidden fields."""

    rows: list[dict[str, Any]]
    audits: tuple[AuditResult, ...]
    records: tuple[EvaluatorRecord, ...] = ()


def run_stream(
    method: Baseline,
    scenario: Scenario,
    settings: StreamSettings,
    split: int,
    master_seed: int,
    stream_index: int = 0,
    replay: ReplayedAudits | None = None,
    controller: Controller | None = None,
    audit_planner: AuditPlanner | None = None,
) -> StreamRun:
    """Run one method on one stream.

    Without replay this is the end-to-end run. With replay (controlled run)
    the method's belief reads the replayed audits and the method does not
    audit.

    A controller (B3) replaces the method's rule and auditor. An
    audit_planner (the fallback, D38) replaces only its auditor; it runs
    end to end, since methods do not audit in a controlled run.

    Each row is one task. A task index counts tasks; timesteps counts its
    decision steps (queries, audits and executions). cpu_s is the task's
    process time, decision rule included. assumed_start / assumed_end are
    the reliability assumed at the first and last decision.
    """
    if split not in SPLITS.values():
        raise ValueError(f"Unknown split {split}")
    if audit_planner is not None and (replay is not None or controller is not None):
        raise ValueError("An audit planner runs end to end and without a controller.")
    stream = TaskStream(
        scenario.schedule,
        audit_cost=settings.audit_cost,
        max_audits_per_task=settings.max_audits_per_task,
        selection=settings.audit_selection,
        recent_tasks=settings.audit_recent_tasks,
        selection_rng=np.random.default_rng(
            [
                PROJECT_SEED,
                split,
                master_seed,
                scenario.index,
                stream_index,
                _AUDIT_SELECTION,
            ]
        ),
    )
    belief = method.belief if replay is None else replay.belief(method.belief)
    auditor = method.auditor if replay is None else None
    rows: list[dict[str, Any]] = []
    for task in range(scenario.num_tasks):
        graph = make_task_graph(
            task_seed(split, master_seed, scenario.index, stream_index, task, _GRAPH),
            num_modules=settings.num_modules,
            num_failures=settings.num_failures,
            module_confidences=settings.module_confidences,
            query_cost=settings.query_cost,
        )
        tracked = _Tracked(belief)
        start = time.process_time()
        outcome = run_task(
            graph,
            settings.rule,
            _graph_query(),
            settings.horizon,
            task_seed(split, master_seed, scenario.index, stream_index, task, _NOISE),
            combine_answers=settings.combine_answers,
            skip_unworthy_queries=settings.skip_unworthy_queries,
            stream=stream,
            auditor=auditor if controller is None and audit_planner is None else None,
            belief=tracked,
            controller=controller,
            timeout_penalty=settings.timeout_penalty,
            audit_planner=audit_planner,
        )
        assumed = tracked.values
        cpu_s = time.process_time() - start
        reliability = scenario.schedule[task]
        rows.append(
            {
                "method": method.name,
                "run": "end-to-end" if replay is None else "controlled",
                "scenario": scenario.name,
                "split": split,
                "master_seed": master_seed,
                "stream": stream_index,
                "task": task,
                "true_reliability": reliability,
                "assumed_start": assumed[0] if assumed else np.nan,
                "assumed_end": assumed[-1] if assumed else np.nan,
                "abs_error": abs(assumed[0] - reliability) if assumed else np.nan,
                "success": outcome.success,
                "timed_out": outcome.timed_out,
                "n_queries": outcome.n_queries,
                "n_audits": outcome.n_audits,
                "n_executions": outcome.n_executions,
                "failed_executions": outcome.failed_executions,
                "timesteps": outcome.timesteps,
                "query_cost": round(outcome.query_cost, 6),
                "audit_cost": round(outcome.audit_cost, 6),
                "cost": round(outcome.cost(settings.timeout_penalty), 6),
                "cpu_s": cpu_s,
            }
        )
    audits = stream.view(0, settings.horizon).audits
    return StreamRun(
        rows,
        audits if replay is None else replay.audits,
        tuple(stream.evaluator_records()),
    )


def label_selection(run: StreamRun) -> list[dict[str, Any]]:
    """Evaluation only: share of right answers among the records a method
    audited and among all its records, per reliability level.

    A difference shows selection bias in which records get audited.
    """
    out = []
    for level in sorted({r.reliability for r in run.records}):
        records = [r for r in run.records if r.reliability == level]
        audited = [r for r in records if r.audited]
        out.append(
            {
                "reliability": level,
                "n_records": len(records),
                "right_records": sum(r.correct for r in records),
                "n_audited": len(audited),
                "right_audited": sum(r.correct for r in audited),
            }
        )
    return out


def collect_audits(
    collector: Baseline,
    scenario: Scenario,
    settings: StreamSettings,
    split: int,
    master_seed: int,
    stream_index: int = 0,
) -> tuple[ReplayedAudits, StreamRun]:
    """Run the collector end to end and return its audit results for replay."""
    assert collector.audits, "The collector must audit."
    run = run_stream(collector, scenario, settings, split, master_seed, stream_index)
    return ReplayedAudits(run.audits), run


def per_seed(
    rows: pd.DataFrame, metric: str, tasks: Sequence[int] | None = None
) -> pd.DataFrame:
    """Mean of metric per (method, scenario, master seed), over the given
    tasks (all if None) and the seed's streams."""
    if tasks is not None:
        rows = rows[rows["task"].isin(list(tasks))]
    return (
        rows.groupby(["method", "scenario", "master_seed"])[metric]
        .mean()
        .rename(metric)
        .reset_index()
    )


def paired_cluster_bootstrap(
    seed_means: pd.DataFrame,
    method_a: str,
    method_b: str,
    metric: str,
    n_boot: int = 10_000,
    rng: np.random.Generator | None = None,
) -> dict[str, float]:
    """Mean of (a - b) over master seeds with a 95% percentile interval.

    seed_means has one row per (method, master_seed) for one scenario
    (from per_seed). A resample draws master seeds with replacement and
    keeps both methods' results of each drawn seed together.
    """
    rng = rng or np.random.default_rng([PROJECT_SEED, 99])
    wide = seed_means.pivot(index="master_seed", columns="method", values=metric)
    diff = (wide[method_a] - wide[method_b]).dropna().to_numpy()
    assert len(diff) > 1, "Need at least two master seeds."
    draws = rng.integers(0, len(diff), size=(n_boot, len(diff)))
    boot = diff[draws].mean(axis=1)
    low, high = np.percentile(boot, [2.5, 97.5])
    return {
        "mean_diff": float(diff.mean()),
        "low": float(low),
        "high": float(high),
        "n_seeds": float(len(diff)),
    }
