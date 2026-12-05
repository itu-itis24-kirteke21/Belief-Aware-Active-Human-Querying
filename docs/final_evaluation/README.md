# Roadmap 05 · Held-out evaluation

> **Reclassified (D31, 2026-12-05).** The run in `results/` used split 1,
> master seeds 0-19. It is now development data. The final evaluation will
> use split 1, master seeds 20-39, once, after the settings are frozen.
> The driver below still runs seeds 0-19 and must be changed first.

The evaluator runs the D29 grid: four query/audit price combinations, six
reliability scenarios and 20 paired master seeds with 60 tasks per stream.
The required graphs are source all-AND DAGs with 10 nodes and three failing
modules. It measures C1–C9, keeping the H3 timing contrast (C7) distinct from
matched-label planning (C8) and posterior uncertainty (C9). The Workload-Aware
control, alternate timeout penalties and additional graph families are
supplementary experiments outside this run.

The driver tunes B0–B2 per cost regime on development seeds 0–9. The test jobs
are created only after those choices and settings have been written to the
manifest. B0 at 1.0 remains a valid fixed comparator. If it wins tuning, the
Bayesian prior mean is 0.99 to keep both Beta parameters positive. Final B3
uses the documented two-task, 16-sample, eight-step, three-query defaults
selected before test results. Both C7 arms use the same planner and belief;
the fixed arm uses the development-tuned schedule. Controlled variants share
one collector's audits. The independent bootstrap unit is the master seed.

Run from the repository root:

```sh
PYTHONPATH=src python -m experiments.final_evaluation --smoke --workers 2 --output /tmp/robotics-step05-smoke
PYTHONPATH=src python -m experiments.final_evaluation --final --workers 8 --output experiments/results/final-step05
```

Use a fresh output directory. The driver writes `manifest.json` before test
jobs, appends `tasks.csv` as paired streams complete, then writes
`comparisons.csv` and `summary.csv`. The small smoke run uses only development
data; the hypothesis tests need completed held-out outputs. The complete C7
grid was projected at about 7–8 CPU-hours; C6, C8 and C9 add planner runs.
