"""Live demo: two methods side by side on one development stream.

Run from the repository root (demo/README.md):

    streamlit run demo/app.py

Both methods meet the same 60 tasks, graphs and answer errors, as in the
evaluation. Each step shows the hidden truth the robot does not see: whether
the person's answer was right.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT / "src", ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

# isort: split
# pylint: disable=wrong-import-position
import html
import time
from math import isnan, lgamma

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from demo.feeding_page import render_feeding
from demo.fetch_page import render_fetch
from demo.trace import (
    LABELS,
    PRESETS,
    Preset,
    StreamTrace,
    TaskTrace,
    cached_trace,
)
from experiments.pilot_baselines import SCENARIOS
from experiments.rollout_state import GraphView

COLORS = ("#257de0", "#f47230")
GREY = "#7C879B"
INK = "#14213D"
STYLE = """
<style>
.chips { display: flex; flex-wrap: wrap; gap: 6px; min-height: 40px; }
.chip { font: 600 15px/1 Inter, Arial, sans-serif; padding: 7px 9px;
        border-radius: 6px; border: 2px solid; white-space: nowrap; }
.chip-query { background: #E6F0FC; border-color: #257de0; color: #14213D; }
.chip-audit { background: #F1ECE2; border-color: #8A6A3B; color: #14213D; }
.chip-execute { background: #E9ECF1; border-color: #4A5568; color: #14213D; }
.chip-bad { background: #FDE6D8; color: #8C3A10; border-style: dashed; }
.chip-done { background: #14213D; color: #F7F5F0; border-color: #14213D; }
</style>
"""


@st.cache_data(show_spinner=False, max_entries=64)
def load(name: str, scenario: int, q: float, v: float, seed: int) -> StreamTrace:
    """A method's traced stream; demo/.cache keeps it across restarts."""
    return cached_trace(name, scenario, (q, v), seed)


def apply_preset(preset: Preset) -> None:
    """Set the sidebar to a preset (runs before the next rerun)."""
    state = st.session_state
    state.scenario = preset.scenario
    state.q, state.v = preset.regime
    state.seed = preset.seed
    state.a, state.b = preset.methods
    state.task = preset.task
    state.story = preset.story


def sidebar() -> tuple[int, float, float, int, str, str]:
    """The stream and the two methods."""
    state = st.session_state
    if "scenario" not in state:
        apply_preset(PRESETS[0])
    side = st.sidebar
    side.header("Presets")
    for preset in PRESETS:
        side.button(
            preset.title,
            on_click=apply_preset,
            args=(preset,),
            width="stretch",
        )
    side.header("Stream")
    scenario = side.selectbox(
        "Scenario",
        range(len(SCENARIOS)),
        format_func=lambda i: SCENARIOS[i].name,
        key="scenario",
    )
    q = side.radio("Query price q", (0.16, 0.32), key="q", horizontal=True)
    v = side.radio("Audit price v", (0.08, 0.32), key="v", horizontal=True)
    seed = side.selectbox("Development seed", range(10), key="seed")
    side.header("Methods")
    a = side.selectbox(
        "Method A", tuple(LABELS), format_func=LABELS.__getitem__, key="a"
    )
    b = side.selectbox(
        "Method B", tuple(LABELS), format_func=LABELS.__getitem__, key="b"
    )
    side.caption(
        "**B0** assumes a fixed reliability. **B1** learns it from all audits,"
        " **B2** from audits of the last 5 tasks. **B3**, our planner, simulates"
        " its options and chooses when to audit."
    )
    side.caption(
        "Development split only. The test seeds 20–39 were used once, by the"
        " final run. Failed execution 1, timeout 10, 40 steps per task. One"
        " stream is an example; the evidence is the final test."
    )
    assert a is not None and b is not None
    return scenario, q, v, seed, a, b


def summary_table(traces: tuple[StreamTrace, StreamTrace]) -> pd.DataFrame:
    """Per-task means of both methods."""
    rows = {LABELS[t.method]: t.summary() for t in traces}
    table = pd.DataFrame(rows)
    table.index = [
        "Cost per task",
        "Success",
        "Timeouts",
        "Failed executions per task",
        "Questions per task",
        "Audits per task",
    ]
    return table.map(lambda x: f"{x:.2f}")


def change_shapes(trace: StreamTrace) -> list[dict[str, object]]:
    """A shaded band where the reliability changes."""
    schedule = trace.scenario.schedule
    changing = [k for k in range(1, len(schedule)) if schedule[k] != schedule[k - 1]]
    if not changing:
        return []
    return [
        {
            "type": "rect",
            "xref": "x",
            "yref": "paper",
            "x0": changing[0] - 0.5,
            "x1": changing[-1] + 0.5,
            "y0": 0,
            "y1": 1,
            "fillcolor": "#ECE8DF",
            "line": {"width": 0},
            "layer": "below",
        }
    ]


def figure(height: int) -> go.Figure:
    """An empty figure in the demo's style."""
    fig = go.Figure()
    fig.update_layout(
        height=height,
        margin={"l": 10, "r": 10, "t": 36, "b": 10},
        plot_bgcolor="#FCFBF8",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Arial, sans-serif", "size": 14, "color": INK},
        legend={"orientation": "h", "y": 1.0, "yanchor": "bottom", "x": 0},
        hovermode="x unified",
    )
    fig.update_xaxes(gridcolor="#E2DDD2", zeroline=False)
    fig.update_yaxes(gridcolor="#E2DDD2", zeroline=False)
    return fig


def stream_tab(traces: tuple[StreamTrace, StreamTrace]) -> None:
    """Cumulative cost, cost per task and the largest differences."""
    tasks = list(range(len(traces[0].tasks)))
    st.markdown("##### Cumulative cost (shaded: where ρ changes)")
    fig = figure(340)
    for trace, color in zip(traces, COLORS):
        costs = np.cumsum([t.cost for t in trace.tasks])
        fig.add_scatter(
            x=tasks,
            y=costs,
            name=LABELS[trace.method],
            line={"color": color, "width": 3},
            hovertemplate="%{y:.1f}",
        )
    fig.update_layout(shapes=change_shapes(traces[0]))
    fig.update_xaxes(title="Task")
    st.plotly_chart(fig, width="stretch")

    st.markdown("##### Cost per task (a timeout adds 10)")
    fig = figure(300)
    for trace, color in zip(traces, COLORS):
        fig.add_bar(
            x=tasks,
            y=[t.cost for t in trace.tasks],
            name=LABELS[trace.method],
            marker={"color": color},
            hovertemplate="%{y:.2f}",
        )
    fig.update_layout(
        shapes=change_shapes(traces[0]),
        barmode="group",
        bargap=0.15,
    )
    fig.update_xaxes(title="Task")
    st.plotly_chart(fig, width="stretch")

    gaps = sorted(
        tasks,
        key=lambda k: -abs(traces[0].tasks[k].cost - traces[1].tasks[k].cost),
    )[:6]
    rows = []
    for k in gaps:
        row: dict[str, object] = {"Task": k, "True ρ": traces[0].tasks[k].reliability}
        for trace in traces:
            task = trace.tasks[k]
            timeout = ", timeout" if task.timed_out else ""
            row[LABELS[trace.method]] = (
                f"{task.cost:.2f}  ({task.count('query')} Q, {task.count('audit')} A,"
                f" {task.failed_executions} failed{timeout})"
            )
        rows.append(row)
    st.markdown("**Largest differences.** Open one in the *Task* tab.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def recovery(trace: StreamTrace) -> str:
    """Tasks after the (last) change until the estimate is within 0.1 of the
    truth for 5 tasks in a row: analyze_failures.py's definition, for one
    stream instead of the mean over seeds."""
    schedule = trace.scenario.schedule
    changes = [k for k in range(1, len(schedule)) if schedule[k] != schedule[k - 1]]
    if not changes:
        return "no change"
    close = [abs(t.assumed - t.reliability) < 0.1 for t in trace.tasks[changes[-1] :]]
    for k in range(len(close) - 4):
        if all(close[k : k + 5]):
            return f"{k} tasks"
    return f"> {len(close) - 1} tasks"


def reliability_tab(traces: tuple[StreamTrace, StreamTrace]) -> None:
    """The true reliability and what each method assumed."""
    tasks = list(range(len(traces[0].tasks)))
    st.markdown("##### Reliability assumed at each task's first decision")
    fig = figure(380)
    fig.add_scatter(
        x=tasks,
        y=list(traces[0].scenario.schedule),
        name="True reliability ρ",
        line={"color": GREY, "width": 3, "dash": "dash", "shape": "hv"},
    )
    for trace, color in zip(traces, COLORS):
        fig.add_scatter(
            x=tasks,
            y=[t.assumed for t in trace.tasks],
            name=f"{LABELS[trace.method]}: assumed",
            line={"color": color, "width": 3},
            hovertemplate="%{y:.3f}",
        )
    fig.update_layout(shapes=change_shapes(traces[0]))
    fig.update_yaxes(range=[0.45, 1.02])
    fig.update_xaxes(title="Task")
    st.plotly_chart(fig, width="stretch")
    columns = st.columns(2)
    for column, trace in zip(columns, traces):
        column.metric(
            f"{LABELS[trace.method]}: back within .1 of ρ after the change",
            recovery(trace),
        )
    st.caption(
        "B1 counts every audit; B2 only answers given in the last 5 tasks; B3"
        " samples ρ from a belief with prior strength 2 and window 5. B0 does not"
        " learn."
    )


def chip(step_kind: str, ok: bool, module: str, source: int) -> str:
    """One step as an HTML chip."""
    mark = "✓" if ok else "✗"
    if step_kind == "query":
        text = f"Q {module.replace('module_', 'm')} {mark}"
        tip = f"Asked about {module}: the answer was {'right' if ok else 'wrong'}"
    elif step_kind == "audit":
        text = f"A t{source} {mark}"
        tip = f"Audited an answer from task {source}: {'right' if ok else 'wrong'}"
    else:
        text = f"E {mark}"
        tip = "Executed: success" if ok else "Executed: failed"
    style = f"chip chip-{step_kind}"
    if step_kind == "execute" and ok:
        style += " chip-done"
    elif not ok:
        style += " chip-bad"
    return f'<span class="{style}" title="{html.escape(tip)}">{text}</span>'


def chips(task: TaskTrace, shown: int) -> str:
    """The first `shown` steps of a task."""
    body = "".join(
        chip(s.kind, s.ok, s.module, s.source_task) for s in task.steps[:shown]
    )
    return f'<div class="chips">{body}</div>'


def beta_pdf(a: float, b: float, x: np.ndarray) -> np.ndarray:
    """Density of Beta(a, b)."""
    norm = lgamma(a) + lgamma(b) - lgamma(a + b)
    return np.exp((a - 1) * np.log(x) + (b - 1) * np.log1p(-x) - norm)


def belief_figure(traces: tuple[StreamTrace, StreamTrace], k: int) -> go.Figure:
    """Each method's Beta belief after task k's audits; a fixed value for
    methods that do not learn."""
    fig = figure(280)
    x = np.linspace(0.005, 0.995, 397)
    curves = {}
    for trace in traces:
        task = trace.tasks[k]
        if task.posterior is not None:
            curves[trace.method] = beta_pdf(*task.posterior, x)
    # A prior strength below 1 puts a spike at 1; the scale ignores it.
    body = [float(y[x <= 0.97].max()) for y in curves.values()]
    top = 1.15 * max(body, default=1.0)
    for trace, color in zip(traces, COLORS):
        task = trace.tasks[k]
        label = LABELS[trace.method]
        if task.posterior is not None:
            a, b = task.posterior
            fig.add_scatter(
                x=x,
                y=curves[trace.method],
                name=f"{label}: Beta({a:.1f}, {b:.1f})",
                line={"color": color, "width": 3},
                fill="tozeroy",
            )
        else:
            fig.add_scatter(
                x=[task.assumed, task.assumed],
                y=[0, top],
                name=f"{label}: assumes {task.assumed:.2f}",
                mode="lines",
                line={"color": color, "width": 3},
            )
    truth = traces[0].tasks[k].reliability
    fig.add_scatter(
        x=[truth, truth],
        y=[0, top],
        name=f"True ρ = {truth:.2f}",
        mode="lines",
        line={"color": GREY, "width": 3, "dash": "dash"},
    )
    fig.update_layout(hovermode=False)
    fig.update_xaxes(range=[0.4, 1.0], title="ρ")
    fig.update_yaxes(range=[0, top], showticklabels=False)
    return fig


def graph_figure(view: GraphView, task: TaskTrace, color: str) -> go.Figure:
    """The task graph: modules the robot doubts in orange, and how often
    this method asked about each."""
    depth = [0] * len(view.names)
    for i, parents in enumerate(view.parents):
        if parents:
            depth[i] = 1 + max(depth[p] for p in parents)
    rows: dict[int, int] = {}
    position = []
    for d in depth:
        position.append((d, rows.get(d, 0)))
        rows[d] = rows.get(d, 0) + 1
    xy = [(x, y - (rows[x] - 1) / 2) for x, y in position]
    asked = {name: 0 for name in view.names}
    for step in task.steps:
        if step.kind == "query":
            asked[step.module] += 1
    fig = figure(300)
    for i, parents in enumerate(view.parents):
        for p in parents:
            fig.add_scatter(
                x=[xy[p][0], xy[i][0]],
                y=[xy[p][1], xy[i][1]],
                mode="lines",
                line={"color": "#C9C2B4", "width": 2},
                hoverinfo="skip",
                showlegend=False,
            )
    labels = [
        n.replace("module_", "m") + (f" ×{asked[n]}" if asked[n] else "")
        for n in view.names
    ]
    fig.add_scatter(
        x=[p[0] for p in xy],
        y=[p[1] for p in xy],
        mode="markers+text",
        text=labels,
        textposition="top center",
        marker={
            "size": [14 + 3 * min(asked[n], 6) for n in view.names],
            "color": ["#f47230" if c < 0.5 else "#B7C3D6" for c in view.confidence],
            "line": {
                "color": [color if asked[n] else "#FCFBF8" for n in view.names],
                "width": 3,
            },
        },
        hovertext=[
            f"{n}: robot confidence {c:.1f}, asked {asked[n]}×"
            for n, c in zip(view.names, view.confidence)
        ],
        hoverinfo="text",
        showlegend=False,
    )
    fig.update_layout(hovermode="closest", margin={"l": 10, "r": 10, "t": 10, "b": 10})
    fig.update_xaxes(visible=False, range=[-0.4, max(depth) + 0.4])
    fig.update_yaxes(
        visible=False,
        range=[min(p[1] for p in xy) - 0.6, max(p[1] for p in xy) + 0.8],
    )
    return fig


def task_header(task: TaskTrace) -> str:
    """One line on what happened in a task."""
    outcome = "solved" if task.success else "timed out (+10)"
    assumed = "–" if isnan(task.assumed) else f"{task.assumed:.2f}"
    return (
        f"assumed ρ {assumed} · {len(task.steps)}/40 steps · {outcome} · "
        f"cost **{task.cost:.2f}**"
    )


def task_tab(traces: tuple[StreamTrace, StreamTrace]) -> None:
    """Step by step: what each method did in one task."""
    k = st.slider("Task", 0, len(traces[0].tasks) - 1, key="task")
    reliability = traces[0].tasks[k].reliability
    st.markdown(
        f"Task **{k}** · true reliability ρ = **{reliability:.2f}** · same graph"
        " and same answer errors for both methods."
    )
    replay = st.button("▶ Replay the steps")
    columns = st.columns(2)
    holders = []
    for i, (column, trace) in enumerate(zip(columns, traces)):
        task = trace.tasks[k]
        column.markdown(f"#### {LABELS[trace.method]}")
        column.markdown(task_header(task))
        holders.append((column.empty(), task))
        column.plotly_chart(
            graph_figure(task.graph, task, COLORS[i]),
            width="stretch",
            key=f"graph-{i}",
        )
    longest = max(len(task.steps) for _, task in holders)
    if replay:
        for shown in range(1, longest + 1):
            for holder, task in holders:
                holder.markdown(chips(task, shown), unsafe_allow_html=True)
            time.sleep(0.12)
    else:
        for holder, task in holders:
            holder.markdown(chips(task, len(task.steps)), unsafe_allow_html=True)
    st.caption(
        "Q m3 = ask the person about module 3; A t12 = audit an answer given in"
        " task 12; E = execute. ✓/✗: whether the answer was right (the robot"
        " learns it only by an audit) or whether the execution succeeded."
        " Graph: orange modules have low robot confidence; ×n is how often this"
        " method asked."
    )
    st.markdown("##### Belief about ρ after this task's audits")
    st.plotly_chart(belief_figure(traces, k), width="stretch")


def main() -> None:
    """The page."""
    st.set_page_config(page_title="Belief-aware querying · demo", layout="wide")
    mode = st.sidebar.radio(
        "Experiment", ("Boolean recovery", "Fetch physics", "Interactive feeding")
    )
    if mode == "Fetch physics":
        render_fetch()
        return
    if mode == "Interactive feeding":
        render_feeding()
        return
    st.markdown(STYLE, unsafe_allow_html=True)
    scenario, q, v, seed, a, b = sidebar()
    st.title("Belief-aware active human querying")
    st.caption(
        f"{SCENARIOS[scenario].name} · q = {q:g}, v = {v:g} · development seed"
        f" {seed} · 60 tasks, 40 steps each"
    )
    if st.session_state.get("story"):
        st.info(st.session_state.story)
    slow = any(name.startswith("B3") for name in (a, b))
    note = "Running the methods (B3 takes about a minute per stream)…"
    with st.spinner(note if slow else "Running the methods…"):
        traces = (load(a, scenario, q, v, seed), load(b, scenario, q, v, seed))
    columns = st.columns([1, 1, 2])
    for i, (column, trace, color) in enumerate(zip(columns, traces, COLORS)):
        cost = trace.summary()["cost"]
        other = traces[1 - i].summary()["cost"]
        column.metric(
            LABELS[trace.method],
            f"{cost:.2f} per task",
            f"{cost - other:+.2f} vs the other",
            delta_color="inverse",
        )
        column.markdown(
            f'<div style="height:6px;background:{color};border-radius:3px"></div>',
            unsafe_allow_html=True,
        )
    columns[2].dataframe(summary_table(traces), width="stretch")
    stream, reliability, task = st.tabs(["Stream", "Reliability", "Task"])
    with stream:
        stream_tab(traces)
    with reliability:
        reliability_tab(traces)
    with task:
        task_tab(traces)


if __name__ == "__main__":
    main()
