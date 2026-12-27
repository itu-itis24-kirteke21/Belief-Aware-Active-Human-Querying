"""Fetch demo using recorded clips and the paired A/B/C pilot results."""

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ASSETS = Path(__file__).parent / "fetch_clips"
SUMMARY = Path(__file__).resolve().parents[1] / "docs" / "fetch_abc" / "summary.json"
SCENARIOS = {
    "stationary_090": "Constant human reliability (90%)",
    "drop_090_to_070": "Human reliability drops from 90% to 70%",
}
ARMS = {"A": "Use audit result", "B": "Discard audit result", "C": "No audit"}


def render_fetch() -> None:
    """Show paired robot attempts and let the reader inspect pilot conditions."""
    st.title("Fetch grasp and lift")
    st.markdown(
        "The robot follows the same grasp-and-lift motion in both clips. "
        "The second run starts from the same scene with a shifted target position."
    )
    manifest = json.loads((ASSETS / "clips.json").read_text(encoding="utf-8"))
    clips = {clip["offset_cm"]: clip for clip in manifest["clips"]}
    offset = st.select_slider(
        "Horizontal error in the target position",
        options=[n for n in clips if n],
        value=5,
        format_func=lambda n: f"{n} cm",
    )
    for column, n in zip(st.columns(2), (0, offset), strict=True):
        clip = clips[n]
        with column:
            st.subheader("Reference target" if n == 0 else f"Target shifted by {n} cm")
            st.video(str(ASSETS / clip["filename"]))
            outcome = "Success" if clip["success"] else "Miss"
            st.metric(
                "Cube lift", f"{clip['lift_cm']:.1f} cm", outcome, delta_color="off"
            )
    st.caption(
        f"Recorded MuJoCo runs from scene seed {manifest['scene_seed']}. "
        f"A lift of at least {manifest['lift_threshold_cm']:.0f} cm counts as success."
    )

    st.subheader("A/B/C audit pilot")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    left, right = st.columns(2)
    scenario = left.selectbox(
        "Human behavior", tuple(SCENARIOS), format_func=SCENARIOS.__getitem__
    )
    prior = right.radio(
        "Initial trust", (0.6, 0.9), format_func=lambda p: f"{p:.0%}", horizontal=True
    )
    rows = {
        row["arm"]: row
        for row in summary["results"]
        if row["scenario"] == scenario and row["prior"] == prior
    }
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Arm": f"{arm} · {label}",
                    "Cost per task": f"{rows[arm]['cost']:.3f}",
                    "Successful lifts": f"{rows[arm]['success']:.1%}",
                    "Audits per task": f"{rows[arm]['audits']:.2f}",
                }
                for arm, label in ARMS.items()
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    for contrast, explanation in (
        ("A-B", "Value of using the label at the same audit cost"),
        ("A-C", "Net cost of buying and using the audit"),
    ):
        cost = rows[contrast]["cost"]
        st.write(
            f"**{contrast}** · {explanation} · "
            f"{cost['mean']:+.3f} [{cost['low']:+.3f}, {cost['high']:+.3f}] per task"
        )
    st.caption(
        f"Recorded development pilot with {summary['seeds']} paired seeds and "
        f"{summary['tasks_per_stream']} tasks per stream. The ranges are paired 95% "
        "bootstrap intervals. Human and sensor reports are simulated and audit timing is fixed."
    )
