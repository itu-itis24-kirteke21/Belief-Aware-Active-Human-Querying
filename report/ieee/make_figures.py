"""Draw the report's figures at IEEE column size from the final run's files.

Run from the repository root of the `project` branch:
    PYTHONPATH=src:. python report/ieee/make_figures.py [OUT_DIR]

Reads docs/final_evaluation/final/ only; no policy is rerun.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

FINAL = Path("docs/final_evaluation/final")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "figures"
INK, INK_2, GRID = "#191919", "#555555", "#e6e6e6"
BLUE, ORANGE, GREEN, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
plt.rcParams.update(
    {
        "font.family": "STIXGeneral",
        "mathtext.fontset": "stix",
        "font.size": 8,
        "axes.titlesize": 8,
        "axes.labelsize": 8,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "axes.edgecolor": INK_2,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK_2,
        "ytick.color": INK,
        "pdf.fonttype": 42,
    }
)


def clean(ax):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0)


def breakdown(tasks):
    names = {
        "B0-tuned": "B0",
        "B1": "B1",
        "B2": "B2",
        "B3-adaptive": "B3",
    }
    t = tasks[(tasks["run"] == "end-to-end") & tasks["method"].isin(names)]
    parts = pd.DataFrame(
        {
            "method": t["method"],
            "queries": t["query_cost"],
            "audits": t["audit_cost"],
            "failed executions": t["failed_executions"],
            "timeouts": 10.0 * t["timed_out"],
        }
    )
    parts = parts.groupby("method").mean().loc[list(names)]
    fig, ax = plt.subplots(figsize=(3.45, 1.7))
    clean(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ys = list(range(len(parts)))[::-1]
    left = [0.0] * len(parts)
    for column, color in zip(parts.columns, (BLUE, ORANGE, GREEN, YELLOW)):
        ax.barh(
            ys,
            parts[column],
            left=left,
            color=color,
            edgecolor="white",
            linewidth=0.8,
            height=0.66,
            label=column,
        )
        left = [a + b for a, b in zip(left, parts[column])]
    for y, total in zip(ys, left):
        ax.annotate(
            f"{total:.2f}",
            (total, y),
            xytext=(3, 0),
            textcoords="offset points",
            va="center",
        )
    ax.set_yticks(ys, [names[m] for m in parts.index])
    ax.set_xlim(0, 7)
    ax.set_xlabel("cost per task (mean of the 24 cells)")
    fig.legend(
        *ax.get_legend_handles_labels(),
        loc="upper center",
        ncol=4,
        frameon=False,
        columnspacing=0.9,
        handlelength=1.0,
        handletextpad=0.4,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.92), pad=0.3)
    fig.savefig(OUT / "breakdown.pdf")
    plt.close(fig)


# One version of each method (D52), so the labels name what is compared.
CONTRASTS = {
    "C1": "C1: B1 − B0",
    "C2": "C2: B1 − fixed value .7",
    "C3": "C3: B1 − best fixed value",
    "C4": "C4: B2 − B1, controlled*",
    "C5": "C5: B2 − B1, end to end*",
    "C6": "C6: B3, windowed − stationary*",
    "C7": "C7: B3 − fixed schedule",
    "C8": "C8: B3 − B2, controlled",
    "C9": "C9: B3, sampled ρ − mean",
}


def contrast_rows():
    """The contrast figure's data, with C3 against the best fixed value (D60)."""
    data = pd.read_csv(FINAL / "analysis/contrasts_figure.csv")
    c = pd.read_csv(FINAL / "comparisons.csv")
    best = c[
        (c["contrast"] == "C3")
        & (c["right"] == "B0-best")
        & (c["scenario"] == "pooled")
        & (c["metric"] == "cost")
    ].set_index(["q", "v"])
    for i in data.index[data["contrast"] == "C3"]:
        row = best.loc[(data.loc[i, "q"], data.loc[i, "v"])]
        for column in ("mean_diff", "low", "high"):
            data.loc[i, column] = row[column]
    return data


def contrasts():
    data = contrast_rows()
    fig, axes = plt.subplots(1, 4, figsize=(7.1, 2.05), sharey=True)
    settings = list(data.groupby(["q", "v"]))
    for ax, ((q, v), rows) in zip(axes, settings):
        clean(ax)
        rows = rows.reset_index(drop=True)
        ax.axvspan(-0.5, 0.5, color="#f0f0f0", zorder=0)
        ax.axvline(0, color=INK_2, linewidth=0.8, zorder=1)
        ys = [len(rows) - 1 - i for i in rows.index]
        ax.hlines(ys, rows["low"], rows["high"], color=BLUE, linewidth=1.5, zorder=2)
        ax.plot(
            rows["mean_diff"],
            ys,
            "o",
            color=BLUE,
            markersize=3.6,
            markeredgecolor="white",
            markeredgewidth=0.6,
            zorder=3,
        )
        ax.set_xlim(-2.6, 0.75)
        ax.set_title(f"$q={q:g}$, $v={v:g}$", loc="left")
        ax.set_yticks(ys, [CONTRASTS[c] for c in rows["contrast"]])
    fig.supxlabel("difference in cost per task", fontsize=8, y=0.03)
    fig.tight_layout(pad=0.3, w_pad=0.8)
    fig.savefig(OUT / "contrasts.pdf")
    plt.close(fig)


def recovery(tasks):
    t = tasks[
        (tasks["run"] == "controlled") & (tasks["q"] == 0.16) & (tasks["v"] == 0.08)
    ]
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 1.8), sharey=True)
    for ax, name, title in zip(
        axes, ("rise 0.7-0.9", "drop 0.9-0.7"), ("rise .7 to .9", "drop .9 to .7")
    ):
        clean(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.6)
        ax.axvline(29.5, color=INK_2, linewidth=0.8, linestyle=(0, (3, 3)))
        for method, label, color in (
            ("B3-stationary", "all audits", BLUE),
            ("B3-windowed", "recent audits", ORANGE),
        ):
            rows = t[(t["scenario"] == name) & (t["method"] == method)]
            curve = rows.groupby("task")["cost"].mean()
            curve = curve.rolling(5, min_periods=1, center=True).mean()
            ax.plot(curve.index, curve.values, color=color, linewidth=1.2, label=label)
        ax.set_title(title, loc="left")
        ax.set_xlabel("task")
        ax.set_xlim(0, 59)
        ax.set_ylim(0, 5)
    axes[0].set_ylabel("cost per task")
    fig.legend(
        *axes[0].get_legend_handles_labels(), loc="upper center", ncol=2, frameon=False
    )
    fig.tight_layout(rect=(0, 0, 1, 0.87), pad=0.3)
    fig.savefig(OUT / "recovery.pdf")
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(FINAL / "tasks.csv.gz")
    breakdown(table)
    contrasts()
    recovery(table)
