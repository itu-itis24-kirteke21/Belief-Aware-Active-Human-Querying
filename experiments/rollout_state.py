"""Public state passed from the evaluator to a rollout controller."""

from dataclasses import dataclass
from typing import Callable, Literal

from experiments.task_stream import StreamView
from modular_query.module_graph import ModuleGraph


@dataclass(frozen=True)
class Action:
    kind: Literal["execute", "query", "audit"]
    module: int | None = None


EXECUTE = Action("execute")
AUDIT = Action("audit")


@dataclass(frozen=True)
class GraphView:
    names: tuple[str, ...]
    parents: tuple[tuple[int, ...], ...]
    confidence: tuple[float, ...]
    query_costs: tuple[float, ...]

    @classmethod
    def observe(cls, graph: ModuleGraph) -> "GraphView":
        """Copy topology, prices and robot-only confidence, without expert calls."""
        modules = graph.topo_order
        indices = {module: index for index, module in enumerate(modules)}
        _, confidence, _ = graph.compute_values(set(), {})
        return cls(
            tuple(module.get_name() for module in modules),
            tuple(
                tuple(indices[p] for p in graph.module_to_parents[m]) for m in modules
            ),
            tuple(confidence[m] for m in modules),
            (0.0,) + tuple(m.get_expert_query_cost() for m in modules[1:]),
        )


@dataclass(frozen=True)
class PlanningView:
    graph: GraphView
    outputs: tuple[bool, ...]
    stream: StreamView
    tasks_left: int
    audit_cost: float
    audit_recent_tasks: int
    audit_cap: int | None
    timeout_penalty: float
    failed_since_query: bool = False


Controller = Callable[[PlanningView], Action]
# The fallback (D38): decides only whether to audit now; the plug-in rule
# makes every other decision.
AuditPlanner = Callable[[PlanningView], bool]
