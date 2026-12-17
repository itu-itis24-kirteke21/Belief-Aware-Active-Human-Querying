"""Tests of the frozen decision rules in experiments.analyze_final (D43,
D45, D46) on hand-made comparison rows."""

from __future__ import annotations

import pandas as pd
import pytest

from experiments import analyze_final as af

SCHEDULES = {
    "stationary 0.9": [0.9] * 60,
    "stationary 0.7": [0.7] * 60,
    "drop 0.9-0.7": [0.9] * 30 + [0.7] * 30,
    "rise 0.7-0.9": [0.7] * 30 + [0.9] * 30,
    "drop 0.9-0.6": [0.9] * 30 + [0.6] * 30,
    "drift 0.9-0.6": [0.9] * 20 + [0.9 - 0.015 * k for k in range(1, 21)] + [0.6] * 20,
}
MANIFEST = {
    "scenarios": [{"name": n, "schedule": s} for n, s in SCHEDULES.items()],
    "settings": [
        {"query_cost": 0.32, "audit_cost": 0.08},
        {"query_cost": 0.16, "audit_cost": 0.08},
    ],
    "choices": [{"c": 0.9}, {"c": 0.8}],
}


def row(
    contrast: str,
    left: str,
    right: str,
    metric: str,
    scenario: str,
    mean: float,
    low: float,
    high: float,
    q: float,
    v: float,
) -> dict[str, object]:
    """One row of comparisons.csv."""
    return {
        "contrast": contrast,
        "left": left,
        "right": right,
        "metric": metric,
        "scenario": scenario,
        "mean_diff": mean,
        "low": low,
        "high": high,
        "q": q,
        "v": v,
    }


def test_qualifying_values_follow_d43() -> None:
    """D43: not tuned B0's value, not 1.0, within 0.2 of the truth."""
    qual = af.qualifying_values(MANIFEST, tuned=0.9)
    assert qual["stationary 0.9"] == [0.8, 0.7]
    assert qual["stationary 0.7"] == [0.8, 0.7, 0.6]
    assert qual["drop 0.9-0.6"] == [0.8, 0.7]
    assert qual["drift 0.9-0.6"] == [0.8, 0.7]
    assert af.tuned_value(MANIFEST, 0.32, 0.08) == 0.9
    with pytest.raises(KeyError):
        af.tuned_value(MANIFEST, 0.32, 0.32)


def h1_rows(c2_high: float, beyond: tuple[float, float]) -> pd.DataFrame:
    """C1 and C2 rows at H1's setting; one qualifying C2 cell is c2_high."""
    q, v = af.H1_SETTING
    out = []
    for sc in SCHEDULES:
        for c in af.FIXED_VALUES:
            high = c2_high if (sc == "stationary 0.7" and c == 0.6) else 0.3
            out.append(
                row(
                    "C2",
                    "B1",
                    f"B0({c:g})",
                    "cost",
                    sc,
                    high - 0.2,
                    high - 0.4,
                    high,
                    q,
                    v,
                )
            )
        out.append(
            row("C1", "B1", "B0-tuned", "beyond_audit_cost", sc, 0.1, *beyond, q, v)
        )
        out.append(
            row("C1", "B1", "B0-tuned", "non_audit_cost", sc, 0.0, -0.1, 0.1, q, v)
        )
    return pd.DataFrame(out)


def test_h1_supported_needs_a_qualifying_c2_and_c1_within_margin() -> None:
    """A qualifying C2 below zero and every C1 upper end below +0.5."""
    verdict, _ = af.h1(h1_rows(c2_high=-0.1, beyond=(-0.2, 0.4)), MANIFEST)
    assert verdict == "supported"


def test_h1_contradicted_without_a_qualifying_c2() -> None:
    """No qualifying C2 below zero contradicts H1."""
    verdict, _ = af.h1(h1_rows(c2_high=0.2, beyond=(-0.2, 0.4)), MANIFEST)
    assert verdict == "contradicted"


def test_h1_contradicted_when_c1_is_above_the_margin() -> None:
    """A C1 interval wholly above +0.5 contradicts H1."""
    verdict, _ = af.h1(h1_rows(c2_high=-0.1, beyond=(0.6, 0.9)), MANIFEST)
    assert verdict == "contradicted"


def test_h1_open_when_c1_interval_reaches_the_margin() -> None:
    """A C1 upper end at or above +0.5 leaves H1 undecided."""
    verdict, _ = af.h1(h1_rows(c2_high=-0.1, beyond=(0.2, 0.7)), MANIFEST)
    assert verdict == "not supported (not contradicted)"


def h2_rows(
    rise: tuple[float, float], stationary_high: float, other_low: float
) -> pd.DataFrame:
    """C6 rows at H2's price, repeated for both audit prices."""
    out = []
    for v in (0.08, 0.32):  # controlled rows repeat across v
        for sc in SCHEDULES:
            if sc == "rise 0.7-0.9":
                low, high = rise
            elif sc.startswith("stationary"):
                low, high = -0.1, stationary_high
            else:
                low, high = other_low, other_low + 0.3
            out.append(
                row(
                    "C6",
                    "B3-windowed",
                    "B3-stationary",
                    "cost",
                    sc,
                    (low + high) / 2,
                    low,
                    high,
                    af.H2_Q,
                    v,
                )
            )
    return pd.DataFrame(out)


@pytest.mark.parametrize(
    ("rise", "stationary_high", "other_low", "expected"),
    [
        ((-0.3, -0.05), 0.3, -0.2, "supported"),
        ((-0.3, 0.05), 0.3, -0.2, "not supported (not contradicted)"),
        ((-0.3, -0.05), 0.6, -0.2, "not supported (not contradicted)"),
        ((-0.3, -0.05), 0.3, 0.1, "contradicted"),
    ],
)
def test_h2_rules(
    rise: tuple[float, float], stationary_high: float, other_low: float, expected: str
) -> None:
    """D46: the rise below zero, stationary within +0.5, no change above zero."""
    verdict, _ = af.h2(h2_rows(rise, stationary_high, other_low))
    assert verdict == expected


def h3_rows(
    test_cost: tuple[float, float], test_success_high: float, other_high: float
) -> pd.DataFrame:
    """Pooled C7 cost and success rows in all four price settings."""
    out = []
    for q in (0.16, 0.32):
        for v in (0.08, 0.32):
            test = (q, v) == af.H3_SETTING
            low, high = test_cost if test else (other_high - 0.3, other_high)
            out.append(
                row(
                    "C7",
                    "B3-adaptive",
                    "B3-fixed",
                    "cost",
                    "pooled",
                    (low + high) / 2,
                    low,
                    high,
                    q,
                    v,
                )
            )
            s_high = test_success_high if test else 0.02
            out.append(
                row(
                    "C7",
                    "B3-adaptive",
                    "B3-fixed",
                    "success",
                    "pooled",
                    s_high - 0.02,
                    s_high - 0.04,
                    s_high,
                    q,
                    v,
                )
            )
    return pd.DataFrame(out)


@pytest.mark.parametrize(
    ("cost", "success_high", "other_high", "expected"),
    [
        ((-0.4, -0.2), 0.01, 0.1, "supported"),
        ((-0.4, -0.2), -0.005, 0.1, "not supported (not contradicted)"),
        ((-0.2, 0.1), 0.01, -0.1, "not supported (not contradicted)"),
        ((-0.2, 0.1), 0.01, 0.1, "contradicted"),
    ],
)
def test_h3_rules(
    cost: tuple[float, float], success_high: float, other_high: float, expected: str
) -> None:
    """D43: pooled C7 below zero at q = v = .32 with success not lower."""
    verdict, _ = af.h3(h3_rows(cost, success_high, other_high))
    assert verdict == expected
