"""Tests for the step 03 baselines (B0-B2) and the evaluation protocol.

See docs/baselines/README.md. B1 and B2 must pass the step 02 leakage
scenarios V8 and V9 (D18); test_b1_b2_pass_v8 and test_b1_b2_pass_v9 repeat
them with the baselines' beliefs and audit schedule.
"""

from typing import Sequence, cast

import numpy as np
import pandas as pd
import pytest

from experiments.baselines import (
    BetaBelief,
    FixedAuditSchedule,
    FixedBelief,
    ReplayedAudits,
    b0,
    b1,
    b2,
)
from experiments.protocol import (
    DEVELOPMENT,
    TEST,
    StreamSettings,
    abrupt,
    collect_audits,
    paired_cluster_bootstrap,
    per_seed,
    run_stream,
    stationary,
    task_seed,
)
from experiments.task_runner import TaskOutcome, make_task_graph, run_task
from experiments.task_stream import (
    AnswerRecord,
    AuditResult,
    StreamView,
    TaskStream,
    abrupt_change,
    linear_drift,
)
from modular_query.query_strategies.graph_query import GraphQueryStrategy

SETTINGS = StreamSettings()
SCHEDULE = FixedAuditSchedule(per_task=2)


def _audit(record_id: int, acquired: int, audited: int, correct: bool) -> AuditResult:
    record = AnswerRecord(record_id, acquired, "m1", (("state", True),), True)
    return AuditResult(record, correct, audited)


def _view(task: int, audits: Sequence[AuditResult], steps: int = 0) -> StreamView:
    return StreamView(task, steps, 40, (), tuple(audits), can_audit=True)


def test_beta_belief_counts_labels() -> None:
    """Prior from mean and strength; each label adds to alpha or beta."""
    belief = BetaBelief.from_mean(0.8, 10)
    assert belief.posterior(_view(0, [])) == pytest.approx((8.0, 2.0))
    audits = [_audit(0, 0, 1, True), _audit(1, 0, 1, False), _audit(2, 0, 1, False)]
    assert belief.posterior(_view(1, audits)) == pytest.approx((9.0, 4.0))
    assert belief(_view(1, audits)) == pytest.approx(9 / 13)


def test_window_uses_acquisition_time_not_audit_time() -> None:
    """B2 counts a record by the task in which the answer was given. A
    record acquired in task 0 and audited in task 9 is outside a window of
    3 at task 9; one acquired in task 7 and audited in task 9 is inside."""
    old = _audit(0, acquired=0, audited=9, correct=False)
    recent = _audit(1, acquired=7, audited=8, correct=True)
    belief = BetaBelief(1.0, 1.0, window=3)
    assert belief.counted(_view(9, [old, recent])) == [recent]
    assert belief.posterior(_view(9, [old, recent])) == (2.0, 1.0)
    # B1 counts both.
    assert BetaBelief(1.0, 1.0).posterior(_view(9, [old, recent])) == (2.0, 2.0)


def test_assumed_value_is_clipped_at_the_floor() -> None:
    """A posterior mean below the floor is assumed as the floor."""
    wrong = [_audit(i, 0, 1, False) for i in range(20)]
    belief = BetaBelief(1.0, 1.0, floor=0.5)
    assert belief.mean(_view(1, wrong)) < 0.5
    assert belief(_view(1, wrong)) == 0.5
    assert FixedBelief(0.7)(_view(1, wrong)) == 0.7


def test_fixed_schedule_audits_only_at_the_start_of_a_task() -> None:
    """per_task audits before the first query; none later in the task."""
    schedule = FixedAuditSchedule(per_task=2)
    assert schedule(_view(3, [], steps=0))
    assert schedule(_view(3, [_audit(0, 2, 3, True)], steps=1))
    assert not schedule(_view(3, [_audit(0, 2, 3, True), _audit(1, 2, 3, True)], 2))
    # One audit, then a query: no more audits in this task.
    assert not schedule(_view(3, [_audit(0, 2, 3, True)], steps=2))
    # Audits of earlier tasks do not count toward this task's budget.
    assert schedule(_view(4, [_audit(0, 2, 3, True), _audit(1, 2, 3, True)], 0))
    every_other = FixedAuditSchedule(per_task=1, every=2)
    assert not every_other(_view(3, []))
    assert every_other(_view(4, []))


def test_b0_never_audits_and_pays_no_audit_cost() -> None:
    """B0 cannot use labels, so it buys none."""
    scenario = stationary(0, "s", 0.8, 4)
    run = run_stream(b0(0.9), scenario, SETTINGS, DEVELOPMENT, 0)
    assert not run.audits
    assert all(r["n_audits"] == 0 and r["audit_cost"] == 0.0 for r in run.rows)
    assert all(r["assumed_start"] == 0.9 for r in run.rows)


def test_b1_learns_from_its_audits() -> None:
    """At reliability 0.6 with a prior at 0.9, B1's assumed value falls and
    its error shrinks; every audit is paid and uses a step."""
    scenario = stationary(0, "s", 0.6, 25)
    run = run_stream(b1(0.9, 2, SCHEDULE), scenario, SETTINGS, DEVELOPMENT, 0)
    rows = pd.DataFrame(run.rows)
    assert rows["assumed_start"].iloc[0] == pytest.approx(0.9)  # no audits yet
    assert rows["n_audits"].iloc[0] == 0  # empty pool in the first task
    assert (rows["n_audits"].iloc[1:] <= 2).all()
    assert rows["audit_cost"].sum() == pytest.approx(
        SETTINGS.audit_cost * rows["n_audits"].sum()
    )
    assert len(run.audits) == rows["n_audits"].sum() > 20
    assert rows["abs_error"].iloc[-5:].mean() < rows["abs_error"].iloc[0]


def test_b2_forgets_the_old_regime() -> None:
    """After a drop from 0.95 to 0.6 at task 15, B2 (W = 5) counts only
    labels of answers acquired in the new regime from task 20 on, while B1
    still counts the old ones; both learn from paid audits."""
    scenario = abrupt(0, "drop", 0.95, 0.6, 15, 40)
    window = BetaBelief.from_mean(0.9, 2, window=5)
    run = run_stream(b2(0.9, 2, 5, SCHEDULE), scenario, SETTINGS, DEVELOPMENT, 0)
    for task in range(20, 40):
        view = _view(task, [a for a in run.audits if a.task <= task])
        counted = window.counted(view)
        assert counted and all(a.record.task >= 15 for a in counted)
        assert any(a.record.task < 15 for a in view.audits)
    b2_end = [r["assumed_start"] for r in run.rows][20:]
    assert all(
        value == pytest.approx(window(_view(t, [a for a in run.audits if a.task <= t])))
        for t, value in zip(range(20, 40), b2_end)
    )


# V8 and V9 for B1 and B2 (D18).
def _draws_outside(low: float, high: float, seed: list[int]) -> list[float]:
    draws = np.random.default_rng(seed).uniform(size=500)
    return [float(u - low) if low <= u < high else float(u) for u in draws]


class _ScriptedDraws:
    def __init__(self, draws: Sequence[float]) -> None:
        self._draws = list(draws)

    def random(self) -> float:
        """The next draw."""
        return self._draws.pop(0)


def _run(
    method_belief: BetaBelief, schedule: Sequence[float], selection: str = "recent"
) -> tuple[list[TaskOutcome], TaskStream]:
    stream = TaskStream(
        schedule,
        audit_cost=0.16,
        max_audits_per_task=3,
        selection=selection,
        recent_tasks=2,
        selection_rng=np.random.default_rng(7),
    )
    outcomes = []
    for task in range(len(schedule)):
        outcomes.append(
            run_task(
                make_task_graph(np.random.default_rng([12, task])),
                "conservative",
                GraphQueryStrategy(0.0, 1.0, workload_eps=1.0),
                horizon=40,
                expert_rng=cast(
                    np.random.Generator,
                    _ScriptedDraws(_draws_outside(0.6, 0.9, [12, task, 1])),
                ),
                combine_answers=True,
                skip_unworthy_queries=True,
                stream=stream,
                auditor=SCHEDULE,
                belief=method_belief,
            )
        )
    return outcomes, stream


@pytest.mark.parametrize("selection", ["recent", "uniform"])
@pytest.mark.parametrize(
    "belief", [BetaBelief.from_mean(0.8, 2), BetaBelief.from_mean(0.8, 2, window=2)]
)
def test_b1_b2_pass_v8(belief: BetaBelief, selection: str) -> None:
    """Same answers under four hidden schedules: B1 and B2 make the same
    decisions and audits and assume the same values."""
    schedules = [
        (0.9,) * 5,
        abrupt_change(0.9, 0.6, 1, 5),
        abrupt_change(0.9, 0.6, 4, 5),
        linear_drift(0.9, 0.6, 0, 4, 5),
    ]
    runs = [_run(belief, s, selection) for s in schedules]
    reference_outcomes, reference_stream = runs[0]
    reference_view = reference_stream.view(0, 40)
    assert reference_view.audits
    assert any(not r.correct for r in reference_stream.evaluator_records())
    for outcomes, stream in runs:
        assert outcomes == reference_outcomes
        assert stream.view(0, 40) == reference_view


def test_b1_b2_pass_v9() -> None:
    """Beliefs read labels only through audits: hidden labels of unaudited
    records do not move them."""
    stream = TaskStream([0.0, 0.0, 0.0], audit_cost=0.16)
    for task in range(2):
        graph = make_task_graph(np.random.default_rng([13, task]))
        stream.start_task(graph)
        graph.root.set_state(True)  # type: ignore[attr-defined]
        graph.compute_values({"module_1"}, {})
        stream.end_task()
    assert len(stream.evaluator_records()) == 2
    belief = BetaBelief.from_mean(0.9, 10)
    stream.start_task(make_task_graph(np.random.default_rng([13, 2])))
    assert belief(stream.view(0, 40)) == pytest.approx(0.9)  # nothing audited
    stream.audit()
    assert belief(stream.view(1, 40)) == pytest.approx(9 / 11)
    stream.end_task()


def test_controlled_run_replays_the_collector_audits() -> None:
    """Every method sees the collector's labels at the collector's tasks and
    buys no audits itself."""
    scenario = abrupt(0, "drop", 0.9, 0.6, 5, 12)
    collector = b1(0.9, 2, SCHEDULE)
    replay, collected = collect_audits(collector, scenario, SETTINGS, DEVELOPMENT, 0)
    assert replay.audits == collected.audits and replay.audits
    seen: dict[str, list[float]] = {}
    for method in (b1(0.9, 2, SCHEDULE), b2(0.9, 2, 3, SCHEDULE)):
        run = run_stream(method, scenario, SETTINGS, DEVELOPMENT, 0, replay=replay)
        assert all(r["n_audits"] == 0 for r in run.rows)
        assert run.audits == replay.audits
        seen[method.name] = [r["assumed_start"] for r in run.rows]
    # B1 under replay assumes exactly what the collector (also B1) assumed.
    assert seen["B1"] == [r["assumed_start"] for r in collected.rows]
    # Replayed audits up to task k only.
    view = StreamView(4, 0, 40, (), (), can_audit=False)
    assert all(a.task <= 4 for a in replay.view(view).audits)
    assert len(ReplayedAudits(()).view(view).audits) == 0


def test_methods_meet_the_same_tasks() -> None:
    """Graphs and noise depend on split, seed, scenario, stream and task,
    not on the method; development and test differ."""
    a = task_seed(DEVELOPMENT, 3, 1, 0, 7, 0).random(4)
    assert np.array_equal(a, task_seed(DEVELOPMENT, 3, 1, 0, 7, 0).random(4))
    assert not np.array_equal(a, task_seed(TEST, 3, 1, 0, 7, 0).random(4))
    scenario = stationary(0, "s", 1.0, 3)
    rows_09 = run_stream(b0(0.9), scenario, SETTINGS, DEVELOPMENT, 1).rows
    rows_09_again = run_stream(b0(0.9), scenario, SETTINGS, DEVELOPMENT, 1).rows
    strip = ("cpu_s",)
    assert [{k: v for k, v in r.items() if k not in strip} for r in rows_09] == [
        {k: v for k, v in r.items() if k not in strip} for r in rows_09_again
    ]


def test_paired_cluster_bootstrap_resamples_master_seeds() -> None:
    """A constant paired difference gives a zero-width interval; the pairing
    is by master seed, so a large shared seed effect does not widen it."""
    seeds = np.arange(10)
    shared = np.random.default_rng(0).normal(0, 50, size=10)
    rows = pd.concat(
        [
            pd.DataFrame({"method": "a", "master_seed": seeds, "cost": shared + 1.5}),
            pd.DataFrame({"method": "b", "master_seed": seeds, "cost": shared}),
        ]
    )
    result = paired_cluster_bootstrap(rows, "a", "b", "cost", n_boot=500)
    assert result["mean_diff"] == pytest.approx(1.5)
    assert result["low"] == pytest.approx(1.5)
    assert result["high"] == pytest.approx(1.5)
    assert result["n_seeds"] == 10


def test_per_seed_averages_tasks_within_a_seed() -> None:
    """The bootstrap unit is the master seed: tasks and streams are
    averaged first."""
    rows = pd.DataFrame(
        {
            "method": ["a"] * 4,
            "scenario": ["s"] * 4,
            "master_seed": [0, 0, 1, 1],
            "task": [0, 1, 0, 1],
            "cost": [1.0, 3.0, 5.0, 7.0],
        }
    )
    means = per_seed(rows, "cost")
    assert means["cost"].tolist() == [2.0, 6.0]
    assert per_seed(rows, "cost", tasks=[1])["cost"].tolist() == [3.0, 7.0]


def _stream_with_answers(
    answers_per_task: Sequence[int], selection: str, recent_tasks: int, seed: int = 0
) -> TaskStream:
    """A stream whose finished tasks gave the given numbers of answers; the
    next task is running."""
    stream = TaskStream(
        [0.5] * (len(answers_per_task) + 1),
        audit_cost=0.16,
        selection=selection,
        recent_tasks=recent_tasks,
        selection_rng=np.random.default_rng(seed),
    )
    for task, n in enumerate(answers_per_task):
        graph = make_task_graph(np.random.default_rng([14, task]))
        graph.root.set_state(True)  # type: ignore[attr-defined]
        graph.reset_expert_value_rng(np.random.default_rng([15, task]))
        stream.start_task(graph)
        for _ in range(n):
            graph.compute_values({"module_1"}, {})
        stream.end_task()
    stream.start_task(make_task_graph(np.random.default_rng([14, 99])))
    return stream


def test_uniform_selection_draws_from_the_recent_tasks_only() -> None:
    """D28: the pool is the unaudited records of the last recent_tasks
    tasks; each is audited at most once; recent-first is D16's rule."""
    stream = _stream_with_answers([3, 2, 4], "uniform", recent_tasks=2)
    pool = stream.audit_pool()
    assert {r.task for r in pool} == {1, 2} and len(pool) == 6
    audited = [stream.audit().record for _ in range(6)]
    assert sorted(r.record_id for r in audited) == [r.record_id for r in pool]
    assert not stream.can_audit()  # task 0's records are outside the pool
    assert len(stream.eligible_records()) == 3

    recent = _stream_with_answers([3, 2, 4], "recent", recent_tasks=2)
    assert [r.record_id for r in recent.audit_pool()] == [8]


def test_uniform_selection_is_uniform_and_seeded() -> None:
    """Every record of the pool is equally likely; the draw is reproducible."""
    counts = np.zeros(6)
    for seed in range(3000):
        stream = _stream_with_answers([3, 3], "uniform", recent_tasks=2, seed=seed)
        counts[stream.audit().record.record_id] += 1
    assert np.all(np.abs(counts / 3000 - 1 / 6) < 0.03)
    first = _stream_with_answers([3, 3], "uniform", 2, seed=5).audit().record
    again = _stream_with_answers([3, 3], "uniform", 2, seed=5).audit().record
    assert first == again
    with pytest.raises(AssertionError):
        TaskStream([0.9], audit_cost=0.16, selection="uniform")  # needs an rng
