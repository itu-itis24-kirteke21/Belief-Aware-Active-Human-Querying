"""Tests for demo/trace.py: the traced runs equal the final evaluation's."""

from dataclasses import asdict

import pytest

from demo.trace import METHODS, build, frozen_choices, run_traced
from experiments.final_evaluation import (
    REGIMES,
    Frozen,
    RunConfig,
    evaluate,
    pilot_scenarios,
    settings_for,
)
from experiments.protocol import DEVELOPMENT
from experiments.rollout import RolloutSettings


def test_frozen_choices_match_the_final_run() -> None:
    """The manifest gives one choice per price setting, as D44 records."""
    choices = frozen_choices()
    assert {regime: choice.c for regime, choice in choices.items()} == {
        (0.16, 0.08): 0.8,
        (0.16, 0.32): 0.8,
        (0.32, 0.08): 0.9,
        (0.32, 0.32): 0.9,
    }
    assert all(choice.window == 5 and choice.audits == 1 for choice in choices.values())


def test_default_rollout_is_the_final_runs() -> None:
    """build uses RunConfig's rollout; the final run used the same."""
    assert asdict(RolloutSettings()) == {
        "samples": 16,
        "tasks": 1,
        "steps_per_task": 8,
        "query_candidates": 3,
        "belief_mode": "sample",
    }


@pytest.mark.parametrize("regime", [REGIMES[0], REGIMES[3]])
def test_traced_runs_equal_evaluate(regime: tuple[float, float]) -> None:
    """Every method's traced run gives evaluate's end-to-end rows, and its
    steps add up to the outcome's counts and costs."""
    config = RunConfig(smoke=True, split=DEVELOPMENT)
    scenario = pilot_scenarios(True)[0]
    frozen = Frozen(0.9, 0.9, 10.0, 1, 5, {scenario.index: 0.8})
    seed = 3
    rows, _ = evaluate((regime, scenario, seed, frozen, config))
    settings = settings_for(regime, config)
    for name in METHODS:
        method, controller = build(name, scenario, regime, seed, frozen, config)
        traced = run_traced(method, scenario, settings, DEVELOPMENT, seed, controller)
        expected = [
            row for row in rows if row["method"] == name and row["run"] == "end-to-end"
        ]
        assert len(traced) == len(expected) == scenario.num_tasks, name
        for task, row in zip(traced, expected):
            assert task.cost == pytest.approx(row["cost"]), name
            assert task.success == row["success"], name
            assert task.count("query") == row["n_queries"], name
            assert task.count("audit") == row["n_audits"], name
            assert task.failed_executions == row["failed_executions"], name
            assert task.assumed == pytest.approx(row["assumed_start"]), name
            executions = [step for step in task.steps if step.kind == "execute"]
            assert sum(step.ok for step in executions) == int(task.success), name
            assert len(task.steps) == row["timesteps"], name
