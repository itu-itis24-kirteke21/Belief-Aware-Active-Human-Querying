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

Pending the full run.
