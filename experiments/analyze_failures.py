"""Failure analysis of the final run, from its task table only.

Usage: python -m experiments.analyze_failures RUN_DIR OUT_DIR

Every number comes from RUN_DIR/tasks.csv (or tasks.csv.gz): no policy is
rerun on the test seeds. OUT_DIR receives failures.md with

- each method's cost split into queries, audits, failed executions and
  timeouts, at the price settings of the frozen tests;
- how much of the cost comes from tasks that time out, and timeouts by the
  true reliability of the task;
- the main contrasts split into the same parts, so that a difference can be
  traced to the step that caused it;
- how far each method's reliability estimate was from the truth after a
  change, and how long it took to come back (H2's recovery time);
- the paired tasks with the largest differences in C7, C1 and C6.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import cast

import pandas as pd

TIMEOUT_PENALTY = 10.0
PARTS = ("queries", "audits", "failed executions", "timeouts")
H1_SETTING = (0.32, 0.08)
H2_Q = 0.16
H3_SETTING = (0.32, 0.32)
END_TO_END = (
    "B0-tuned",
    "B0-best",
    "oracle",
    "B1",
    "B2",
    "B2-adaptive",
    "B3-fixed",
    "B3-adaptive",
)
CONTROLLED = ("B2", "B3-windowed", "B3-stationary", "B3-mean")
KEY = ["scenario", "master_seed", "stream", "task"]
EXAMPLE_COLUMNS = [
    "cost",
    "n_queries",
    "n_audits",
    "failed_executions",
    "timed_out",
    "true_reliability",
]


def with_parts(tasks: pd.DataFrame) -> pd.DataFrame:
    """Add the four cost parts of a task as columns."""
    return tasks.assign(
        queries=tasks["query_cost"],
        audits=tasks["audit_cost"],
        **{"failed executions": tasks["failed_executions"].astype(float)},
        timeouts=tasks["timed_out"].astype(float) * TIMEOUT_PENALTY,
    )


def setting(tasks: pd.DataFrame, q: float, v: float | None = None) -> pd.DataFrame:
    """The tasks of one query price (and audit price)."""
    sel = tasks["q"] == q
    if v is not None:
        sel &= tasks["v"] == v
    return tasks[sel]


def run_of(tasks: pd.DataFrame, run: str, methods: tuple[str, ...]) -> pd.DataFrame:
    """The tasks of one kind of run and some methods."""
    return tasks[(tasks["run"] == run) & tasks["method"].isin(methods)]


def after_change(tasks: pd.DataFrame, smoke: bool) -> pd.DataFrame:
    """Tasks after the change (30-59, 40-59 for the drift)."""
    begin = tasks["scenario"].map(
        lambda s: 3 if smoke else (40 if s.startswith("drift") else 30)
    )
    return tasks[
        ~tasks["scenario"].str.startswith("stationary") & (tasks["task"] >= begin)
    ]


def ordered(frame: pd.DataFrame, methods: tuple[str, ...]) -> pd.DataFrame:
    """Rows in the order of methods, index named method."""
    frame = frame.loc[[m for m in methods if m in frame.index]]
    frame.index.name = "method"
    return frame


def table(frame: pd.DataFrame, fmt: str = "{:.2f}") -> list[str]:
    """A markdown table of frame, numbers in fmt."""
    cols = list(frame.columns)
    head = [str(frame.index.name or ""), *map(str, cols)]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * (len(cols) + 1)]
    for idx, row in frame.iterrows():
        cells = [fmt.format(x) if isinstance(x, float) else str(x) for x in row]
        out.append(f"| {idx} | " + " | ".join(cells) + " |")
    return out


def section(title: str, *lines: str) -> list[str]:
    """A titled block of failures.md."""
    return [f"## {title}", "", *lines, ""]


def breakdown(tasks: pd.DataFrame, run: str, methods: tuple[str, ...]) -> pd.DataFrame:
    """Mean cost parts, success, timeouts, queries and audits per method."""
    cols = [*PARTS, "cost", "success", "timed_out", "n_queries", "n_audits"]
    g = run_of(tasks, run, methods).groupby("method")[cols].mean()
    g["timeout share"] = g["timeouts"] / g["cost"]
    return ordered(g, methods)


def timeouts_by_reliability(tasks: pd.DataFrame) -> pd.DataFrame:
    """Timeout rate per method by the task's true reliability."""
    t = run_of(tasks, "end-to-end", END_TO_END)
    level = t["true_reliability"].round(2)
    level = level.where(level.isin([0.6, 0.7, 0.9]), other=-1.0)
    g = (
        t.assign(level=level)
        .groupby(["method", "level"])["timed_out"]
        .mean()
        .unstack("level")
    )
    g = g.rename(columns={-1.0: "drifting", 0.6: "0.6", 0.7: "0.7", 0.9: "0.9"})
    return ordered(g, END_TO_END)


def timeout_tasks(tasks: pd.DataFrame) -> pd.DataFrame:
    """How much of each method's cost comes from tasks that time out."""
    rows = {}
    for method, g in run_of(tasks, "end-to-end", END_TO_END).groupby("method"):
        out = g[g["timed_out"]]
        failed = max(float(g["failed_executions"].sum()), 1.0)
        rows[str(method)] = {
            "timeout rate": g["timed_out"].mean(),
            "mean cost, timed out": out["cost"].mean(),
            "mean cost, solved": g.loc[~g["timed_out"], "cost"].mean(),
            "share of cost": out["cost"].sum() / g["cost"].sum(),
            "share of failed executions": out["failed_executions"].sum() / failed,
            "queries per timed-out task": out["n_queries"].mean(),
        }
    return ordered(pd.DataFrame(rows).T, END_TO_END)


def split_contrast(
    tasks: pd.DataFrame, run: str, left: str, right: str
) -> pd.DataFrame:
    """Mean paired difference (left - right) of each cost part, per scenario."""
    t = run_of(tasks, run, (left, right))
    cols = [*PARTS, "cost", "success"]
    a = t[t["method"] == left].set_index(KEY)[cols].astype(float)
    b = t[t["method"] == right].set_index(KEY)[cols].astype(float)
    diff = (a - b).dropna().reset_index()
    g = diff.groupby("scenario")[cols].mean()
    g.loc["all scenarios"] = diff[cols].mean()
    g.index.name = "scenario"
    return g


def estimate_error(
    tasks: pd.DataFrame, run: str, methods: tuple[str, ...], smoke: bool
) -> pd.DataFrame:
    """Mean |assumed reliability at the task's start - truth|, after a change."""
    t = after_change(run_of(tasks, run, methods), smoke)
    err = (t["assumed_start"] - t["true_reliability"]).abs()
    g = (
        t.assign(err=err)
        .groupby(["method", "scenario"])["err"]
        .mean()
        .unstack("scenario")
    )
    return ordered(g, methods)


def recovery(
    tasks: pd.DataFrame,
    run: str,
    methods: tuple[str, ...],
    smoke: bool,
) -> pd.DataFrame:
    """Tasks after the change until the estimate is back within 0.1 of the
    truth: the first task from which the mean error over the master seeds
    stays below 0.1 for five tasks in a row (the drift counts from task 40)."""
    tol, hold = 0.1, 5
    t = after_change(run_of(tasks, run, methods), smoke)
    err = t.assign(err=(t["assumed_start"] - t["true_reliability"]).abs())
    curve = err.groupby(["method", "scenario", "task"])["err"].mean()
    out: dict[tuple[str, str], str] = {}
    for key, series in curve.groupby(level=["method", "scenario"]):
        method, scenario = cast(tuple[str, str], key)
        values = series.droplevel([0, 1]).sort_index()
        begin = int(values.index.min())
        below = (values < tol).astype(int).rolling(hold).sum().shift(-(hold - 1))
        hits = below[below >= hold].index
        last = int(values.index.max()) - begin
        out[(method, scenario)] = (
            f"{int(hits[0]) - begin}" if len(hits) else f"> {last}"
        )
    return ordered(pd.Series(out).unstack(), methods)


def describe(r: pd.Series, side: str) -> str:
    """One method's cost of an example task, with (Q, A, F, T)."""
    counts = ", ".join(
        str(int(r[f"{c}_{side}"]))
        for c in ("n_queries", "n_audits", "failed_executions", "timed_out")
    )
    return f"{r['cost_' + side]:.2f} ({counts})"


def examples(
    tasks: pd.DataFrame, run: str, left: str, right: str, n: int = 3
) -> list[str]:
    """The paired tasks where left - right is largest and smallest."""
    t = run_of(tasks, run, (left, right))
    a = t[t["method"] == left].set_index(KEY)[EXAMPLE_COLUMNS]
    b = t[t["method"] == right].set_index(KEY)[EXAMPLE_COLUMNS]
    joined = a.join(b, lsuffix="_L", rsuffix="_R", how="inner")
    joined["diff"] = joined["cost_L"] - joined["cost_R"]
    picks = pd.concat([joined.nlargest(n, "diff"), joined.nsmallest(n, "diff")])
    out = [
        f"| scenario, seed, task | ρ | {left}: cost (Q, A, F, T) "
        f"| {right}: cost (Q, A, F, T) | diff |",
        "|---|---|---|---|---|",
    ]
    for key, r in picks.iterrows():
        sc, seed, _stream, task = cast(tuple[str, int, int, int], key)
        out.append(
            f"| {sc}, {seed}, {task} | {r['true_reliability_L']:.2f} "
            f"| {describe(r, 'L')} | {describe(r, 'R')} | {r['diff']:+.2f} |"
        )
    return out


def read_tasks(run_dir: Path) -> pd.DataFrame:
    """tasks.csv, or its gzip copy as committed (D47)."""
    path = run_dir / "tasks.csv"
    return pd.read_csv(path if path.exists() else run_dir / "tasks.csv.gz")


def cost_sections(
    tasks: pd.DataFrame, h1: tuple[float, float], h3: tuple[float, float]
) -> list[str]:
    """Cost by part per method, and where timeouts happen."""
    lowest_v = tasks[tasks["v"] == tasks["v"].min()]
    return [
        *section(
            "Cost by part, end to end, all 24 cells",
            *table(breakdown(tasks, "end-to-end", END_TO_END)),
        ),
        *section(
            f"Cost by part, end to end, q = {h3[0]}, v = {h3[1]} (H3's setting)",
            *table(breakdown(setting(tasks, *h3), "end-to-end", END_TO_END)),
        ),
        *section(
            f"Cost by part, end to end, q = {h1[0]}, v = {h1[1]} (H1's setting)",
            *table(breakdown(setting(tasks, *h1), "end-to-end", END_TO_END)),
        ),
        *section(
            "Cost by part, controlled, all 12 distinct cells",
            *table(breakdown(lowest_v, "controlled", CONTROLLED)),
        ),
        *section(
            "Tasks that time out, end to end, all cells",
            *table(timeout_tasks(tasks), "{:.3f}"),
        ),
        *section(
            "Timeout rate by the task's true reliability, end to end, all cells",
            *table(timeouts_by_reliability(tasks), "{:.3f}"),
        ),
    ]


def contrast_sections(
    tasks: pd.DataFrame,
    h1: tuple[float, float],
    h3: tuple[float, float],
    c6: pd.DataFrame,
) -> list[str]:
    """C1, C7, C6 and C8 split into cost parts."""
    signed = "{:+.3f}"
    out = [
        *section(
            f"C1 by part (B1 − B0-tuned), q = {h1[0]}, v = {h1[1]}",
            *table(
                split_contrast(setting(tasks, *h1), "end-to-end", "B1", "B0-tuned"),
                signed,
            ),
        ),
        *section(
            f"C7 by part (B3-adaptive − B3-fixed), q = {h3[0]}, v = {h3[1]}",
            *table(
                split_contrast(
                    setting(tasks, *h3), "end-to-end", "B3-adaptive", "B3-fixed"
                ),
                signed,
            ),
        ),
    ]
    for q, v in sorted(set(zip(tasks["q"], tasks["v"]))):
        if (q, v) == h3:
            continue
        g = split_contrast(
            setting(tasks, q, v), "end-to-end", "B3-adaptive", "B3-fixed"
        )
        out += [
            f"C7 by part at q = {q}, v = {v}:",
            "",
            *table(g.loc[["all scenarios"]], signed),
            "",
        ]
    lowest_v = tasks[tasks["v"] == tasks["v"].min()]
    out += section(
        f"C6 by part (B3-windowed − B3-stationary), controlled, "
        f"q = {c6['q'].iloc[0]}, after the change",
        *table(
            split_contrast(c6, "controlled", "B3-windowed", "B3-stationary"), signed
        ),
    )
    out += section(
        "C8 by part (B3-windowed − B2), controlled, all cells",
        *table(split_contrast(lowest_v, "controlled", "B3-windowed", "B2"), signed),
    )
    return out


def belief_sections(tasks: pd.DataFrame, h2q: float, smoke: bool) -> list[str]:
    """Estimate error after a change, and recovery time (H2)."""
    e2e = ("B0-tuned", "B1", "B2", "B2-adaptive", "B3-fixed", "B3-adaptive")
    controlled = ("B2", "B3-windowed", "B3-stationary")
    rec = setting(tasks, h2q, tasks["v"].min())
    return [
        *section(
            "Reliability estimate error after a change (|assumed − true|, task start)",
            "End to end:",
            "",
            *table(estimate_error(tasks, "end-to-end", e2e, smoke), "{:.3f}"),
            "",
            "Controlled:",
            "",
            *table(estimate_error(tasks, "controlled", controlled, smoke), "{:.3f}"),
        ),
        *section(
            f"Recovery time after a change, q = {h2q} (tasks until the estimate "
            "stays within 0.1 of the truth for 5 tasks)",
            "End to end, v = lowest:",
            "",
            *table(recovery(rec, "end-to-end", e2e[1:], smoke)),
            "",
            "Controlled:",
            "",
            *table(recovery(rec, "controlled", controlled, smoke)),
        ),
    ]


def main(run_dir: Path, out: Path) -> None:
    """Write failures.md to out."""
    out.mkdir(parents=True, exist_ok=True)
    tasks = with_parts(read_tasks(run_dir))
    smoke = bool(tasks["task"].max() < 30)
    first = (float(tasks["q"].iloc[0]), float(tasks["v"].iloc[0]))
    h1 = first if smoke else H1_SETTING
    h3 = first if smoke else H3_SETTING
    h2q = first[0] if smoke else H2_Q
    c6 = after_change(setting(tasks[tasks["v"] == tasks["v"].min()], h2q), smoke)
    text = [
        "# Failure analysis of the final run",
        "",
        "From tasks.csv only. Cost parts per task: queries and audits are their "
        "prices, failed executions cost 1 each, timeouts 10. Q, A, F, T: queries, "
        "audits, failed executions, timeout.",
        "",
        *cost_sections(tasks, h1, h3),
        *contrast_sections(tasks, h1, h3, c6),
        *belief_sections(tasks, h2q, smoke),
        *section(
            f"Example tasks: C7 at q = {h3[0]}, v = {h3[1]} "
            "(largest loss and gain of adaptive audits)",
            *examples(setting(tasks, *h3), "end-to-end", "B3-adaptive", "B3-fixed"),
        ),
        *section(
            f"Example tasks: C1 at q = {h1[0]}, v = {h1[1]}",
            *examples(setting(tasks, *h1), "end-to-end", "B1", "B0-tuned"),
        ),
        *section(
            f"Example tasks: C6 at q = {h2q}, after the change",
            *examples(c6, "controlled", "B3-windowed", "B3-stationary"),
        ),
    ]
    (out / "failures.md").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
