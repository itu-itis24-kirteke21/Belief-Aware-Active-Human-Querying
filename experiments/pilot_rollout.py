"""Development-only rollout pilot for the C6-C9 integration and CPU budget.

With --audit-only it pilots the fallback (D38) instead: C7 compares B3
deciding only when to audit with B2, the same rule and belief on a fixed
schedule.
"""

import json
import subprocess
from argparse import ArgumentParser, Namespace
from dataclasses import asdict, replace
from functools import partial
from time import perf_counter

import numpy as np
import pandas as pd

from experiments.baselines import (
    Baseline,
    BetaBelief,
    FixedAuditSchedule,
    FixedBelief,
    ReplayedAudits,
)
from experiments.protocol import (
    DEVELOPMENT,
    PROJECT_SEED,
    StreamSettings,
    abrupt,
    collect_audits,
    paired_cluster_bootstrap,
    per_seed,
    run_stream,
    stationary,
)
from experiments.rollout import AuditMode, RolloutPlanner, RolloutSettings
from experiments.rollout_state import Action, GraphView, PlanningView
from experiments.task_runner import make_task_graph
from modular_query.modules import StateModule


def future_graph_bank(
    settings: StreamSettings, seed: int, size: int = 16
) -> tuple[GraphView, ...]:
    """Generate independent synthetic tasks with the source topology generator."""
    bank = []
    for child in np.random.SeedSequence([PROJECT_SEED, seed, 47]).spawn(size):
        graph = make_task_graph(
            np.random.default_rng(child),
            num_modules=settings.num_modules,
            num_failures=settings.num_failures,
            module_confidences=settings.module_confidences,
            query_cost=settings.query_cost,
        )
        assert isinstance(graph.root, StateModule)
        graph.root.set_state(True)
        bank.append(GraphView.observe(graph))
    return tuple(bank)


def replayed_plan(
    planner: RolloutPlanner, replay: ReplayedAudits, view: PlanningView
) -> Action:
    """Plan with the collector's replayed audits in place of the method's own."""
    stream = replace(replay.view(view.stream), can_audit=False)
    return planner(replace(view, stream=stream))


def run_pilot(args: Namespace) -> dict:
    """Run the pilot on development seeds and return its record."""
    settings = StreamSettings(
        num_modules=args.nodes,
        num_failures=min(args.failures, args.nodes - 1),
        query_cost=args.query_cost,
        audit_cost=args.audit_cost,
    )
    config = RolloutSettings(args.samples, args.lookahead, args.rollout_steps)
    fixed = FixedAuditSchedule(1)
    belief = BetaBelief.from_mean(0.9, args.prior_strength, window=args.window)
    collector = Baseline("collector", FixedBelief(0.9), fixed)
    scenarios = (
        stationary(0, "stationary 0.9", 0.9, args.tasks),
        abrupt(4, "drop 0.9-0.6", 0.9, 0.6, args.tasks // 2, args.tasks),
    )
    rows = []
    collector_costs: list[float] = []
    start = perf_counter()
    for scenario in scenarios:
        for seed in range(10, 10 + args.seeds):
            rng = np.random.default_rng([PROJECT_SEED, DEVELOPMENT, seed, 48])
            plan_seed = int(rng.integers(2**32))
            bank = future_graph_bank(settings, plan_seed)
            planner = RolloutPlanner(
                belief, bank, plan_seed, config, fixed=fixed, rule=settings.rule
            )
            if args.audit_only:
                rows.extend(
                    run_stream(
                        Baseline("audit-only", belief, None),
                        scenario,
                        settings,
                        DEVELOPMENT,
                        seed,
                        audit_planner=replace(
                            planner, audit_mode="audit-only"
                        ).wants_audit,
                    ).rows
                )
                rows.extend(
                    run_stream(
                        Baseline("B2", belief, fixed),
                        scenario,
                        settings,
                        DEVELOPMENT,
                        seed,
                    ).rows
                )
                continue
            modes: tuple[AuditMode, ...] = ("adaptive", "fixed")
            for mode in modes:
                run = run_stream(
                    Baseline(mode, belief, None),
                    scenario,
                    settings,
                    DEVELOPMENT,
                    seed,
                    controller=replace(planner, audit_mode=mode),
                )
                rows.extend(run.rows)
            if not args.contrasts:
                continue
            replay, acquisition = collect_audits(
                collector, scenario, settings, DEVELOPMENT, seed
            )
            collector_costs.extend(row["audit_cost"] for row in acquisition.rows)
            rows.extend(
                run_stream(
                    Baseline("controlled-plugin", belief, None),
                    scenario,
                    settings,
                    DEVELOPMENT,
                    seed,
                    replay=replay,
                ).rows
            )
            for tag, local_belief, local_config in (
                ("controlled-rollout", belief, config),
                ("controlled-stationary", replace(belief, window=None), config),
                ("controlled-mean", belief, replace(config, belief_mode="mean")),
            ):
                no_audit = replace(
                    planner, belief=local_belief, config=local_config, audit_mode="none"
                )
                run = run_stream(
                    Baseline(tag, local_belief, None),
                    scenario,
                    settings,
                    DEVELOPMENT,
                    seed,
                    replay=replay,
                    controller=partial(replayed_plan, no_audit, replay),
                )
                rows.extend(run.rows)

    data = pd.DataFrame(rows)
    comparisons = [
        ("C7", "audit-only", "B2") if args.audit_only else ("C7", "adaptive", "fixed")
    ]
    if args.contrasts:
        comparisons += [
            ("C6", "controlled-rollout", "controlled-stationary"),
            ("C8", "controlled-rollout", "controlled-plugin"),
            ("C9", "controlled-rollout", "controlled-mean"),
        ]
    results = {}
    for scenario in scenarios:
        subset = data[data["scenario"] == scenario.name]
        summaries = {}
        for method, group in subset.groupby("method"):
            summaries[method] = {
                metric: float(group[metric].mean())
                for metric in (
                    "cost",
                    "success",
                    "n_queries",
                    "n_audits",
                    "failed_executions",
                    "timed_out",
                    "cpu_s",
                )
            }
            summaries[method]["cpu_p95_s"] = float(group["cpu_s"].quantile(0.95))
        contrasts = {}
        for name, left, right in comparisons:
            scope = (
                list(range(args.tasks // 2, args.tasks))
                if name == "C6" and scenario.index
                else None
            )
            contrasts[name] = {
                metric: paired_cluster_bootstrap(
                    per_seed(subset, metric, tasks=scope), left, right, metric
                )
                for metric in ("cost", "success")
            }
        results[scenario.name] = {"methods": summaries, "contrasts": contrasts}

    def git(*command: str) -> str:
        return subprocess.check_output(["git", *command], text=True).strip()

    return {
        "base_project_commit": "5b57938ed047678e90829e11a5f9af64dc1d0503",
        "checkout_commit": git("rev-parse", "HEAD"),
        "checkout_has_changes": bool(
            git("status", "--porcelain", "--untracked-files=no")
        ),
        "split": "development",
        "b3": "audit-only" if args.audit_only else "full",
        "master_seeds": list(range(10, 10 + args.seeds)),
        "settings": asdict(settings),
        "rollout": asdict(config),
        "belief": asdict(belief),
        "collector_mean_audit_cost": (
            float(np.mean(collector_costs)) if collector_costs else None
        ),
        "tasks": args.tasks,
        "change_before_task": args.tasks // 2,
        "wall_s": perf_counter() - start,
        "results": results,
    }


def main() -> None:
    """Parse the command line and print the pilot record as JSON."""
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--nodes", type=int, default=5)
    parser.add_argument("--failures", type=int, default=2)
    parser.add_argument("--tasks", type=int, default=12)
    parser.add_argument("--seeds", type=int, default=3)
    parser.add_argument("--samples", type=int, default=16)
    parser.add_argument("--lookahead", type=int, default=2)
    parser.add_argument("--rollout-steps", type=int, default=8)
    parser.add_argument("--prior-strength", type=float, default=10)
    parser.add_argument("--window", type=int, default=5)
    parser.add_argument("--query-cost", type=float, default=0.16)
    parser.add_argument("--audit-cost", type=float, default=0.08)
    parser.add_argument(
        "--contrasts", action="store_true", help="Also run controlled C6, C8 and C9."
    )
    parser.add_argument(
        "--audit-only",
        action="store_true",
        help="Pilot the fallback (D38): C7 is B3 deciding only audits vs B2.",
    )
    args = parser.parse_args()
    if args.audit_only and args.contrasts:
        parser.error("The fallback evaluates only C7; drop --contrasts.")
    if (
        min(args.tasks, args.seeds, args.nodes) < 2
        or args.nodes > 10
        or min(
            args.samples, args.lookahead, args.rollout_steps, args.failures, args.window
        )
        < 1
        or min(args.query_cost, args.audit_cost, args.prior_strength) <= 0
    ):
        parser.error(
            "Use 2–10 nodes, at least two seeds and tasks, and positive rollout"
            " budgets and costs."
        )
    print(json.dumps(run_pilot(args), indent=2))


if __name__ == "__main__":
    main()
