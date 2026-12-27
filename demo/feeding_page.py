"""Interactive robot-assisted feeding demo page (live human operator mode).

Built with native Streamlit 1.68 layout primitives (st.grid, bordered containers,
st.badge, st.segmented_control) and Apache ECharts (st.echarts_chart) so the
10-module feeding pipeline renders with crisp non-overlapping node cards and
smooth live Beta belief updates.
"""

from math import lgamma, prod
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from demo.feeding_engine import (
    AUDIT_RECENT_TASKS,
    FEEDING_METHODS,
    FEEDING_PIPELINE,
    HORIZON,
    FeedingSession,
    FeedingStep,
    replay_methods_on_history,
)

BLUE = "#257DE0"
ORANGE = "#D95A1A"
TEAL = "#0A9C7F"
INK = "#14213D"
EDGE = "#B8B1A3"

# Planar 6-column x 3-row coordinates (zero node/edge collisions on all viewports).
NODE_POSITIONS: tuple[tuple[float, float], ...] = (
    (0.0, 1.0),  # 0: RGB-D scene
    (1.0, 0.0),  # 1: Plate detection
    (2.0, 1.0),  # 2: Obstacle check
    (2.0, 2.0),  # 3: Mouth alignment
    (2.0, 0.0),  # 4: Food segmentation
    (3.0, 0.0),  # 5: 3D bite pose
    (3.9, 0.45),  # 6: Fork grasp point
    (3.9, 1.75),  # 7: Inverse kinematics
    (4.85, 1.0),  # 8: Trajectory plan
    (5.8, 1.0),  # 9: Feeding motion
)

POLICY_SUMMARIES: dict[str, str] = {
    "B3": "Simulates 16 rollouts, treats failed executions as evidence, and decides when to audit.",
    "B2": f"Audits once per task and counts only answers from the last {AUDIT_RECENT_TASKS} tasks.",
    "B1": "Audits once per task from Task 2 onward and counts every audit.",
    "B0": "Never audits and keeps its fixed initial reliability assumption.",
}


def _beta_pdf(alpha: float, beta: float, x: np.ndarray) -> np.ndarray:
    log_norm = lgamma(alpha + beta) - lgamma(alpha) - lgamma(beta)
    return np.exp(log_norm + (alpha - 1) * np.log(x) + (beta - 1) * np.log(1 - x))


def _new_session(
    method: str, q: float, v: float, prior: float, seed: int
) -> FeedingSession:
    session = FeedingSession(method=method, q=q, v=v, prior=prior, seed=seed)
    session.step_robot(pause_each_step=False)
    return session


def _get_session(
    method: str, q: float, v: float, prior: float, seed: int
) -> FeedingSession:
    cfg = (method, q, v, prior, seed)
    if (
        "feeding_session" not in st.session_state
        or st.session_state.get("feeding_cfg") != cfg
    ):
        st.session_state.feeding_session = _new_session(method, q, v, prior, seed)
        st.session_state.feeding_cfg = cfg
        st.session_state.feeding_compare = None
    return st.session_state.feeding_session


def _pipeline_echarts_option(session: FeedingSession) -> dict[str, Any]:
    """Build an ECharts 6.1 planar graph spec with crisp rounded node cards."""
    est = session.current_estimate()
    _, confs, keys = session.forward(est)
    asked = [0] * len(FEEDING_PIPELINE)
    for step in session.steps:
        if step.kind == "query" and step.module_idx is not None:
            asked[step.module_idx] += 1

    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    for idx, mod in enumerate(FEEDING_PIPELINE):
        x, y = NODE_POSITIONS[idx]
        c = confs[idx]
        is_pending = session.pending_query == idx
        votes = len(session.current_answers.get(keys[idx], ()))
        times = f" ×{asked[idx]}" if asked[idx] else ""

        if idx == 0:
            bg, border, text_color, border_w = "#ECE8DF", "#94A3B8", INK, 1.5
            sub = "Camera input"
            status_desc = "Root camera observation (confidence 1.00)"
        elif is_pending:
            bg, border, text_color, border_w = BLUE, INK, "#FFFFFF", 2.5
            sub = "Asking now"
            status_desc = f"Awaiting your answer · current confidence {c:.2f} · asked {asked[idx]}×"
        elif c < 0.5:
            bg, border, text_color, border_w = "#FEF0E6", ORANGE, "#8C3A10", 2.0
            sub = f"Low · {c:.2f}"
            status_desc = f"Low robot confidence ({c:.2f}) · asked {asked[idx]}×"
        elif votes > 0:
            bg, border, text_color, border_w = "#E6F7F2", TEAL, "#065F46", 2.0
            sub = f"Human · {c:.2f}"
            status_desc = f"Updated by {votes} human answer(s) · confidence {c:.2f}"
        else:
            bg, border, text_color, border_w = "#FFFFFF", "#CBD5E1", INK, 1.5
            sub = f"OK · {c:.2f}"
            status_desc = f"Confident robot module ({c:.2f}) · asked {asked[idx]}×"

        item_style: dict[str, Any] = {
            "color": bg,
            "borderColor": border,
            "borderWidth": border_w,
            "borderRadius": 8,
        }
        if is_pending:
            item_style["shadowBlur"] = 12
            item_style["shadowColor"] = "rgba(37, 125, 224, 0.35)"

        nodes.append(
            {
                "id": str(idx),
                "name": mod.label,
                "x": x * 155,
                "y": y * 118,
                "value": f"{mod.label}: {status_desc}",
                "symbol": "roundRect",
                "symbolSize": [104, 46],
                "itemStyle": item_style,
                "label": {
                    "show": True,
                    "position": "inside",
                    "formatter": f"{mod.short}{times}\n{sub}",
                    "color": text_color,
                    "fontSize": 11,
                    "fontWeight": 600 if is_pending else 500,
                    "lineHeight": 15,
                    "align": "center",
                    "verticalAlign": "middle",
                },
            }
        )

        for parent_idx in mod.parents:
            highlighted = is_pending
            links.append(
                {
                    "source": str(parent_idx),
                    "target": str(idx),
                    "lineStyle": {
                        "color": BLUE if highlighted else EDGE,
                        "width": 2.4 if highlighted else 1.7,
                        "curveness": 0.04,
                        "opacity": 0.95 if highlighted else 0.85,
                    },
                }
            )

    return {
        "tooltip": {
            "trigger": "item",
            "formatter": "{c}",
            "confine": True,
        },
        "animationDurationUpdate": 350,
        "series": [
            {
                "type": "graph",
                "layout": "none",
                "roam": False,
                "left": "4%",
                "right": "4%",
                "top": "8%",
                "bottom": "8%",
                "edgeSymbol": ["none", "arrow"],
                "edgeSymbolSize": [0, 8],
                "emphasis": {
                    "focus": "adjacency",
                    "lineStyle": {"width": 3},
                },
                "data": nodes,
                "links": links,
            }
        ],
    }


def _belief_echarts_option(session: FeedingSession) -> dict[str, Any]:
    """Build an ECharts 6.1 area chart for the live Beta belief distribution."""
    est = session.current_estimate()
    emp = session.empirical_accuracy()
    post = session.posterior()

    mark_lines: list[dict[str, Any]] = [
        {
            "xAxis": round(est, 3),
            "name": "Assumed",
            "lineStyle": {"color": BLUE, "type": "solid", "width": 2},
            "label": {"formatter": f"Assumed {est:.2f}", "position": "insideEndTop"},
        }
    ]
    if emp is not None:
        mark_lines.append(
            {
                "xAxis": round(max(0.35, min(1.0, emp)), 3),
                "name": "Your accuracy",
                "lineStyle": {"color": ORANGE, "type": "dashed", "width": 2},
                "label": {
                    "formatter": f"You {emp:.0%}",
                    "position": "insideMiddleTop",
                },
            }
        )

    if post is not None:
        a, b = post
        xs = np.linspace(0.35, 0.995, 160)
        ys = _beta_pdf(a, b, xs)
        cap = float(np.max(ys[xs <= 0.96])) * 1.15
        ys = np.minimum(ys, cap)
        df = pd.DataFrame({"rho": np.round(xs, 3), "density": np.round(ys, 3)})
        series_name = f"{session.method}: Beta({a:.1f}, {b:.1f})"
        y_max = round(max(cap, 1.0), 2)
    else:
        df = pd.DataFrame({"rho": [0.35, 1.0], "density": [0.0, 0.0]})
        series_name = f"B0 fixed ({session.prior:.2f})"
        y_max = 4.0

    return {
        "tooltip": {
            "trigger": "axis",
            "confine": True,
        },
        "grid": {
            "left": 18,
            "right": 20,
            "top": 28,
            "bottom": 34,
            "containLabel": False,
        },
        "dataset": {"source": df},
        "xAxis": {
            "type": "value",
            "min": 0.35,
            "max": 1.0,
            "name": "Human reliability ρ",
            "nameLocation": "middle",
            "nameGap": 22,
            "splitLine": {"show": True, "lineStyle": {"opacity": 0.3}},
        },
        "yAxis": {
            "type": "value",
            "min": 0,
            "max": y_max,
            "axisLabel": {"show": False},
            "splitLine": {"show": False},
        },
        "animationDurationUpdate": 400,
        "series": [
            {
                "type": "line",
                "name": series_name,
                "smooth": True,
                "showSymbol": False,
                "encode": {"x": "rho", "y": "density"},
                "lineStyle": {"color": BLUE, "width": 2.5},
                "areaStyle": {"color": BLUE, "opacity": 0.16},
                "markLine": {
                    "symbol": ["none", "none"],
                    "silent": True,
                    "data": mark_lines,
                },
            }
        ],
    }


def _track_echarts_option(session: FeedingSession) -> dict[str, Any]:
    """Build an ECharts 6.1 line chart tracking assumed vs true accuracy across tasks."""
    rows = []
    for item in session.history:
        rows.append(
            {
                "Task": str(item.task + 1),
                "Assumed reliability": round(item.assumed_end, 3),
                "Your true accuracy": (
                    round(item.human_right / item.human_total, 3)
                    if item.human_total > 0
                    else None
                ),
            }
        )
    df = pd.DataFrame(rows)
    return {
        "legend": {"top": 0},
        "tooltip": {"trigger": "axis", "confine": True},
        "grid": {"left": 42, "right": 18, "top": 34, "bottom": 32},
        "dataset": {"source": df},
        "xAxis": {
            "type": "category",
            "name": "Task",
            "nameLocation": "middle",
            "nameGap": 20,
        },
        "yAxis": {
            "type": "value",
            "min": 0.0,
            "max": 1.05,
        },
        "series": [
            {
                "type": "line",
                "name": f"{session.method} assumed ρ̂",
                "encode": {"x": "Task", "y": "Assumed reliability"},
                "lineStyle": {"color": BLUE, "width": 2.5},
                "itemStyle": {"color": BLUE},
                "symbolSize": 7,
            },
            {
                "type": "line",
                "name": "Your true accuracy (hidden)",
                "encode": {"x": "Task", "y": "Your true accuracy"},
                "lineStyle": {"color": ORANGE, "width": 2.5, "type": "dashed"},
                "itemStyle": {"color": ORANGE},
                "symbolSize": 7,
            },
        ],
    }


def _render_timeline_badges(steps: list[FeedingStep], show_truth: bool) -> None:
    """Render step-by-step decisions using native Streamlit badges."""
    if not steps:
        st.caption("No decisions taken yet — respond to the robot's question below.")
        return
    with st.container(horizontal=True, gap="xsmall"):
        for step in steps:
            if step.kind == "query":
                short = (
                    FEEDING_PIPELINE[step.module_idx].short
                    if step.module_idx is not None
                    else "module"
                )
                if not show_truth:
                    st.badge(f"Q · {short}", icon=":material/help:", color="blue")
                elif step.ok:
                    st.badge(f"Q · {short}", icon=":material/check:", color="blue")
                else:
                    st.badge(f"Q · {short}", icon=":material/close:", color="orange")
            elif step.kind == "audit":
                src = (
                    FEEDING_PIPELINE[step.source_module_idx].short
                    if step.source_module_idx is not None
                    else "past"
                )
                t_num = (step.source_task or 0) + 1
                st.badge(
                    f"A · T{t_num} {src}",
                    icon=":material/fact_check:" if step.ok else ":material/warning:",
                    color="green" if step.ok else "red",
                )
            else:
                if step.ok:
                    st.badge(
                        "Execute · Solved",
                        icon=":material/check_circle:",
                        color="green",
                    )
                else:
                    st.badge("Execute · Failed", icon=":material/cancel:", color="red")


def render_feeding() -> None:
    """Render the interactive robot-assisted feeding demo page."""
    with st.sidebar:
        st.header("Feeding setup")
        method = st.segmented_control(
            "Robot policy",
            options=list(FEEDING_METHODS),
            default="B3",
            required=True,
            key="feed_method",
            width="stretch",
        )
        assert isinstance(method, str)
        st.caption(FEEDING_METHODS[method])

        q = st.segmented_control(
            "Query price q",
            options=[0.16, 0.32],
            default=0.32,
            required=True,
            format_func=lambda x: f"{x:.2f}",
            key="feed_q",
            width="stretch",
        )
        v = st.segmented_control(
            "Audit price v",
            options=[0.08, 0.32],
            default=0.32,
            required=True,
            format_func=lambda x: f"{x:.2f}",
            key="feed_v",
            width="stretch",
        )
        prior = st.segmented_control(
            "Initial belief",
            options=[0.90, 0.60],
            default=0.90,
            required=True,
            format_func=lambda x: f"{x:.0%} ({'good' if x > 0.75 else 'low'})",
            key="feed_prior",
            width="stretch",
        )
        assert (
            isinstance(q, float) and isinstance(v, float) and isinstance(prior, float)
        )

        show_truth = st.toggle(
            "Show hidden truth on timeline",
            value=True,
            key="feed_truth",
        )
        pause_each = st.toggle(
            "Pause after Audit / Execute",
            value=False,
            key="feed_pause",
        )
        auto_rho = st.slider(
            "Simulated accuracy ρ",
            min_value=0.50,
            max_value=1.00,
            value=0.90,
            step=0.05,
            help="Used only when you click Auto-finish task.",
            key="feed_auto_rho",
        )
        if st.button(
            "Reset session",
            icon=":material/restart_alt:",
            width="stretch",
            key="feed_reset",
        ):
            st.session_state.feeding_session = _new_session(method, q, v, prior, seed=1)
            st.session_state.feeding_cfg = (method, q, v, prior, 1)
            st.session_state.feeding_compare = None
            st.rerun()

        st.caption(
            "You play the human operator. The robot sees only your answers, "
            "execution failures, and paid audits of previous tasks."
        )

    session = _get_session(method, q, v, prior, seed=1)
    est = session.current_estimate()
    _, confs, keys = session.forward(est)
    p_success = prod(confs[1:])
    emp = session.empirical_accuracy()
    post = session.posterior()

    st.title(
        "Interactive robot-assisted feeding", icon=":material/precision_manufacturing:"
    )
    st.caption(
        f"Task {session.task + 1} · {session.scene_name} · {FEEDING_METHODS[method]} · "
        f"q = {q:g}, v = {v:g}, prior = {prior:.0%}"
    )

    # Row 1: four uniform equal-height KPI cards
    belief_sub = (
        f"Beta({post[0]:.1f}, {post[1]:.1f})" if post is not None else "Fixed prior"
    )
    cost_sub = (
        "Last execution failed"
        if session.failed_since_query
        else f"Predicted success {p_success:.0%}"
    )
    acc_val = "—" if emp is None else f"{emp:.0%}"
    acc_sub = (
        "No answers yet"
        if emp is None
        else f"{sum(session.truth.values())}/{len(session.truth)} right (hidden)"
    )

    with st.grid(4, gap="small"):
        st.metric(
            "Task progress",
            f"Task {session.task + 1}",
            f"{session.steps_used} / {HORIZON} steps",
            delta_color="off",
            border=True,
            height="stretch",
        )
        st.metric(
            "Robot assumed ρ̂",
            f"{est:.2f}",
            belief_sub,
            delta_color="off",
            border=True,
            height="stretch",
        )
        st.metric(
            "Current task cost",
            f"{session.current_cost():.2f}",
            cost_sub,
            delta_color="off",
            border=True,
            height="stretch",
        )
        st.metric(
            "Your true accuracy",
            acc_val,
            acc_sub,
            delta_color="off",
            border=True,
            height="stretch",
        )

    # Audit reveal callout whenever a past answer is verified
    if session.last_audit_event is not None:
        if session.last_audit_event.ok:
            st.success(
                session.last_audit_event.note,
                title="Audit reveal — past answer verified correct",
                icon=":material/fact_check:",
            )
        else:
            st.warning(
                session.last_audit_event.note,
                title="Audit reveal — past error caught",
                icon=":material/warning:",
            )

    # Row 2: full-width planar 10-module DAG + native badge timeline
    with st.container(border=True):
        with st.container(
            horizontal=True,
            horizontal_alignment="distribute",
            vertical_alignment="center",
        ):
            st.markdown("##### Feeding robot pipeline")
            with st.container(horizontal=True, gap="xsmall", width="content"):
                st.badge("Asking now", icon=":material/help:", color="blue")
                st.badge(
                    "Low confidence", icon=":material/priority_high:", color="orange"
                )
                st.badge("Human updated", icon=":material/check:", color="green")

        pending_name = (
            FEEDING_PIPELINE[session.pending_query].label
            if session.pending_query is not None
            else "none"
        )
        st.echarts_chart(
            _pipeline_echarts_option(session),
            height=330,
            renderer="svg",
            key="feed_dag_chart",
            alt=(
                f"Ten-module feeding pipeline for task {session.task + 1} "
                f"({session.scene_name}); currently querying {pending_name}."
            ),
        )
        st.caption("Decision timeline for the current task")
        _render_timeline_badges(session.steps, show_truth)

    # Row 3: two balanced cards — Live operator console & Beta belief curve
    op_col, belief_col = st.columns([1.1, 1.0], gap="medium")

    with op_col:
        with st.container(border=True, height="stretch"):
            st.markdown("##### Live human operator console")
            if session.task_done:
                pool_next = session.next_task_pool_size()
                if session.task_success:
                    st.success(
                        f"Solved in {session.steps_used} steps for a cost of "
                        f"{session.current_cost():.2f}. {pool_next} unaudited answer(s) "
                        "enter the audit pool for the next task.",
                        title=f"Task {session.task + 1} completed",
                        icon=":material/check_circle:",
                    )
                else:
                    st.error(
                        f"Reached the {HORIZON}-step limit (cost {session.current_cost():.2f}, "
                        f"including +10 timeout penalty). {pool_next} unaudited answer(s) "
                        "enter the audit pool for the next task.",
                        title=f"Task {session.task + 1} timed out",
                        icon=":material/timer_off:",
                    )
                st.space("stretch")
                if st.button(
                    "Next feeding task",
                    type="primary",
                    icon=":material/arrow_forward:",
                    width="stretch",
                    key="feed_btn_next",
                ):
                    session.start_next_task(auto_advance=not pause_each)
                    st.session_state.feeding_compare = None
                    st.rerun()
            elif session.pending_query is not None:
                idx = session.pending_query
                mod = FEEDING_PIPELINE[idx]
                votes = len(session.current_answers.get(keys[idx], ()))
                with st.container(
                    horizontal=True, vertical_alignment="center", gap="small"
                ):
                    st.badge(mod.label, icon=":material/smart_toy:", color="blue")
                    st.caption(
                        f"Confidence {confs[idx]:.2f} · {votes} prior vote(s) · "
                        f"Audit pool: {len(session.eligible_pool())}"
                    )
                st.markdown(f"**“{mod.question}”**")
                st.caption(
                    f"Answering costs q = {q:g}. The robot does not know whether your "
                    "answer is right unless it audits this task later."
                )
                st.space("stretch")
                c_ok, c_bad = st.columns(2, gap="small")
                if c_ok.button(
                    "Give correct answer",
                    type="primary",
                    icon=":material/check:",
                    width="stretch",
                    key="feed_btn_correct",
                ):
                    session.answer_human(True, auto_advance=not pause_each)
                    st.rerun()
                if c_bad.button(
                    "Give wrong answer",
                    icon=":material/close:",
                    width="stretch",
                    key="feed_btn_wrong",
                ):
                    session.answer_human(False, auto_advance=not pause_each)
                    st.rerun()
                if st.button(
                    f"Auto-finish task at {auto_rho:.0%} accuracy",
                    icon=":material/fast_forward:",
                    width="stretch",
                    key="feed_btn_auto",
                ):
                    session.auto_play_task(auto_rho)
                    st.rerun()
            else:
                st.info(
                    "Paused before the robot's next Audit or Execute step.",
                    icon=":material/pause_circle:",
                )
                st.space("stretch")
                if st.button(
                    "Run next robot step",
                    type="primary",
                    icon=":material/play_arrow:",
                    width="stretch",
                    key="feed_btn_step",
                ):
                    session.step_robot(pause_each_step=pause_each)
                    st.rerun()

    with belief_col:
        with st.container(border=True, height="stretch"):
            st.markdown("##### Live belief over your reliability")
            st.echarts_chart(
                _belief_echarts_option(session),
                height=230,
                renderer="svg",
                key="feed_belief_chart",
                alt=(
                    f"{session.method} belief over human reliability centered at {est:.2f}"
                    + (
                        f" compared with your hidden accuracy of {emp:.0%}."
                        if emp is not None
                        else "."
                    )
                ),
            )
            st.caption(POLICY_SUMMARIES[session.method])

    # Row 4: session history and B0-B3 replay comparison tabs
    tab_hist, tab_cmp = st.tabs(
        [
            ":material/timeline: Session history",
            ":material/compare_arrows: Compare B0–B3 on your tasks",
        ]
    )
    with tab_hist:
        if not session.history:
            st.caption(
                "Finish Task 1 to record task costs and track how the robot's estimate "
                "follows your reliability across tasks."
            )
        else:
            hist_df = pd.DataFrame(
                [
                    {
                        "Task": item.task + 1,
                        "Scene": item.scene_name,
                        "Status": "Solved" if item.success else "Timed out",
                        "Cost": round(item.cost, 2),
                        "Queries": item.queries,
                        "Audits": item.audits,
                        "Failed exec": item.failed_executions,
                        "Assumed ρ̂": round(item.assumed_end, 2),
                        "Your accuracy": (
                            "—"
                            if item.human_total == 0
                            else f"{item.human_right}/{item.human_total} "
                            f"({item.human_right / item.human_total:.0%})"
                        ),
                    }
                    for item in session.history
                ]
            )
            st.dataframe(
                hist_df,
                hide_index=True,
                width="stretch",
                alt=f"Completed feeding tasks and costs for {session.method}.",
            )
            if len(session.history) >= 2:
                st.echarts_chart(
                    _track_echarts_option(session),
                    height=240,
                    renderer="svg",
                    key="feed_track_chart",
                    alt=(
                        f"{session.method} assumed reliability compared against your true "
                        f"accuracy across {len(session.history)} completed tasks."
                    ),
                )

    with tab_cmp:
        if not session.history:
            st.caption(
                "Complete at least one feeding task first to replay B0, B1, B2 and B3 "
                "on the exact same scenes and your exact right/wrong answers."
            )
        else:
            st.write(
                f"Replay **B0, B1, B2 and B3** on your **{len(session.history)} completed "
                "feeding task(s)** using the exact same fault scenes and click sequence."
            )
            if st.button(
                "Run B0–B3 comparison on my tasks",
                type="primary",
                icon=":material/compare_arrows:",
                key="feed_btn_compare",
            ):
                with st.spinner("Replaying B0, B1, B2 and B3 on your tasks…"):
                    st.session_state.feeding_compare = replay_methods_on_history(
                        session.history, q, v, prior, session.seed
                    )
            if st.session_state.get("feeding_compare"):
                st.dataframe(
                    pd.DataFrame(st.session_state.feeding_compare),
                    hide_index=True,
                    width="stretch",
                    alt="Side-by-side replay costs of B0, B1, B2 and B3 on your played feeding tasks.",
                )
