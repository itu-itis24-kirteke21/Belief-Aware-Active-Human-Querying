#!/usr/bin/env python3
"""Roadmap step 01, second half: fixed expert-confidence pilot.

Question: when B0 (GraphQuery with a fixed expert confidence) assumes the
wrong expert confidence, do its recovery decisions and costs change, and
under which conditions?

Run from the repository root:
    python -m experiments.pilot_fixed_confidence             # run, summarize, plot
    python -m experiments.pilot_fixed_confidence --skip-run  # reuse saved runs
    python -m experiments.pilot_fixed_confidence --quick     # smoke test

Parts
-----
A. F.6 noise check: the Fig. 11 graphs (size 10) with the expert noise shared
   by all trials, as released, and redrawn for every trial.
B. Constant-accuracy grid: true accuracy x assumed confidence x query cost x
   module confidences, for two querying algorithms with GraphQuery.
C. Task streams: accuracy changes halfway through a stream of tasks. B0 keeps
   the confidence that was correct before the change; the reference policy
   switches to the new value at the change (it uses hidden information).

Temporary choices until roadmap step 02 fixes the simulator rules: the
repository's accounting (cost 1 per failed execution plus query costs, at most
20 decision steps per task, no separate timeout penalty), 10-module all-AND
graphs with 3 failing modules, equal query costs for all modules, and
GraphQuery with workload epsilon 1.0 as in the paper's experiments.
See docs/pilot_fixed_confidence/README.md.
"""

import argparse
import multiprocessing as mp
import time
from pathlib import Path
from typing import Any, Callable

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap, Normalize, TwoSlopeNorm
from matplotlib.patches import Rectangle

from experiments.task_runner import (
    VARIANT_NAMES,
    VARIANTS,
    TaskOutcome,
    make_task_graph,
    run_task,
)
from modular_query.query_strategies.graph_query import GraphQueryStrategy

SEED = 20261203
NUM_MODULES = 10
NUM_FAILURES = 3
HORIZON = 2 * NUM_MODULES

# Part A: Fig. 11 settings.
F6_CONFIDENCES = (1.0, 0.8, 0.6, 0.4)
F6_QUERY_COST = 0.32
F6_TRIALS = 100

# Part B: constant-accuracy grid.
RULES = ("balanced-2", "conservative")
RULE_SHORT_NAMES = {"balanced-2": "Workload-Aware", "conservative": "Until-Confident"}
QUERY_COSTS = (0.08, 0.16, 0.32, 0.64)
MODULE_CONFIDENCES = ((1.0, 0.1), (0.8, 0.3))
TRUE_ACCURACIES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4)
ASSUMED_CONFIDENCES = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3)
GRID_TASKS = 100

# Part C: task streams.
STREAM_SCENARIOS = {"degradation": (0.9, 0.6), "improvement": (0.6, 0.9)}
STREAM_POLICIES = ("fixed", "switched")
STREAM_LENGTH = 60
CHANGE_AT = 30  # index of the first task with the new accuracy
STREAM_RULES = ("balanced-2", "conservative")
STREAM_FILE_NAMES = {"balanced-2": "workload_aware", "conservative": "until_confident"}
STREAM_QUERY_COST = 0.32
STREAM_MODULE_CONFIDENCES = (1.0, 0.1)
STREAMS = 100

RESULTS_DIR = Path("experiments/results/pilot_fixed_confidence")
OUTPUT_DIR = Path("docs/pilot_fixed_confidence")

# Chart colours (validated with the dataviz palette checker).
INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SERIES = {"fixed": "#257de0", "switched": "#f47230"}
ACCURACY_LINES = {0.4: "#84b9f3", 0.6: "#338ced", 0.8: "#1b64be", 1.0: "#0e3d7e"}
SEQUENTIAL = LinearSegmentedColormap.from_list(
    "blues", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#0e3d7e"]
)
DIVERGING = LinearSegmentedColormap.from_list(
    "blue_gray_red", ["#1757ac", "#efefef", "#ec4647"]
)


def _graph_query() -> GraphQueryStrategy:
    return GraphQueryStrategy(0.0, 1.0, workload_eps=1.0)


def _row(outcome: TaskOutcome, **keys: Any) -> dict[str, Any]:
    return {
        **keys,
        "success": outcome.success,
        "n_queries": outcome.n_queries,
        "query_cost": round(outcome.query_cost, 6),
        "failed_executions": outcome.failed_executions,
        "total_cost": round(outcome.total_cost, 6),
        "timesteps": outcome.timesteps,
        "decisions": " ".join(outcome.decisions),
    }


def _conf_label(module_confidences: tuple[float, float]) -> str:
    return f"{module_confidences[0]}/{module_confidences[1]}"


# --- Workers (top level so that multiprocessing can pickle them) ---


def f6_job(args: tuple[str, float, str, int]) -> list[dict[str, Any]]:
    """Part A: one variant and expert confidence on the Fig. 11 graphs."""
    variant, confidence, noise, n_trials = args
    rng = np.random.default_rng(0)  # run_experiment's seed
    for _ in range(F6_TRIALS):  # the size-5 graphs come first in that stream
        rng.spawn(1)
    rows = []
    for trial in range(n_trials):
        graph = make_task_graph(
            rng.spawn(1)[0], query_cost=F6_QUERY_COST, expert_confidence=confidence
        )
        noise_rng = (
            np.random.default_rng(0)
            if noise == "shared"
            else np.random.default_rng([SEED, 2, trial])
        )
        outcome = run_task(graph, variant, _graph_query(), HORIZON, noise_rng)
        rows.append(
            _row(
                outcome,
                variant=VARIANT_NAMES[variant],
                expert_confidence=confidence,
                noise=noise,
                trial=trial,
            )
        )
    return rows


def grid_job(
    args: tuple[str, float, tuple[float, float], float, int],
) -> list[dict[str, Any]]:
    """Part B: every assumed confidence for one rule, cost, setting, accuracy."""
    rule, query_cost, module_confidences, accuracy, n_tasks = args
    rows = []
    for task in range(n_tasks):
        graph = make_task_graph(
            np.random.default_rng([SEED, 0, task]),
            num_modules=NUM_MODULES,
            num_failures=NUM_FAILURES,
            module_confidences=module_confidences,
            query_cost=query_cost,
        )
        graph.expert_true_accuracy = accuracy
        for assumed in ASSUMED_CONFIDENCES:
            graph.expert_query_confidence = assumed
            outcome = run_task(
                graph,
                rule,
                _graph_query(),
                HORIZON,
                np.random.default_rng([SEED, 0, task, 1]),
            )
            rows.append(
                _row(
                    outcome,
                    rule=VARIANT_NAMES[rule],
                    module_query_cost=query_cost,
                    module_confidences=_conf_label(module_confidences),
                    true_accuracy=accuracy,
                    assumed_confidence=assumed,
                    task=task,
                )
            )
    return rows


def stream_job(args: tuple[str, str, str, int]) -> list[dict[str, Any]]:
    """Part C: one stream of tasks for one rule, scenario and policy.

    Graphs and expert noise depend only on (stream, task), so the rules and
    policies are compared on the same tasks.
    """
    rule, scenario, policy, stream = args
    before, after = STREAM_SCENARIOS[scenario]
    rows = []
    for task in range(STREAM_LENGTH):
        changed = task >= CHANGE_AT
        accuracy = after if changed else before
        assumed = after if (changed and policy == "switched") else before
        graph = make_task_graph(
            np.random.default_rng([SEED, 1, stream, task]),
            num_modules=NUM_MODULES,
            num_failures=NUM_FAILURES,
            module_confidences=STREAM_MODULE_CONFIDENCES,
            query_cost=STREAM_QUERY_COST,
            expert_confidence=assumed,
        )
        graph.expert_true_accuracy = accuracy
        outcome = run_task(
            graph,
            rule,
            _graph_query(),
            HORIZON,
            np.random.default_rng([SEED, 1, stream, task, 1]),
        )
        rows.append(
            _row(
                outcome,
                rule=VARIANT_NAMES[rule],
                scenario=scenario,
                policy=policy,
                stream=stream,
                task=task,
                true_accuracy=accuracy,
                assumed_confidence=assumed,
            )
        )
    return rows


def _run_parallel(
    name: str, job: Callable[[Any], list[dict[str, Any]]], args: list[Any]
) -> pd.DataFrame:
    start = time.perf_counter()
    rows: list[dict[str, Any]] = []
    with mp.Pool(mp.cpu_count()) as pool:
        for i, result in enumerate(pool.imap_unordered(job, args), start=1):
            rows.extend(result)
            if i % max(1, len(args) // 10) == 0 or i == len(args):
                print(f"[pilot] {name}: {i}/{len(args)} jobs", flush=True)
    print(f"[pilot] {name}: {len(rows)} tasks in {time.perf_counter() - start:.0f} s")
    return pd.DataFrame(rows)


def run_all(results_dir: Path, quick: bool, parts: str = "ABC") -> None:
    """Run the selected parts (A-C) and save one row per task."""
    results_dir.mkdir(parents=True, exist_ok=True)
    f6_trials = 5 if quick else F6_TRIALS
    grid_tasks = 5 if quick else GRID_TASKS
    streams = 4 if quick else STREAMS

    f6_args = [
        (variant, confidence, noise, f6_trials)
        for variant in VARIANTS
        for confidence in F6_CONFIDENCES
        for noise in ("shared", "redrawn")
    ]
    if "A" in parts:
        _run_parallel("A (F.6 noise)", f6_job, f6_args).to_csv(
            results_dir / "f6_noise_tasks.csv", index=False
        )

    grid_args = [
        (rule, query_cost, module_confidences, accuracy, grid_tasks)
        for rule in RULES
        for query_cost in QUERY_COSTS
        for module_confidences in MODULE_CONFIDENCES
        for accuracy in TRUE_ACCURACIES
    ]
    if "B" in parts:
        _run_parallel("B (grid)", grid_job, grid_args).to_csv(
            results_dir / "grid_tasks.csv", index=False
        )

    stream_args = [
        (rule, scenario, policy, stream)
        for rule in STREAM_RULES
        for scenario in STREAM_SCENARIOS
        for policy in STREAM_POLICIES
        for stream in range(streams)
    ]
    if "C" in parts:
        _run_parallel("C (streams)", stream_job, stream_args).to_csv(
            results_dir / "stream_tasks.csv", index=False
        )


# --- Summaries ---


def _bootstrap_ci(
    values: np.ndarray, rng: np.random.Generator, n_boot: int = 2000
) -> tuple[float, float]:
    """95% percentile bootstrap interval of the mean."""
    idx = rng.integers(0, len(values), size=(n_boot, len(values)))
    means = values[idx].mean(axis=1)
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def summarize_f6(tasks: pd.DataFrame) -> pd.DataFrame:
    """Fig. 11 bottom-row metrics with shared and redrawn expert noise."""
    grouped = tasks.groupby(["variant", "expert_confidence", "noise"], sort=False)
    summary = grouped.agg(
        task_cost=("success", lambda s: 1.0 - s.mean()),
        success_rate=("success", "mean"),
        median_query_cost=("query_cost", "median"),
        median_failed_executions=("failed_executions", "median"),
        median_timesteps=("timesteps", "median"),
        n_trials=("success", "size"),
    ).reset_index()
    return summary


def summarize_grid(tasks: pd.DataFrame) -> pd.DataFrame:
    """Per cell: outcomes, decision change and cost regret vs the correct value."""
    rng = np.random.default_rng(SEED)
    keys = ["rule", "module_query_cost", "module_confidences", "true_accuracy"]
    rows = []
    for key, block in tasks.groupby(keys, sort=False):
        correct = block[np.isclose(block["assumed_confidence"], block["true_accuracy"])]
        correct = correct.set_index("task")
        for assumed, cell in block.groupby("assumed_confidence", sort=False):
            cell = cell.set_index("task").loc[correct.index]
            diff = (cell["total_cost"] - correct["total_cost"]).to_numpy(float)
            low, high = _bootstrap_ci(diff, rng)
            rows.append(
                {
                    **dict(zip(keys, key)),
                    "assumed_confidence": assumed,
                    "success_rate": cell["success"].mean(),
                    "mean_queries": cell["n_queries"].mean(),
                    "mean_query_cost": cell["query_cost"].mean(),
                    "mean_failed_executions": cell["failed_executions"].mean(),
                    "mean_total_cost": cell["total_cost"].mean(),
                    "decision_change_rate": (
                        cell["decisions"] != correct["decisions"]
                    ).mean(),
                    "regret": diff.mean(),
                    "regret_ci_low": low,
                    "regret_ci_high": high,
                    "n_tasks": len(cell),
                }
            )
    return pd.DataFrame(rows)


def summarize_streams(tasks: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per task index, and per phase (before/after the change), per rule."""
    per_task, per_phase = [], []
    for rule, block in tasks.groupby("rule", sort=False):
        # A fresh generator per rule keeps each rule's intervals independent
        # of which other rules were run.
        rule_task, rule_phase = _summarize_rule_streams(block.drop(columns="rule"))
        per_task.append(rule_task.assign(rule=rule))
        per_phase.append(rule_phase.assign(rule=rule))
    first = ["rule"]
    task_table, phase_table = pd.concat(per_task), pd.concat(per_phase)
    return (
        task_table[first + [c for c in task_table.columns if c != "rule"]],
        phase_table[first + [c for c in phase_table.columns if c != "rule"]],
    )


def _summarize_rule_streams(
    tasks: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    tasks = tasks.sort_values(["scenario", "policy", "stream", "task"])
    tasks["cumulative_cost"] = tasks.groupby(["scenario", "policy", "stream"])[
        "total_cost"
    ].cumsum()
    per_task = []
    for (scenario, policy, task), block in tasks.groupby(
        ["scenario", "policy", "task"], sort=False
    ):
        cumulative = block["cumulative_cost"].to_numpy(float)
        low, high = _bootstrap_ci(cumulative, rng, n_boot=1000)
        per_task.append(
            {
                "scenario": scenario,
                "policy": policy,
                "task": task,
                "true_accuracy": block["true_accuracy"].iloc[0],
                "assumed_confidence": block["assumed_confidence"].iloc[0],
                "success_rate": block["success"].mean(),
                "mean_queries": block["n_queries"].mean(),
                "mean_cost": block["total_cost"].mean(),
                "mean_cumulative_cost": cumulative.mean(),
                "cumulative_ci_low": low,
                "cumulative_ci_high": high,
                "n_streams": len(block),
            }
        )

    tasks["phase"] = np.where(tasks["task"] < CHANGE_AT, "before", "after")
    per_stream = (
        tasks.groupby(["scenario", "phase", "policy", "stream"])
        .agg(cost=("total_cost", "mean"), success=("success", "mean"))
        .reset_index()
    )
    per_phase = []
    for (scenario, phase), block in per_stream.groupby(["scenario", "phase"]):
        wide = block.pivot(index="stream", columns="policy", values="cost")
        diff = (wide["fixed"] - wide["switched"]).to_numpy(float)
        low, high = _bootstrap_ci(diff, rng)
        success = block.groupby("policy")["success"].mean()
        cost = block.groupby("policy")["cost"].mean()
        per_phase.append(
            {
                "scenario": scenario,
                "phase": phase,
                "fixed_success_rate": success["fixed"],
                "switched_success_rate": success["switched"],
                "fixed_cost_per_task": cost["fixed"],
                "switched_cost_per_task": cost["switched"],
                "fixed_minus_switched": diff.mean(),
                "diff_ci_low": low,
                "diff_ci_high": high,
                "n_streams": len(wide),
            }
        )
    return pd.DataFrame(per_task), pd.DataFrame(per_phase)


# --- Figures ---


def _style() -> None:
    plt.switch_backend("Agg")
    plt.rcParams.update(
        {
            "font.family": ["Segoe UI", "DejaVu Sans"],
            "font.size": 9,
            "text.color": INK,
            "axes.labelcolor": INK_2,
            "axes.titlecolor": INK,
            "axes.titlesize": 10,
            "axes.edgecolor": AXIS,
            "axes.linewidth": 0.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": GRID,
            "grid.linewidth": 0.6,
            "xtick.color": INK_2,
            "ytick.color": INK_2,
            "lines.linewidth": 2.0,
            "legend.frameon": False,
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def _save(fig: plt.Figure, path_stem: Path) -> None:
    for suffix in (".png", ".pdf"):
        fig.savefig(path_stem.with_suffix(suffix), dpi=150, bbox_inches="tight")
    plt.close(fig)


def _cell_matrix(cells: pd.DataFrame, column: str) -> np.ndarray:
    matrix = np.full((len(TRUE_ACCURACIES), len(ASSUMED_CONFIDENCES)), np.nan)
    for _, row in cells.iterrows():
        i = TRUE_ACCURACIES.index(row["true_accuracy"])
        j = ASSUMED_CONFIDENCES.index(row["assumed_confidence"])
        matrix[i, j] = row[column]
    return matrix


def _heatmap_axes(ax: Axes, show_x: bool, show_y: bool) -> None:
    ax.grid(False)
    ax.set_xticks(range(len(ASSUMED_CONFIDENCES)))
    ax.set_xticklabels([f"{c:.1f}" for c in ASSUMED_CONFIDENCES])
    ax.set_yticks(range(len(TRUE_ACCURACIES)))
    ax.set_yticklabels([f"{a:.1f}" for a in TRUE_ACCURACIES])
    for i, accuracy in enumerate(TRUE_ACCURACIES):
        j = ASSUMED_CONFIDENCES.index(accuracy)
        ax.add_patch(
            Rectangle((j - 0.5, i - 0.5), 1, 1, fill=False, edgecolor=INK, lw=1.2)
        )
    if show_x:
        ax.set_xlabel("Assumed confidence (B0)")
    if show_y:
        ax.set_ylabel("True accuracy")
    for spine in ax.spines.values():
        spine.set_visible(False)


def plot_grid_heatmaps(summary: pd.DataFrame, output_dir: Path) -> None:
    """Regret and decision-change heatmaps, one figure per module setting."""
    for module_confidences in MODULE_CONFIDENCES:
        label = _conf_label(module_confidences)
        part = summary[summary["module_confidences"] == label]
        limit = float(np.nanmax(np.abs(part["regret"]))) or 1.0
        specs = [
            (
                "regret",
                "Cost difference per task vs. correct confidence",
                DIVERGING,
                TwoSlopeNorm(vcenter=0.0, vmin=-limit, vmax=limit),
            ),
            (
                "decision_change_rate",
                "Share of tasks with different decisions",
                SEQUENTIAL,
                Normalize(0.0, 1.0),
            ),
        ]
        for column, bar_label, cmap, norm in specs:
            fig, axes = plt.subplots(
                len(RULES),
                len(QUERY_COSTS),
                figsize=(13, 6.6),
                squeeze=False,
                sharex=True,
                sharey=True,
            )
            image = None
            for r, rule in enumerate(RULES):
                for c, query_cost in enumerate(QUERY_COSTS):
                    ax = axes[r, c]
                    cells = part[
                        (part["rule"] == VARIANT_NAMES[rule])
                        & np.isclose(part["module_query_cost"], query_cost)
                    ]
                    image = ax.imshow(
                        _cell_matrix(cells, column), cmap=cmap, norm=norm, aspect="auto"
                    )
                    _heatmap_axes(ax, show_x=r == len(RULES) - 1, show_y=c == 0)
                    if r == 0:
                        ax.set_title(f"Query cost {query_cost}")
                    if c == 0:
                        ax.set_ylabel(f"{RULE_SHORT_NAMES[rule]}\n\nTrue accuracy")
            assert image is not None
            colorbar = fig.colorbar(image, ax=axes, shrink=0.8, pad=0.02)
            colorbar.set_label(bar_label, color=INK_2)
            colorbar.outline.set_visible(False)
            fig.suptitle(
                f"Fixed-confidence B0 with GraphQuery, module confidences {label}. "
                "Outlined cells: assumed = true.",
                color=INK,
            )
            name = "regret" if column == "regret" else "decision_change"
            safe_label = label.replace("/", "_").replace(".", "p")
            _save(fig, output_dir / f"{name}_modules_{safe_label}")


def plot_f6_setting(summary: pd.DataFrame, output_dir: Path) -> None:
    """Outcome vs assumed confidence in the F.6 setting (Workload-Aware)."""
    part = summary[
        (summary["rule"] == VARIANT_NAMES["balanced-2"])
        & np.isclose(summary["module_query_cost"], F6_QUERY_COST)
        & (summary["module_confidences"] == _conf_label((1.0, 0.1)))
    ]
    panels = [
        ("success_rate", "Success rate"),
        ("mean_queries", "Queries per task"),
        ("mean_total_cost", "Cost per task"),
    ]
    x = np.arange(len(ASSUMED_CONFIDENCES))
    fig, axes = plt.subplots(1, len(panels), figsize=(13, 3.8))
    # Cost at assumed confidence 1.0, where the cost labels go.
    first_costs = {
        accuracy: float(
            part[
                np.isclose(part["true_accuracy"], accuracy)
                & np.isclose(part["assumed_confidence"], ASSUMED_CONFIDENCES[0])
            ]["mean_total_cost"].iloc[0]
        )
        for accuracy in ACCURACY_LINES
    }
    for ax, (column, ylabel) in zip(axes, panels):
        for accuracy, colour in ACCURACY_LINES.items():
            rows = part[np.isclose(part["true_accuracy"], accuracy)]
            by_assumed = dict(zip(rows["assumed_confidence"], rows[column]))
            y = [float(by_assumed[c]) for c in ASSUMED_CONFIDENCES]
            ax.plot(x, y, color=colour, marker="o", markersize=4, label=f"{accuracy}")
            j = ASSUMED_CONFIDENCES.index(accuracy)
            ax.plot(
                x[j],
                y[j],
                marker="o",
                markersize=10,
                markerfacecolor="white",
                markeredgecolor=colour,
                markeredgewidth=2,
                linestyle="none",
            )
            if column == "mean_total_cost":
                # Label at assumed confidence 1.0, below the line when
                # another line runs just above it.
                crowded = any(0 < other - y[0] < 2.0 for other in first_costs.values())
                ax.annotate(
                    f"accuracy {accuracy}",
                    (x[0], y[0]),
                    xytext=(10, -6 if crowded else 6),
                    textcoords="offset points",
                    va="top" if crowded else "bottom",
                    color=INK_2,
                    fontsize=8,
                )
        ax.set_xticks(x)
        ax.set_xticklabels([f"{c:.1f}" for c in ASSUMED_CONFIDENCES])
        ax.set_xlabel("Assumed confidence (B0)")
        ax.set_ylabel(ylabel)
    axes[0].legend(title="True accuracy", fontsize=8, title_fontsize=8)
    fig.suptitle(
        "F.6 setting: GraphQuery + Workload-Aware, query cost 0.32, module "
        f"confidences 1.0/0.1, {int(part['n_tasks'].iloc[0])} tasks per point. "
        "Rings: assumed = true.",
        color=INK,
    )
    fig.tight_layout()
    _save(fig, output_dir / "f6_setting_by_assumed_confidence")


def plot_streams(per_task: pd.DataFrame, output_dir: Path) -> None:
    """One figure per querying rule."""
    for rule in STREAM_RULES:
        rows = per_task[per_task["rule"] == VARIANT_NAMES[rule]]
        if not rows.empty:
            _plot_rule_streams(rule, rows, output_dir)


def _plot_rule_streams(rule: str, per_task: pd.DataFrame, output_dir: Path) -> None:
    """Success, queries and cumulative cost along the streams."""
    panels = [
        ("success_rate", "Success rate"),
        ("mean_queries", "Queries per task"),
        ("mean_cumulative_cost", "Cumulative cost"),
    ]
    labels = {
        "fixed": "B0 keeps its confidence",
        "switched": "Switched at change (uses hidden information)",
    }
    fig, axes = plt.subplots(
        len(panels), len(STREAM_SCENARIOS), figsize=(12, 8), sharex=True
    )
    for c, (scenario, (before, after)) in enumerate(STREAM_SCENARIOS.items()):
        scenario_rows = per_task[per_task["scenario"] == scenario]
        final = scenario_rows[scenario_rows["task"] == scenario_rows["task"].max()]
        ends = dict(zip(final["policy"], final["mean_cumulative_cost"]))
        # Spread the end labels when the two curves end close together.
        close = abs(ends["fixed"] - ends["switched"]) < 0.06 * max(ends.values())
        for r, (column, ylabel) in enumerate(panels):
            ax = axes[r, c]
            for policy in STREAM_POLICIES:
                rows = per_task[
                    (per_task["scenario"] == scenario) & (per_task["policy"] == policy)
                ].sort_values("task")
                x = rows["task"].to_numpy() + 1
                ax.plot(x, rows[column], color=SERIES[policy], label=labels[policy])
                if column == "mean_cumulative_cost":
                    ax.fill_between(
                        x,
                        rows["cumulative_ci_low"],
                        rows["cumulative_ci_high"],
                        color=SERIES[policy],
                        alpha=0.15,
                        linewidth=0,
                    )
                    is_higher = ends[policy] >= max(ends.values())
                    shift = (5 if is_higher else -5) if close else 0
                    ax.annotate(
                        "keeps" if policy == "fixed" else "switched",
                        (x[-1], rows[column].iloc[-1]),
                        xytext=(6, shift),
                        textcoords="offset points",
                        va="center",
                        color=INK_2,
                        fontsize=8,
                    )
            ax.axvline(CHANGE_AT + 0.5, color=AXIS, linewidth=1)
            if r == 0:
                ax.set_title(
                    f"{scenario.capitalize()}: true accuracy {before} -> {after} "
                    f"at task {CHANGE_AT + 1}"
                )
                ax.set_ylim(-0.03, 1.03)
            if r == len(panels) - 1:
                ax.set_xlabel("Task in stream")
            if c == 0:
                ax.set_ylabel(ylabel)
    n_streams = int(per_task["n_streams"].iloc[0])
    fig.suptitle(
        f"GraphQuery + {RULE_SHORT_NAMES[rule]}, query cost {STREAM_QUERY_COST}, "
        f"module confidences {_conf_label(STREAM_MODULE_CONFIDENCES)}; "
        f"mean of {n_streams} streams, 95% bootstrap band on cumulative cost",
        color=INK,
    )
    handles, legend_labels = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(
        handles,
        legend_labels,
        loc="upper center",
        bbox_to_anchor=(0.5, 0.955),
        ncol=len(STREAM_POLICIES),
        fontsize=9,
    )
    _save(fig, output_dir / f"streams_{STREAM_FILE_NAMES[rule]}")


def summarize_and_plot(results_dir: Path, output_dir: Path) -> None:
    """Write summary tables and figures from the saved per-task results."""
    output_dir.mkdir(parents=True, exist_ok=True)
    f6 = summarize_f6(pd.read_csv(results_dir / "f6_noise_tasks.csv"))
    f6.to_csv(output_dir / "f6_noise_check.csv", index=False, float_format="%.4f")
    grid = summarize_grid(pd.read_csv(results_dir / "grid_tasks.csv"))
    grid.to_csv(output_dir / "grid_summary.csv", index=False, float_format="%.4f")
    per_task, per_phase = summarize_streams(
        pd.read_csv(results_dir / "stream_tasks.csv")
    )
    per_task.to_csv(output_dir / "stream_by_task.csv", index=False, float_format="%.4f")
    per_phase.to_csv(
        output_dir / "stream_by_phase.csv", index=False, float_format="%.4f"
    )
    _style()
    plot_grid_heatmaps(grid, output_dir)
    plot_f6_setting(grid, output_dir)
    plot_streams(per_task, output_dir)
    print(f"[pilot] Wrote tables and figures to {output_dir}")


def main() -> None:
    """Run the pilot, then summarize and plot."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-run", action="store_true", help="Reuse saved runs.")
    parser.add_argument("--quick", action="store_true", help="Few tasks; smoke test.")
    parser.add_argument(
        "--parts", default="ABC", help="Parts to run, e.g. C (default: ABC)."
    )
    args = parser.parse_args()
    results_dir = RESULTS_DIR / "quick" if args.quick else RESULTS_DIR
    output_dir = results_dir / "figures" if args.quick else OUTPUT_DIR
    if not args.skip_run:
        run_all(results_dir, args.quick, args.parts.upper())
    summarize_and_plot(results_dir, output_dir)


if __name__ == "__main__":
    main()
