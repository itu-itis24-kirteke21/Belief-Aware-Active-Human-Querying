"""Checks for the final-run driver (D31, D33)."""

from typing import Callable

import pytest

from experiments import final_evaluation


def test_final_seeds_skip_the_development_run() -> None:
    """The final test uses test-split seeds 20-39, not the seeds 0-19 of the
    earlier run, which are development data (D31)."""
    assert final_evaluation.FINAL_SEEDS == tuple(range(20, 40))
    assert not set(final_evaluation.FINAL_SEEDS) & set(range(20))


def _fake_git(status: str, remotes: str) -> Callable[..., str]:
    def git(*args: str) -> str:
        answers = {"status": status, "rev-parse": "abc123", "branch": remotes}
        return answers[args[0]]

    return git


@pytest.mark.parametrize(
    "status, remotes, message",
    [(" M experiments/rollout.py", "origin/project", "Commit"), ("", "", "Push")],
)
def test_final_run_needs_a_pushed_commit(
    monkeypatch: pytest.MonkeyPatch, status: str, remotes: str, message: str
) -> None:
    """Uncommitted changes or an unpushed HEAD stop the final run (D33)."""
    monkeypatch.setattr(final_evaluation, "_git", _fake_git(status, remotes))
    with pytest.raises(SystemExit, match=message):
        final_evaluation.frozen_commit()


def test_clean_pushed_head_is_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    """A committed, pushed HEAD is the commit the manifest records."""
    monkeypatch.setattr(final_evaluation, "_git", _fake_git("", "origin/project"))
    assert final_evaluation.frozen_commit() == "abc123"
