# Reproduction of Fig. 11 (Appendix F.6, expert confidence)

Roadmap step 01, first half: reproduce the reference result with the original
code before changing anything. Run on 2026-12-03.

## What was run

| Item | Value |
|---|---|
| Code | `feature/noisy-experts` at `f787f44` (the `main` branch has no expert noise) |
| Command | `python -m experiments.reproduce_f6` from the repository root |
| Settings | noisy-expert configuration of `experiments/run_experiment.py`: 3 failures, all-AND graphs, module confidences (1.0, 0.1), query cost 0.32, no query-cost noise, 100 trials, expert confidence 1.0 / 0.8 / 0.6 / 0.4, all five querying algorithms |
| Figure settings | as `experiments/plot_appendix_ivs.py`: graph size 10; top row fixes Query-Until-Confident-Workload-Aware, bottom row fixes GraphQuery; medians, mean for Task Cost |
| Runtime | about 65 s on 8 CPU cores |

Outputs: `fig11_values.csv` (every plotted point), `fig11_reproduced.png/.pdf`.

### Differences from the original run

- **Graph sizes 5 and 10 only** (original: 5 to 100). Fig. 11 uses size 10.
  Graphs come from one random stream in size order, so running size 5 first
  gives the same size-10 graphs as the full configuration.
- **Figure drawn without pandas.** Windows Smart App Control blocked the pandas
  binaries on the machine used, so `reproduce_f6.py` builds the table and figure
  with numpy and matplotlib. Where pandas loads, it also produces the original
  `plot_appendix_ivs` figure.
- MIP is disabled, as in the original configuration.

## Acceptance criteria (agreed before running)

- Query Cost, Total Failed Attempts, Task Cost and Total Timesteps show the same
  trends and jump points as the paper, with values equal within the precision
  the plot can be read.
- Computation Time depends on hardware and is compared by ordering only.
- An exact match is not required: NumPy does not guarantee identical random
  streams across versions, and the authors' NumPy version is unknown.
- Mismatches are recorded, not tuned away.

## Result

**Accepted.** All 160 non-timing values (40 plotted points x 4 metrics) equal
the paper's plotted values. Values below are for expert confidence
1.0 / 0.8 / 0.6 / 0.4 and are the same in the paper and in this run.

Top row, querying algorithm Query-Until-Confident-Workload-Aware:

| Module selector | Query cost | Failed attempts | Task cost | Timesteps |
|---|---|---|---|---|
| Never Query | 0 / 0 / 0 / 0 | 20 / 20 / 20 / 20 | 1 / 1 / 1 / 1 | 20 / 20 / 20 / 20 |
| Graph Query | 0.96 / 0.96 / 0.32 / 0 | 0 / 0 / 19 / 20 | 0 / 0 / 1 / 1 | 4 / 4 / 20 / 20 |
| Brute Force | 0.96 / 0.96 / 0.96 / 0 | 0 / 0 / 17 / 20 | 0 / 0 / 1 / 1 | 4 / 4 / 20 / 20 |
| Binary Tree Query | 0.32 / 0.32 / 0.32 / 0 | 19 / 19 / 19 / 20 | 0.98 / 0.98 / 0.60 / 1 | 20 / 20 / 20 / 20 |
| Confidence Query | 0.96 / 0.96 / 0.96 / 0 | 0 / 0 / 17 / 20 | 0 / 0 / 1 / 1 | 4 / 4 / 20 / 20 |
| Topo Query | 0 / 0 / 0 / 0 | 20 / 20 / 20 / 20 | 0.98 / 0.98 / 1 / 1 | 20 / 20 / 20 / 20 |

Bottom row, module selector GraphQuery:

| Querying algorithm | Query cost | Failed attempts | Task cost | Timesteps |
|---|---|---|---|---|
| Execute-First | 0.96 / 0.96 / 3.2 / 3.2 | 3 / 3 / 10 / 10 | 0 / 0 / 1 / 1 | 7 / 7 / 20 / 20 |
| Query-Then-Execute | 0.96 / 0.96 / 3.2 / 3.2 | 2 / 2 / 10 / 10 | 0 / 0 / 1 / 1 | 6 / 6 / 20 / 20 |
| Query-Until-Confident | 0.96 / 0.96 / 6.4 / 6.4 | 0 / 0 / 0 / 0 | 0 / 0 / 1 / 1 | 4 / 4 / 20 / 20 |
| Query-Until-Confident-Workload-Aware | 0.96 / 0.96 / 0.32 / 0 | 0 / 0 / 19 / 20 | 0 / 0 / 1 / 1 | 4 / 4 / 20 / 20 |
| Query-For-All | 6.4 / 6.4 / 6.4 / 6.4 | 0 / 0 / 0 / 0 | 1 / 1 / 1 / 1 | 20 / 20 / 20 / 20 |

**Computation time: ordering partly matches.** Times are 2 to 6 times higher
than in the paper. GraphQuery is the slowest selector, Query-For-All the slowest
and Execute-First the fastest querying algorithm, as in the paper. At expert
confidence 1.0 and 0.8, Query-Then-Execute and Query-Until-Confident are slower
than Workload-Aware here but faster in the paper. These are wall-clock times
measured while four configurations ran in parallel.

## Observations from the code

These are facts about the released code. Their effect on results has not been
measured yet.

1. **One parameter is both the truth and the assumption.**
   `expert_query_confidence` sets the probability that an expert answer is
   correct (`src/modular_query/module_graph.py:199`) and the confidence that
   policies give to answers (`module_graph.py:209`, `module_graph.py:227`,
   `src/modular_query/modular_policy.py:125`). F.6 therefore never evaluates a
   policy whose fixed expert confidence is wrong.
2. **All trials share one expert-noise sequence.** The expert random generator
   is reset to `default_rng(seed)` with `seed = 0` for every trial and strategy
   (`experiments/run_experiment.py:146`, `:387`). Its first draws are 0.637,
   0.270, 0.041 and 0.017, so at expert confidence 0.8 the first four answers are
   correct in every trial. This is consistent with 0.8 giving the same results
   as 1.0 above. Redrawing the noise per trial is part of the pilot.
3. **Workload-Aware decisions are threshold-based.** In this configuration
   (module confidences 1.0 / 0.1, query cost 0.32) with GraphQuery, an assumed
   confidence of at least 0.68 queries every failed module, 0.42 to 0.68 queries
   once and stops, and below 0.42 never queries. This was predicted from the code
   before running and matches the query costs 0.96 / 0.96 / 0.32 / 0 above.

## Next (roadmap step 01, second half)

Separate the true reliability from the assumed confidence, redraw expert noise
per trial, then run the fixed-confidence pilot: correct, optimistic and
pessimistic B0 under constant reliability, then a mid-stream change.
