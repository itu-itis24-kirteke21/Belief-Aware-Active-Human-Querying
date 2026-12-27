"""Read the final run's outputs and apply the frozen tests (D43, D45, D46).

Usage: python -m experiments.analyze_final RUN_DIR OUT_DIR

RUN_DIR holds the driver's manifest.json, comparisons.csv, summary.csv,
labels.csv and tasks.csv. OUT_DIR receives results.md (the verdicts and the
tables of the report) and the figures, as PNG and PDF.

Nothing here reruns a policy: every number comes from the driver's files,
and the hypothesis tests read the rows of comparisons.csv that D43-D46
name. The extra intervals (pooled after-change rows for the contrast
figure) use the driver's own bootstrap, protocol.paired_cluster_bootstrap.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, cast

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402  pylint: disable=wrong-import-position
import pandas as pd  # noqa: E402  pylint: disable=wrong-import-position

from experiments.protocol import (  # noqa: E402  pylint: disable=wrong-import-position
    paired_cluster_bootstrap,
)

# Frozen price settings of the tests (D43).
H1_SETTING = (0.32, 0.08)
H2_Q = 0.16
H3_SETTING = (0.32, 0.32)
MARGIN = 0.5  # D25, D45, D46
CHANGE_SCENARIOS = ("drop 0.9-0.7", "rise 0.7-0.9", "drop 0.9-0.6", "drift 0.9-0.6")
STATIONARY = ("stationary 0.9", "stationary 0.7")
SCENARIO_ORDER = (*STATIONARY, *CHANGE_SCENARIOS)
SCENARIO_LABELS = {
    "stationary 0.9": "const .9",
    "stationary 0.7": "const .7",
    "drop 0.9-0.7": "drop .9→.7",
    "rise 0.7-0.9": "rise .7→.9",
    "drop 0.9-0.6": "drop .9→.6",
    "drift 0.9-0.6": "drift .9→.6",
}
FIXED_VALUES = (1.0, 0.9, 0.8, 0.7, 0.6)


def present(data: pd.DataFrame, names: tuple[str, ...] = SCENARIO_ORDER) -> list[str]:
    """The scenarios of names that the run has (all six in the final run)."""
    have = set(data["scenario"])
    return [s for s in names if s in have]


# Reference palette (dataviz skill), categorical slots in fixed order.
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"
SURFACE = "#ffffff"
SLOTS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
METHODS_SHOWN = ("B0-tuned", "B1", "B2", "B3-fixed", "B3-adaptive")
METHOD_LABELS = {
    "B0-tuned": "B0 (tuned)",
    "B1": "B1",
    "B2": "B2",
    "B3-fixed": "B3, fixed audits",
    "B3-adaptive": "B3, adaptive audits",
}


def interval(row: pd.Series) -> str:
    """Mean difference and 95% interval, as the tables print them."""
    return f"{row['mean_diff']:+.2f} [{row['low']:+.2f}, {row['high']:+.2f}]"


def sign(row: pd.Series) -> str:
    """Where the interval lies relative to zero."""
    if row["high"] < 0:
        return "below 0"
    if row["low"] > 0:
        return "above 0"
    return "spans 0"


def rows(
    comp: pd.DataFrame,
    contrast: str,
    left: str,
    right: str,
    metric: str,
    q: float,
    v: float | None = None,
) -> pd.DataFrame:
    """Rows of one contrast, left, right, metric and price, by scenario."""
    sel = (
        (comp["contrast"] == contrast)
        & (comp["left"] == left)
        & (comp["right"] == right)
        & (comp["metric"] == metric)
        & (comp["q"] == q)
    )
    if v is not None:
        sel &= comp["v"] == v
    return comp[sel].set_index("scenario")


def cell(frame: pd.DataFrame, label: str) -> pd.Series:
    """The one row of frame with this index label."""
    row = frame.loc[label]
    if not isinstance(row, pd.Series):
        raise ValueError(f"{label} is not unique")
    return row


def price_settings(frame: pd.DataFrame) -> list[tuple[float, float]]:
    """The (q, v) pairs of a table, in order."""
    return sorted({(float(q), float(v)) for q, v in zip(frame["q"], frame["v"])})


def qualifying_values(manifest: dict[str, Any], tuned: float) -> dict[str, list[float]]:
    """D43: fixed values that differ from tuned B0's, are not 1.0 and stay
    within 0.2 of the true reliability throughout the stream."""
    out = {}
    for scenario in manifest["scenarios"]:
        schedule = scenario["schedule"]
        out[scenario["name"]] = [
            c
            for c in FIXED_VALUES
            if c != 1.0
            and abs(c - tuned) > 1e-9
            and all(abs(c - r) <= 0.2 + 1e-9 for r in schedule)
        ]
    return out


def tuned_value(manifest: dict[str, Any], q: float, v: float) -> float:
    """Tuned B0's fixed value at a price setting, from the manifest."""
    for setting, choice in zip(manifest["settings"], manifest["choices"]):
        if setting["query_cost"] == q and setting["audit_cost"] == v:
            return float(choice["c"])
    raise KeyError((q, v))


def h1(comp: pd.DataFrame, manifest: dict[str, Any]) -> tuple[str, list[str]]:
    """H1's frozen test (D43 as amended by D45)."""
    q, v = H1_SETTING
    tuned = tuned_value(manifest, q, v)
    qual = qualifying_values(manifest, tuned)
    lines = [f"Setting q = {q}, v = {v}; tuned B0 = {tuned:g}.", ""]
    lines += [
        "| Scenario | C2 against qualifying B0 | C1 beyond audit spend "
        "| C1 net of audit price |",
        "|---|---|---|---|",
    ]
    c2_hit = False
    c1_ok = True
    c1_contra = False
    zero_margin_contra = False
    beyond = rows(comp, "C1", "B1", "B0-tuned", "beyond_audit_cost", q, v)
    net = rows(comp, "C1", "B1", "B0-tuned", "non_audit_cost", q, v)
    for sc in present(comp):
        c2_parts = []
        for c in qual[sc]:
            r = cell(rows(comp, "C2", "B1", f"B0({c:g})", "cost", q, v), sc)
            c2_parts.append(f"B0({c:g}) {interval(r)}")
            c2_hit |= bool(r["high"] < 0)
        b = cell(beyond, sc)
        n = cell(net, sc)
        c1_ok &= bool(b["high"] < MARGIN)
        c1_contra |= bool(b["low"] > MARGIN)
        zero_margin_contra |= bool(n["low"] > 0)
        lines.append(
            f"| {sc} | {'; '.join(c2_parts) or '–'} | {interval(b)} | {interval(n)} |"
        )
    if c1_contra or not c2_hit:
        verdict = "contradicted"
    elif c1_ok:
        verdict = "supported"
    else:
        verdict = "not supported (not contradicted)"
    lines += [
        "",
        f"- C2 below zero against a qualifying B0 in some scenario: {c2_hit}.",
        f"- C1 beyond audit spend, every upper end below +{MARGIN}: {c1_ok}; "
        f"some lower end above +{MARGIN}: {c1_contra}.",
        "- Proposal's zero-margin reading (net of the audit price only): "
        + (
            "C1 above zero in some scenario."
            if zero_margin_contra
            else "C1 never above zero."
        ),
        f"- **H1: {verdict}.**",
    ]
    return verdict, lines


def h2(comp: pd.DataFrame) -> tuple[str, list[str]]:
    """H2's frozen test (D43 as amended by D46)."""
    c6 = rows(comp, "C6", "B3-windowed", "B3-stationary", "cost", H2_Q)
    c6 = c6[c6["v"] == c6["v"].min()]  # controlled: equal across v
    lines = [f"Setting q = {H2_Q} (controlled; v-independent).", ""]
    lines += ["| Scenario | C6 (after the change) | |", "|---|---|---|"]
    for sc in present(comp):
        r = cell(c6, sc)
        lines.append(f"| {sc} | {interval(r)} | {sign(r)} |")
    rise_ok = "rise 0.7-0.9" in c6.index and bool(c6.loc["rise 0.7-0.9", "high"] < 0)
    ni_ok = all(c6.loc[sc, "high"] < MARGIN for sc in present(comp, STATIONARY))
    contra = any(c6.loc[sc, "low"] > 0 for sc in present(comp, CHANGE_SCENARIOS))
    if contra:
        verdict = "contradicted"
    elif rise_ok and ni_ok:
        verdict = "supported"
    else:
        verdict = "not supported (not contradicted)"
    lines += [
        "",
        f"- After the rise, interval below zero: {rise_ok}.",
        f"- Constant reliability, both upper ends below +{MARGIN}: {ni_ok}.",
        f"- Some change scenario above zero: {contra}.",
        f"- **H2: {verdict}.**",
    ]
    return verdict, lines


def c7_pooled(comp: pd.DataFrame, metric: str, q: float, v: float) -> pd.Series:
    """C7's row pooled over the six scenarios."""
    return cell(rows(comp, "C7", "B3-adaptive", "B3-fixed", metric, q, v), "pooled")


def h3(comp: pd.DataFrame) -> tuple[str, list[str]]:
    """H3's frozen test (D43)."""
    lines = ["| q, v | C7 pooled cost | C7 pooled success |", "|---|---|---|"]
    below_any = False
    for q, v in price_settings(comp):
        cost = c7_pooled(comp, "cost", q, v)
        succ = c7_pooled(comp, "success", q, v)
        below_any |= bool(cost["high"] < 0)
        mark = " (test)" if (q, v) == H3_SETTING else ""
        success = f"{succ['mean_diff']:+.3f} [{succ['low']:+.3f}, {succ['high']:+.3f}]"
        lines.append(f"| {q}, {v}{mark} | {interval(cost)} | {success} |")
    q, v = H3_SETTING
    cost = c7_pooled(comp, "cost", q, v)
    succ = c7_pooled(comp, "success", q, v)
    ok = bool(cost["high"] < 0) and not bool(succ["high"] < 0)
    if not below_any:
        verdict = "contradicted"
    elif ok:
        verdict = "supported"
    else:
        verdict = "not supported (not contradicted)"
    lines += [
        "",
        f"- At q = {q}, v = {v}: pooled cost below zero {bool(cost['high'] < 0)}, "
        f"pooled success below zero {bool(succ['high'] < 0)}.",
        f"- Pooled C7 below zero in some setting: {below_any}.",
        f"- **H3: {verdict}.**",
    ]
    return verdict, lines


def contrast_table(comp: pd.DataFrame) -> list[str]:
    """Every contrast's cost rows: mean over the six scenarios and how many
    cells lie below or above zero (description, D43)."""
    cost = comp[(comp["metric"] == "cost") & (comp["scenario"] != "pooled")]
    out = [
        "| Contrast | Left − right | q, v | Mean of 6 scenarios | Below 0 | Above 0 |",
        "|---|---|---|---|---|---|",
    ]
    for (con, left, right, q, v), g in cost.groupby(
        ["contrast", "left", "right", "q", "v"], sort=True
    ):
        out.append(
            f"| {con} | {left} − {right} | {q}, {v} | {g['mean_diff'].mean():+.2f} | "
            f"{int((g['high'] < 0).sum())} | {int((g['low'] > 0).sum())} |"
        )
    return out


def method_table(summary: pd.DataFrame) -> list[str]:
    """End-to-end means over the six scenarios, per price setting."""
    e2e = summary[summary["run"] == "end-to-end"]
    methods = [
        m
        for m in (
            "B0-tuned",
            "B0-best",
            "oracle",
            "B1",
            "B2",
            "B2-adaptive",
            "B3-adaptive",
            "B3-fixed",
        )
        if m in set(e2e["method"])
    ]
    g = (
        e2e[e2e["method"].isin(methods)]
        .groupby(["q", "v", "method"])[
            [
                "cost",
                "success",
                "timed_out",
                "failed_executions",
                "n_queries",
                "n_audits",
                "cpu_s",
            ]
        ]
        .mean()
    )
    out = [
        "| q, v | Method | Cost/task | Success | Timeouts | Failed exec. "
        "| Queries | Audits | CPU s/task |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, r in g.iterrows():
        q, v, m = cast(tuple[float, float, str], key)
        out.append(
            f"| {q}, {v} | {m} | {r['cost']:.2f} | {r['success']:.3f} "
            f"| {r['timed_out']:.3f} | {r['failed_executions']:.2f} "
            f"| {r['n_queries']:.2f} | {r['n_audits']:.2f} | {r['cpu_s']:.2f} |"
        )
    return out


def label_table(labels: pd.DataFrame) -> list[str]:
    """Label gap pooled over all cells, at reliability 0.6, 0.7 and 0.9."""
    e2e = labels[(labels["run"] == "end-to-end") & labels["accuracy_audited"].notna()]
    g = e2e[e2e["reliability"].isin([0.6, 0.7, 0.9])].copy()
    g["right_all"] = g["accuracy_all"] * g["n_records"]
    agg = g.groupby(["method", "reliability"])[
        ["n_records", "right_all", "n_audited", "right_audited"]
    ].sum()
    agg["gap"] = (
        agg["right_audited"] / agg["n_audited"] - agg["right_all"] / agg["n_records"]
    )
    table = agg["gap"].unstack("reliability")
    out = ["| Method | 0.6 | 0.7 | 0.9 |", "|---|---|---|---|"]
    for m, r in table.iterrows():
        out.append(f"| {m} | " + " | ".join(f"{x:+.3f}" for x in r) + " |")
    return out


def after_change(tasks: pd.DataFrame, smoke: bool) -> pd.DataFrame:
    """Tasks after the change (30-59, 40-59 for the drift); none of the
    stationary scenarios."""
    begin = tasks["scenario"].map(
        lambda s: 3 if smoke else (40 if s.startswith("drift") else 30)
    )
    return tasks[
        ~tasks["scenario"].str.startswith("stationary") & (tasks["task"] >= begin)
    ]


def pooled_after(
    tasks: pd.DataFrame,
    left: str,
    right: str,
    run: str,
    q: float,
    v: float,
    smoke: bool,
) -> dict[str, float]:
    """Bootstrap of left - right over the tasks after the change, the four
    change scenarios pooled (C4-C6 in the contrast figure)."""
    t = tasks[
        (tasks["run"] == run)
        & (tasks["q"] == q)
        & (tasks["v"] == v)
        & tasks["method"].isin([left, right])
    ]
    t = after_change(t, smoke)
    seed = t.groupby(["method", "master_seed"])["cost"].mean().reset_index()
    return paired_cluster_bootstrap(seed, left, right, "cost")


FOREST_ROWS = (
    ("C1", "B1", "B0-tuned", "B1 − B0 tuned", "pooled"),
    ("C2", "B1", "B0(0.7)", "B1 − B0(.7)", "pooled"),
    ("C3", "B1", "oracle", "B1 − oracle", "pooled"),
    ("C4", "B2", "B1", "B2 − B1, controlled*", "after"),
    ("C5", "B2", "B1", "B2 − B1, end to end*", "after"),
    ("C6", "B3-windowed", "B3-stationary", "windowed − stationary B3*", "after"),
    ("C7", "B3-adaptive", "B3-fixed", "adaptive − fixed audits", "pooled"),
    ("C8", "B3-windowed", "B2", "B3 − B2, controlled", "pooled"),
    ("C9", "B3-windowed", "B3-mean", "sampled ρ − mean", "pooled"),
)
RUNS = {
    "C1": "end-to-end",
    "C2": "end-to-end",
    "C3": "end-to-end",
    "C4": "controlled",
    "C5": "end-to-end",
    "C6": "controlled",
    "C7": "end-to-end",
    "C8": "controlled",
    "C9": "controlled",
}


def forest_data(comp: pd.DataFrame, tasks: pd.DataFrame, smoke: bool) -> pd.DataFrame:
    """The rows of the contrast figure, per price setting."""
    out = []
    for q, v in price_settings(comp):
        for con, left, right, label, kind in FOREST_ROWS:
            if kind == "pooled":
                r = cell(rows(comp, con, left, right, "cost", q, v), "pooled")
                res = {"mean_diff": r["mean_diff"], "low": r["low"], "high": r["high"]}
            else:
                full = pooled_after(tasks, left, right, RUNS[con], q, v, smoke)
                res = {k: full[k] for k in ("mean_diff", "low", "high")}
            out.append(
                {"q": q, "v": v, "contrast": con, "label": f"{con}  {label}", **res}
            )
    return pd.DataFrame(out)


def style(ax: plt.Axes) -> None:
    """Recessive axes: no frame but the baseline, grey ticks."""
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK_2)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    ax.xaxis.label.set_color(INK_2)
    ax.yaxis.label.set_color(INK_2)


def fig_cost(summary: pd.DataFrame, out: Path) -> None:
    """Cost per task by scenario, one panel per price setting."""
    e2e = summary[
        (summary["run"] == "end-to-end") & summary["method"].isin(METHODS_SHOWN)
    ]
    settings = price_settings(e2e)
    fig, axes = plt.subplots(2, 2, figsize=(11, 6.4), sharey=True, facecolor=SURFACE)
    width = 0.16
    order = present(e2e)
    ymax = e2e["cost"].max() * 1.08
    for ax, (q, v) in zip(axes.flat, settings):
        style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        sub = e2e[(e2e["q"] == q) & (e2e["v"] == v)].set_index(["scenario", "method"])[
            "cost"
        ]
        for i, m in enumerate(METHODS_SHOWN):
            xs = [
                k + (i - (len(METHODS_SHOWN) - 1) / 2) * (width + 0.01)
                for k in range(len(order))
            ]
            ys = [sub.get((sc, m), float("nan")) for sc in order]
            ax.bar(
                xs,
                ys,
                width=width,
                color=SLOTS[i],
                label=METHOD_LABELS[m],
                edgecolor=SURFACE,
                linewidth=1,
            )
        ax.set_xticks(range(len(order)), [SCENARIO_LABELS[s] for s in order])
        ax.set_ylim(0, ymax)
        ax.set_title(f"query {q:g}, audit {v:g}", loc="left", fontsize=10, color=INK)
    axes[0, 0].set_ylabel("cost per task")
    axes[1, 0].set_ylabel("cost per task")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="upper center",
        ncol=5,
        frameon=False,
        fontsize=9,
        labelcolor=INK,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    for ext in ("png", "pdf"):
        fig.savefig(out / f"cost_by_scenario.{ext}", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_forest(forest: pd.DataFrame, out: Path) -> None:
    """C1-C9 with their intervals, one panel per price setting."""
    settings = price_settings(forest)
    fig, axes = plt.subplots(1, 4, figsize=(13, 4.6), sharey=True, facecolor=SURFACE)
    lo = min(forest["low"].min(), -0.6)
    hi = max(forest["high"].max(), 0.6)
    pad = 0.05 * (hi - lo)
    labels = [r[3] for r in FOREST_ROWS]
    for ax, (q, v) in zip(axes, settings):
        style(ax)
        sub = forest[(forest["q"] == q) & (forest["v"] == v)].reset_index(drop=True)
        ax.axvspan(-MARGIN, MARGIN, color="#f3f3f3", zorder=0)
        ax.axvline(0, color=INK_2, linewidth=1, zorder=1)
        for i, (_, r) in enumerate(sub.iterrows()):
            y = len(sub) - 1 - i
            color = SLOTS[0]
            ax.plot(
                [r["low"], r["high"]],
                [y, y],
                color=color,
                linewidth=2,
                solid_capstyle="round",
                zorder=2,
            )
            ax.plot(
                [r["mean_diff"]],
                [y],
                "o",
                color=color,
                markersize=6,
                markeredgecolor=SURFACE,
                markeredgewidth=1.5,
                zorder=3,
            )
        ax.set_xlim(lo - pad, hi + pad)
        ax.set_yticks(range(len(labels)), [f"C{9 - k}" for k in range(len(labels))])
        ax.set_title(f"query {q:g}, audit {v:g}", loc="left", fontsize=10, color=INK)
        ax.set_xlabel("difference in cost per task")
    axes[0].set_yticks(
        range(len(labels)),
        list(reversed([f"C{k + 1}  {lab}" for k, lab in enumerate(labels)])),
    )
    fig.text(
        0.01,
        0.01,
        "Pooled over the six scenarios; *tasks after the change, four change "
        "scenarios pooled. Points: mean over the master seeds; bars: 95% paired "
        "cluster-bootstrap intervals; grey band: ±0.5 (small). Negative favors "
        "the first method.",
        fontsize=8,
        color=INK_2,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    for ext in ("png", "pdf"):
        fig.savefig(out / f"contrasts.{ext}", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_recovery(tasks: pd.DataFrame, out: Path, smoke: bool) -> None:
    """Controlled B3 cost by task around a change, windowed vs stationary."""
    t = tasks[
        (tasks["run"] == "controlled")
        & (tasks["q"] == H2_Q)
        & (tasks["v"] == tasks["v"].min())
    ]
    t = t[t["method"].isin(["B3-windowed", "B3-stationary"])]
    scenarios = present(t, ("rise 0.7-0.9", "drop 0.9-0.7")) or present(t)[:2]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), facecolor=SURFACE)
    for ax, sc in zip(axes, scenarios):
        style(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        sub = t[t["scenario"] == sc]
        change = 3 if smoke else 30
        ax.axvline(change - 0.5, color=INK_2, linewidth=1, linestyle=(0, (3, 3)))
        for i, (m, label) in enumerate(
            (("B3-stationary", "stationary B3"), ("B3-windowed", "windowed B3"))
        ):
            curve = (
                sub[sub["method"] == m]
                .groupby("task")["cost"]
                .mean()
                .rolling(5, min_periods=1, center=True)
                .mean()
            )
            ax.plot(curve.index, curve.values, color=SLOTS[i], linewidth=2, label=label)
            ax.annotate(
                label,
                (curve.index[-1], curve.values[-1]),
                xytext=(4, 0),
                textcoords="offset points",
                color=INK,
                fontsize=9,
                va="center",
            )
        ax.set_title(
            f"{SCENARIO_LABELS[sc]}, query {H2_Q:g}", loc="left", fontsize=10, color=INK
        )
        ax.set_xlabel("task in the stream")
        ax.set_xlim(0, sub["task"].max() + 12)
    axes[0].set_ylabel("cost per task (5-task mean)")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(out / f"recovery.{ext}", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_breakdown(tasks: pd.DataFrame, out: Path) -> None:
    """Each method's cost split into its parts, all cells pooled."""
    e2e = tasks[(tasks["run"] == "end-to-end") & tasks["method"].isin(METHODS_SHOWN)]
    timeout_penalty = 10.0
    parts = (
        pd.DataFrame(
            {
                "method": e2e["method"],
                "queries": e2e["query_cost"],
                "audits": e2e["audit_cost"],
                "failed executions": e2e["failed_executions"],
                "timeouts": e2e["timed_out"] * timeout_penalty,
            }
        )
        .groupby("method")
        .mean()
        .loc[list(METHODS_SHOWN)]
    )
    fig, ax = plt.subplots(figsize=(8, 3.6), facecolor=SURFACE)
    style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    left = [0.0] * len(parts)
    ys = list(range(len(parts)))[::-1]
    for i, col in enumerate(parts.columns):
        ax.barh(
            ys,
            parts[col],
            left=left,
            color=SLOTS[i],
            edgecolor=SURFACE,
            linewidth=2,
            height=0.6,
            label=col,
        )
        left = [a + b for a, b in zip(left, parts[col])]
    for y, total in zip(ys, left):
        ax.annotate(
            f"{total:.2f}",
            (total, y),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_yticks(ys, [METHOD_LABELS[m] for m in parts.index])
    ax.set_xlabel("cost per task, mean of all 24 cells")
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, 1.18),
        ncol=4,
        frameon=False,
        fontsize=9,
        labelcolor=INK,
    )
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(out / f"cost_breakdown.{ext}", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def read_tasks(run_dir: Path) -> pd.DataFrame:
    """tasks.csv, or its gzip copy as committed (D47)."""
    path = run_dir / "tasks.csv"
    return pd.read_csv(path if path.exists() else run_dir / "tasks.csv.gz")


def main(run_dir: Path, out: Path) -> None:
    """Write results.md, verdicts.json and the figures to out."""
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    smoke = manifest.get("mode") == "smoke"
    comp = pd.read_csv(run_dir / "comparisons.csv")
    if smoke:  # the smoke run has one price setting: test the code paths there
        global H1_SETTING, H2_Q, H3_SETTING  # pylint: disable=global-statement
        first = (float(comp["q"].iloc[0]), float(comp["v"].iloc[0]))
        H1_SETTING, H2_Q, H3_SETTING = first, first[0], first
    summary = pd.read_csv(run_dir / "summary.csv")
    labels = pd.read_csv(run_dir / "labels.csv")
    tasks = read_tasks(run_dir)

    commit = manifest.get("checkout_commit", "")[:7]
    text = [f"# Final results ({manifest.get('mode')}, commit {commit})", ""]
    verdicts = {}
    for name, (verdict, lines) in (
        ("H1", h1(comp, manifest)),
        ("H2", h2(comp)),
        ("H3", h3(comp)),
    ):
        verdicts[name] = verdict
        text += [f"## {name}", "", *lines, ""]
    text += [
        "## Methods, end to end, mean over the six scenarios",
        "",
        *method_table(summary),
        "",
    ]
    text += [
        "## Every contrast (cost), per price setting",
        "",
        *contrast_table(comp),
        "",
    ]
    text += [
        "## Label gap (audited minus all answers), end to end, all cells",
        "",
        *label_table(labels),
        "",
    ]
    forest = forest_data(comp, tasks, smoke)
    forest.to_csv(out / "contrasts_figure.csv", index=False)
    text += [
        "## Contrast figure rows",
        "",
        forest.round(3).to_markdown(index=False),
        "",
    ]
    (out / "results.md").write_text("\n".join(text), encoding="utf-8")
    (out / "verdicts.json").write_text(json.dumps(verdicts, indent=2), encoding="utf-8")

    fig_cost(summary, out)
    fig_forest(forest, out)
    fig_recovery(tasks, out, smoke)
    fig_breakdown(tasks, out)
    print("\n".join(text))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
