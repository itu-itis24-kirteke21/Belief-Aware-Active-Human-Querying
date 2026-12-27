"""B3 without audits and with a sparser fixed schedule (exploratory).

Development streams only (test split, master seeds 0-9, D31); the final test
seeds are never read. Every arm is the final run's end-to-end B3 (belief,
rollout settings, seeds) and differs only in when it audits:

    adaptive       the planner chooses (the C7 arm)
    fixed          one audit at each task's start (the C7 comparison)
    fixed-every-2  one audit at every second task's start
    never          no audits, so the belief stays at its prior

Run from the repository root of the `project` branch (about 20 CPU-minutes per
arm and price setting):
    PYTHONPATH=src:. python report/ieee/no_audit_check.py OUT.csv \
        --q 0.32 --v 0.32 --workers 4

With `--start 0.6` the belief starts from that mean instead of the tuned one
(same strength and window); `wrong_start_b3.csv` holds that run:
    ... no_audit_check.py OUT.csv --start 0.6 --arms never adaptive

A fifth arm, `known`, is a privileged diagnostic, not a method: B3 is told the
true reliability of every task and never audits, so it shows what a perfect
estimate is worth. `known_reliability_b3.csv` holds that run, compared with the
recorded runs above:
    ... no_audit_check.py OUT.csv --arms known --compare \\
        report/ieee/no_audit_check.csv report/ieee/wrong_start_b3.csv
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

import experiments.final_evaluation as driver
from experiments.baselines import Baseline, BetaBelief, FixedAuditSchedule
from experiments.protocol import TEST, paired_cluster_bootstrap, per_seed
from experiments.rollout import RolloutPlanner

MANIFEST = Path("docs/final_evaluation/final/manifest.json")
# arm -> (audit mode, the fixed schedule audits every n-th task)
ARMS = {
    "adaptive": ("adaptive", 1),
    "fixed": ("fixed", 1),
    "fixed-every-2": ("fixed", 2),
    "never": ("none", 1),
    "known": ("none", 1),
}


@dataclass(frozen=True)
class KnownReliability(BetaBelief):
    """A belief fixed, almost surely, at the current task's true reliability.

    It reads the hidden schedule, which no policy may (D18).
    """

    schedule: tuple[float, ...] = ()

    def posterior(self, view):
        rho = self.schedule[view.task]
        return 1e4 * rho, 1e4 * (1 - rho)


def run(job):
    """One arm on one development stream."""
    q, v, scenario, seed, arm, start = job
    assert seed in driver.DEVELOPMENT_SEEDS
    config = driver.RunConfig()
    settings = driver.settings_for((q, v), config)
    frozen = driver.reused_choices(MANIFEST, [(q, v)], config)[(q, v)]
    belief = driver.c7_belief(frozen, config)
    if start is not None:
        strength = belief.alpha0 + belief.beta0
        belief = BetaBelief.from_mean(start, strength, belief.window)
    if arm == "known":
        belief = KnownReliability(1, 1, None, belief.floor, scenario.schedule)
    plan_seed = 406_000_000 + TEST * 1_000_000 + scenario.index * 1000 + seed
    mode, every = ARMS[arm]
    planner = RolloutPlanner(
        belief,
        driver.future_graph_bank(settings, plan_seed),
        plan_seed,
        config.rollout,
        audit_mode=mode,
        fixed=FixedAuditSchedule(frozen.audits, every),
        rule=settings.rule,
    )
    method = Baseline(arm, belief, None)
    return driver.run_stream(
        method, scenario, settings, TEST, seed, controller=planner
    ).rows


def summarize(tasks):
    """Print each arm's means and the paired differences between arms."""
    columns = ["cost", "success", "timed_out", "n_queries", "n_audits", "abs_error"]
    print(tasks.groupby("method")[columns].mean().round(3).to_string())
    pooled = per_seed(tasks.assign(scenario="pooled"), "cost")
    arms = sorted(tasks["method"].unique())
    for left in arms:
        for right in arms:
            if left < right:
                r = paired_cluster_bootstrap(pooled, left, right, "cost")
                print(
                    f"{left} - {right}: {r['mean_diff']:+.2f} "
                    f"[{r['low']:+.2f}, {r['high']:+.2f}]"
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--q", type=float, default=0.32)
    parser.add_argument("--v", type=float, default=0.32)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--arms", nargs="+", choices=ARMS, default=list(ARMS)[:4])
    parser.add_argument("--start", type=float, help="belief mean at the start")
    parser.add_argument("--compare", nargs="*", type=Path, default=[])
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    assert json.loads(MANIFEST.read_text())["mode"] == "final"
    jobs = [
        (args.q, args.v, scenario, seed, arm, args.start)
        for seed in range(args.seeds)
        for scenario in driver.SCENARIOS
        for arm in args.arms
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [row for stream in pool.map(run, jobs) for row in stream]
    tasks = pd.DataFrame(rows).assign(q=args.q, v=args.v)
    summary = [
        "cost",
        "success",
        "timed_out",
        "failed_executions",
        "n_queries",
        "n_audits",
        "audit_cost",
        "abs_error",
    ]
    streams = (
        tasks.groupby(["q", "v", "scenario", "method", "master_seed"])[summary]
        .mean()
        .reset_index()
    )
    streams.to_csv(args.output, index=False)
    summarize(streams)
    for path in args.compare:
        old = pd.read_csv(path)
        same = (old["q"] == args.q) & (old["v"] == args.v)
        same &= old["master_seed"] < args.seeds
        print(f"\nWith {path}:")
        summarize(pd.concat([streams, old[same]]))


if __name__ == "__main__":
    main()
