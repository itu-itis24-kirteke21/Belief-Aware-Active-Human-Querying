"""Tests for separating an expert's true accuracy from its assumed confidence."""

from typing import Any

import numpy as np

from modular_query.module_graph import ModuleGraph
from modular_query.module_utils import create_module
from modular_query.modules import ActionModule, StateModule


def _and_gate(inputs: dict[str, Any]) -> bool:
    return all(inputs.values())


def _broken(_inputs: dict[str, Any]) -> tuple[Any, float]:
    return False, 0.1


def _working(inputs: dict[str, Any]) -> tuple[Any, float]:
    return _and_gate(inputs), 1.0


def _graph(expert_query_confidence: float) -> ModuleGraph:
    """State -> broken middle module -> action, with state True."""
    state = StateModule()
    middle = create_module("middle", _broken, 0.5, _and_gate)
    action = create_module(
        "action", _working, 0.5, _and_gate, ActionModule  # type: ignore[type-abstract]
    )
    graph = ModuleGraph(
        {state: [], middle: [state], action: [middle]},
        expert_query_confidence=expert_query_confidence,
        expert_value_rng=np.random.default_rng(0),
    )
    state.set_state(True)
    return graph


def _query_middle(graph: ModuleGraph) -> tuple[Any, float]:
    """Query the expert for the middle module; return its value and confidence."""
    values, confidences, _ = graph.compute_values({"middle"}, {})
    middle = graph.get_module_by_name("middle")
    assert middle is not None
    return values[middle], confidences[middle]


def test_true_accuracy_defaults_to_confidence():
    """Without a separate value, accuracy follows expert_query_confidence."""
    graph = _graph(0.7)
    assert graph.expert_true_accuracy == 0.7
    graph.expert_query_confidence = 0.4
    assert graph.expert_true_accuracy == 0.4


def test_true_accuracy_changes_answers_not_confidence():
    """Accuracy decides whether answers are right; confidence stays assumed."""
    graph = _graph(0.9)

    graph.expert_true_accuracy = 0.0
    for _ in range(20):
        assert _query_middle(graph) == (False, 0.9)  # the correct value is True

    graph.expert_true_accuracy = 1.0
    for _ in range(20):
        assert _query_middle(graph) == (True, 0.9)

    graph.expert_true_accuracy = None
    assert graph.expert_true_accuracy == 0.9
