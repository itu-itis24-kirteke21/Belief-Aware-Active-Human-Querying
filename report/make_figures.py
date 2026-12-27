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
    "C6": "B3, windowed − stationary*",
    "C7": "B3 − fixed schedule",
    "C9": "B3, sampled ρ − mean",
}


def main() -> None:
    """Draw the cost and the contrast figure."""
    analysis.METHODS_SHOWN = tuple(METHODS)
    analysis.METHOD_LABELS = METHODS
    analysis.FOREST_ROWS = tuple(
        (name, left, right, CONTRASTS.get(name, label), kind)
        for name, left, right, label, kind in analysis.FOREST_ROWS
    )
    analysis.fig_cost(pd.read_csv(FINAL / "summary.csv"), OUT)
    analysis.fig_forest(pd.read_csv(FINAL / "analysis/contrasts_figure.csv"), OUT)
    for png in ("cost_by_scenario.png", "contrasts.png"):
        (OUT / png).unlink()  # the report uses the PDFs


if __name__ == "__main__":
    main()
