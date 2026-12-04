"""Baselines B0-B2: what each assumes about the human and when it audits.

Roadmap step 03; protocol in ``docs/baselines/README.md``.

All three use the same recovery rule (``run_task`` with a querying algorithm
and answer mechanism fixed by the experiment). They differ only in the
reliability the rule assumes at each decision and in the audits they buy:

- **B0** assumes a fixed value and never audits. It cannot use labels, so it
  pays no audit cost.
- **B1** assumes the posterior mean of a Beta belief over every audited
  record, and audits on a fixed schedule.
- **B2** is B1 with a window: it counts only audited records *acquired* in
  the last W tasks.

A belief and an auditor read only the ``StreamView`` (D18), so B1 and B2
cannot see the hidden schedule or unaudited labels.

For the controlled experiment, ``ReplayedAudits`` gives a method the audit
results of a common collector run instead of its own, at the same tasks.
"""

from dataclasses import dataclass, replace
from typing import Callable

from experiments.task_stream import AuditResult, StreamView

Belief = Callable[[StreamView], float]
Auditor = Callable[[StreamView], bool]


@dataclass(frozen=True)
class FixedBelief:
    """B0: always assume the same reliability."""

    value: float

    def __post_init__(self) -> None:
        assert 0.0 <= self.value <= 1.0

    def __call__(self, view: StreamView) -> float:
        return self.value


@dataclass(frozen=True)
class BetaBelief:
    """A Beta belief over the human's reliability, from audit labels only.

    Starts from Beta(alpha0, beta0). Each counted audit adds its label y to
    alpha and 1 - y to beta. With window=None every audit counts (B1). With
    a window W, only audits of records acquired in the last W tasks before
    the current one count (B2): a record's acquisition time is the task in
    which the answer was given, not the task in which it was audited.

    Human answers that were not audited, agreement with robot modules and
    execution outcomes are deliberately not used (docs/baselines/README.md).

    The policy assumes the posterior mean, clipped to [floor, 1]. The floor
    keeps the assumed value in the range where an answer is evidence for
    its own value (D11); it is a policy-side assumption.
    """

    alpha0: float
    beta0: float
    window: int | None = None
    floor: float = 0.5

    def __post_init__(self) -> None:
        assert self.alpha0 > 0 and self.beta0 > 0
        assert self.window is None or self.window >= 1
        assert 0.0 <= self.floor < 1.0

    @classmethod
    def from_mean(
        cls,
        mean: float,
        strength: float,
        window: int | None = None,
        floor: float = 0.5,
    ) -> "BetaBelief":
        """The prior with this mean and alpha0 + beta0 = strength."""
        assert 0.0 < mean < 1.0 and strength > 0
        return cls(mean * strength, (1.0 - mean) * strength, window, floor)

    def counted(self, view: StreamView) -> list[AuditResult]:
        """The audits this belief counts at the current task."""
        if self.window is None:
            return list(view.audits)
        first = view.task - self.window
        return [a for a in view.audits if a.record.task >= first]

    def posterior(self, view: StreamView) -> tuple[float, float]:
        """(alpha, beta) after the counted audits."""
        counted = self.counted(view)
        right = sum(a.correct for a in counted)
        return self.alpha0 + right, self.beta0 + len(counted) - right

    def mean(self, view: StreamView) -> float:
        """Posterior mean, not clipped."""
        alpha, beta = self.posterior(view)
        return alpha / (alpha + beta)

    def __call__(self, view: StreamView) -> float:
        return min(max(self.mean(view), self.floor), 1.0)


@dataclass(frozen=True)
class ScheduleOracle:
    """Assumes the true reliability of the current task.

    Information-privileged: it reads the hidden schedule, which no policy
    may (D18). It is a diagnostic reference, not a comparable method.
    """

    schedule: tuple[float, ...]

    def __call__(self, view: StreamView) -> float:
        return self.schedule[view.task]


@dataclass(frozen=True)
class FixedAuditSchedule:
    """Audit up to per_task records at the start of every `every`-th task.

    The schedule does not look at labels, so it is the same for B1 and B2
    and does not depend on what they believe. Audits are taken at the
    first decision steps of a task, before any query; the stream picks the
    most recent eligible record.
    """

    per_task: int
    every: int = 1

    def __post_init__(self) -> None:
        assert self.per_task >= 0 and self.every >= 1

    def __call__(self, view: StreamView) -> bool:
        if view.task % self.every != 0:
            return False
        made = sum(1 for a in view.audits if a.task == view.task)
        return made < self.per_task and view.steps_used == made


@dataclass(frozen=True)
class ReplayedAudits:
    """The audit results of a collector run, shown at the tasks they were made.

    For the controlled experiment: every method sees the same labels at the
    same tasks, whatever answers it collects itself. The collector audits at
    the start of a task (FixedAuditSchedule), so the replayed view at task k
    holds the collector's audits made in tasks 0 to k.
    """

    audits: tuple[AuditResult, ...]

    def view(self, own: StreamView) -> StreamView:
        """own, with its audits replaced by the collector's up to now."""
        shown = tuple(a for a in self.audits if a.task <= own.task)
        return replace(own, audits=shown)

    def belief(self, belief: Belief) -> Belief:
        """belief, computed from the replayed audits."""

        def replayed(view: StreamView) -> float:
            return belief(self.view(view))

        return replayed


@dataclass(frozen=True)
class Baseline:
    """A method of the comparison: its belief, and its auditor (None: no
    audits and no audit cost)."""

    name: str
    belief: Belief
    auditor: Auditor | None

    @property
    def audits(self) -> bool:
        """Whether the method buys audits."""
        return self.auditor is not None


def b0(value: float, name: str | None = None) -> Baseline:
    """B0: fixed assumed reliability, no audits."""
    return Baseline(name or f"B0({value:g})", FixedBelief(value), None)


def b1(
    prior_mean: float, prior_strength: float, schedule: FixedAuditSchedule
) -> Baseline:
    """B1: Beta posterior mean over every audit."""
    return Baseline("B1", BetaBelief.from_mean(prior_mean, prior_strength), schedule)


def b2(
    prior_mean: float,
    prior_strength: float,
    window: int,
    schedule: FixedAuditSchedule,
) -> Baseline:
    """B2: Beta posterior mean over audits of records acquired in the last
    `window` tasks."""
    return Baseline(
        f"B2(W={window})",
        BetaBelief.from_mean(prior_mean, prior_strength, window=window),
        schedule,
    )


def oracle(schedule: tuple[float, ...]) -> Baseline:
    """The true-reliability oracle (privileged diagnostic, no audits)."""
    return Baseline("oracle", ScheduleOracle(schedule), None)
