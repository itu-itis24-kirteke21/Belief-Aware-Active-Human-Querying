# Pilot: can the original algorithms use a confidence below 1?

Follow-up to `docs/pilot_fixed_confidence/README.md`. Code:
`experiments/pilot_answer_mechanisms.py`; run with
`python -m experiments.pilot_answer_mechanisms` from the repository root.

## Question

The fixed-confidence pilot found that neither original querying algorithm can
use an assumed expert confidence below about 0.8-0.9. In the code an answer's
confidence is always the assumed value, so asking again never raises it.
Workload-Aware then stops querying after one answer, and
Query-Until-Confident asks until the step limit without executing.

As long as this holds, a learned reliability (B1, B2) used in place of the
fixed confidence cannot show H1. This pilot tests two changes to the policy.
With them, is assuming the true accuracy close to the best fixed value, and
does a wrong value still make a difference?

## Mechanisms

Both options are in `ModularPolicy` and are off by default
(`tests/test_answer_mechanisms.py`).

- **Combine answers** (`combine_answers`). Each answer is stored with the
  module's inputs at the time. A module uses the majority of the answers given
  for its current inputs. Its confidence is the posterior probability that the
  majority is right: `1 / (1 + ((1 - c) / c) ** margin)`, where c is the assumed
  confidence and margin is the majority's lead. A single answer keeps c, as in
  the original code; a tie gives 0.5. The records in the proposal keep the same
  input snapshot.
- **Skip unworthy queries** (`skip_unworthy_queries`, Workload-Aware only).
  When the proposed module is not worth asking, Workload-Aware treats it as
  certain and asks GraphQuery for another module, instead of not querying at
  all. A one-step gain rule can never justify asking the same module again:
  after one answer, the expected confidence after a second answer is unchanged.
  For Workload-Aware, combining answers therefore has no effect on its own.

| Name | Combine answers | Skip unworthy queries | Steps per task |
|---|---|---|---|
| original | no | no | 20 |
| combined | yes | yes | 20 |
| combined-40 | yes | yes | 40 |

One difference from the original at assumed confidence 1.0 was found while
testing. When a module is asked again, the original code discards the answers
of every module downstream of it, even when their inputs did not change. This
lets it re-ask a downstream module after a failed execution. With combined
answers, an answer stays valid while the module's inputs are unchanged. A policy
that treats answers as certain then cannot revise a wrong one. In 400 tasks
(accuracy 0.7, assumed 1.0), this changed 125 Query-Until-Confident tasks. With
every answer right, nothing changes. B0 is therefore also reported under the
original mechanism.

## Design

Same tasks and seeds as the fixed-confidence pilot: 10-module all-AND graphs
with 3 failing modules and module confidences 1.0/0.1. GraphQuery with workload
epsilon 1.0.

- **Grid.** Querying algorithm (Workload-Aware, Query-Until-Confident) ×
  mechanism × query cost (0.08, 0.16, 0.32, 0.64) × true accuracy (1.0 to 0.5) ×
  assumed confidence (1.0 to 0.5), 100 tasks each. Accuracy below 0.5 is left
  out: in Boolean modules the opposite of the answer would then be more
  informative than the answer.
- **Streams.** 100 streams of 60 tasks, query cost 0.32, accuracy 0.9 to 0.6
  and 0.6 to 0.9 at task 31. B0 either keeps its old value or switches to the
  true one. Mechanisms: original and combined.
- **Cost.** Query costs plus 1 per failed execution, plus a penalty of 10 for
  an unfinished task. The penalty is a pilot value; step 02 sets the real one.
  Tables also give the cost without the penalty.

## Criteria (recorded before the full run)

For each algorithm and mechanism, over the 24 conditions (query cost × true
accuracy):

- **A. Correct value close to the best.** A condition passes when assuming the
  true accuracy costs at most 1.0 per task more than the best fixed value. The
  mechanism meets A when at least 22 of 24 conditions pass.
- **B. A wrong value matters.** Count the conditions where some fixed value
  costs at least 1.0 per task more than the true one. H1 needs such conditions.
- **C. Tracking helps.** After the change in a stream, switching to the true
  value is not significantly worse than keeping the old one, in both
  directions: the 95% interval of keeping minus switching does not lie entirely
  below 0.

## Predictions (recorded before the full run)

These were worked out from the code before any run of this pilot. A 5-task
smoke test was then run to check the script. Its pass counts (A) were:
Workload-Aware 10 / 21 / 21 and Query-Until-Confident 9 / 19 / 19 of 24 for
original / combined / combined-40. Its stream intervals were also seen before
these predictions were written down.

1. **Original.** About as in the fixed-confidence pilot: A fails for both
   algorithms.
2. **Workload-Aware, combined.** It asks each failing module once whenever
   c >= q + 0.1, and never asks a module again. For q <= 0.32 every assumed
   value from 0.5 to 1.0 therefore behaves alike, and only q = 0.64 with
   accuracy 0.5-0.7 fails (the correct value asks nothing). That is 21 of 24,
   just short of A. B: a wrong value matters only in those 3 conditions, so
   Workload-Aware cannot test H1 even with the change. It is a natural
   small-difference control.
3. **Query-Until-Confident, combined.** It asks until the estimated success
   reaches 0.5, which takes more agreeing answers the lower c is. It passes at
   accuracy 0.8 and above. At 0.6 and below it fails in most query costs:
   about four agreeing answers per failing module are needed, which the
   20-step limit rarely allows. 0.7 is uncertain. B holds in most conditions.
4. **Query-Until-Confident, combined-40.** Better than combined at 0.6-0.7, but
   still short of A.
5. **Streams.** Workload-Aware combined: keeping and switching cost the same in
   both directions (0.9 and 0.6 behave alike at q = 0.32). Query-Until-Confident
   combined: switching helps after the improvement. After the degradation,
   switching to 0.6 asks more questions and hits the step limit more often, so
   keeping 0.9 stays cheaper. C fails there.

If these hold, neither change makes the original algorithms a fair test bed
for H1 on its own under a 20-step limit. The useful one is Query-Until-Confident
with combined answers. There, the step limit, or the cost of asking many
questions at moderate reliability, decides whether knowing the true value helps.

## Results

Full run on 2026-12-04: 86,400 grid tasks and 96,000 stream tasks, about 31
minutes on 8 cores. The first attempt was stopped partway and saved nothing; it
was rerun unchanged. Tables: `pass_rates.csv`, `correct_vs_best.csv`,
`grid_summary.csv`, `streams.csv`. The "original" rows repeat the
fixed-confidence pilot exactly (288 cells, identical success and cost).

![Correct value minus best fixed value](correct_vs_best.png)

| Algorithm | Mechanism | A: passing (of 24) | B: a wrong value matters | Success, correct value | Success, best value |
|---|---|---|---|---|---|
| Workload-Aware | original | 10 | 10 | 0.33 | 0.52 |
| Workload-Aware | combined | 21 | 3 | 0.48 | 0.52 |
| Workload-Aware | combined-40 | 21 | 3 | 0.48 | 0.52 |
| Query-Until-Confident | original | 9 | 9 | 0.35 | 0.76 |
| Query-Until-Confident | combined | 15 | 19 | 0.60 | 0.74 |
| Query-Until-Confident | combined-40 | 18 | 23 | 0.69 | 0.83 |

Success columns are means over the 24 conditions.

### Predictions checked

| # | Prediction | Result |
|---|---|---|
| 1 | Original: A fails for both | Confirmed: 10 and 9 of 24. |
| 2 | Workload-Aware, combined: 21 of 24, failing only at q = 0.64 with accuracy 0.5-0.7; B in those 3 only | Confirmed exactly, with 20 and 40 steps. |
| 3 | Query-Until-Confident, combined: passes at accuracy >= 0.8, fails at <= 0.6 in most query costs, 0.7 uncertain | Confirmed. Passes at accuracy 0.8 and above, and at 0.7 except q = 0.64 (gap 1.09). Fails in all 8 conditions at 0.6 and 0.5: 15 of 24. B: 19. |
| 4 | Query-Until-Confident, combined-40: better at 0.6-0.7, still short of A | Confirmed: 18 of 24. All conditions at 0.7 and above pass; 6 of the 8 at 0.6 and 0.5 fail. B: 23. |
| 5 | Streams: Workload-Aware combined equal; Query-Until-Confident combined helps after improvement, keeping is cheaper after degradation (C fails) | Confirmed. Keeping minus switching after the change: Workload-Aware 0.00 in both directions. Query-Until-Confident: +2.46 [2.35, 2.58] after improvement, -4.57 [-4.88, -4.27] after degradation. |

![Keeping minus switching after the change](streams_keep_minus_switch.png)

### Why the correct value still loses at low reliability

At accuracy 0.6 and q = 0.32, Query-Until-Confident with combined answers:

| Assumed value | Queries per task | Success | Cost incl. penalty |
|---|---|---|---|
| 0.6 (correct) | 19.6 | 0.08 | 15.55 |
| 0.9 | 9.3 | 0.47 | 12.83 |

The algorithm asks until its estimated success reaches 0.5. With a correct
belief at 0.6, that takes more agreeing answers than 20 steps allow. A policy
that overstates the expert acts sooner, and after a failed execution it asks
again. The stopping rule ignores query and failure costs, so a correct belief
makes it ask too much. With 40 steps the correct value reaches success 0.41,
against 0.66 for 0.9.

Without the penalty for an unfinished task, the correct value is the cheapest
at q <= 0.32 (gap 0.00). As in the fixed-confidence pilot, cost alone hides a
near-zero success rate.

### Side effect: combining answers hurts an overconfident B0

At accuracy 0.6 and q = 0.32, assuming 1.0 succeeds in 0.32 of tasks with
combined answers and 0.59 with the original mechanism; assuming 0.9 succeeds in
0.47 and 0.61. The original's discarding of downstream answers (see
Mechanisms) acts as an accidental retry, which the combined mechanism removes.
B0 must therefore also be reported under the original mechanism (D7).

### Candidate H1 regime

Query-Until-Confident with combined answers, 40 steps, accuracy 0.7-1.0:

- **A** holds in all 16 conditions.
- **B:** a wrong value now matters in both directions. Compared with the
  correct value:

  | Assumed value | Extra cost per task (mean) | Conditions with at least 1.0 extra |
  |---|---|---|
  | 0.2 too low | 4.02 | 44% |
  | 0.1 too low | 0.82 | 25% |
  | 0.1 too high | 2.77 | 50% |
  | 0.2 too high | 6.06 | 88% |

  A mismatch of 0.1 is often a small-difference condition.
- **C** is not tested by the streams above, which change between 0.9 and 0.6
  with 20 steps. The addendum tests it: it holds after an improvement and fails
  by 0.48 per task after a degradation.

## Conclusions

1. **Workload-Aware cannot test H1, even with the change.** Once it skips
   unworthy queries, a fixed confidence barely matters (3 of 24 conditions).
   It is a small-difference control: a learned reliability should neither help
   nor hurt there.
2. **Query-Until-Confident with combined answers is the only setting where A
   and B mostly hold.** With 40 steps and accuracy 0.7-1.0, both hold in every
   condition.
3. **Below 0.7 the correct value loses.** Query-Until-Confident's stopping rule
   ignores costs, so a calibrated belief makes it over-ask. A plug-in baseline
   (B1, B2) inherits this rule. At low reliability, learning the true value
   should then make it worse than an overconfident B0. This supports the
   proposal's claim that substituting a posterior mean is not enough. It also
   says where plug-in learning is expected to fail, which is the gap a
   cost-aware rule (B3) has to close.

## Addendum: streams in the candidate regime

Query-Until-Confident, query cost 0.32, accuracy 0.9 to 0.7 and 0.7 to 0.9 at
task 31, 100 streams; mechanisms original and combined-40
(`python -m experiments.pilot_answer_mechanisms --regime-check`).

### Predictions (recorded before the run)

From the matching grid cells (100 tasks each, ± 95% interval). A 4-stream
smoke test of the script was seen first; its combined-40 improvement
difference was +0.48.

| Mechanism | Change | Keep: success / cost | Switch: success / cost | Keep minus switch |
|---|---|---|---|---|
| combined-40 | 0.9 to 0.7 | 0.84 / 10.70 ± 2.25 | 0.86 / 9.53 ± 1.90 | +1.18 ± 1.28 |
| combined-40 | 0.7 to 0.9 | 1.00 / 2.47 ± 0.23 | 1.00 / 2.15 ± 0.48 | +0.33 ± 0.32 |
| original | 0.9 to 0.7 | 0.71 / 8.48 ± 1.67 | 0.00 / 16.40 | -7.92 ± 1.67 |
| original | 0.7 to 0.9 | 0.00 / 16.40 | 0.93 / 3.15 ± 1.05 | +13.25 ± 1.05 |

C is expected to hold for combined-40, with small effects in both directions,
and to fail for the original mechanism after the degradation.

### Results

48,000 tasks in 161 s; table `regime_streams.csv`. After the change, cost per
task includes the penalty; intervals are 95% bootstrap over streams.

| Mechanism | Change | Keep: success / cost | Switch: success / cost | Keep minus switch | Predicted |
|---|---|---|---|---|---|
| combined-40 | 0.9 to 0.7 | 0.87 / 8.83 | 0.86 / 9.31 | -0.48 [-0.73, -0.21] | +1.18 ± 1.28 |
| combined-40 | 0.7 to 0.9 | 1.00 / 2.60 | 1.00 / 2.15 | +0.45 [0.39, 0.52] | +0.33 ± 0.32 |
| original | 0.9 to 0.7 | 0.73 / 7.75 | 0.00 / 16.40 | -8.65 [-8.90, -8.40] | -7.92 ± 1.67 |
| original | 0.7 to 0.9 | 0.00 / 16.40 | 0.92 / 3.29 | +13.11 [12.92, 13.31] | +13.25 ± 1.05 |

- **Original:** both rows match their predictions. The large effects come from
  Query-Until-Confident never executing at an assumed 0.7.
- **combined-40, improvement:** matches the prediction. C holds.
- **combined-40, degradation:** the sign is wrong. Keeping the old 0.9 is
  cheaper by 0.48 per task, and the interval lies below 0, so C fails there.
  The prediction came from 100 grid tasks with a wide interval; the streams
  have 3,000 tasks after the change.
- Both combined-40 effects are below the 1.0 margin. In this regime, knowing the
  new value at once is worth less than 0.5 per task, in either direction.

**Consequence for H2.** A plug-in baseline that tracks a change (B2) can gain
at most these amounts over one that does not (B1). Between 0.7 and 0.9 the
expected effect is small; after a degradation it may be negative, as it is for
0.9 to 0.6 above (-4.57). The reason is the same as at low reliability:
Query-Until-Confident's stopping rule ignores costs, so a lower, correct belief
makes it ask more.
