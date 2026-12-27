"""Interactive robot-assisted feeding demo page (live human operator mode)."""

import html
from math import lgamma, prod

import numpy as np
import pandas as pd
import plotly.graph_objects as go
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

BLUE = "#257de0"
ORANGE = "#f47230"
TEAL = "#0a9c7f"
GREY = "#7C879B"
INK = "#14213D"

FEEDING_STYLE = """
<style>
.feed-chips { display: flex; flex-wrap: wrap; gap: 6px; min-height: 38px; margin-top: 6px; }
.feed-chip { font: 600 14px/1 Inter, Arial, sans-serif; padding: 6px 9px;
             border-radius: 6px; border: 2px solid; white-space: nowrap; }
.fc-query { background: #E6F0FC; border-color: #257de0; color: #14213D; }
.fc-audit { background: #F1ECE2; border-color: #8A6A3B; color: #14213D; }
.fc-exec { background: #E9ECF1; border-color: #4A5568; color: #14213D; }
.fc-bad { background: #FDE6D8; color: #8C3A10; border-style: dashed; }
.fc-done { background: #0a9c7f; color: #FFFFFF; border-color: #0a9c7f; }
.op-card { background: #FCFBF8; border: 2px solid #257de0; border-radius: 10px;
           padding: 16px 18px; margin-bottom: 12px; }
.op-card h4 { margin: 0 0 6px 0; color: #14213D; }
.op-q { font-size: 17px; font-weight: 600; color: #14213D; margin: 8px 0 6px 0; }
.op-meta { font-size: 13px; color: #4A5568; margin-bottom: 4px; }
.audit-banner { background: #FFF7E6; border-left: 5px solid #B45309; border-radius: 6px;
                padding: 10px 14px; margin: 8px 0 12px 0; color: #14213D; font-size: 14px; }
</style>
"""


def _beta_pdf(alpha: float, beta: float, x: np.ndarray) -> np.ndarray:
    log_norm = lgamma(alpha + beta) - lgamma(alpha) - lgamma(beta)
    return np.exp(log_norm + (alpha - 1) * np.log(x) + (beta - 1) * np.log(1 - x))


def _new_session(method: str, q: float, v: float, prior: float, seed: int) -> FeedingSession:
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


def _pipeline_figure(session: FeedingSession) -> go.Figure:
    est = session.current_estimate()
    _, confs, keys = session.forward(est)
    asked = [0] * len(FEEDING_PIPELINE)
    for step in session.steps:
        if step.kind == "query" and step.module_idx is not None:
            asked[step.module_idx] += 1

    fig = go.Figure()
    for idx, mod in enumerate(FEEDING_PIPELINE):
        for p in mod.parents:
            parent = FEEDING_PIPELINE[p]
            fig.add_scatter(
                x=[parent.layer, mod.layer],
                y=[parent.row, mod.row],
                mode="lines",
                line={"color": "#C9C2B4", "width": 2.2},
                hoverinfo="skip",
                showlegend=False,
            )

    colors = []
    line_colors = []
    line_widths = []
    sizes = []
    labels = []
    hovers = []
    for idx, mod in enumerate(FEEDING_PIPELINE):
        c = confs[idx]
        is_pending = session.pending_query == idx
        votes = len(session.current_answers.get(keys[idx], ()))
        if idx == 0:
            colors.append("#64748B")
        elif is_pending:
            colors.append(BLUE)
        elif c < 0.5:
            colors.append(ORANGE)
        elif votes > 0:
            colors.append(TEAL)
        else:
            colors.append("#94A3B8")

        line_colors.append(INK if is_pending else "#FCFBF8")
        line_widths.append(4 if is_pending else 2.5)
        sizes.append(28 if is_pending else (21 if (c < 0.5 or votes > 0) else 17))
        suffix = f" ×{asked[idx]}" if asked[idx] else ""
        tag = f"<b>{mod.short}{suffix}</b>" if is_pending else f"{mod.short}{suffix}"
        labels.append(tag)
        status = "Awaiting human answer" if is_pending else f"confidence {c:.2f}"
        hovers.append(
            f"<b>{mod.label}</b><br>{status}<br>Asked in task: {asked[idx]}×"
        )

    fig.add_scatter(
        x=[m.layer for m in FEEDING_PIPELINE],
        y=[m.row for m in FEEDING_PIPELINE],
        mode="markers+text",
        text=labels,
        textposition="top center",
        marker={
            "size": sizes,
            "color": colors,
            "line": {"color": line_colors, "width": line_widths},
        },
        hovertext=hovers,
        hoverinfo="text",
        showlegend=False,
    )
    fig.update_layout(
        height=310,
        margin={"l": 14, "r": 14, "t": 14, "b": 10},
        plot_bgcolor="#FCFBF8",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Arial, sans-serif", "size": 13, "color": INK},
        hovermode="closest",
    )
    fig.update_xaxes(visible=False, range=[-0.5, 7.6])
    fig.update_yaxes(visible=False, range=[-1.55, 1.65])
    return fig


def _belief_figure(session: FeedingSession) -> go.Figure:
    fig = go.Figure()
    x = np.linspace(0.01, 0.99, 360)
    post = session.posterior()
    if post is not None:
        a, b = post
        y = _beta_pdf(a, b, x)
        top = 1.15 * float(y[x <= 0.96].max())
        fig.add_scatter(
            x=x,
            y=y,
            name=f"{session.method}: Beta({a:.1f}, {b:.1f}) · ρ̂={session.current_estimate():.2f}",
            line={"color": BLUE, "width": 3},
            fill="tozeroy",
        )
    else:
        top = 4.0
        fig.add_scatter(
            x=[session.prior, session.prior],
            y=[0, top],
            name=f"B0: fixed ρ̂={session.prior:.2f}",
            mode="lines",
            line={"color": BLUE, "width": 3},
        )
    emp = session.empirical_accuracy()
    if emp is not None:
        fig.add_scatter(
            x=[emp, emp],
            y=[0, top],
            name=f"Your true accuracy ({emp:.0%}, hidden)",
            mode="lines",
            line={"color": ORANGE, "width": 2.5, "dash": "dash"},
        )
    fig.update_layout(
        height=240,
        margin={"l": 10, "r": 10, "t": 34, "b": 10},
        plot_bgcolor="#FCFBF8",
        paper_bgcolor="rgba(0,0,0,0)",
        font={"family": "Inter, Arial, sans-serif", "size": 13, "color": INK},
        legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
        hovermode=False,
    )
    fig.update_xaxes(range=[0.35, 1.0], title="Human reliability ρ", gridcolor="#E2DDD2")
    fig.update_yaxes(range=[0, top], showticklabels=False, gridcolor="#E2DDD2")
    return fig


def _render_chips(steps: list[FeedingStep], show_truth: bool) -> str:
    if not steps:
        return '<div class="feed-chips"><span class="op-meta">No steps yet — answer the robot\'s first question on the right.</span></div>'
    parts = []
    for s in steps:
        if s.kind == "query":
            short = FEEDING_PIPELINE[s.module_idx].short if s.module_idx is not None else "?"
            mark = ("✓" if s.ok else "✗") if show_truth else "?"
            cls = "fc-query" + ("" if (s.ok or not show_truth) else " fc-bad")
            text = f"Q {short} {mark}"
        elif s.kind == "audit":
            src_short = (
                FEEDING_PIPELINE[s.source_module_idx].short
                if s.source_module_idx is not None
                else "?"
            )
            t_num = (s.source_task or 0) + 1
            cls = "fc-audit" + ("" if s.ok else " fc-bad")
            text = f"A t{t_num} {src_short} {'✓' if s.ok else '✗'}"
        else:
            cls = "fc-done" if s.ok else "fc-exec fc-bad"
            text = f"E {'✓' if s.ok else '✗'}"
        parts.append(f'<span class="feed-chip {cls}">{html.escape(text)}</span>')
    return '<div class="feed-chips">' + "".join(parts) + "</div>"


def render_feeding() -> None:
    """Interactive robot-assisted feeding page where a live user answers queries."""
    st.markdown(FEEDING_STYLE, unsafe_allow_html=True)

    side = st.sidebar
    side.header("Feeding robot setup")
    method = side.selectbox(
        "Robot policy",
        tuple(FEEDING_METHODS),
        format_func=FEEDING_METHODS.__getitem__,
        key="feed_method",
    )
    q = side.radio("Query price q", (0.16, 0.32), index=1, horizontal=True, key="feed_q")
    v = side.radio("Audit price v", (0.08, 0.32), index=1, horizontal=True, key="feed_v")
    prior = side.radio(
        "Initial belief about human",
        (0.90, 0.60),
        format_func=lambda x: f"{x:.0%} ({'good start' if x > 0.75 else 'low start'})",
        horizontal=True,
        key="feed_prior",
    )
    show_truth = side.toggle("Show hidden truth (✓/✗) on chips", value=True, key="feed_truth")
    pause_each = side.toggle("Pause after every Audit / Execute", value=False, key="feed_pause")
    auto_rho = side.slider(
        "Simulated accuracy ρ (for Auto-finish)",
        min_value=0.50,
        max_value=1.00,
        value=0.90,
        step=0.05,
        key="feed_auto_rho",
    )
    if side.button("Reset session", width="stretch"):
        st.session_state.feeding_session = _new_session(method, q, v, prior, seed=1)
        st.session_state.feeding_cfg = (method, q, v, prior, 1)
        st.session_state.feeding_compare = None
        st.rerun()

    side.caption(
        "Live interactive mode on a 10-module robot-assisted feeding pipeline. "
        "You play the human operator: the robot sees only your answers, "
        "execution failures and paid audits of past tasks."
    )

    session = _get_session(method, q, v, prior, seed=1)
    est = session.current_estimate()
    _, confs, keys = session.forward(est)
    p_success = prod(confs[1:])
    emp = session.empirical_accuracy()

    st.title("Interactive robot-assisted feeding")
    st.caption(
        f"Task {session.task + 1} · {session.scene_name} · {FEEDING_METHODS[method]} · "
        f"q = {q:g}, v = {v:g}, prior = {prior:.0%}"
    )

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Task / Steps", f"#{session.task + 1} · {session.steps_used}/{HORIZON}")
    k2.metric("Robot's assumed ρ̂", f"{est:.2f}")
    k3.metric(
        "Predicted P(success)",
        "0% (failed)" if session.failed_since_query else f"{p_success:.0%}",
    )
    k4.metric("Current task cost", f"{session.current_cost():.2f}")
    k5.metric(
        "Your true accuracy (hidden)",
        "—" if emp is None else f"{emp:.0%} ({sum(session.truth.values())}/{len(session.truth)})",
    )

    if session.last_audit_event is not None:
        st.markdown(
            f'<div class="audit-banner"><b>Audit reveal:</b> '
            f"{html.escape(session.last_audit_event.note)}</div>",
            unsafe_allow_html=True,
        )

    left, right = st.columns([1.45, 1.0], gap="large")

    with left:
        st.markdown("##### Feeding robot pipeline (10-module all-AND DAG)")
        st.plotly_chart(_pipeline_figure(session), width="stretch", key="feed_dag")
        st.caption(
            "Orange: low robot confidence (0.10) · Blue: module being asked right now · "
            "Teal: updated by human answer(s) · ×n: times queried in this task."
        )
        st.markdown("##### Decision timeline (current task)")
        st.markdown(_render_chips(session.steps, show_truth), unsafe_allow_html=True)

    with right:
        st.markdown("##### Live human operator console")
        if session.task_done:
            if session.task_success:
                st.success(
                    f"Task {session.task + 1} solved in {session.steps_used} steps "
                    f"(cost {session.current_cost():.2f}). "
                    f"{session.next_task_pool_size()} unaudited answer(s) will be "
                    "eligible for auditing on the next task."
                )
            else:
                st.error(
                    f"Task {session.task + 1} timed out at {HORIZON} steps "
                    f"(cost {session.current_cost():.2f}, includes +10 timeout penalty). "
                    f"{session.next_task_pool_size()} unaudited answer(s) will be "
                    "eligible for auditing on the next task."
                )
            if st.button("Next feeding task →", type="primary", width="stretch"):
                session.start_next_task(auto_advance=not pause_each)
                st.session_state.feeding_compare = None
                st.rerun()
        elif session.pending_query is not None:
            idx = session.pending_query
            mod = FEEDING_PIPELINE[idx]
            votes = len(session.current_answers.get(keys[idx], ()))
            st.markdown(
                f'<div class="op-card">'
                f"<h4>Robot asks about: {html.escape(mod.label)}</h4>"
                f'<div class="op-q">“{html.escape(mod.question)}”</div>'
                f'<div class="op-meta">Current confidence: <b>{confs[idx]:.2f}</b> · '
                f"Previous answers on this module: <b>{votes}</b> · "
                f"Query cost: <b>{q:g}</b> · Audit pool: <b>{len(session.eligible_pool())}</b></div>"
                f"</div>",
                unsafe_allow_html=True,
            )
            b_ok, b_bad = st.columns(2)
            if b_ok.button("✓ Give correct answer", type="primary", width="stretch"):
                session.answer_human(True, auto_advance=not pause_each)
                st.rerun()
            if b_bad.button("✗ Give wrong answer", width="stretch"):
                session.answer_human(False, auto_advance=not pause_each)
                st.rerun()
            if st.button(
                f"Auto-finish task at ρ = {auto_rho:.0%}", width="stretch"
            ):
                session.auto_play_task(auto_rho)
                st.rerun()
        else:
            st.info("Paused before the robot's next Audit / Execute decision.")
            if st.button("▶ Run next robot step", type="primary", width="stretch"):
                session.step_robot(pause_each_step=pause_each)
                st.rerun()

        st.markdown("##### Live belief over your reliability")
        st.plotly_chart(_belief_figure(session), width="stretch", key="feed_belief")
        if session.method == "B0":
            st.caption("B0 never audits and keeps its fixed assumption.")
        elif session.method == "B1":
            st.caption("B1 audits once per task from Task 2 onward and counts all audits.")
        elif session.method == "B2":
            st.caption(
                f"B2 audits once per task and counts only answers from the last {AUDIT_RECENT_TASKS} tasks."
            )
        else:
            st.caption(
                "B3 simulates 16 rollouts, treats failed executions as evidence, and decides when to audit."
            )

    tab_hist, tab_cmp = st.tabs(
        ["Session history & belief track", "Compare B0–B3 on your played tasks"]
    )
    with tab_hist:
        if not session.history:
            st.info(
                "Finish Task 1 (click Correct/Wrong above, or use Auto-finish) to see "
                "task-by-task costs and how the robot tracks your reliability across tasks."
            )
        else:
            df = pd.DataFrame(
                [
                    {
                        "Task": t.task + 1,
                        "Scene": t.scene_name,
                        "Solved": "✓" if t.success else "✗",
                        "Cost": round(t.cost, 2),
                        "Queries": t.queries,
                        "Audits": t.audits,
                        "Failed exec": t.failed_executions,
                        "Assumed ρ̂ (end)": round(t.assumed_end, 2),
                        "Your accuracy": (
                            "—"
                            if t.human_total == 0
                            else f"{t.human_right}/{t.human_total} ({t.human_right / t.human_total:.0%})"
                        ),
                    }
                    for t in session.history
                ]
            )
            st.dataframe(df, hide_index=True, width="stretch")

            if len(session.history) >= 2:
                fig = go.Figure()
                xs = [t.task + 1 for t in session.history]
                fig.add_scatter(
                    x=xs,
                    y=[t.assumed_end for t in session.history],
                    name=f"{session.method} assumed ρ̂",
                    mode="lines+markers",
                    line={"color": BLUE, "width": 3},
                )
                acc_x = [t.task + 1 for t in session.history if t.human_total > 0]
                acc_y = [
                    t.human_right / t.human_total
                    for t in session.history
                    if t.human_total > 0
                ]
                if acc_x:
                    fig.add_scatter(
                        x=acc_x,
                        y=acc_y,
                        name="Your true accuracy per task (hidden)",
                        mode="lines+markers",
                        line={"color": ORANGE, "width": 2.5, "dash": "dash"},
                    )
                fig.update_layout(
                    height=240,
                    margin={"l": 10, "r": 10, "t": 30, "b": 10},
                    plot_bgcolor="#FCFBF8",
                    paper_bgcolor="rgba(0,0,0,0)",
                    legend={"orientation": "h", "y": 1.02, "yanchor": "bottom", "x": 0},
                )
                fig.update_xaxes(title="Task", dtick=1, gridcolor="#E2DDD2")
                fig.update_yaxes(range=[0.0, 1.05], title="Reliability", gridcolor="#E2DDD2")
                st.plotly_chart(fig, width="stretch", key="feed_track")

    with tab_cmp:
        if not session.history:
            st.info(
                "Complete at least one feeding task first, then replay all four methods "
                "(B0, B1, B2, B3) on the exact same tasks and your exact right/wrong answers."
            )
        else:
            st.write(
                f"Replay **B0, B1, B2 and B3** on the **{len(session.history)} completed "
                f"feeding task(s)** using the exact same fault scenes and your exact "
                f"correct/wrong click sequence."
            )
            if st.button("Run B0–B3 comparison on my tasks", type="primary"):
                with st.spinner("Replaying B0, B1, B2 and B3 on your tasks…"):
                    st.session_state.feeding_compare = replay_methods_on_history(
                        session.history, q, v, prior, session.seed
                    )
            if st.session_state.get("feeding_compare"):
                st.dataframe(
                    pd.DataFrame(st.session_state.feeding_compare),
                    hide_index=True,
                    width="stretch",
                )
