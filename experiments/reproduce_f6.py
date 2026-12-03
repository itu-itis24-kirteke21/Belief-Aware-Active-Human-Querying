#!/usr/bin/env python3
"""Reproduce Fig. 11 (Appendix F.6, expert confidence ablation) using the
original experiment code unchanged.

Run from the repository root:
    python -m experiments.reproduce_f6            # run, then summarize
    python -m experiments.reproduce_f6 --skip-run # summarize existing results

Settings are those of the noisy-expert configuration in
``experiments/run_experiment.py`` (``main``), with one difference: only graph
sizes 5 and 10 are run instead of 5-100. Fig. 11 shows size 10 only. Size 5
is still run because graphs are drawn from one random stream in size order,
so running it first gives the same size-10 graphs as the full configuration.

The summary table and figure are made with numpy and matplotlib only. If
pandas can be imported, the original appendix plot
(``experiments/plot_appendix_ivs.py``) is also produced.

Outputs:
- raw results: experiments/results/noisy_expert/ (git-ignored)
- docs/reproduction_f6/fig11_values.csv: the values plotted in Fig. 11
- docs/reproduction_f6/fig11_reproduced.png/.pdf: the reproduced figure
"""

import argparse
import csv
import json
import pickle as pkl
import shutil
import time
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np

from experiments.run_experiment import exp_grid_search_parallel

RESULTS_ROOT = Path("experiments/results")
DATA_DIR = RESULTS_ROOT / "noisy_expert"
OUTPUT_DIR = Path("docs/reproduction_f6")

# Same order as the "all-variants" option of run_experiment.py.
VARIANTS = ["balanced", "greedy", "conservative", "balanced-2", "query-all"]
EXPERT_CONFIDENCES = [1.0, 0.8, 0.6, 0.4]

CONFIG: dict[str, Any] = {
    "graph_sizes": [5, 10],  # original: [3, 5, 10, 15, 18, 25, 50, 75, 100]
    "num_trials": 100,
    "num_failures_list": [3],
    "confidences_list": [(1.0, 0.1)],
    "redundancy_list": ["all_AND"],
    "c_query_list": [0.32],
    "expert_query_confidence_list": EXPERT_CONFIDENCES,
    "query_cost_noise_width_fraction": 0.0,
}

# Figure settings, as in experiments/plot_appendix_ivs.py.
GRAPH_SIZE = 10
TOP_ROW_VARIANT = "balanced-2"
BOTTOM_ROW_SELECTOR = "Graph Query"
MODULE_SELECTORS = [
    "Never Query",
    "Graph Query",
    "Brute Force",
    "Binary Tree Query",
    "Confidence Query",
    "Topo Query",
]

# Figure column -> (metric key in the results, axis label).
# Task Cost is 1 - mean(total_correct); every other column is a median.
METRICS = {
    "query_cost": ("query_cost_total", "Query Cost"),
    "failed_attempts": ("total_failed_attempts", "Total Failed Attempts"),
    "computation_time_s": ("execution_time_total", "Computation Time (s)"),
    "task_cost": ("total_correct", "Task Cost"),
    "total_timesteps": ("total_timesteps", "Total Timesteps"),
}

VARIANT_NAMES = {
    "greedy": "Execute-First",
    "balanced": "Query-Then-Execute",
    "conservative": "Query-Until-Confident",
    "balanced-2": "Query-Until-Confident-Workload-Aware",
    "query-all": "Query-For-All",
}


def run_grid() -> None:
    """Run all variants and move their outputs into DATA_DIR."""
    if DATA_DIR.exists() and any(DATA_DIR.iterdir()):
        raise SystemExit(
            f"{DATA_DIR} is not empty; remove it or pass --skip-run to reuse it."
        )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for variant in VARIANTS:
        start = time.perf_counter()
        exp_grid_search_parallel(variant, CONFIG)
        moved = 0
        for path in RESULTS_ROOT.glob(f"*_variant_{variant}_run_*"):
            shutil.move(str(path), DATA_DIR / path.name)
            moved += 1
        print(
            f"[reproduce_f6] {variant}: {moved} files in "
            f"{time.perf_counter() - start:.1f} s"
        )


def load_runs() -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Load (config, results) pairs written by exp_grid_search_parallel."""
    runs = []
    for config_path in sorted(DATA_DIR.glob("config_variant_*.json")):
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)
        results_path = config_path.with_name(
            config_path.name.replace("config", "results", 1).replace(".json", ".pkl")
        )
        with open(results_path, "rb") as f:
            results = pkl.load(f)
        runs.append((config, results))
    if not runs:
        raise SystemExit(f"No results found in {DATA_DIR}.")
    return runs


def summarize(runs: list[tuple[dict[str, Any], dict[str, Any]]]) -> list[dict]:
    """Return the values plotted in Fig. 11, one row per line point."""
    rows = []
    for config, results in runs:
        variant = config["variant"]
        for strategy, metrics in results.items():
            in_top = variant == TOP_ROW_VARIANT
            in_bottom = strategy == BOTTOM_ROW_SELECTOR
            if not (in_top or in_bottom):
                continue
            row: dict[str, Any] = {
                "expert_confidence": config["expert_query_confidence"],
                "variant": VARIANT_NAMES[variant],
                "module_selector": strategy,
                "in_top_row": in_top,
                "in_bottom_row": in_bottom,
            }
            for column, (key, _) in METRICS.items():
                values = np.asarray(metrics[key][GRAPH_SIZE], dtype=float)
                if key == "total_correct":
                    row[column] = 1.0 - float(np.mean(values))
                else:
                    row[column] = float(np.median(values))
            row["n_trials"] = len(metrics["total_correct"][GRAPH_SIZE])
            rows.append(row)
    rows.sort(
        key=lambda r: (
            not r["in_top_row"],
            r["variant"],
            r["module_selector"],
            -r["expert_confidence"],
        )
    )
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    """Write the summary rows to a CSV file."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {k: f"{v:.4f}" if isinstance(v, float) else v for k, v in row.items()}
            )


def plot(rows: list[dict], path_stem: Path) -> None:
    """Draw Fig. 11's 2 x 5 layout from the summary rows."""
    fig, axes = plt.subplots(2, len(METRICS), figsize=(25, 8))
    x = np.arange(len(EXPERT_CONFIDENCES))
    row_specs = [
        ("in_top_row", "module_selector", MODULE_SELECTORS),
        ("in_bottom_row", "variant", [VARIANT_NAMES[v] for v in VARIANTS]),
    ]
    for r, (flag, label_key, labels) in enumerate(row_specs):
        for c, (column, (_, ylabel)) in enumerate(METRICS.items()):
            ax = axes[r, c]
            for label in labels:
                by_conf = {
                    row["expert_confidence"]: row[column]
                    for row in rows
                    if row[flag] and row[label_key] == label
                }
                if by_conf:
                    y = [by_conf.get(e, np.nan) for e in EXPERT_CONFIDENCES]
                    ax.plot(x, y, marker="o", label=label)
            ax.set_xticks(x, [str(e) for e in EXPERT_CONFIDENCES])
            ax.set_ylabel(ylabel)
            if r == 1:
                ax.set_xlabel("Expert Confidence")
        axes[r, 0].legend(fontsize=8, loc="best")
    axes[0, 2].set_title(
        f"Module selectors (querying algorithm: {VARIANT_NAMES[TOP_ROW_VARIANT]})"
    )
    axes[1, 2].set_title(
        f"Querying algorithms (module selector: {BOTTOM_ROW_SELECTOR})"
    )
    fig.suptitle(
        f"Reproduced Fig. 11: graph size {GRAPH_SIZE}, "
        f"{rows[0]['n_trials']} trials; medians, mean for Task Cost"
    )
    fig.tight_layout()
    for suffix in (".png", ".pdf"):
        fig.savefig(path_stem.with_suffix(suffix), dpi=150)
    plt.close(fig)


def plot_original() -> None:
    """Also produce the original appendix plot when pandas is available."""
    # pylint: disable=import-outside-toplevel
    try:
        from experiments import pickles_to_df
        from experiments.plot_appendix_ivs import plot_appendix_ivs
    except ImportError as exc:
        print(f"[reproduce_f6] Skipping the original plot (pandas unavailable: {exc})")
        return
    pickles_to_df.main(str(DATA_DIR))
    # Index 4 is expert_query_confidence in plot_appendix_ivs.py's IV list.
    plot_appendix_ivs(str(OUTPUT_DIR), "expert_query_confidence", 4)


def main(skip_run: bool) -> None:
    """Run the experiment, then write the table and figures."""
    if not skip_run:
        run_grid()
    rows = summarize(load_runs())
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(rows, OUTPUT_DIR / "fig11_values.csv")
    plot(rows, OUTPUT_DIR / "fig11_reproduced")
    plot_original()
    print(f"[reproduce_f6] Wrote {len(rows)} rows and figures to {OUTPUT_DIR}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-run",
        action="store_true",
        help="Reuse existing results in experiments/results/noisy_expert/.",
    )
    args = parser.parse_args()
    main(args.skip_run)
