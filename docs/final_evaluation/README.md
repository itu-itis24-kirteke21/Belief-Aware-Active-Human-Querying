# Roadmap 05 · Held-out evaluation

> **Reclassified (D31, 2026-12-05).** The run in `results/` used split 1,
> master seeds 0-19. It is now development data. The final evaluation will
> use split 1, master seeds 20-39, once, after the settings are frozen.
> The driver runs seeds 20-39 since D33. It refuses `--final` unless HEAD is
> committed and pushed, so that the manifest names a commit teammates can
> check out; the earlier run recorded a local commit (`a3c5aac`) that is not
> in the repository.

The evaluator runs the D29 grid: four query/audit price combinations, six
reliability scenarios and 20 paired master seeds with 60 tasks per stream,
one stream per cell: 480 paired streams.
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
data; the hypothesis tests need completed held-out outputs.

**Compute.** The run in `results/` is the same grid, so its process CPU time
(`cpu_s`, summed over tasks) measures what the final test needs:

| Arms | CPU-hours | s per task |
|---|---|---|
| B3 adaptive / fixed (C7, end-to-end) | 11.8 / 8.7 | 1.47 / 1.09 |
| B3 windowed, stationary, mean (controlled) | 6.4, 6.2, 6.5 | about 0.8 |
| All non-planner methods | 2.7 | – |
| **Total** | **42.2** | |

That is about 5–6 hours on 8 workers. An earlier projection of 7–8
CPU-hours for C7 used 10-module pilot rates (0.49–0.54 s per task, two
scenarios); on the full grid C7 took 20.5 CPU-hours.
