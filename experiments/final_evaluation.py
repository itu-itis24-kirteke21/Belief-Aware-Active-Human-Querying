"""Freeze development choices, then run the paired D29 evaluation.

Three modes:

- ``--smoke``: a small development run (5 modules, two seeds).
- ``--development``: the full grid on development streams, the test-split
  master seeds 0-19 of the earlier run (D31). Its options change the
  timeout penalty, the rule, the prices, the scenarios, the B3 arms and the
  rollout, for development checks (TASKS.md: gate, horizon and prior,
  timeout sensitivity, C10, label gap).
- ``--final``: the frozen grid on test-split master seeds 20-39, once. It
  takes no options but ``--fallback``.
"""

import json
import subprocess
from argparse import ArgumentParser, Namespace
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from functools import partial
from itertools import product
from pathlib import Path
from statistics import mean
from typing import Any, Callable, Sequence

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
    StreamRun,
    StreamSettings,
    collect_audits,
    label_selection,
    paired_cluster_bootstrap,
    per_seed,
    run_stream,
)
from experiments.rollout import AuditMode, RolloutPlanner, RolloutSettings
from experiments.task_runner import TIMEOUT_PENALTY

REGIMES = tuple(product((0.16, 0.32), (0.08, 0.32)))
BASE = "5b57938ed047678e90829e11a5f9af64dc1d0503"
# D31: test-split seeds 0-19 were used by an earlier run and are development
# data now; the final test uses seeds 20-39 of the test split, once.
FINAL_SEEDS = tuple(range(20, 40))
DEVELOPMENT_SEEDS = tuple(range(20))
SMOKE_SEEDS = (0, 1)
# B3's arms. The first five are the full B3 (D33); "audit-only" is the
# fallback (D38).
FULL_ARMS = ("adaptive", "fixed", "windowed", "stationary", "mean")
FALLBACK_ARMS = ("audit-only",)
ARMS = FULL_ARMS + FALLBACK_ARMS
RULES = ("conservative", "balanced-2")
# Prior strength of B3's end-to-end arms (D40); their prior mean and window
# are B2's tuned ones. The controlled B3 variants use B2's belief.
B3_PRIOR_STRENGTH = 2.0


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
    """The B0-B2 choices tuned for one price setting on development seeds."""

    c: float
    prior_mean: float
    strength: float
    audits: int
    window: int
    best_fixed: dict[int, float]


@dataclass(frozen=True)
class RunConfig:
    """Everything a run's jobs share besides the price setting.

    The defaults are the frozen configuration; only development runs
    change them.
    """

    smoke: bool = False
    split: int = TEST
    timeout_penalty: float = TIMEOUT_PENALTY
    rule: str = "conservative"
    arms: tuple[str, ...] = FULL_ARMS
    rollout: RolloutSettings = field(default_factory=RolloutSettings)
    # None: B3 uses B2's tuned prior strength (D33).
    b3_strength: float | None = None


def settings_for(regime: tuple[float, float], config: RunConfig) -> StreamSettings:
    """The stream settings of one price setting in this run."""
    return StreamSettings(
        query_cost=regime[0],
        audit_cost=regime[1],
        num_modules=5 if config.smoke else 10,
        num_failures=2 if config.smoke else 3,
        horizon=8 if config.smoke else 40,
        timeout_penalty=config.timeout_penalty,
        rule=config.rule,
    )


Regime = tuple[float, float]


def stream_costs(
    args: tuple[Regime, RunConfig, Baseline, Scenario, int],
) -> list[float]:
    """The task costs of one tuning stream (development split)."""
    regime, config, method, scenario, seed = args
    settings = settings_for(regime, config)
    return [
        row["cost"]
        for row in run_stream(method, scenario, settings, DEVELOPMENT, seed).rows
    ]


def tune(
    pool: ProcessPoolExecutor, regimes: Sequence[Regime], config: RunConfig
) -> dict[Regime, Frozen]:
    """Tune B0-B2 per price setting on development seeds 0-9 (D20, D29).

    Every tuning stream is a separate job, so all workers share the work.
    A method's cost is the mean over all tasks of its streams, taken in the
    same order as one process would, so the choices do not depend on the
    number of workers.
    """
    scenarios = pilot_scenarios(config.smoke)
    seeds = range(2 if config.smoke else 10)

    def costs(
        candidates: dict[tuple[Regime, Any], Baseline],
        cases: Callable[[Any], tuple[Scenario, ...]] = lambda _: scenarios,
    ) -> dict[tuple[Regime, Any], float]:
        keys = list(candidates)
        jobs = [
            (key, (key[0], config, candidates[key], scenario, seed))
            for key in keys
            for scenario, seed in product(cases(key), seeds)
        ]
        results = pool.map(stream_costs, [job for _, job in jobs])
        rows: dict[tuple[Regime, Any], list[float]] = {key: [] for key in keys}
        for (key, _), result in zip(jobs, results):
            rows[key].extend(result)
        return {key: mean(values) for key, values in rows.items()}

    fixed_costs = costs(
        {
            (regime, (c, s.index)): b0(c)
            for regime in regimes
            for c in FIXED_VALUES
            for s in scenarios
        },
        lambda key: tuple(s for s in scenarios if s.index == key[1][1]),
    )
    chosen = {}
    for regime in regimes:
        fixed = {
            c: {s.index: fixed_costs[(regime, (c, s.index))] for s in scenarios}
            for c in FIXED_VALUES
        }
        pooled = {c: mean(fixed[c].values()) for c in FIXED_VALUES}
        best_fixed = {}
        for s in scenarios:
            alone = {c: fixed[c][s.index] for c in FIXED_VALUES}
            best_fixed[s.index] = min(FIXED_VALUES, key=alone.__getitem__)
        chosen[regime] = (min(FIXED_VALUES, key=pooled.__getitem__), best_fixed)

    def prior(regime: Regime) -> float:
        # A proper Beta prior has positive mass on both outcomes.
        return min(chosen[regime][0], 0.99)

    pairs = tuple(product(PRIOR_STRENGTHS, AUDITS_PER_TASK))
    b1_costs = costs(
        {
            (regime, pair): b1(prior(regime), pair[0], FixedAuditSchedule(pair[1]))
            for regime in regimes
            for pair in pairs
        }
    )
    b1_choice = {}
    for regime in regimes:
        scored = {pair: b1_costs[(regime, pair)] for pair in pairs}
        b1_choice[regime] = min(pairs, key=scored.__getitem__)
    b2_costs = costs(
        {
            (regime, w): b2(
                prior(regime),
                b1_choice[regime][0],
                w,
                FixedAuditSchedule(b1_choice[regime][1]),
            )
            for regime in regimes
            for w in WINDOWS
        }
    )
    frozen = {}
    for regime in regimes:
        strength, k = b1_choice[regime]
        scored_windows = {w: b2_costs[(regime, w)] for w in WINDOWS}
        window = min(WINDOWS, key=scored_windows.__getitem__)
        c, best_fixed = chosen[regime]
        frozen[regime] = Frozen(c, prior(regime), strength, k, window, best_fixed)
    return frozen


def pilot_scenarios(smoke: bool) -> tuple[Scenario, ...]:
    """The scenarios of the run: the six D29 scenarios, or one short smoke scenario."""
    if smoke:
        return (replace(SCENARIOS[4], schedule=(0.9,) * 3 + (0.6,) * 3),)
    return SCENARIOS


def c7_belief(frozen: Frozen, config: RunConfig) -> BetaBelief:
    """The belief of B3's end-to-end arms (C7): B2's tuned prior mean and
    window with prior strength 2 (D40), unless a development run sets
    another strength."""
    strength = config.b3_strength or B3_PRIOR_STRENGTH
    return replace(
        BetaBelief.from_mean(frozen.prior_mean, strength), window=frozen.window
    )


def evaluate(
    args: tuple[tuple[float, float], Scenario, int, Frozen, RunConfig],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """One paired stream: every method on one regime, scenario and seed.

    Returns the task rows and the label counts (label_selection) of every
    run. In the fallback (D37, D38), B3 decides only when to audit
    ("B3-audit-only"); the full B3 arms and the controlled B3 variants are
    not run, since without B3's own queries they would equal B2.
    """
    regime, scenario, seed, frozen, config = args
    settings = settings_for(regime, config)
    split = config.split
    rows: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []

    def run(method: Baseline, **kwargs: Any) -> StreamRun:
        result = run_stream(method, scenario, settings, split, seed, **kwargs)
        rows.extend(result.rows)
        for level in label_selection(result):
            labels.append(
                {
                    "method": method.name,
                    "run": result.rows[0]["run"],
                    "scenario": scenario.name,
                    "master_seed": seed,
                    **level,
                }
            )
        return result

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
    for method in methods:
        run(method)
    b3_windowed = c7_belief(frozen, config)
    plan_seed = 406_000_000 + split * 1_000_000 + scenario.index * 1000 + seed
    planner = RolloutPlanner(
        b3_windowed,
        future_graph_bank(settings, plan_seed),
        plan_seed,
        config.rollout,
        fixed=schedule,
        rule=settings.rule,
    )
    if "audit-only" in config.arms:
        run(
            Baseline("B3-audit-only", b3_windowed, None),
            audit_planner=replace(planner, audit_mode="audit-only").wants_audit,
        )
    modes: tuple[AuditMode, ...] = ("adaptive", "fixed")
    for mode in modes:
        if mode in config.arms:
            run(
                Baseline(f"B3-{mode}", b3_windowed, None),
                controller=replace(planner, audit_mode=mode),
            )
    collector = Baseline("collector", FixedBelief(frozen.c), schedule)
    replay, collection = collect_audits(collector, scenario, settings, split, seed)
    rows.extend(collection.rows)
    labels.extend(
        {
            "method": collector.name,
            "run": "end-to-end",
            "scenario": scenario.name,
            "master_seed": seed,
            **level,
        }
        for level in label_selection(collection)
    )
    for method in methods[-3:]:
        run(method, replay=replay)
    # The controlled variants use B2's tuned belief exactly (D40), so that C8
    # compares planning alone and C6 the window alone.
    variants = (
        ("windowed", windowed, planner.config),
        ("stationary", stationary, planner.config),
        ("mean", windowed, replace(planner.config, belief_mode="mean")),
    )
    for arm, belief, rollout in variants:
        if arm not in config.arms:
            continue
        controlled = replace(planner, belief=belief, config=rollout, audit_mode="none")
        run(
            Baseline(f"B3-{arm}", belief, None),
            replay=replay,
            controller=partial(replayed_plan, controlled, replay),
        )
    for row in rows + labels:
        row["q"], row["v"] = regime
    return rows, labels


# (contrast, run, left, right, after the change only)
CONTRASTS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("C1", "end-to-end", "B1", "B0-tuned", False),
    *(("C2", "end-to-end", "B1", f"B0({c:g})", False) for c in FIXED_VALUES),
    ("C3", "end-to-end", "B1", "B0-best", False),
    ("C3", "end-to-end", "B1", "oracle", False),
    ("C4", "controlled", "B2", "B1", True),
    ("C4", "controlled", "B2-adaptive", "B1", True),
    ("C5", "end-to-end", "B2", "B1", True),
    ("C5", "end-to-end", "B2-adaptive", "B1", True),
    ("C6", "controlled", "B3-windowed", "B3-stationary", True),
    ("C7", "end-to-end", "B3-adaptive", "B3-fixed", False),
    # The fallback's C7: the same rule and belief on B2's fixed schedule.
    ("C7", "end-to-end", "B3-audit-only", "B2", False),
    ("C8", "controlled", "B3-windowed", "B2", False),
    ("C9", "controlled", "B3-windowed", "B3-mean", False),
)


POOLED = "pooled"


def comparisons(data: pd.DataFrame, smoke: bool) -> list[dict[str, Any]]:
    """Paired contrasts between the methods that ran.

    Each contrast is computed per scenario. Contrasts over all tasks also
    get a row with scenario "pooled": each master seed's mean over every
    task of the six scenarios, which is the mean of its scenario means
    (D43). Contrasts restricted to the tasks after a change have no pooled
    row.

    Metrics are cost and success. C1 also gets two costs beyond audit spend
    (B0 never audits):
    - "non_audit_cost", cost minus audit cost (D43), reported;
    - "beyond_audit_cost", which also charges each audit of a task that
      timed out as one failed execution, the most the step it took could
      have cost otherwise. H1's second condition uses it (D45).

    In the fallback only B3-audit-only runs, so C7 compares it with B2 and
    C6, C8 and C9 are not evaluated (D37, D38).
    """
    if "audit_cost" in data:
        data = data.assign(non_audit_cost=data["cost"] - data["audit_cost"])
        if {"timed_out", "n_audits"} <= set(data.columns):
            data = data.assign(
                beyond_audit_cost=data["non_audit_cost"]
                + data["timed_out"] * data["n_audits"]
            )
    keys = ["q", "v", "scenario", "run"]
    groups = [*data.groupby(keys), *data.assign(scenario=POOLED).groupby(keys)]
    output = []
    for (q, v, scenario, run), group in groups:
        present = set(group["method"])
        name = str(scenario)
        for label, protocol, left, right, after in CONTRASTS:
            if protocol != run or not {left, right} <= present:
                continue
            if after and name == POOLED:
                continue
            begin = 3 if smoke else (40 if name.startswith("drift") else 30)
            tasks = (
                range(begin, int(group["task"].max()) + 1)
                if after and not name.startswith("stationary")
                else None
            )
            metrics = ["cost", "success"]
            if label == "C1":
                metrics += [
                    metric
                    for metric in ("non_audit_cost", "beyond_audit_cost")
                    if metric in group
                ]
            for metric in metrics:
                result = paired_cluster_bootstrap(
                    per_seed(group, metric, tasks), left, right, metric
                )
                output.append(
                    {
                        "q": q,
                        "v": v,
                        "scenario": scenario,
                        "contrast": label,
                        "left": left,
                        "right": right,
                        "metric": metric,
                        **result,
                    }
                )
    return output


def label_gap(counts: pd.DataFrame) -> pd.DataFrame:
    """The label gap (proposal, D34): accuracy of the audited answers minus
    accuracy of all answers, per price setting, scenario, run, method and
    reliability level. Methods that audit nothing have no audited accuracy.
    """
    keys = ["q", "v", "scenario", "run", "method", "reliability"]
    totals = (
        counts.groupby(keys)[
            ["n_records", "right_records", "n_audited", "right_audited"]
        ]
        .sum()
        .reset_index()
    )
    totals["accuracy_all"] = totals["right_records"] / totals["n_records"]
    audited = totals["n_audited"].where(totals["n_audited"] > 0)
    totals["accuracy_audited"] = totals["right_audited"] / audited
    totals["label_gap"] = totals["accuracy_audited"] - totals["accuracy_all"]
    return totals


def summarize(output: Path, smoke: bool) -> None:
    """comparisons.csv, summary.csv and labels.csv from the run's raw files."""
    frame = pd.read_csv(output / "tasks.csv")
    pd.DataFrame(comparisons(frame, smoke)).to_csv(
        output / "comparisons.csv", index=False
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
    ].mean().reset_index().to_csv(output / "summary.csv", index=False)
    label_gap(pd.read_csv(output / "label_counts.csv")).to_csv(
        output / "labels.csv", index=False
    )


def reused_choices(
    path: Path, regimes: Sequence[Regime], config: RunConfig
) -> dict[Regime, Frozen]:
    """The tuning choices of an earlier run with the same stream settings."""
    earlier = json.loads(path.read_text())
    found = {}
    for regime in regimes:
        wanted = asdict(settings_for(regime, config))
        matches = [
            choice
            for settings, choice in zip(earlier["settings"], earlier["choices"])
            if settings == json.loads(json.dumps(wanted))
        ]
        if not matches:
            raise SystemExit(f"{path} has no tuning for {wanted}.")
        choice = matches[0]
        choice["best_fixed"] = {int(k): v for k, v in choice["best_fixed"].items()}
        found[regime] = Frozen(**choice)
    return found


def _regime(text: str) -> tuple[float, float]:
    q, v = text.split(":")
    return float(q), float(v)


def parse(argv: Sequence[str] | None = None) -> Namespace:
    """Parse and check the command line."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=6)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--smoke", action="store_true", help="Small development run; no test access."
    )
    group.add_argument(
        "--development",
        action="store_true",
        help="The full grid on the development streams of D31 (test split, "
        "master seeds 0-19).",
    )
    group.add_argument(
        "--final", action="store_true", help="Run the frozen D29 test grid."
    )
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="B3 missed the gate (D37, D38): B3 decides only when to audit.",
    )
    development = parser.add_argument_group(
        "development options", "Not allowed with --final."
    )
    development.add_argument("--seeds", type=int, help="Use the first N seeds.")
    development.add_argument(
        "--timeout-penalty", type=float, help="λ_T (default 10; D17: 5 and 20)."
    )
    development.add_argument("--rule", choices=RULES, help="C10: balanced-2.")
    development.add_argument(
        "--regimes", nargs="+", type=_regime, metavar="Q:V", help="Price settings."
    )
    development.add_argument(
        "--scenarios", nargs="+", type=int, metavar="INDEX", help="Scenario indices."
    )
    development.add_argument(
        "--b3-arms",
        nargs="*",
        choices=ARMS,
        help="B3 arms to run (none: B0-B2 only).",
    )
    development.add_argument(
        "--rollout-tasks", type=int, help="Rollout horizon in tasks (default 1)."
    )
    development.add_argument(
        "--rollout-samples", type=int, help="Samples per decision (default 16)."
    )
    development.add_argument(
        "--b3-prior-strength",
        type=float,
        help="Prior strength of B3's end-to-end arms (default 2).",
    )
    development.add_argument(
        "--choices-from",
        type=Path,
        help="Reuse the B0-B2 tuning of an earlier run's manifest.json with the "
        "same settings.",
    )
    args = parser.parse_args(argv)
    if args.workers < 1:
        parser.error("--workers must be positive")
    options = (
        "seeds",
        "timeout_penalty",
        "rule",
        "regimes",
        "scenarios",
        "b3_arms",
        "rollout_tasks",
        "rollout_samples",
        "b3_prior_strength",
        "choices_from",
    )
    if args.final and any(getattr(args, name) is not None for name in options):
        parser.error("The final run uses the frozen settings: no development options.")
    if args.b3_arms is not None and args.fallback:
        parser.error("Choose either --fallback or --b3-arms.")
    if args.seeds is not None and not 2 <= args.seeds <= len(DEVELOPMENT_SEEDS):
        parser.error(f"--seeds must be between 2 and {len(DEVELOPMENT_SEEDS)}.")
    return args


def configure(
    args: Namespace,
) -> tuple[
    RunConfig, tuple[tuple[float, float], ...], tuple[Scenario, ...], tuple[int, ...]
]:
    """The run's configuration, price settings, scenarios and master seeds."""
    rollout = (
        RolloutSettings(samples=4, steps_per_task=3)
        if args.smoke
        else RolloutSettings()
    )
    if args.rollout_tasks is not None:
        rollout = replace(rollout, tasks=args.rollout_tasks)
    if args.rollout_samples is not None:
        rollout = replace(rollout, samples=args.rollout_samples)
    if args.b3_arms is not None:
        arms = tuple(args.b3_arms)
    else:
        arms = FALLBACK_ARMS if args.fallback else FULL_ARMS
    config = RunConfig(
        smoke=args.smoke,
        split=DEVELOPMENT if args.smoke else TEST,
        timeout_penalty=(
            TIMEOUT_PENALTY if args.timeout_penalty is None else args.timeout_penalty
        ),
        rule=args.rule or "conservative",
        arms=arms,
        rollout=rollout,
        b3_strength=args.b3_prior_strength,
    )
    regimes = tuple(args.regimes) if args.regimes else REGIMES
    if args.smoke and not args.regimes:
        regimes = REGIMES[:1]
    scenarios = pilot_scenarios(args.smoke)
    if args.scenarios:
        scenarios = tuple(s for s in scenarios if s.index in args.scenarios)
    seeds: tuple[int, ...]
    if args.smoke:
        seeds = SMOKE_SEEDS
    elif args.development:
        seeds = DEVELOPMENT_SEEDS[: args.seeds or len(DEVELOPMENT_SEEDS)]
    else:
        seeds = FINAL_SEEDS
    return config, regimes, scenarios, seeds


def main(argv: Sequence[str] | None = None) -> None:
    """Tune, write the manifest, run the paired streams and summarize them."""
    args = parse(argv)
    config, regimes, scenarios, seeds = configure(args)
    manifest = args.output / "manifest.json"
    if manifest.exists():
        raise SystemExit(
            "Use a fresh output directory so a frozen run cannot be overwritten."
        )
    commit = frozen_commit() if args.final else _git("rev-parse", "HEAD")
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        frozen = (
            reused_choices(args.choices_from, regimes, config)
            if args.choices_from
            else tune(pool, regimes, config)
        )
        manifest.write_text(
            json.dumps(
                {
                    "base_commit": BASE,
                    "checkout_commit": commit,
                    "checkout_has_changes": bool(
                        _git("status", "--porcelain", "--untracked-files=no")
                    ),
                    "mode": (
                        "smoke"
                        if args.smoke
                        else "development" if args.development else "final"
                    ),
                    "split": "development" if config.split == DEVELOPMENT else "test",
                    "b3": (
                        "audit-only"
                        if config.arms == FALLBACK_ARMS
                        else "full" if config.arms == FULL_ARMS else list(config.arms)
                    ),
                    "tuning_seeds": list(range(2 if args.smoke else 10)),
                    "master_seeds": list(seeds),
                    "settings": [asdict(settings_for(r, config)) for r in regimes],
                    "scenarios": [asdict(s) for s in scenarios],
                    "rollout": asdict(config.rollout),
                    "b3_prior_strength": config.b3_strength or B3_PRIOR_STRENGTH,
                    "choices_from": (
                        str(args.choices_from) if args.choices_from else None
                    ),
                    "choices": [asdict(frozen[r]) for r in regimes],
                },
                indent=2,
            )
        )
        jobs = [
            (r, s, seed, frozen[r], config)
            for r, s, seed in product(regimes, scenarios, seeds)
        ]
        task_path = args.output / "tasks.csv"
        label_path = args.output / "label_counts.csv"
        for number, (rows, labels) in enumerate(pool.map(evaluate, jobs), 1):
            pd.DataFrame(rows).to_csv(
                task_path, index=False, mode="a", header=number == 1
            )
            pd.DataFrame(labels).to_csv(
                label_path, index=False, mode="a", header=number == 1
            )
            if number == 1 or number % 10 == 0 or number == len(jobs):
                print(f"{number}/{len(jobs)} paired streams", flush=True)
    summarize(args.output, args.smoke)


if __name__ == "__main__":
    main()
