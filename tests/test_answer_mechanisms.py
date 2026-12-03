"""Tests for combining repeated expert answers and skipping unworthy queries."""

import numpy as np
import pytest

from experiments.task_runner import make_task_graph, run_task
from modular_query.module_graph import combine_expert_answers
from modular_query.query_strategies.graph_query import GraphQueryStrategy


def test_single_answer_keeps_confidence():
    """One answer gives the assumed confidence, as in the original code."""
    assert combine_expert_answers([True], 0.6) == (True, pytest.approx(0.6))
    assert combine_expert_answers([False], 0.9) == (False, pytest.approx(0.9))


def test_agreeing_answers_raise_confidence():
    """Two agreeing answers: c^2 / (c^2 + (1 - c)^2)."""
    value, confidence = combine_expert_answers([True, True], 0.6)
    assert value is True
    assert confidence == pytest.approx(0.36 / (0.36 + 0.16))


def test_majority_and_ties():
    """The majority wins with its margin; a tie gives 0.5 and the latest answer."""
    value, confidence = combine_expert_answers([True, False, False], 0.7)
    assert value is False
    assert confidence == pytest.approx(0.7)
    assert combine_expert_answers([True, False], 0.7) == (False, 0.5)
    assert combine_expert_answers([True, False], 1.0) == (False, 0.5)


def _outcomes(
    variant: str, combine: bool, skip: bool, assumed: float, accuracy: float = 0.9
) -> list:
    outcomes = []
    for task in range(5):
        graph = make_task_graph(
            np.random.default_rng([7, task]), expert_confidence=assumed
        )
        graph.expert_true_accuracy = accuracy
        outcomes.append(
            run_task(
                graph,
                variant,
                GraphQueryStrategy(0.0, 1.0, workload_eps=1.0),
                horizon=20,
                expert_rng=np.random.default_rng([7, task, 1]),
                combine_answers=combine,
                skip_unworthy_queries=skip,
            )
        )
    return outcomes


def test_options_do_nothing_with_correct_certain_answers():
    """Assumed 1.0 and every answer right: both options change nothing."""
    for variant in ("balanced-2", "conservative"):
        assert _outcomes(variant, False, False, 1.0, 1.0) == _outcomes(
            variant, True, True, 1.0, 1.0
        )


def test_skip_does_nothing_at_full_confidence():
    """At assumed 1.0 Workload-Aware asks every failing module anyway."""
    assert _outcomes("balanced-2", False, False, 1.0) == _outcomes(
        "balanced-2", False, True, 1.0
    )


def test_skip_asks_every_failing_module():
    """Workload-Aware with skipping asks all three failing modules at 0.6.

    Without skipping it stops after the first answer (query cost 0.32).
    """
    for outcome in _outcomes("balanced-2", False, False, 0.6):
        assert outcome.n_queries == 1
    for outcome in _outcomes("balanced-2", False, True, 0.6):
        assert len({d for d in outcome.decisions if d.startswith("Q:")}) == 3


def test_combining_lets_until_confident_execute():
    """Query-Until-Confident at 0.7 never executes unless answers combine."""
    assert all(
        o.n_executions == 0 for o in _outcomes("conservative", False, False, 0.7)
    )
    assert any(o.n_executions > 0 for o in _outcomes("conservative", True, False, 0.7))
