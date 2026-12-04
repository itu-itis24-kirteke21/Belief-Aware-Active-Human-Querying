"""A stream of recovery tasks with one simulated human: answer records and audits.

Implements the step 02 rules in ``docs/simulator_rules/README.md``:

- The human's true reliability comes from a schedule that is hidden from
  policies. It is set at the start of each task and stays fixed within it.
- Every human answer becomes a record: the module, its inputs when it was
  asked, the answer, and the task in which the answer was given (its
  acquisition time). Whether the answer was right is decided when it is
  given and stays hidden until the record is audited.
- A record can be audited from the task after the one in which it was given,
  and only once. An audit returns whether the answer was right for the
  saved inputs. Which record is audited: with selection="recent" (D16),
  the most recent eligible record; with selection="uniform" (D28, used by
  the experiments), a record drawn uniformly from the unaudited records of
  the last `recent_tasks` tasks.

``experiments.task_runner.run_task`` runs one task of a stream and charges
audits. Policies may read only ``StreamView``; the schedule and the hidden
labels are for evaluation (``TaskStream.evaluator_records``).
"""

from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

from modular_query.module_graph import ModuleGraph


@dataclass(frozen=True)
class AnswerRecord:
    """One human answer, as the policy knows it: everything but its
    correctness.

    record_id is the order in which answers were given across the stream;
    task is the task in which the answer was given.
    """

    record_id: int
    task: int
    module: str
    inputs: tuple[tuple[str, Any], ...]
    answer: Any


@dataclass(frozen=True)
class AuditResult:
    """What an audit tells the policy: whether the answer was right for its
    saved inputs.

    task is the task during which the audit was made, not the one in
    which the answer was given (that is record.task).
    """

    record: AnswerRecord
    correct: bool
    task: int


@dataclass(frozen=True)
class StreamView:
    """What a policy may see of the stream at a decision step."""

    task: int
    steps_used: int
    horizon: int
    records: tuple[AnswerRecord, ...]
    audits: tuple[AuditResult, ...]
    can_audit: bool


@dataclass(frozen=True)
class EvaluatorRecord:
    """A record with its hidden fields, for evaluation only."""

    record: AnswerRecord
    correct: bool
    reliability: float
    audited: bool


def abrupt_change(
    before: float, after: float, change_task: int, num_tasks: int
) -> tuple[float, ...]:
    """Reliability `before` for tasks 0 to change_task - 1, then `after`."""
    assert 0 <= change_task <= num_tasks
    return (before,) * change_task + (after,) * (num_tasks - change_task)


def linear_drift(
    start: float, end: float, first_task: int, last_task: int, num_tasks: int
) -> tuple[float, ...]:
    """Reliability `start` up to first_task, a straight line to `end` at
    last_task, and `end` after it."""
    assert 0 <= first_task < last_task < num_tasks
    schedule = []
    for task in range(num_tasks):
        fraction = min(max((task - first_task) / (last_task - first_task), 0.0), 1.0)
        schedule.append(start + fraction * (end - start))
    return tuple(schedule)


class TaskStream:
    """A stream of tasks answered by one simulated human."""

    def __init__(
        self,
        reliability: Sequence[float],
        audit_cost: float,
        max_audits_per_task: int | None = None,
        selection: str = "recent",
        recent_tasks: int = 5,
        selection_rng: np.random.Generator | None = None,
    ) -> None:
        """reliability[k] is the hidden probability that an answer given in
        task k is right.

        Each audit costs audit_cost and one decision step of the current
        task; max_audits_per_task (None: no cap besides the step cap)
        limits audits per task.

        selection picks the audited record: "recent" takes the most recent
        eligible record (D16); "uniform" draws one uniformly, with
        selection_rng, from the eligible records acquired in the last
        recent_tasks tasks (D28). Recent-first over-represents the last
        answer before a successful execution, so its labels are biased
        upward (docs/baselines/README.md).
        """
        assert selection in ("recent", "uniform"), selection
        assert recent_tasks >= 1
        assert selection == "recent" or selection_rng is not None
        self.selection = selection
        self.recent_tasks = recent_tasks
        self._selection_rng = selection_rng
        assert len(reliability) > 0, "Need at least one task."
        assert all(0.0 <= r <= 1.0 for r in reliability)
        assert audit_cost > 0, "Audits must cost something."
        assert max_audits_per_task is None or max_audits_per_task >= 0
        self.audit_cost = audit_cost
        self.max_audits_per_task = max_audits_per_task
        # Hidden from policies.
        self._reliability = tuple(float(r) for r in reliability)
        self._correct: list[bool] = []
        # Known to the policy.
        self._records: list[AnswerRecord] = []
        self._audits: list[AuditResult] = []
        self._audited: set[int] = set()
        self._task = -1
        self._graph: ModuleGraph | None = None
        self._audits_this_task = 0

    @property
    def num_tasks(self) -> int:
        """Number of tasks in the stream."""
        return len(self._reliability)

    @property
    def task(self) -> int:
        """Index of the current (or last finished) task; -1 before the first."""
        return self._task

    @property
    def in_task(self) -> bool:
        """Whether a task is running."""
        return self._graph is not None

    def start_task(self, graph: ModuleGraph) -> None:
        """Start the next task on this graph.

        Sets the expert's true accuracy from the schedule and records
        every answer given until end_task.
        """
        assert self._graph is None, "End the previous task first."
        assert self._task + 1 < self.num_tasks, "The stream has no tasks left."
        self._task += 1
        self._audits_this_task = 0
        graph.expert_true_accuracy = self._reliability[self._task]
        graph.expert_answer_hook = self._record_answer
        self._graph = graph

    def end_task(self) -> None:
        """End the current task; its answers become eligible for audit."""
        assert self._graph is not None, "No task is running."
        self._graph.expert_answer_hook = None
        self._graph = None

    def _record_answer(
        self,
        module: str,
        inputs: tuple[tuple[str, Any], ...],
        answer: Any,
        correct: bool,
    ) -> None:
        assert self._graph is not None, "Answers are recorded only during a task."
        self._records.append(
            AnswerRecord(len(self._records), self._task, module, inputs, answer)
        )
        self._correct.append(correct)

    def eligible_records(self) -> list[AnswerRecord]:
        """Unaudited records from tasks that have ended, oldest first."""
        current = self._task if self.in_task else self._task + 1
        return [
            r
            for r in self._records
            if r.task < current and r.record_id not in self._audited
        ]

    def audit_pool(self) -> list[AnswerRecord]:
        """The records the next audit may pick, oldest first."""
        eligible = self.eligible_records()
        if self.selection == "recent":
            return eligible[-1:]
        first = self._task - self.recent_tasks
        return [r for r in eligible if r.task >= first]

    def can_audit(self) -> bool:
        """Whether Audit is an available action now."""
        if not self.in_task:
            return False
        if (
            self.max_audits_per_task is not None
            and self._audits_this_task >= self.max_audits_per_task
        ):
            return False
        return bool(self.audit_pool())

    def audit(self) -> AuditResult:
        """Audit one record of the pool (see selection).

        The caller charges audit_cost and one decision step.
        """
        if not self.can_audit():
            raise RuntimeError("Audit is not available now.")
        pool = self.audit_pool()
        if self.selection == "recent":
            record = pool[-1]
        else:
            assert self._selection_rng is not None
            record = pool[int(self._selection_rng.integers(len(pool)))]
        result = AuditResult(record, self._correct[record.record_id], self._task)
        self._audited.add(record.record_id)
        self._audits.append(result)
        self._audits_this_task += 1
        return result

    def view(self, steps_used: int, horizon: int) -> StreamView:
        """What the policy may see at a decision step of the current task."""
        return StreamView(
            task=self._task,
            steps_used=steps_used,
            horizon=horizon,
            records=tuple(self._records),
            audits=tuple(self._audits),
            can_audit=self.can_audit(),
        )

    def evaluator_records(self) -> list[EvaluatorRecord]:
        """All records with their hidden fields. Evaluation only."""
        return [
            EvaluatorRecord(
                record=r,
                correct=self._correct[r.record_id],
                reliability=self._reliability[r.task],
                audited=r.record_id in self._audited,
            )
            for r in self._records
        ]

    def evaluator_schedule(self) -> tuple[float, ...]:
        """The hidden reliability schedule. Evaluation only."""
        return self._reliability
