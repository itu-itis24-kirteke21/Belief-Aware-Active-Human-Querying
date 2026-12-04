#!/usr/bin/env python3
"""Step 03 pilot: tune B0-B2 on development streams and run both experiment
types once.

Design and predictions: docs/baselines/README.md ("Development pilot").
Only the development split is used; the test split stays untouched until
the evaluation settings are frozen (roadmap step 05).

Phases
------
tune-b0   every fixed value on the tuning seeds; the tuned B0 has the lowest
          mean cost pooled over all scenarios (ties: the higher value);
tune-b1   prior strength x audits per task, prior mean = tuned B0 value;
tune-b2   window, with B1's prior strength and audits per task;
pilot     on separate development seeds: end-to-end (every fixed value,
          the oracle, B1, B2) and controlled (collector = tuned B0 with
          B1's audit schedule; B1 and B2 read its audits).

Run from the repository root:
    python -m experiments.pilot_baselines            # run, summarize, plot
    python -m experiments.pilot_baselines --skip-run # reuse saved runs
    python -m experiments.pilot_baselines --quick    # smoke test
    python -m experiments.pilot_baselines --selection recent  # D16's rule

The audit selection rule is passed to the worker processes through the
environment variable PILOT_AUDIT_SELECTION ("uniform", D28, by default).
"""

import argparse
import dataclasses
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from experiments.baselines import (
    Baseline,
    FixedAuditSchedule,
    FixedBelief,
    b0,
    b1,
    b2,
    oracle,
)
from experiments.protocol import (
    DEVELOPMENT,
    Scenario,
    StreamSettings,
    abrupt,
    collect_audits,
    label_selection,
    paired_cluster_bootstrap,
    per_seed,
    run_stream,
    stationary,
)
from experiments.task_stream import linear_drift

# q = 0.32, v = 0.16, audit cap 3, H = 40, λ_T = 10; audit selection D28
# unless PILOT_AUDIT_SELECTION says otherwise.
SETTINGS = StreamSettings(
    audit_selection=os.environ.get("PILOT_AUDIT_SELECTION", "uniform")
)
NUM_TASKS = 60
CHANGE = 30
SCENARIOS = (
    stationary(0, "stationary 0.9", 0.9, NUM_TASKS),
    stationary(1, "stationary 0.7", 0.7, NUM_TASKS),
    abrupt(2, "drop 0.9-0.7", 0.9, 0.7, CHANGE, NUM_TASKS),
    abrupt(3, "rise 0.7-0.9", 0.7, 0.9, CHANGE, NUM_TASKS),
    abrupt(4, "drop 0.9-0.6", 0.9, 0.6, CHANGE, NUM_TASKS),
    Scenario(5, "drift 0.9-0.6", linear_drift(0.9, 0.6, 20, 40, NUM_TASKS)),
)
FIXED_VALUES = (1.0, 0.9, 0.8, 0.7, 0.6)
PRIOR_STRENGTHS = (2.0, 10.0)
AUDITS_PER_TASK = (1, 2, 3)
WINDOWS = (5, 10, 20)
TUNE_SEEDS = tuple(range(0, 10))
PILOT_SEEDS = tuple(range(10, 20))

RESULTS_DIR = Path("experiments/results/pilot_baselines")
OUTPUT_DIR = Path("docs/baselines")


Rows = list[dict[str, Any]]


def _job(args: tuple[str, Baseline, int, int, int]) -> tuple[Rows, Rows]:
    phase, method, scenario_index, seed, num_tasks = args
    scenario = SCENARIOS[scenario_index]
    scenario = Scenario(scenario.index, scenario.name, scenario.schedule[:num_tasks])
    if method.name == "oracle":
        method = oracle(scenario.schedule)
    run = run_stream(method, scenario, SETTINGS, DEVELOPMENT, seed)
    keys = {"phase": phase, "run": "end-to-end", "method": method.name}
    labels = [
        {**keys, "scenario": scenario.name, "master_seed": seed, **row}
        for row in label_selection(run)
    ]
    return [{**row, "phase": phase} for row in run.rows], labels


def _controlled_job(
    args: tuple[Baseline, tuple[Baseline, ...], int, int, int],
) -> tuple[Rows, Rows]:
    collector, methods, scenario_index, seed, num_tasks = args
    scenario = SCENARIOS[scenario_index]
    scenario = Scenario(scenario.index, scenario.name, scenario.schedule[:num_tasks])
    replay, collected = collect_audits(collector, scenario, SETTINGS, DEVELOPMENT, seed)
    rows = [{**r, "phase": "pilot", "run": "collector"} for r in collected.rows]
    keys = {"phase": "pilot", "run": "collector", "method": collector.name}
    labels = [
        {**keys, "scenario": scenario.name, "master_seed": seed, **row}
        for row in label_selection(collected)
    ]
    for method in methods:
        run = run_stream(method, scenario, SETTINGS, DEVELOPMENT, seed, replay=replay)
        rows.extend({**r, "phase": "pilot"} for r in run.rows)
    return rows, labels


LABELS: list[dict[str, Any]] = []


def _parallel(name: str, job: Any, args: list[Any]) -> pd.DataFrame:
    """Run jobs on all cores; task rows are returned, label rows are kept in
    LABELS."""
    start = time.perf_counter()
    rows: Rows = []
    with mp.Pool(mp.cpu_count()) as pool:
        for task_rows, label_rows in pool.imap_unordered(job, args):
            rows.extend(task_rows)
            LABELS.extend(label_rows)
    print(
        f"[pilot_baselines] {name}: {len(rows)} tasks in "
        f"{time.perf_counter() - start:.0f} s",
        flush=True,
    )
    return pd.DataFrame(rows)


def _jobs(
    phase: str, methods: list[Baseline], seeds: tuple[int, ...], num_tasks: int
) -> list[tuple[str, Baseline, int, int, int]]:
    return [
        (phase, m, s.index, seed, num_tasks)
        for m in methods
        for s in SCENARIOS
        for seed in seeds
    ]


def _commit() -> str:
    """The repository commit, marked dirty when files are modified."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=False
        ).stdout.strip()

    dirty = git("status", "--porcelain", "--untracked-files=no")
    return git("rev-parse", "--short", "HEAD") + ("-dirty" if dirty else "")


def _pick(tasks: pd.DataFrame, order: list[str]) -> str:
    """The method with the lowest mean cost over all scenarios; ties go to
    the method listed first in order."""
    means = tasks.groupby("method")["cost"].mean().round(9)
    best = means.min()
    return next(m for m in order if means[m] == best)


def run_all(results_dir: Path, quick: bool) -> dict[str, Any]:
    """Tune on TUNE_SEEDS, then run the pilot on PILOT_SEEDS."""
    results_dir.mkdir(parents=True, exist_ok=True)
    tune_seeds = TUNE_SEEDS[:2] if quick else TUNE_SEEDS
    pilot_seeds = PILOT_SEEDS[:2] if quick else PILOT_SEEDS
    num_tasks = 34 if quick else NUM_TASKS

    fixed = [b0(c) for c in FIXED_VALUES]
    tuned_b0 = _parallel(
        "tune-b0", _job, _jobs("tune-b0", fixed, tune_seeds, num_tasks)
    )
    best_b0 = _pick(tuned_b0, [m.name for m in fixed])
    c_star = next(c for c in FIXED_VALUES if b0(c).name == best_b0)

    b1_grid = {
        (n0, k): b1(c_star, n0, FixedAuditSchedule(k))
        for n0 in PRIOR_STRENGTHS
        for k in AUDITS_PER_TASK
    }
    b1_named = {
        f"B1(n0={n0:g},k={k})": Baseline(f"B1(n0={n0:g},k={k})", m.belief, m.auditor)
        for (n0, k), m in b1_grid.items()
    }
    tuned_b1 = _parallel(
        "tune-b1",
        _job,
        _jobs("tune-b1", list(b1_named.values()), tune_seeds, num_tasks),
    )
    best_b1 = _pick(tuned_b1, list(b1_named))
    n0_star, k_star = next(
        key for key, name in zip(b1_grid, b1_named) if name == best_b1
    )
    schedule = FixedAuditSchedule(k_star)

    b2_grid = [b2(c_star, n0_star, w, schedule) for w in WINDOWS]
    tuned_b2 = _parallel(
        "tune-b2", _job, _jobs("tune-b2", b2_grid, tune_seeds, num_tasks)
    )
    best_b2 = _pick(tuned_b2, [m.name for m in b2_grid])
    w_star = next(w for w, m in zip(WINDOWS, b2_grid) if m.name == best_b2)

    chosen = {
        "commit": _commit(),
        "settings": dataclasses.asdict(SETTINGS),
        "split": "development",
        "tune_seeds": list(tune_seeds),
        "pilot_seeds": list(pilot_seeds),
        "b0_value": c_star,
        "b1_prior_mean": c_star,
        "b1_prior_strength": n0_star,
        "audits_per_task": k_star,
        "b2_window": w_star,
    }
    print(f"[pilot_baselines] tuned: {chosen}", flush=True)

    method_b1 = b1(c_star, n0_star, schedule)
    method_b2 = Baseline("B2", b2(c_star, n0_star, w_star, schedule).belief, schedule)
    end_to_end = fixed + [
        Baseline("oracle", FixedBelief(1.0), None),  # replaced in the worker
        method_b1,
        method_b2,
    ]
    pilot = _parallel(
        "pilot end-to-end", _job, _jobs("pilot", end_to_end, pilot_seeds, num_tasks)
    )
    collector = Baseline("collector", FixedBelief(c_star), schedule)
    controlled = _parallel(
        "pilot controlled",
        _controlled_job,
        [
            (collector, (method_b1, method_b2), s.index, seed, num_tasks)
            for s in SCENARIOS
            for seed in pilot_seeds
        ],
    )
    tasks = pd.concat([tuned_b0, tuned_b1, tuned_b2, pilot, controlled])
    tasks.to_csv(results_dir / "tasks.csv.gz", index=False)
    pd.DataFrame(LABELS).to_csv(results_dir / "labels.csv.gz", index=False)
    (results_dir / "chosen.json").write_text(json.dumps(chosen, indent=2))
    return chosen


# --- Summaries ---


def summarize_tuning(tasks: pd.DataFrame) -> pd.DataFrame:
    """Mean cost per candidate, pooled and per scenario (tuning seeds)."""
    tune = tasks[tasks["phase"].str.startswith("tune")]
    pooled = tune.groupby(["phase", "method"]).agg(
        cost=("cost", "mean"), success=("success", "mean"), audits=("n_audits", "mean")
    )
    by_scenario = tune.pivot_table(
        index=["phase", "method"], columns="scenario", values="cost", aggfunc="mean"
    )
    return pooled.join(by_scenario).round(3).reset_index()


def _window(tasks: pd.DataFrame, which: str) -> pd.DataFrame:
    if which == "all":
        return tasks
    if which == "after":
        return tasks[tasks["task"] >= CHANGE]
    return tasks[tasks["task"] < CHANGE]


def summarize_pilot(tasks: pd.DataFrame) -> pd.DataFrame:
    """Per run, method, scenario and stream half: means over tasks."""
    pilot = tasks[tasks["phase"] == "pilot"]
    frames = []
    for which in ("all", "before", "after"):
        part = _window(pilot, which)
        summary = part.groupby(["run", "method", "scenario"]).agg(
            cost=("cost", "mean"),
            success=("success", "mean"),
            timeouts=("timed_out", "mean"),
            queries=("n_queries", "mean"),
            audits=("n_audits", "mean"),
            audit_cost=("audit_cost", "mean"),
            steps=("timesteps", "mean"),
            abs_error=("abs_error", "mean"),
            cpu_ms=("cpu_s", lambda s: 1000 * s.mean()),
        )
        frames.append(summary.assign(tasks=which).reset_index())
    return pd.concat(frames).round(4)


COMPARISONS = (
    # (run, a, b, tasks): mean of a - b per master seed, paired bootstrap.
    ("end-to-end", "B1", "tuned B0", "all"),
    ("end-to-end", "B1", "best B0", "all"),
    ("end-to-end", "B1", "worst B0", "all"),
    ("end-to-end", "B2", "B1", "after"),
    ("end-to-end", "B1", "oracle", "all"),
    ("controlled", "B2", "B1", "after"),
)


def compare(tasks: pd.DataFrame, chosen: dict[str, Any]) -> pd.DataFrame:
    """Paired cluster-bootstrap comparisons on the pilot seeds.

    best/worst B0 are the fixed values with the lowest/highest mean cost on
    the tuning seeds, per scenario (best B0 is information-privileged)."""
    tune = tasks[tasks["phase"] == "tune-b0"]
    by_value = tune.groupby(["scenario", "method"])["cost"].mean()
    pilot = tasks[tasks["phase"] == "pilot"].copy()
    tuned_name = b0(chosen["b0_value"]).name
    rows = []
    for scenario in pilot["scenario"].unique():
        costs = by_value[scenario]
        aliases = {
            "tuned B0": tuned_name,
            "best B0": costs.idxmin(),
            "worst B0": costs.idxmax(),
        }
        for run, a, b, which in COMPARISONS:
            part = _window(pilot[(pilot["scenario"] == scenario)], which)
            part = part[part["run"] == run]
            names = {a: aliases.get(a, a), b: aliases.get(b, b)}
            part = part[part["method"].isin(names.values())]
            means = per_seed(part, "cost")
            means["method"] = means["method"].map({v: k for k, v in names.items()})
            result = paired_cluster_bootstrap(means, a, b, "cost")
            rows.append(
                {
                    "scenario": scenario,
                    "run": run,
                    "comparison": f"{a} - {b}",
                    "b_is": names[b],
                    "tasks": which,
                    **result,
                }
            )
    return pd.DataFrame(rows).round(3)


def recovery(tasks: pd.DataFrame) -> pd.DataFrame:
    """Tasks after the change until the assumed value is within 0.05 of the
    truth (B1, B2, end-to-end and controlled), mean over seeds; NaN where a
    stream never gets there."""
    pilot = tasks[
        (tasks["phase"] == "pilot")
        & tasks["method"].isin(["B1", "B2"])
        & tasks["scenario"].str.startswith(("drop", "rise", "drift"))
    ]
    rows = []
    for (run, method, scenario, seed), part in pilot.groupby(
        ["run", "method", "scenario", "master_seed"]
    ):
        after = part[part["task"] >= CHANGE].sort_values("task")
        close = after[after["abs_error"] <= 0.05]
        rows.append(
            {
                "run": run,
                "method": method,
                "scenario": scenario,
                "master_seed": seed,
                "tasks_to_recover": (
                    float(close["task"].iloc[0] - CHANGE) if len(close) else np.nan
                ),
            }
        )
    out = pd.DataFrame(rows)
    return (
        out.groupby(["run", "method", "scenario"])["tasks_to_recover"]
        .agg(["mean", "count"])
        .rename(columns={"count": "seeds_recovered"})
        .round(2)
        .reset_index()
    )


def summarize_labels(labels: pd.DataFrame) -> pd.DataFrame:
    """Selection bias of audited labels (pilot seeds, methods that audit):
    share right among audited records and among all records, per
    reliability level (the drift ramp's levels pooled); pooled over seeds
    and scenarios."""
    part = labels[(labels["phase"] == "pilot") & (labels["n_records"] > 0)]
    part = part[part["method"].isin(["B1", "B2", "collector"])].copy()
    levels = {0.6: "0.6", 0.7: "0.7", 0.9: "0.9"}
    part["reliability"] = [
        levels.get(round(r, 6), "drift ramp (0.6-0.9)") for r in part["reliability"]
    ]
    sums = part.groupby(["method", "reliability"])[
        ["n_records", "right_records", "n_audited", "right_audited"]
    ].sum()
    sums["share_right_all"] = sums["right_records"] / sums["n_records"]
    sums["share_right_audited"] = sums["right_audited"] / sums["n_audited"]
    sums["bias"] = sums["share_right_audited"] - sums["share_right_all"]
    return sums.round(4).reset_index()


def plot_beliefs(tasks: pd.DataFrame, output_dir: Path) -> None:
    """Assumed reliability over the stream: B1 and B2 against the truth."""
    pilot = tasks[(tasks["phase"] == "pilot") & (tasks["run"] == "end-to-end")]
    fig, axes = plt.subplots(2, 3, figsize=(11, 6), sharex=True, sharey=True)
    colors = {"B1": "#257de0", "B2": "#f47230"}
    for ax, scenario in zip(axes.flat, SCENARIOS):
        part = pilot[pilot["scenario"] == scenario.name]
        if part.empty:
            ax.set_visible(False)
            continue
        tasks_axis = np.arange(part["task"].max() + 1)
        ax.plot(
            tasks_axis,
            scenario.schedule[: len(tasks_axis)],
            color="#333333",
            lw=1.5,
            label="true reliability",
        )
        for method, color in colors.items():
            mean = part[part["method"] == method].groupby("task")["assumed_start"]
            ax.plot(mean.mean().index, mean.mean().values, color=color, label=method)
            ax.fill_between(
                mean.mean().index,
                mean.quantile(0.1).values,
                mean.quantile(0.9).values,
                color=color,
                alpha=0.15,
                lw=0,
            )
        ax.axhline(0.5 ** (1 / 3), color="#999999", lw=0.8, ls=":")
        ax.set_title(scenario.name, fontsize=10)
        ax.set_ylim(0.45, 1.0)
    axes[0, 0].legend(fontsize=8, frameon=False)
    for ax in axes[1]:
        ax.set_xlabel("task")
    for ax in axes[:, 0]:
        ax.set_ylabel("assumed reliability")
    fig.suptitle(
        "Assumed reliability at the start of each task (mean, 10-90% band over "
        "seeds; dotted: 0.794, where 3 single answers reach P = 0.5)",
        fontsize=9,
    )
    fig.tight_layout()
    for suffix in ("png", "pdf"):
        fig.savefig(output_dir / f"assumed_reliability.{suffix}", dpi=150)
    plt.close(fig)


def summarize_and_plot(results_dir: Path, output_dir: Path) -> None:
    """Write the summary tables and the figure."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tasks = pd.read_csv(results_dir / "tasks.csv.gz")
    chosen = json.loads((results_dir / "chosen.json").read_text())
    (output_dir / "chosen.json").write_text(json.dumps(chosen, indent=2) + "\n")
    summarize_tuning(tasks).to_csv(output_dir / "tuning.csv", index=False)
    summarize_pilot(tasks).to_csv(output_dir / "pilot_summary.csv", index=False)
    compare(tasks, chosen).to_csv(output_dir / "comparisons.csv", index=False)
    recovery(tasks).to_csv(output_dir / "recovery.csv", index=False)
    labels = pd.read_csv(results_dir / "labels.csv.gz")
    summarize_labels(labels).to_csv(output_dir / "label_selection.csv", index=False)
    plot_beliefs(tasks, output_dir)
    print(f"[pilot_baselines] wrote summaries to {output_dir}")


def main() -> None:
    """Command line entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-run", action="store_true", help="Reuse saved runs.")
    parser.add_argument("--quick", action="store_true", help="Few tasks; smoke test.")
    parser.add_argument(
        "--selection",
        choices=("uniform", "recent"),
        default="uniform",
        help="Audit selection rule (uniform: D28; recent: D16).",
    )
    args = parser.parse_args()
    if args.selection != SETTINGS.audit_selection:
        # Workers re-import this module, so they read the variable too.
        os.environ["PILOT_AUDIT_SELECTION"] = args.selection
        raise SystemExit(
            subprocess.call(
                [sys.executable, "-m", "experiments.pilot_baselines", *sys.argv[1:]]
            )
        )
    results_dir = RESULTS_DIR / args.selection
    output_dir = OUTPUT_DIR if args.selection == "uniform" else OUTPUT_DIR / "recent"
    if args.quick:
        results_dir = results_dir / "quick"
        output_dir = results_dir / "figures"
    if not args.skip_run:
        run_all(results_dir, args.quick)
    summarize_and_plot(results_dir, output_dir)


if __name__ == "__main__":
    main()
