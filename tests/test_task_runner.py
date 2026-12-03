"""Check experiments/task_runner.py against experiments/run_experiment.py."""

from pathlib import Path

import numpy as np
import pytest

from experiments.run_experiment import run_experiment
from experiments.task_runner import VARIANTS, make_task_graph, run_task
from modular_query.query_strategies.graph_query import GraphQueryStrategy

SIZE = 10
TRIALS = 6
QUERY_COST = 0.32


@pytest.mark.parametrize("expert_confidence", [1.0, 0.6])
@pytest.mark.parametrize("variant", VARIANTS)
def test_run_task_matches_run_experiment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    variant: str,
    expert_confidence: float,
) -> None:
    """Same graphs and expert noise give the same per-trial GraphQuery results."""
    # run_experiment writes logs and plots to relative paths.
    monkeypatch.chdir(tmp_path)
    (tmp_path / "experiments" / "results").mkdir(parents=True)

    expected = run_experiment(
        graph_sizes=[SIZE],
        num_trials=TRIALS,
        correct_answer_cost=0.0,
        incorrect_answer_cost=1.0,
        query_cost=QUERY_COST,
        workload_eps=1.0,
        incorrect_module_count=np.array([0, 0, 0, TRIALS]),
        variant=variant,
        dependency_structure="all_AND",
        correct_module_confidence=1.0,
        incorrect_module_confidence=0.1,
        expert_query_confidence=expert_confidence,
        disable_mip=True,
        query_cost_noise_width_fraction=0.0,
    )["Graph Query"]

    rng = np.random.default_rng(0)  # run_experiment's default seed
    for trial in range(TRIALS):
        graph = make_task_graph(
            rng.spawn(1)[0],
            num_modules=SIZE,
            query_cost=QUERY_COST,
            expert_confidence=expert_confidence,
        )
        outcome = run_task(
            graph,
            variant,
            GraphQueryStrategy(0.0, 1.0, workload_eps=1.0),
            horizon=2 * SIZE,
            expert_rng=np.random.default_rng(0),
        )
        assert outcome.success == expected["total_correct"][SIZE][trial]
        assert outcome.query_cost == pytest.approx(
            expected["query_cost_total"][SIZE][trial]
        )
        assert outcome.n_queries == expected["total_queries"][SIZE][trial]
        assert outcome.timesteps == expected["total_timesteps"][SIZE][trial]
        assert outcome.n_executions == expected["total_executions"][SIZE][trial]
        assert (
            outcome.failed_executions == expected["total_failed_attempts"][SIZE][trial]
        )
        assert outcome.task_cost == pytest.approx(
            expected["total_task_cost"][SIZE][trial]
        )
        assert outcome.decisions.count("E") == outcome.n_executions
