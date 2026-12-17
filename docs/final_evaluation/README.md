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
uses the defaults chosen on development data before the test (D40): a
one-task horizon, 16 samples, eight simulated decisions per task, three query
candidates, and prior strength 2 with B2's tuned prior mean and window. Both C7 arms use the same planner and belief;
the fixed arm uses the development-tuned schedule. Controlled variants share
one collector's audits. The independent bootstrap unit is the master seed.

Run from the repository root:

```sh
PYTHONPATH=src python -m experiments.final_evaluation --smoke --workers 2 --output /tmp/robotics-step05-smoke
PYTHONPATH=src python -m experiments.final_evaluation --final --workers 8 --output experiments/results/final-step05
```

Use a fresh output directory. The driver writes `manifest.json` before test
jobs, appends `tasks.csv` and `label_counts.csv` as paired streams complete,
then writes `comparisons.csv`, `summary.csv` and `labels.csv`. The small smoke
run uses only development data; the hypothesis tests need completed held-out
outputs.

`comparisons.csv` has one row per contrast, price setting, scenario and
metric. Contrasts over all tasks (C1–C3 and C7–C9) also get a row with
scenario `pooled`. That row pairs each master seed's mean over every task
of the six scenarios, which is the mean of its six scenario means, with the
same cluster bootstrap. C4–C6 use only the tasks after a change, so they
have no pooled row (D43). Besides cost and success, C1 has the metric
`non_audit_cost` (cost minus audit cost). B0 never audits, so it is what B1
costs beyond its audit spend, H1's second condition.

**Label gap (TASKS.md, F1).** `label_counts.csv` has, per run, method, master
seed and reliability level, the number of answers, how many were right, how
many were audited and how many of those were right (`protocol.label_selection`).
`labels.csv` pools the seeds and adds `accuracy_all`, `accuracy_audited` and
`label_gap` (audited minus all) per price setting, scenario, run, method and
reliability level. Methods that do not audit, and every method in a
controlled run, have no audited accuracy; the collector's row is the
controlled runs' label gap.

**Development runs.** `--development` runs the same pipeline on the
development streams of D31 (test split, master seeds 0–19). Its options are
for development checks only; `--final` refuses them:

| Option | Use |
|---|---|
| `--seeds N` | the first N development seeds |
| `--timeout-penalty 5` / `20` | timeout sensitivity (D17; TASKS.md, A1) |
| `--rule balanced-2` | C10: C1 and C4 under Workload-Aware (A2) |
| `--regimes Q:V ...`, `--scenarios INDEX ...` | a subset of the grid |
| `--b3-arms ARM ...` | B3 arms to run (`adaptive fixed windowed stationary mean audit-only`; none for B0–B2 only) |
| `--rollout-tasks`, `--rollout-samples`, `--b3-prior-strength` | horizon and prior tests (I6) |
| `--choices-from manifest.json` | reuse the B0–B2 tuning of an earlier run with the same settings |

Tuning runs every tuning stream as its own job, so all workers share it; the
choices do not depend on the number of workers. On the four price settings
at λ_T = 10 it reproduces the choices in `results/manifest.json` exactly.

The driver cannot resume a stopped run. A long run should therefore be
started so that it outlives the terminal or tool that launched it, for
example with `nohup` or as a detached process.

Summary files of the development runs since D39 are in `development/`, one
folder per run (`manifest.json`, `comparisons.csv`, `summary.csv`,
`labels.csv`; the large `tasks.csv` stays in `experiments/results/`):

| Folder | Run | Decision |
|---|---|---|
| `main-b3repair` | repaired B3, full grid, seeds 0–9 | D39 (gate) |
| `sweep-h{1,2,4}-s{2,10}` | horizon × B3 prior strength, C7 arms, q = 0.16, seeds 0–4 | D40 |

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
