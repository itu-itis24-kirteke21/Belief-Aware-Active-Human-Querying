"""Checks for the final-run driver (D31, D33) and its development runs."""

from typing import Callable

import pandas as pd
import pytest

from experiments import final_evaluation
from experiments.protocol import DEVELOPMENT, TEST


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


def test_development_runs_the_reclassified_seeds_only() -> None:
    """--development uses the earlier run's test-split seeds 0-19 (D31), never
    the final seeds."""
    args = final_evaluation.parse(["--development", "--output", "out"])
    config, regimes, scenarios, seeds = final_evaluation.configure(args)
    assert seeds == tuple(range(20)) and config.split == TEST
    assert not set(seeds) & set(final_evaluation.FINAL_SEEDS)
    assert regimes == final_evaluation.REGIMES and len(scenarios) == 6
    assert config.arms == final_evaluation.FULL_ARMS
    args = final_evaluation.parse(
        ["--development", "--output", "out", "--seeds", "5", "--b3-arms"]
    )
    config, _, _, seeds = final_evaluation.configure(args)
    assert seeds == tuple(range(5)) and not config.arms


@pytest.mark.parametrize(
    "option",
    [["--rule", "balanced-2"], ["--timeout-penalty", "5"], ["--b3-arms", "fixed"]],
)
def test_final_run_takes_no_development_options(option: list[str]) -> None:
    """The final run cannot change the frozen settings."""
    with pytest.raises(SystemExit):
        final_evaluation.parse(["--final", "--output", "out", *option])


def test_development_options_reach_the_streams() -> None:
    """Timeout penalty, rule, prices and horizon reach the run."""
    args = final_evaluation.parse(
        [
            "--development",
            "--output",
            "out",
            "--timeout-penalty",
            "20",
            "--rule",
            "balanced-2",
            "--regimes",
            "0.32:0.08",
            "--rollout-tasks",
            "4",
        ]
    )
    config, regimes, _, _ = final_evaluation.configure(args)
    settings = final_evaluation.settings_for(regimes[0], config)
    assert regimes == ((0.32, 0.08),)
    assert (settings.timeout_penalty, settings.rule) == (20.0, "balanced-2")
    assert config.rollout.tasks == 4


def test_label_gap_compares_audited_and_all_answers() -> None:
    """The gap is audited minus overall accuracy, pooled over seeds."""
    counts = pd.DataFrame(
        [
            ("B1", 0, 10, 7, 2, 2),
            ("B1", 1, 10, 6, 2, 1),
            ("B0", 0, 8, 6, 0, 0),
        ],
        columns=[
            "method",
            "master_seed",
            "n_records",
            "right_records",
            "n_audited",
            "right_audited",
        ],
    ).assign(q=0.16, v=0.08, scenario="s", run="end-to-end", reliability=0.7)
    gap = final_evaluation.label_gap(counts).set_index("method")
    assert gap.loc["B1", "accuracy_all"] == pytest.approx(13 / 20)
    assert gap.loc["B1", "accuracy_audited"] == pytest.approx(3 / 4)
    assert gap.loc["B1", "label_gap"] == pytest.approx(3 / 4 - 13 / 20)
    assert pd.isna(gap.loc["B0", "accuracy_audited"])


def test_label_counts_match_each_runs_audits() -> None:
    """Every end-to-end run reports its records and the ones it audited."""
    config = final_evaluation.RunConfig(smoke=True, split=DEVELOPMENT, arms=())
    frozen = final_evaluation.Frozen(0.9, 0.9, 10.0, 1, 5, {4: 0.9})
    scenario = final_evaluation.pilot_scenarios(True)[0]
    rows, labels = final_evaluation.evaluate(
        ((0.16, 0.08), scenario, 0, frozen, config)
    )
    tasks, counts = pd.DataFrame(rows), pd.DataFrame(labels)
    end_to_end = tasks[tasks["run"] == "end-to-end"]
    audits = end_to_end.groupby("method")["n_audits"].sum()
    audited = (
        counts[counts["run"] == "end-to-end"]
        .groupby("method")["n_audited"]
        .sum()
        .reindex(audits.index, fill_value=0)
    )
    assert audits["B1"] > 0
    assert audited.tolist() == audits.tolist()
    assert set(counts["reliability"]) <= set(scenario.schedule)


def test_pooled_contrast_averages_each_seeds_scenarios() -> None:
    """The pooled row pairs each seed's mean over all scenarios; contrasts
    restricted to the tasks after a change get no pooled row."""
    rows = []
    for seed, (a, b) in enumerate([((1.0, 3.0), (0.0, 0.0)), ((2.0, 6.0), (1.0, 1.0))]):
        for scenario, left, right in zip(("rise 0.7-0.9", "stationary 0.9"), a, b):
            for task in range(4):
                for run, method, cost in (
                    ("end-to-end", "B3-adaptive", left),
                    ("end-to-end", "B3-fixed", right),
                    ("controlled", "B3-windowed", left),
                    ("controlled", "B3-stationary", right),
                ):
                    rows.append(
                        {
                            "q": 0.32,
                            "v": 0.32,
                            "scenario": scenario,
                            "run": run,
                            "method": method,
                            "master_seed": seed,
                            "task": task,
                            "cost": cost,
                            "success": 1.0,
                        }
                    )
    output = pd.DataFrame(final_evaluation.comparisons(pd.DataFrame(rows), True))
    pooled = output[output["scenario"] == final_evaluation.POOLED]
    assert set(pooled["contrast"]) == {"C7"}
    row = pooled[pooled["metric"] == "cost"].iloc[0]
    # Seed 0: (1 + 3) / 2 - 0 = 2; seed 1: (2 + 6) / 2 - 1 = 3.
    assert row["mean_diff"] == pytest.approx(2.5)
    per_scenario = output[output["scenario"] != final_evaluation.POOLED]
    assert set(per_scenario["contrast"]) == {"C6", "C7"}


def test_c1_reports_the_cost_beyond_audit_spend() -> None:
    """H1's second condition: B1's cost minus its audit cost, against tuned
    B0, which never audits."""
    rows = [
        {
            "q": 0.32,
            "v": 0.08,
            "scenario": "stationary 0.9",
            "run": "end-to-end",
            "method": method,
            "master_seed": seed,
            "task": 0,
            "cost": cost + audit,
            "audit_cost": audit,
            "success": 1.0,
        }
        for seed in range(3)
        for method, cost, audit in (("B1", 2.0 + seed, 0.08), ("B0-tuned", 2.0, 0.0))
    ]
    output = pd.DataFrame(final_evaluation.comparisons(pd.DataFrame(rows), True))
    c1 = output[(output["contrast"] == "C1") & (output["scenario"] != "pooled")]
    by_metric = c1.set_index("metric")["mean_diff"]
    assert by_metric["cost"] == pytest.approx(1.08)
    assert by_metric["non_audit_cost"] == pytest.approx(1.0)
    # Without the timeout and audit columns there is no step adjustment.
    assert "beyond_audit_cost" not in by_metric


def test_c1_charges_audit_steps_of_timed_out_tasks() -> None:
    """D45: an audit takes a step; in a task that timed out, that step would
    otherwise have been at most a failed execution, so beyond_audit_cost
    charges it as one. Tasks that did not time out are not adjusted."""
    rows = [
        {
            "q": 0.32,
            "v": 0.08,
            "scenario": "drift 0.9-0.6",
            "run": "end-to-end",
            "method": method,
            "master_seed": seed,
            "task": task,
            "cost": cost,
            "audit_cost": 0.08 * audits,
            "n_audits": audits,
            "timed_out": float(task == 0),
            "success": float(task != 0),
        }
        for seed in range(3)
        for task in range(2)
        # Task 0 times out: B1's two audits replaced two of B0's failed
        # executions. Task 1 succeeds after one audit.
        for method, cost, audits in (
            ("B1", (48.16 if task == 0 else 1.08), 2 if task == 0 else 1),
            ("B0-tuned", (50.0 if task == 0 else 1.0), 0),
        )
    ]
    output = pd.DataFrame(final_evaluation.comparisons(pd.DataFrame(rows), True))
    c1 = output[(output["contrast"] == "C1") & (output["scenario"] != "pooled")]
    by_metric = c1.set_index("metric")["mean_diff"]
    # Per task: (48.16 - 50) and (1.08 - 1), averaged over the two tasks.
    assert by_metric["cost"] == pytest.approx((-1.84 + 0.08) / 2)
    # Net of the audit price: (48.0 - 50) and (1.0 - 1).
    assert by_metric["non_audit_cost"] == pytest.approx(-1.0)
    # The two audit steps of the timed-out task count as failed executions.
    assert by_metric["beyond_audit_cost"] == pytest.approx(0.0)


def test_c7_arms_use_strength_two_and_controlled_arms_b2s_belief() -> None:
    """D40: the C7 arms' belief has B2's prior mean and window with strength
    2; controlled windowed B3 reads the same labels with B2's own belief, so
    its reliability estimate follows controlled B2's task by task."""
    scenario = final_evaluation.pilot_scenarios(True)[0]
    frozen = final_evaluation.Frozen(0.9, 0.9, 10.0, 1, 5, {scenario.index: 0.9})
    config = final_evaluation.RunConfig(
        smoke=True, split=DEVELOPMENT, arms=("windowed",)
    )
    belief = final_evaluation.c7_belief(frozen, config)
    assert (belief.alpha0, belief.beta0) == pytest.approx((1.8, 0.2))
    assert belief.window == 5
    stronger = final_evaluation.RunConfig(smoke=True, b3_strength=10.0)
    assert final_evaluation.c7_belief(frozen, stronger).alpha0 == pytest.approx(9.0)

    rows, _ = final_evaluation.evaluate(((0.16, 0.08), scenario, 0, frozen, config))
    tasks = pd.DataFrame(rows)
    controlled = tasks[tasks["run"] == "controlled"].sort_values("task")
    b3 = controlled[controlled["method"] == "B3-windowed"]["assumed_start"]
    b2 = controlled[controlled["method"] == "B2"]["assumed_start"]
    assert b3.tolist() == pytest.approx(b2.tolist())
    assert b2.nunique() > 1
