#!/usr/bin/env python3
"""Pilot: can the original querying algorithms use a confidence below 1?

The fixed-confidence pilot (docs/pilot_fixed_confidence/README.md) found that
neither Workload-Aware nor Query-Until-Confident makes productive use of an
assumed expert confidence below about 0.8-0.9: asking again never raises an
answer's confidence. This pilot adds two options to the policy and checks
whether, with them, assuming the true accuracy is close to the best fixed
value, and whether misspecifying it matters.

Mechanisms
----------
original     the released behavior;
combined     repeated answers about a module given the same inputs are
             combined (ModularPolicy combine_answers), and Workload-Aware
             skips a module not worth asking and considers the next one
             (skip_unworthy_queries); at most 20 decision steps per task;
combined-40  the same with at most 40 decision steps.

Run from the repository root:
    python -m experiments.pilot_answer_mechanisms             # run, summarize, plot
    python -m experiments.pilot_answer_mechanisms --skip-run  # reuse saved runs
    python -m experiments.pilot_answer_mechanisms --quick     # smoke test

Graphs and expert noise use the seeds of the fixed-confidence pilot, so the
"original" rows repeat its results. See docs/pilot_answer_mechanisms/README.md.
"""

import argparse
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from experiments.pilot_fixed_confidence import (
    AXIS,
    CHANGE_AT,
    INK,
    INK_2,
    NUM_FAILURES,
    NUM_MODULES,
    RULE_SHORT_NAMES,
    SEED,
    SEQUENTIAL,
    SERIES,
    STREAM_LENGTH,
    STREAM_POLICIES,
    STREAM_SCENARIOS,
    STREAMS,
    _bootstrap_ci,
    _graph_query,
    _row,
    _run_parallel,
    _save,
    _style,
)
from experiments.task_runner import VARIANT_NAMES, make_task_graph, run_task

RULES = ("balanced-2", "conservative")
# name -> (combine_answers, skip_unworthy_queries, horizon)
MECHANISMS = {
    "original": (False, False, 20),
    "combined": (True, True, 20),
    "combined-40": (True, True, 40),
}
STREAM_MECHANISMS = ("original", "combined")
QUERY_COSTS = (0.08, 0.16, 0.32, 0.64)
MODULE_CONFIDENCES = (1.0, 0.1)
TRUE_ACCURACIES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
ASSUMED_CONFIDENCES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
GRID_TASKS = 100
STREAM_QUERY_COST = 0.32

# Regime check: streams inside the candidate H1 regime (accuracy 0.7-1.0).
REGIME_RULE = "conservative"
REGIME_SCENARIOS = {"degradation": (0.9, 0.7), "improvement": (0.7, 0.9)}
REGIME_MECHANISMS = ("original", "combined-40")

# Pilot value for the cost of an unfinished task (roadmap step 02 sets it).
TIMEOUT_PENALTY = 10.0
# A condition passes when the correct value costs at most this much more per
# task than the best fixed value (with the timeout penalty).
PASS_MARGIN = 1.0

RESULTS_DIR = Path("experiments/results/pilot_answer_mechanisms")
OUTPUT_DIR = Path("docs/pilot_answer_mechanisms")


def _run(
    graph_rng: np.random.Generator,
    noise_rng: np.random.Generator,
    rule: str,
    mechanism: str,
    query_cost: float,
    accuracy: float,
    assumed: float,
) -> Any:
    combine, skip, horizon = MECHANISMS[mechanism]
    graph = make_task_graph(
        graph_rng,
        num_modules=NUM_MODULES,
        num_failures=NUM_FAILURES,
        module_confidences=MODULE_CONFIDENCES,
        query_cost=query_cost,
        expert_confidence=assumed,
    )
    graph.expert_true_accuracy = accuracy
    return run_task(
        graph,
        rule,
        _graph_query(),
        horizon,
        noise_rng,
        combine_answers=combine,
        skip_unworthy_queries=skip,
    )


def grid_job(args: tuple[str, str, float, float, int]) -> list[dict[str, Any]]:
    """All assumed confidences for one rule, mechanism, query cost, accuracy."""
    rule, mechanism, query_cost, accuracy, n_tasks = args
    rows = []
    for task in range(n_tasks):
        for assumed in ASSUMED_CONFIDENCES:
            outcome = _run(
                np.random.default_rng([SEED, 0, task]),
                np.random.default_rng([SEED, 0, task, 1]),
                rule,
                mechanism,
                query_cost,
                accuracy,
                assumed,
            )
            rows.append(
                _row(
                    outcome,
                    rule=VARIANT_NAMES[rule],
                    mechanism=mechanism,
                    module_query_cost=query_cost,
                    true_accuracy=accuracy,
                    assumed_confidence=assumed,
                    task=task,
                )
            )
    return rows


def stream_job(
    args: tuple[str, str, str, tuple[float, float], str, int],
) -> list[dict[str, Any]]:
    """One stream of tasks; accuracy changes from before to after at CHANGE_AT."""
    rule, mechanism, scenario, (before, after), policy, stream = args
    rows = []
    for task in range(STREAM_LENGTH):
        changed = task >= CHANGE_AT
        accuracy = after if changed else before
        assumed = after if (changed and policy == "switched") else before
        outcome = _run(
            np.random.default_rng([SEED, 1, stream, task]),
            np.random.default_rng([SEED, 1, stream, task, 1]),
            rule,
            mechanism,
            STREAM_QUERY_COST,
            accuracy,
            assumed,
        )
        rows.append(
            _row(
                outcome,
                rule=VARIANT_NAMES[rule],
                mechanism=mechanism,
                scenario=scenario,
                policy=policy,
                stream=stream,
                task=task,
            )
        )
    return rows


def run_all(results_dir: Path, quick: bool) -> None:
    """Run the grid and the streams; save one row per task."""
    results_dir.mkdir(parents=True, exist_ok=True)
    n_tasks = 5 if quick else GRID_TASKS
    n_streams = 4 if quick else STREAMS
    grid_args = [
        (rule, mechanism, query_cost, accuracy, n_tasks)
        for rule in RULES
        for mechanism in MECHANISMS
        for query_cost in QUERY_COSTS
        for accuracy in TRUE_ACCURACIES
    ]
    _run_parallel("grid", grid_job, grid_args).to_csv(
        results_dir / "grid_tasks.csv", index=False
    )
    stream_args = [
        (rule, mechanism, scenario, accuracies, policy, stream)
        for rule in RULES
        for mechanism in STREAM_MECHANISMS
        for scenario, accuracies in STREAM_SCENARIOS.items()
        for policy in STREAM_POLICIES
        for stream in range(n_streams)
    ]
    _run_parallel("streams", stream_job, stream_args).to_csv(
        results_dir / "stream_tasks.csv", index=False
    )


def run_regime_check(results_dir: Path, quick: bool) -> None:
    """Streams with accuracy 0.9 <-> 0.7, Query-Until-Confident only."""
    results_dir.mkdir(parents=True, exist_ok=True)
    stream_args = [
        (REGIME_RULE, mechanism, scenario, accuracies, policy, stream)
        for mechanism in REGIME_MECHANISMS
        for scenario, accuracies in REGIME_SCENARIOS.items()
        for policy in STREAM_POLICIES
        for stream in range(4 if quick else STREAMS)
    ]
    _run_parallel("regime streams", stream_job, stream_args).to_csv(
        results_dir / "regime_stream_tasks.csv", index=False
    )


# --- Summaries ---


def _with_penalty(tasks: pd.DataFrame) -> pd.DataFrame:
    """Add the cost with a penalty for an unfinished task."""
    return tasks.assign(
        cost_with_penalty=tasks["total_cost"]
        + TIMEOUT_PENALTY * (1 - tasks["success"].astype(float))
    )


def summarize_grid(tasks: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per cell, and per condition: the correct value against the best one."""
    tasks = _with_penalty(tasks)
    keys = ["rule", "mechanism", "module_query_cost", "true_accuracy"]
    cells = (
        tasks.groupby([*keys, "assumed_confidence"], sort=False)
        .agg(
            success_rate=("success", "mean"),
            mean_queries=("n_queries", "mean"),
            mean_executions=("failed_executions", "mean"),
            mean_cost=("total_cost", "mean"),
            mean_cost_with_penalty=("cost_with_penalty", "mean"),
            n_tasks=("success", "size"),
        )
        .reset_index()
    )
    rows = []
    for key, block in cells.groupby(keys, sort=False):
        assumed = block["assumed_confidence"].to_numpy(float)
        costs = block["mean_cost_with_penalty"].to_numpy(float)
        raw_costs = block["mean_cost"].to_numpy(float)
        success = block["success_rate"].to_numpy(float)
        i = int(np.flatnonzero(np.isclose(assumed, block["true_accuracy"]))[0])
        best = int(np.argmin(costs))
        gap = float(costs[i] - costs[best])
        worst_minus_correct = float(costs.max() - costs[i])
        rows.append(
            {
                **dict(zip(keys, key)),
                "correct_success": success[i],
                "best_success": success.max(),
                "correct_cost_with_penalty": costs[i],
                "best_cost_with_penalty": costs[best],
                "best_assumed": assumed[best],
                "gap": gap,
                "gap_without_penalty": float(raw_costs[i] - raw_costs.min()),
                "worst_minus_correct": worst_minus_correct,
                "passes": gap <= PASS_MARGIN,
                "misspecification_matters": worst_minus_correct >= PASS_MARGIN,
            }
        )
    return cells, pd.DataFrame(rows)


def summarize_pass_rates(conditions: pd.DataFrame) -> pd.DataFrame:
    """Share of conditions that pass, per rule and mechanism."""
    return (
        conditions.groupby(["rule", "mechanism"], sort=False)
        .agg(
            conditions=("passes", "size"),
            passing=("passes", "sum"),
            misspecification_matters=("misspecification_matters", "sum"),
            mean_gap=("gap", "mean"),
            mean_correct_success=("correct_success", "mean"),
            mean_best_success=("best_success", "mean"),
        )
        .reset_index()
    )


def summarize_streams(tasks: pd.DataFrame) -> pd.DataFrame:
    """Per rule, mechanism, scenario and phase: keeping vs switching."""
    rng = np.random.default_rng(SEED)
    tasks = _with_penalty(tasks)
    tasks["phase"] = np.where(tasks["task"] < CHANGE_AT, "before", "after")
    per_stream = (
        tasks.groupby(["rule", "mechanism", "scenario", "phase", "policy", "stream"])
        .agg(
            cost=("cost_with_penalty", "mean"),
            cost_without_penalty=("total_cost", "mean"),
            success=("success", "mean"),
        )
        .reset_index()
    )
    rows = []
    for key, block in per_stream.groupby(
        ["rule", "mechanism", "scenario", "phase"], sort=False
    ):
        wide = block.pivot(index="stream", columns="policy", values="cost")
        diff = (wide["fixed"] - wide["switched"]).to_numpy(float)
        low, high = _bootstrap_ci(diff, rng)
        means = {
            policy: {
                column: float(group[column].mean())
                for column in ("success", "cost", "cost_without_penalty")
            }
            for policy, group in block.groupby("policy")
        }
        fixed, switched = means["fixed"], means["switched"]
        rows.append(
            {
                **dict(zip(["rule", "mechanism", "scenario", "phase"], key)),
                "fixed_success_rate": fixed["success"],
                "switched_success_rate": switched["success"],
                "fixed_cost_with_penalty": fixed["cost"],
                "switched_cost_with_penalty": switched["cost"],
                "fixed_minus_switched": diff.mean(),
                "diff_ci_low": low,
                "diff_ci_high": high,
                "fixed_minus_switched_without_penalty": fixed["cost_without_penalty"]
                - switched["cost_without_penalty"],
                "n_streams": len(wide),
            }
        )
    return pd.DataFrame(rows)


# --- Figures ---


def plot_gaps(conditions: pd.DataFrame, output_dir: Path) -> None:
    """Extra cost of the correct value over the best fixed value."""
    fig, axes = plt.subplots(
        len(RULES), len(MECHANISMS), figsize=(12, 7), sharex=True, sharey=True
    )
    limit = max(float(conditions["gap"].max()), PASS_MARGIN)
    image = None
    for r, rule in enumerate(RULES):
        for c, mechanism in enumerate(MECHANISMS):
            ax = axes[r, c]
            part = conditions[
                (conditions["rule"] == VARIANT_NAMES[rule])
                & (conditions["mechanism"] == mechanism)
            ]
            matrix = np.full((len(TRUE_ACCURACIES), len(QUERY_COSTS)), np.nan)
            for _, row in part.iterrows():
                i = TRUE_ACCURACIES.index(row["true_accuracy"])
                j = QUERY_COSTS.index(row["module_query_cost"])
                matrix[i, j] = row["gap"]
            image = ax.imshow(
                matrix, cmap=SEQUENTIAL, vmin=0.0, vmax=limit, aspect="auto"
            )
            for i in range(matrix.shape[0]):
                for j in range(matrix.shape[1]):
                    value = matrix[i, j]
                    ax.text(
                        j,
                        i,
                        f"{value:.1f}",
                        ha="center",
                        va="center",
                        fontsize=8,
                        color="white" if value > 0.6 * limit else INK,
                    )
            ax.set_xticks(range(len(QUERY_COSTS)))
            ax.set_xticklabels([str(q) for q in QUERY_COSTS])
            ax.set_yticks(range(len(TRUE_ACCURACIES)))
            ax.set_yticklabels([f"{a:.1f}" for a in TRUE_ACCURACIES])
            ax.tick_params(length=0)
            ax.grid(False)
            for spine in ax.spines.values():
                spine.set_visible(False)
            if r == 0:
                ax.set_title(mechanism)
            if r == len(RULES) - 1:
                ax.set_xlabel("Query cost")
            if c == 0:
                ax.set_ylabel(f"{RULE_SHORT_NAMES[rule]}\n\nTrue accuracy")
    assert image is not None
    colorbar = fig.colorbar(image, ax=axes, shrink=0.8, pad=0.02)
    colorbar.set_label(
        "Correct value minus best fixed value (cost per task)", color=INK_2
    )
    colorbar.outline.set_visible(False)
    fig.suptitle(
        f"Cost includes {TIMEOUT_PENALTY:g} per unfinished task; "
        f"a condition passes at <= {PASS_MARGIN:g}",
        color=INK,
    )
    _save(fig, output_dir / "correct_vs_best")


def plot_streams(streams: pd.DataFrame, output_dir: Path) -> None:
    """Keeping minus switching after the change, with 95% intervals."""
    after = streams[streams["phase"] == "after"]
    labels = [(rule, mechanism) for rule in RULES for mechanism in STREAM_MECHANISMS]
    fig, axes = plt.subplots(1, len(STREAM_SCENARIOS), figsize=(11, 3.4), sharey=True)
    for ax, (scenario, (before, new)) in zip(axes, STREAM_SCENARIOS.items()):
        for y, (rule, mechanism) in enumerate(labels):
            row = after[
                (after["rule"] == VARIANT_NAMES[rule])
                & (after["mechanism"] == mechanism)
                & (after["scenario"] == scenario)
            ].iloc[0]
            colour = SERIES["fixed"] if mechanism == "original" else SERIES["switched"]
            ax.errorbar(
                row["fixed_minus_switched"],
                y,
                xerr=[
                    [row["fixed_minus_switched"] - row["diff_ci_low"]],
                    [row["diff_ci_high"] - row["fixed_minus_switched"]],
                ],
                fmt="o",
                color=colour,
                markersize=7,
                capsize=3,
            )
        ax.axvline(0.0, color=AXIS, linewidth=1)
        ax.set_title(f"{scenario.capitalize()}: {before} -> {new}")
        ax.set_xlabel("Keeping minus switching (cost per task after the change)")
        ax.grid(axis="y", visible=False)
    axes[0].set_yticks(range(len(labels)))
    axes[0].set_yticklabels(
        [f"{RULE_SHORT_NAMES[rule]}, {mechanism}" for rule, mechanism in labels]
    )
    axes[0].invert_yaxis()
    fig.suptitle(
        f"Positive: switching to the true value helps. Cost includes "
        f"{TIMEOUT_PENALTY:g} per unfinished task.",
        color=INK,
    )
    fig.tight_layout()
    _save(fig, output_dir / "streams_keep_minus_switch")


def summarize_and_plot(results_dir: Path, output_dir: Path) -> None:
    """Write summary tables and figures from the saved per-task results."""
    output_dir.mkdir(parents=True, exist_ok=True)
    cells, conditions = summarize_grid(pd.read_csv(results_dir / "grid_tasks.csv"))
    cells.to_csv(output_dir / "grid_summary.csv", index=False, float_format="%.4f")
    conditions.to_csv(
        output_dir / "correct_vs_best.csv", index=False, float_format="%.4f"
    )
    rates = summarize_pass_rates(conditions)
    rates.to_csv(output_dir / "pass_rates.csv", index=False, float_format="%.4f")
    streams = summarize_streams(pd.read_csv(results_dir / "stream_tasks.csv"))
    streams.to_csv(output_dir / "streams.csv", index=False, float_format="%.4f")
    _style()
    plot_gaps(conditions, output_dir)
    plot_streams(streams, output_dir)
    print(rates.to_string(index=False))
    print(f"[pilot] Wrote tables and figures to {output_dir}")


def main() -> None:
    """Run the pilot, then summarize and plot."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-run", action="store_true", help="Reuse saved runs.")
    parser.add_argument("--quick", action="store_true", help="Few tasks; smoke test.")
    parser.add_argument(
        "--regime-check",
        action="store_true",
        help="Only the streams with accuracy 0.9 <-> 0.7 (Query-Until-Confident).",
    )
    args = parser.parse_args()
    results_dir = RESULTS_DIR / "quick" if args.quick else RESULTS_DIR
    output_dir = results_dir / "figures" if args.quick else OUTPUT_DIR
    if args.regime_check:
        if not args.skip_run:
            run_regime_check(results_dir, args.quick)
        output_dir.mkdir(parents=True, exist_ok=True)
        regime = summarize_streams(pd.read_csv(results_dir / "regime_stream_tasks.csv"))
        regime.to_csv(
            output_dir / "regime_streams.csv", index=False, float_format="%.4f"
        )
        print(regime.round(3).to_string(index=False))
        return
    if not args.skip_run:
        run_all(results_dir, args.quick)
    summarize_and_plot(results_dir, output_dir)


if __name__ == "__main__":
    main()
