"""B1 against B0 when both start from the same, possibly wrong, value (exploratory).

Development streams only (test split, master seeds 0-9, D31); the final test
seeds are never read. B0 keeps the start value for the whole stream. B1 starts
its belief there and audits once at each task's start, as in the final test
(prior strength 10). A weaker start (strength 2) is run as well.

B0 and B1 do not look at the audit price, so one run gives the cost at both
audit prices; `price_changes_nothing` checks this on one stream.

Run from the repository root of the `project` branch (about 40 CPU-minutes):
    PYTHONPATH=src:. python report/ieee/wrong_start_check.py OUT.csv --workers 4
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import pandas as pd

import experiments.final_evaluation as driver
from experiments.baselines import FixedAuditSchedule, b0, b1
from experiments.protocol import TEST, paired_cluster_bootstrap, per_seed

STARTS = (0.6, 0.7, 0.8, 0.9)
QUERY_COSTS = (0.16, 0.32)
AUDIT_COSTS = (0.08, 0.32)
# method -> B1's prior strength; None is B0
METHODS = {"B0": None, "B1": 10, "B1-weak": 2}
AUDITS = FixedAuditSchedule(1)


def run(job):
    """One method on one development stream."""
    q, v, start, name, scenario, seed = job
    assert seed in driver.DEVELOPMENT_SEEDS
    settings = driver.settings_for((q, v), driver.RunConfig())
    strength = METHODS[name]
    method = b0(start) if strength is None else b1(start, strength, AUDITS)
    rows = driver.run_stream(method, scenario, settings, TEST, seed).rows
    return [{**row, "method": name, "start": start, "q": q} for row in rows]


def price_changes_nothing():
    """Check that B1 acts the same at both audit prices."""
    acts = ["n_queries", "n_audits", "failed_executions", "timed_out", "success"]
    cheap, dear = (
        pd.DataFrame(run((0.32, v, 0.6, "B1", driver.SCENARIOS[4], 0)))
        for v in AUDIT_COSTS
    )
    assert cheap[acts].equals(dear[acts])


def summarize(seeds):
    """Print the mean costs and B1 - B0 for each start and price setting."""
    columns = ["n_queries", "n_audits", "timed_out", "success", "abs_error"]
    print(seeds.groupby(["q", "start", "method"])[columns].mean().round(2).to_string())
    for q, v, start in product(QUERY_COSTS, AUDIT_COSTS, STARTS):
        part = seeds[(seeds["q"] == q) & (seeds["start"] == start)]
        part = part.assign(
            cost=part["cost_without_audits"] + v * part["n_audits"],
            scenario="pooled",
        )
        pooled = per_seed(part, "cost")
        costs = part.groupby("method")["cost"].mean()
        line = f"q={q} v={v} start={start}: B0 {costs['B0']:.2f}"
        for name in ("B1", "B1-weak"):
            r = paired_cluster_bootstrap(pooled, name, "B0", "cost")
            line += (
                f" | {name} {costs[name]:.2f}, "
                f"{r['mean_diff']:+.2f} [{r['low']:+.2f}, {r['high']:+.2f}]"
            )
        print(line)


def main():
    """Run the check, write the per-seed means and print the summary."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    price_changes_nothing()
    v = AUDIT_COSTS[0]
    jobs = [
        (q, v, start, name, scenario, seed)
        for seed, scenario, q, start, name in product(
            range(args.seeds), driver.SCENARIOS, QUERY_COSTS, STARTS, METHODS
        )
    ]
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [row for stream in pool.map(run, jobs) for row in stream]
    tasks = pd.DataFrame(rows)
    tasks["cost_without_audits"] = tasks["cost"] - v * tasks["n_audits"]
    summary = [
        "cost_without_audits",
        "n_audits",
        "n_queries",
        "failed_executions",
        "timed_out",
        "success",
        "abs_error",
    ]
    keys = ["q", "start", "scenario", "method", "master_seed"]
    seeds = tasks.groupby(keys)[summary].mean().reset_index()
    seeds.to_csv(args.output, index=False)
    summarize(seeds)


if __name__ == "__main__":
    main()
