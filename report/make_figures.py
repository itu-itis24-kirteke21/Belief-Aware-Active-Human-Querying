"""Draw the figures of report/Report.tex with one version of each method (D52).

The same charts as experiments/analyze_final.py, from the final run's files, but
with the methods named B0, B1, B2 and B3. No policy is rerun.

Run from the repository root of the `project` branch:
    PYTHONPATH=src:. python report/make_figures.py [OUT_DIR]
"""

import sys
from pathlib import Path

import pandas as pd

import experiments.analyze_final as analysis

FINAL = Path("docs/final_evaluation/final")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "figures"
METHODS = {"B0-tuned": "B0", "B1": "B1", "B2": "B2", "B3-adaptive": "B3"}
CONTRASTS = {
    "C1": "B1 − B0",
    "C2": "B1 − fixed value .7",
    "C3": "B1 − best fixed value",
    "C6": "B3, windowed − stationary*",
    "C7": "B3 − fixed schedule",
    "C9": "B3, sampled ρ − mean",
}


def contrast_rows() -> pd.DataFrame:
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


def main() -> None:
    """Draw the cost and the contrast figure."""
    analysis.METHODS_SHOWN = tuple(METHODS)
    analysis.METHOD_LABELS = METHODS
    analysis.FOREST_ROWS = tuple(
        (name, left, right, CONTRASTS.get(name, label), kind)
        for name, left, right, label, kind in analysis.FOREST_ROWS
    )
    analysis.fig_cost(pd.read_csv(FINAL / "summary.csv"), OUT)
    analysis.fig_forest(contrast_rows(), OUT)
    for png in ("cost_by_scenario.png", "contrasts.png"):
        (OUT / png).unlink()  # the report uses the PDFs


if __name__ == "__main__":
    main()
