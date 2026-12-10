"""Freeze development choices, then run the paired D29 evaluation."""

import json
import subprocess
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from statistics import mean
from typing import Any

import pandas as pd

from experiments.baselines import (
    Baseline,
    BetaBelief,
    FixedAuditSchedule,
    FixedBelief,
    b0,
    b1,
    b2,
    oracle,
)
from experiments.pilot_baselines import (
    AUDITS_PER_TASK,
    FIXED_VALUES,
    PRIOR_STRENGTHS,
    SCENARIOS,
    WINDOWS,
)
from experiments.pilot_rollout import future_graph_bank, replayed_plan
from experiments.protocol import (
    DEVELOPMENT,
    TEST,
    Scenario,
    StreamSettings,
    collect_audits,
    paired_cluster_bootstrap,
    per_seed,
    run_stream,
)
from experiments.rollout import AuditMode, RolloutPlanner, RolloutSettings

REGIMES = tuple(product((0.16, 0.32), (0.08, 0.32)))
BASE = "5b57938ed047678e90829e11a5f9af64dc1d0503"
# D31: test-split seeds 0-19 were used by an earlier run and are development
# data now; the final test uses seeds 20-39 of the test split, once.
FINAL_SEEDS = tuple(range(20, 40))
SMOKE_SEEDS = (0, 1)


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def frozen_commit() -> str:
    """HEAD, after checking that it is committed and pushed (D33).

    The manifest must name a commit that teammates can check out.
    """
    if _git("status", "--porcelain"):
        raise SystemExit("Commit all changes before the final run.")
    head = _git("rev-parse", "HEAD")
    if not _git("branch", "--remotes", "--contains", head):
        raise SystemExit("Push the frozen commit before the final run.")
    return head


@dataclass(frozen=True)
class Frozen:
    c: float
    prior_mean: float
    strength: float
    audits: int
    window: int
    best_fixed: dict[int, float]


def settings_for(regime: tuple[float, float], smoke: bool) -> StreamSettings:
    return StreamSettings(
        query_cost=regime[0],
        audit_cost=regime[1],
        num_modules=5 if smoke else 10,
        num_failures=2 if smoke else 3,
        horizon=8 if smoke else 40,
    )


def tune(args: tuple[tuple[float, float], bool]) -> tuple[tuple[float, float], Frozen]:
    regime, smoke = args
    settings = settings_for(regime, smoke)
    scenarios = pilot_scenarios(smoke)
    seeds = range(2 if smoke else 10)

    def cost(method: Baseline, cases: tuple[Scenario, ...] = scenarios) -> float:
        return mean(
            row["cost"]
            for scenario, seed in product(cases, seeds)
            for row in run_stream(method, scenario, settings, DEVELOPMENT, seed).rows
        )

    fixed = {c: {s.index: cost(b0(c), (s,)) for s in scenarios} for c in FIXED_VALUES}
    c = min(FIXED_VALUES, key=lambda c: mean(fixed[c].values()))
    best_fixed = {
        s.index: min(FIXED_VALUES, key=lambda c: fixed[c][s.index]) for s in scenarios
    }
    prior_mean = min(c, 0.99)  # A proper Beta prior has positive mass on both outcomes.
    strength, k = min(
        product(PRIOR_STRENGTHS, AUDITS_PER_TASK),
        key=lambda pair: cost(b1(prior_mean, pair[0], FixedAuditSchedule(pair[1]))),
    )
    window = min(
        WINDOWS, key=lambda w: cost(b2(prior_mean, strength, w, FixedAuditSchedule(k)))
    )
    return regime, Frozen(c, prior_mean, strength, k, window, best_fixed)


def pilot_scenarios(smoke: bool) -> tuple[Scenario, ...]:
    if smoke:
        return (replace(SCENARIOS[4], schedule=(0.9,) * 3 + (0.6,) * 3),)
    return SCENARIOS


def evaluate(
    args: tuple[tuple[float, float], Scenario, int, Frozen, bool, bool],
) -> list[dict[str, Any]]:
    """One paired stream: every method on one regime, scenario and seed.

    With fallback (D37, D38), B3 decides only when to audit
    ("B3-audit-only"); the full B3 arms and the controlled B3 variants are
    not run, since without B3's own queries they would equal B2.
    """
    regime, scenario, seed, frozen, smoke, fallback = args
    settings = settings_for(regime, smoke)
    split = DEVELOPMENT if smoke else TEST
    schedule = FixedAuditSchedule(frozen.audits)
    stationary = BetaBelief.from_mean(frozen.prior_mean, frozen.strength)
    windowed = replace(stationary, window=frozen.window)
    adaptive = BetaBelief.from_mean(frozen.prior_mean, 2, window=10)
    methods = [
        b0(frozen.c, "B0-tuned"),
        b0(frozen.best_fixed[scenario.index], "B0-best"),
        *(b0(c) for c in FIXED_VALUES),
        oracle(scenario.schedule),
        Baseline("B1", stationary, schedule),
        Baseline("B2", windowed, schedule),
        Baseline("B2-adaptive", adaptive, schedule),
    ]
    rows = [
        row
        for method in methods
        for row in run_stream(method, scenario, settings, split, seed).rows
    ]
    plan_seed = 406_000_000 + split * 1_000_000 + scenario.index * 1000 + seed
    planner = RolloutPlanner(
        windowed,
        future_graph_bank(settings, plan_seed),
        plan_seed,
        RolloutSettings(samples=4, steps_per_task=3) if smoke else RolloutSettings(),
        fixed=schedule,
        rule=settings.rule,
    )
    if fallback:
        rows.extend(
            run_stream(
                Baseline("B3-audit-only", windowed, None),
                scenario,
                settings,
                split,
                seed,
                audit_planner=replace(planner, audit_mode="audit-only").wants_audit,
            ).rows
        )
    modes: tuple[AuditMode, ...] = () if fallback else ("adaptive", "fixed")
    for mode in modes:
        rows.extend(
            run_stream(
                Baseline(f"B3-{mode}", windowed, None),
                scenario,
                settings,
                split,
                seed,
                controller=replace(planner, audit_mode=mode),
            ).rows
        )
    collector = Baseline("collector", FixedBelief(frozen.c), schedule)
    replay, collection = collect_audits(collector, scenario, settings, split, seed)
    rows.extend(collection.rows)
    for method in methods[-3:]:
        rows.extend(
            run_stream(method, scenario, settings, split, seed, replay=replay).rows
        )
    variants: tuple[tuple[str, BetaBelief, RolloutSettings], ...] = (
        ()
        if fallback
        else (
            ("B3-windowed", windowed, planner.config),
            ("B3-stationary", stationary, planner.config),
            ("B3-mean", windowed, replace(planner.config, belief_mode="mean")),
        )
    )
    for name, belief, config in variants:
        controlled = replace(planner, belief=belief, config=config, audit_mode="none")
        rows.extend(
            run_stream(
                Baseline(name, belief, None),
                scenario,
                settings,
                split,
                seed,
                replay=replay,
                controller=partial(replayed_plan, controlled, replay),
            ).rows
        )
    for row in rows:
        row["q"], row["v"] = regime
    return rows


def comparisons(
    data: pd.DataFrame, smoke: bool, fallback: bool = False
) -> list[dict[str, Any]]:
    """Paired contrasts. In the fallback, C7 compares B3 choosing when to
    audit with B2 (the same rule and belief on B2's fixed schedule); C6, C8
    and C9 are not evaluated (D37, D38)."""
    planner: tuple[tuple[str, str, str, str, bool], ...] = (
        (("C7", "end-to-end", "B3-audit-only", "B2", False),)
        if fallback
        else (
            ("C6", "controlled", "B3-windowed", "B3-stationary", True),
            ("C7", "end-to-end", "B3-adaptive", "B3-fixed", False),
            ("C8", "controlled", "B3-windowed", "B2", False),
            ("C9", "controlled", "B3-windowed", "B3-mean", False),
        )
    )
    contrasts = (
        ("C1", "end-to-end", "B1", "B0-tuned", False),
        *(("C2", "end-to-end", "B1", f"B0({c:g})", False) for c in FIXED_VALUES),
        ("C3", "end-to-end", "B1", "B0-best", False),
        ("C3", "end-to-end", "B1", "oracle", False),
        ("C4", "controlled", "B2", "B1", True),
        ("C4", "controlled", "B2-adaptive", "B1", True),
        ("C5", "end-to-end", "B2", "B1", True),
        ("C5", "end-to-end", "B2-adaptive", "B1", True),
        *planner,
    )
    output = []
    for (q, v, scenario, run), group in data.groupby(["q", "v", "scenario", "run"]):
        for label, protocol, left, right, after in contrasts:
            if protocol != run:
                continue
            begin = 3 if smoke else (40 if scenario.startswith("drift") else 30)
            tasks = (
                range(begin, int(group["task"].max()) + 1)
                if after and not scenario.startswith("stationary")
                else None
            )
            for metric in ("cost", "success"):
                result = paired_cluster_bootstrap(
                    per_seed(group, metric, tasks), left, right, metric
                )
                output.append(
                    dict(
                        q=q,
                        v=v,
                        scenario=scenario,
                        contrast=label,
                        left=left,
                        right=right,
                        metric=metric,
                        **result,
                    )
                )
    return output


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=6)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--smoke", action="store_true", help="Small development run; no test access."
    )
    group.add_argument(
        "--final", action="store_true", help="Run the frozen D29 test grid."
    )
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="B3 missed the gate (D37, D38): B3 decides only when to audit.",
    )
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    regimes = REGIMES[:1] if args.smoke else REGIMES
    seeds = SMOKE_SEEDS if args.smoke else FINAL_SEEDS
    scenarios = pilot_scenarios(args.smoke)
    manifest = args.output / "manifest.json"
    if manifest.exists():
        parser.error(
            "Use a fresh output directory so a frozen run cannot be overwritten."
        )
    commit = _git("rev-parse", "HEAD") if args.smoke else frozen_commit()
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        frozen = dict(pool.map(tune, ((r, args.smoke) for r in regimes)))
        manifest.write_text(
            json.dumps(
                {
                    "base_commit": BASE,
                    "checkout_commit": commit,
                    "split": "development" if args.smoke else "test",
                    "b3": "audit-only" if args.fallback else "full",
                    "tuning_seeds": list(range(2 if args.smoke else 10)),
                    "master_seeds": seeds,
                    "settings": [asdict(settings_for(r, args.smoke)) for r in regimes],
                    "scenarios": [asdict(s) for s in scenarios],
                    "rollout": asdict(
                        RolloutSettings(samples=4, steps_per_task=3)
                        if args.smoke
                        else RolloutSettings()
                    ),
                    "choices": [asdict(frozen[r]) for r in regimes],
                },
                indent=2,
            )
        )
        jobs = [
            (r, s, seed, frozen[r], args.smoke, args.fallback)
            for r, s, seed in product(regimes, scenarios, seeds)
        ]
        task_path = args.output / "tasks.csv"
        for number, rows in enumerate(pool.map(evaluate, jobs), 1):
            pd.DataFrame(rows).to_csv(
                task_path, index=False, mode="a", header=number == 1
            )
            if number == 1 or number % 10 == 0 or number == len(jobs):
                print(f"{number}/{len(jobs)} paired streams", flush=True)
    frame = pd.read_csv(task_path)
    pd.DataFrame(comparisons(frame, args.smoke, args.fallback)).to_csv(
        args.output / "comparisons.csv", index=False
    )
    metrics = [
        "cost",
        "success",
        "n_queries",
        "n_audits",
        "failed_executions",
        "timed_out",
        "cpu_s",
    ]
    frame.groupby(["q", "v", "scenario", "run", "method"])[
        metrics
    ].mean().reset_index().to_csv(args.output / "summary.csv", index=False)


if __name__ == "__main__":
    main()
