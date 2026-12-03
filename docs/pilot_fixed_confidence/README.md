# Pilot: does a fixed expert confidence change B0's decisions?

Roadmap step 01, second half. Code: `experiments/pilot_fixed_confidence.py`,
run with `python -m experiments.pilot_fixed_confidence` from the repository root.

## Question

B0 recovers with a fixed expert confidence: every expert answer is trusted at
the same assumed value. When the expert's true accuracy differs from that
value, do B0's decisions and costs change, and under which conditions? The
answer decides which conditions the main H1 experiment must contain.

## Design

| Item | Choice |
|---|---|
| B0 | GraphQuery module selector (workload epsilon 1.0, as in the paper's runs) with a fixed assumed confidence |
| Querying algorithms | Query-Until-Confident-Workload-Aware (main; Fig. 11 top row) and Query-Until-Confident |
| Tasks | 10-module all-AND graphs with 3 failing modules, as in F.6; at most 20 decision steps per task |
| Cost | 1 per failed execution plus the query costs paid (the repository's accounting) |
| True accuracy | ModuleGraph.expert_true_accuracy, hidden from the policy |
| Expert noise | drawn per task; shared across the compared conditions of the same task |

Cost, horizon and graph family are temporary choices. Roadmap step 02 fixes
the simulator rules; the pilot only needs them to be the same for every
condition.

### Part A: F.6 with redrawn noise

The Fig. 11 graphs (same seeds as the reproduction) run twice for each of the
five querying algorithms with GraphQuery: with one expert-noise sequence for
all trials, as in the released code, and with noise redrawn per trial.

### Part B: constant accuracy

For every combination of true accuracy (1.0 to 0.4) and assumed confidence
(1.0 to 0.3), on the same 100 tasks: query cost per module 0.08, 0.16, 0.32,
0.64 and module confidences 1.0/0.1 (F.6) or 0.8/0.3. Assumed = true is the
"correct" B0; assumed > true is optimistic, assumed < true pessimistic.

Reported per cell: success rate, queries, cost per task, the share of tasks
whose decision sequence differs from the correct B0 on the same task, and the
cost difference to the correct B0 (paired by task, 95% bootstrap interval).

### Part C: accuracy changes mid-stream

100 streams of 60 tasks (Workload-Aware, query cost 0.32, module confidences
1.0/0.1). True accuracy changes at task 31: 0.9 to 0.6 (degradation) and
0.6 to 0.9 (improvement). B0 keeps the confidence that was correct before the
change. The reference policy switches to the new true value at the change; it
uses hidden information and is not a candidate method.

## Predictions

Derived from the code before the full run (a 5-task smoke test had been run
to check the script). They concern Workload-Aware with module confidences
1.0/0.1 and query cost q; the other settings are exploratory.

1. **Three bands of assumed confidence c.** Workload-Aware queries a module
   only if `c - module confidence >= q`; GraphQuery proposes re-querying an
   answered module when `1 - c > q`, and Workload-Aware then refuses (gain 0)
   and stops. So:
   - `c < q + 0.1`: no queries;
   - `q + 0.1 <= c < 1 - q`: one query, then stop;
   - `c >= max(q + 0.1, 1 - q)`: one query per failing module (3).

   For q = 0.32 the edges are 0.42 and 0.68; for q = 0.08 they are 0.18 and 0.92.
2. **Decisions depend on the band only, not on the true accuracy.** The
   decision sequence differs from the correct B0 exactly when c and the true
   accuracy fall in different bands.
3. **Success.** In the three-query band, success is close to accuracy^3 (a
   wrong answer is never re-queried). In the other bands it is near 0.
4. **Optimism is cheap, pessimism is expensive.** Within a band the cost is
   the same. Assuming too low a confidence can move B0 into a band with fewer
   queries and near-certain failure (cost about 19-20 instead of about
   3q + 17(1 - accuracy^3)). When the true accuracy lies below the three-query
   band, an optimistic c is cheaper than the correct one: with q = 0.32 and
   accuracy 0.6, about 14.3 instead of 19.3.
5. **Streams.** Degradation 0.9 to 0.6: keeping 0.9 stays in the three-query
   band (success about 0.22 after the change); switching to 0.6 stops after
   one query (success near 0), so switching costs more. Improvement 0.6 to 0.9:
   keeping 0.6 fails almost always; switching gives success about 0.73.
6. **Part A.** With noise redrawn per trial, expert confidence 0.8 no longer
   matches 1.0: Workload-Aware success falls to about 0.8^3 = 0.51.

## Results

Full run on 2026-12-03: 4,000 + 89,600 + 24,000 tasks, about 9 minutes on 8
cores. Tables: `f6_noise_check.csv`, `grid_summary.csv`, `stream_by_phase.csv`,
`stream_by_task.csv`. Per-task rows are in
`experiments/results/pilot_fixed_confidence/` (not tracked; rerun the script).

### Predictions checked

| # | Prediction | Result |
|---|---|---|
| 1 | Three bands with edges q + 0.1 and 1 - q | Confirmed for all four query costs: 0, 1 or 3 queries per task, exactly at the predicted edges. |
| 2 | Decisions depend on the band only | Confirmed: in all 224 cells the share of tasks with changed decisions is exactly 0 or 1. |
| 3 | Success about accuracy^3 in the three-query band, near 0 elsewhere | Partly. 0.74 / 0.52 / 0.32 at accuracy 0.9 / 0.8 / 0.7 (predicted 0.73 / 0.51 / 0.34), but 0.21 at 0.4 (predicted 0.06). One-query band 0.02, no-query band 0. See "Wrong answers can cancel" below. |
| 4 | Optimism cheap, pessimism expensive; optimism can beat the correct value | Confirmed. q = 0.32, accuracy 0.6: correct B0 costs 18.94, assumed 1.0 costs 13.37 (predicted 19.3 and 14.3); difference -5.57 [-6.97, -4.17]. |
| 5 | Streams: switching hurts after degradation, helps after improvement | Confirmed in direction. Degradation, after the change: keeping 0.9 succeeds in 0.33 of tasks at 12.30 per task, switching in 0.007 at 19.19 (predicted 0.22 / 14.3 and 0 / 19.3). Improvement: keeping 0.6 gives 0.010 / 19.14, switching 0.74 / 5.32 (predicted 0 / 19.3 and 0.73 / 5.6). |
| 6 | F.6 at 0.8 with redrawn noise: Workload-Aware success about 0.51 | Direction confirmed, value higher: 0.66 instead of 1.0. |

### Wrong answers can cancel

The expert answers about a module given the inputs the module currently
receives, and a wrong answer is the flipped value. A wrong answer on a module
downstream of another wrongly answered module can therefore restore the correct
action. With every answer wrong (accuracy 0) and assumed confidence 1.0,
Workload-Aware still succeeds in 24 of the same 100 tasks (q = 0.32). This sets
the floor of about 0.21 in the three-query band. Whether the expert should
answer about the module's local inputs or about the true state is a simulator
rule for roadmap step 02. The rule matters for H1 because it makes a low
expert accuracy cheaper than it would otherwise be.

### Part A: shared noise hides the expert's accuracy in Fig. 11

Success rate at expert confidence 0.8 (100 F.6 graphs, GraphQuery):

| Querying algorithm | Shared noise (released code) | Redrawn per trial |
|---|---|---|
| Execute-First | 1.00 | 0.85 |
| Query-Then-Execute | 1.00 | 0.85 |
| Query-Until-Confident | 1.00 | 0.89 |
| Query-Until-Confident-Workload-Aware | 1.00 | 0.66 |
| Query-For-All | 0.00 | 0.00 |

At 1.0, 0.6 and 0.4 nothing changes. The medians of query cost, failed attempts
and timesteps are the same under both noise schemes. Of Fig. 11's panels, only
task cost (1 - success rate) changes, and only at 0.8. With 100 trials the 95%
interval on a success rate is about ±0.1; the grid's own 0.8/0.8 cell, on
different graphs, gave 0.52.

### Part B: where a fixed confidence changes decisions

![Cost difference to the correct B0](regret_modules_1p0_0p1.png)

`regret_*` shows the cost per task minus that of the correct B0 on the same
tasks; `decision_change_*` shows the share of tasks with different decisions.
Each figure has one row per querying algorithm and one column per query cost;
`f6_setting_by_assumed_confidence.png` shows the F.6 setting in detail.

**Workload-Aware.** With module confidences 1.0/0.1, decisions change only when
the assumed confidence and the true accuracy fall in different bands (13, 22, 34
and 27 of 49 mismatched cells for q = 0.08 / 0.16 / 0.32 / 0.64). When they do,
the cost difference is large: no changed cell differs by less than 1 per task. Assuming too
high a confidence never costs more than the correct value, in both module
settings. Assuming too low a confidence costs up to 19 more per task. Assumed
confidence 1.0 has the lowest cost in every setting. When the true accuracy lies
below the three-query band, the correct value is significantly worse than 1.0,
by 4.7 to 14.0 per task (q = 0.08: accuracy up to 0.9; q = 0.32: up to 0.6).

**Query-Until-Confident.** Below a threshold of assumed confidence, this
algorithm never executes. It keeps querying, asking again about modules it has
already asked about, until the 20-step limit. With module confidences 1.0/0.1
the threshold is assumed confidence 0.9 or lower at q = 0.08, 0.8 or lower at
q = 0.16, and 0.7 or lower at q = 0.32 and 0.64. With module confidences 0.8/0.3,
every value below 1.0 loops. Each such task fails and costs 20q, whatever the
true accuracy. With the correct value, Query-Until-Confident never executes in
43 of the 48 conditions with accuracy below 1. Its mean success there is 0.22,
against 0.69 for the best fixed value.

*Correction.* An earlier version of this section concluded that the correct
value is a good default for Query-Until-Confident, because no other fixed value
was much cheaper. That was wrong. It compared cost only, and the repository's
accounting charges nothing for an unfinished task beyond its queries, so never
executing looks cheap. Example (q = 0.32, accuracy 0.6): the correct value costs
6.40 per task with success 0; assuming 0.9 costs 6.37 with success 0.61.

**Common cause.** Both algorithms fail for the same reason. When an answer is
not certain, GraphQuery proposes asking about an answered module again. In the
code an answer's confidence is always the assumed value, so asking again never
raises it. Workload-Aware computes a gain of 0 for that query, refuses it and
stops querying altogether, so the other failing modules are never asked about.
Query-Until-Confident accepts it and repeats it until the step limit. Only an
assumed confidence close to 1 avoids both. In this simulator a policy cannot
make productive use of a confidence below about 0.8-0.9, so knowing the true
accuracy only moves B0 between failure modes.

**How large a mismatch matters.** Averaged over all conditions, a mismatch of
0.1 changes the decisions in 20% of tasks (Workload-Aware) and 32%
(Until-Confident); a mismatch of 0.4 in 63% and 71%; from 0.7 on, in every task.

### Part C: accuracy changes mid-stream

![Streams, Workload-Aware](streams_workload_aware.png)

Before the change both policies are the same B0. After it (tasks 31-60, 100
streams), the cost per task of keeping the old confidence minus that of
switching is -6.89 [-7.18, -6.63] for degradation and +13.81 [13.51, 14.10] for
improvement. Under Workload-Aware, tracking the true accuracy pays off only when
the accuracy rises. When it falls, the old, now too high value is the better one
to keep. Query-Until-Confident: see the addendum.

## Pilot output

**When does a fixed confidence change B0's decisions?** Only when the assumed
value crosses a threshold of the querying algorithm. For Workload-Aware the
thresholds are q + (failing module's confidence) and 1 - q. For
Query-Until-Confident it is the value below which the algorithm never executes.
Between thresholds a mismatch of any size changes nothing. Across them,
Workload-Aware changes every decision and Query-Until-Confident most of them. A
mismatch of 0.1 changes the decisions in 20-32% of tasks.

**Neither original algorithm can use a confidence below about 0.8-0.9.** Asking
again never raises a module's confidence in this code. So with a lower value,
Workload-Aware stops querying after one answer, and Query-Until-Confident
queries until the step limit without executing. The correct value is often the
worst fixed choice: Workload-Aware pays 4.7 to 14.0 more per task than with 1.0,
and Query-Until-Confident never executes in 43 of 48 conditions. A learned
reliability (B1, B2) used in place of the fixed confidence would inherit this.

**For the main experiment (proposals for the team, not decided here):**

1. **How a reliability below 1 enters decisions (blocking for H1).** As long as
   repeated answers do not raise confidence, H1 cannot be tested by plugging a
   learned reliability into either original algorithm. Step 02 has to choose a
   mechanism. Candidates:
   - combine repeated answers about a module into its confidence, so asking
     again can raise it;
   - stop proposing a module that has already been answered in the current task;
   - use the rollout planner (B3) as the decision rule, with the plug-in
     baselines as its reference.

   B0 uses the same mechanism with its fixed value, and is also reported under
   the source protocol. Each candidate needs a short pilot like this one: under
   the chosen mechanism, the correct value should be close to the best fixed
   value.
2. **Cost of an unfinished task.** The repository charges only the queries for a
   task that hits the step limit. The proposal's objective already has a
   timeout penalty; step 02 should set it, and every table should report
   success next to cost.
3. **Comparison with B0.** Report B0 at preset values that are too high and too
   low, since often only one direction hurts. Report the best fixed value per
   condition, chosen on separate seeds, as an information-privileged reference.
4. **Small-difference conditions to keep.** Under the current algorithms:
   mismatches that stay between two thresholds (for example Workload-Aware,
   q = 0.32, accuracy and assumed confidence both in 0.7-1.0), and mismatches of
   0.1, which change the decisions in only 20-32% of tasks. Rederive them once
   step 02 fixes the mechanism. A method that only wins where B0 fails badly
   would not show that it helps here.
5. **Other simulator rules for step 02.** Redraw expert noise per task, since
   shared noise hid the effect in F.6. Decide whether wrong answers may cancel
   each other. In Boolean modules an accuracy below 0.5 makes the opposite of an
   answer more informative than the answer itself, so a low-reliability setting
   of about 0.6 is easier to defend than 0.4.
6. **Streams.** Include both directions of change. With both original
   algorithms, switching to the true value after a fall in accuracy does not
   lower the cost (see the addendum); tracking pays off only after a rise.

## Addendum: streams with Query-Until-Confident

Added after the results above, because Query-Until-Confident was considered as
the main querying algorithm. Part C is rerun on the same 100 streams (same
graphs and expert noise) with both algorithms
(`python -m experiments.pilot_fixed_confidence --parts C`). Workload-Aware must
reproduce the numbers above exactly.

### Predictions (recorded before the run)

Within a phase the confidence and the accuracy are fixed and the tasks are
independent, so each phase should match one grid cell (q = 0.32, module
confidences 1.0/0.1; the grid has 100 other tasks per cell, shown with 95%
intervals). For Workload-Aware, the grid cells predicted all six phase costs and
both differences within these intervals.

| Phase | Policy | Grid cell (accuracy, assumed) | Success | Cost per task |
|---|---|---|---|---|
| Degradation, before | both | 0.9, 0.9 | 0.93 | 2.45 ± 0.60 |
| Degradation, after | keeps 0.9 | 0.6, 0.9 | 0.61 | 6.37 ± 0.87 |
| Degradation, after | switches to 0.6 | 0.6, 0.6 | 0.00 | 6.40 |
| Improvement, before | both | 0.6, 0.6 | 0.00 | 6.40 |
| Improvement, after | keeps 0.6 | 0.9, 0.6 | 0.00 | 6.40 |
| Improvement, after | switches to 0.9 | 0.9, 0.9 | 0.93 | 2.45 ± 0.60 |

Keeping minus switching after the change: about 0 (-0.03 ± 0.87) for
degradation and +3.95 ± 0.60 for improvement.

With assumed confidence 0.6, every task costs exactly 6.40 because
Query-Until-Confident asks about the same module 20 times and never executes
(found in the grid while deriving these predictions). GraphQuery proposes
asking again about a module that has already been answered. The answer's
confidence is set to the assumed value again, so repeated answers never raise
it, and the stopping condition (task-cost proxy below 0.5) is never met.
The repository's accounting charges nothing for an unfinished task beyond the
queries. So 20 queries without an execution cost about as much as assuming 0.9
and succeeding in 61% of tasks.

### Results

Workload-Aware reproduced the phase table above exactly (same tasks and seeds).

| Phase | Policy | Predicted success / cost | Observed success / cost |
|---|---|---|---|
| Degradation, before | both | 0.93 / 2.45 ± 0.60 | 0.92 / 2.55 |
| Degradation, after | keeps 0.9 | 0.61 / 6.37 ± 0.87 | 0.66 / 5.94 |
| Degradation, after | switches to 0.6 | 0.00 / 6.40 | 0.00 / 6.40 |
| Improvement, before | both | 0.00 / 6.40 | 0.00 / 6.40 |
| Improvement, after | keeps 0.6 | 0.00 / 6.40 | 0.00 / 6.40 |
| Improvement, after | switches to 0.9 | 0.93 / 2.45 ± 0.60 | 0.92 / 2.48 |

Keeping minus switching after the change: -0.46 [-0.61, -0.31] for degradation
(predicted -0.03 ± 0.87) and +3.92 [3.81, 4.04] for improvement (predicted
+3.95 ± 0.60). All predictions hold. Every task with assumed confidence 0.6
queried 20 times without executing. The repeated questions were not always
about the same module: some tasks cycled through the modules already asked.

![Streams, Query-Until-Confident](streams_until_confident.png)

After a fall in accuracy, switching to the true value makes
Query-Until-Confident stop executing. Its success drops from 0.66 to 0 at about
the same cost, because the step limit is cheap under the repository's accounting.
After a rise, switching restores success 0.92 and saves 3.9 per task. So
Query-Until-Confident does not escape the problem found for Workload-Aware. It
fails the same way, by querying until the step limit instead of stopping. This
moved the recommendation from "use Query-Until-Confident as the main algorithm"
to item 1 of the pilot output.
