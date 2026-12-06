# Baselines B0-B2 and the evaluation protocol (roadmap step 03)

This document fixes what B0, B1 and B2 do, how methods are compared, and how
cost and uncertainty are reported. It also records a development pilot that
tunes B0-B2 and runs both experiment types once.

Step 03 is done by Alperen, with Furkan. Its decisions are D20-D29 in
`docs/DECISIONS.md`. They are *agreed (pending team)*: Alperen settled them
in D28 and D29, and the team still has to confirm them.

Code:

- `experiments/baselines.py`: the beliefs, the audit schedule, the replay of
  audits for the controlled experiment, and B0-B2;
- `experiments/protocol.py`: scenarios, seeds and splits, the end-to-end and
  controlled runs, per-seed means and the paired cluster bootstrap;
- `experiments/pilot_baselines.py`: the development pilot;
- `run_task(..., belief=...)` in `experiments/task_runner.py`: sets the
  reliability the policy assumes before each decision;
- `tests/test_baselines.py`: belief and schedule tests, and V8 and V9 repeated
  for B1 and B2.

## The common recovery rule

All of B0-B2 use the same recovery rule. Only the reliability c that the rule
assumes, and the audits a method buys, differ.

| Part | Choice | Source |
|---|---|---|
| Module selection | GraphQuery (workload epsilon 1.0) | paper; pilots |
| Querying algorithm | Query-Until-Confident: query until P̂(success) ≥ 0.5, then execute; after a failed execution, query again | D12 |
| Answer mechanism | combined answers; skipping unworthy queries is on but affects only Workload-Aware | D12 |
| Step cap | H = 40 decision steps per task (queries, audits, executions) | D12, D16 |
| Control rule | Workload-Aware with the same mechanism: learning should neither help nor hurt there | D12 |
| Source protocol | B0 also under the original mechanism (20 steps) | D7 |

The rule reads c in two places: the confidence of combined answers,
1/(1+((1-c)/c)^m), and through it P̂, the product of confidences (simulator
rules, "Task success probability"). With combined answers and three failing
modules, one answer per failing module reaches P̂ ≥ 0.5 when c is above
0.5^(1/3) ≈ 0.794. GraphQuery also proposes asking an answered module again
only when 1 − c > q. So decisions change only where c crosses one of these
thresholds. In the step 01 grid (combined answers), c = 0.8 and c = 0.9 give
identical results in every cell at q = 0.08, 0.32 and 0.64. At q = 0.16 they
differ, because 1 − c crosses q between them. A change of belief matters
only when it crosses such a threshold.

## B0, B1 and B2

| | Assumed reliability at a decision | Audits | Audit cost |
|---|---|---|---|
| **B0** | a fixed value c | none | 0 |
| **B1** | posterior mean of Beta(α0, β0) updated with every audit label | fixed schedule | paid |
| **B2** | same, counting only audited records *acquired* in the last W tasks | same schedule as B1 | paid |

**B0** cannot use labels, so it does not audit and pays nothing for audits.
It is reported at:

- *tuned B0*: the single value with the lowest mean cost on development
  streams, pooled over all scenarios of the experiment. It does not know the
  scenario, so it is a fair, deployable baseline;
- every fixed value of the grid (1.0, 0.9, 0.8, 0.7, 0.6): values above and
  below the truth, for H1's misspecified conditions (D7);
- *best B0*: the best fixed value per scenario, chosen on the tuning seeds.
  It is information-privileged, because it knows the scenario (D7).

**B1** starts from a prior with mean equal to the tuned B0 value and strength
n0 = α0 + β0. B1 therefore differs from tuned B0 only by learning. Each
audit adds y to α and 1 - y to β. The policy assumes the posterior mean
clipped to [0.5, 1]. The floor of 0.5 is a policy-side assumption: below
0.5 an answer would be evidence against its own value (D11).

**B2** is B1 with a window. At task k it counts audits of records acquired
in tasks k - W to k - 1. Acquisition is the task in which the answer was
given (`AnswerRecord.task`), not the task of the audit. An old answer
audited late is therefore not current evidence (V6;
`test_window_uses_acquisition_time_not_audit_time`).

**Audit schedule of B1 and B2** (`FixedAuditSchedule`). At the start of every
task, before any query, a method buys up to k audits. The stream audits the
most recent eligible record (D16). The schedule never looks at labels or
beliefs, so B1 and B2 buy the same audits. The audit cap per task is 3 for
every method (D16 left it to step 03). k ≤ 3 is tuned on development streams.

**Oracle.** The oracle assumes the current task's true reliability. It reads
the hidden schedule, which no policy may do (D18). It is a diagnostic only.
The step 01 pilots also showed that it is not the best fixed policy under
Query-Until-Confident.

## What the Beta belief is, and what it leaves out

**Which observations update it.** Only audit labels. Three other
observations carry indirect information about reliability, and all of them
are deliberately excluded for every method:

| Observation | Why it carries information | Why it is excluded |
|---|---|---|
| Human answers that were not audited | Repeated answers to the same inputs that disagree show that one of them is wrong. | Using this needs a model of the answer process. The combined-answer confidence already uses it within a task. A second use would count the same evidence twice. |
| Agreement with robot outputs | A robot module with confidence 1.0 is right by construction, so disagreeing with it would reveal a wrong answer. | This depends on the simulator's calibration (simulator rules, assumption 4). It would also let policies exploit module internals (D18). |
| Task outcomes | Success after a repair suggests that the answers were right. | Two wrong answers can cancel (D8), and the action reveals itself (D18). The proposal states that a task outcome is not a correctness label. |

Because the information set is restricted, B1-B3 all learn from the same kind
of evidence. Better use of indirect evidence is not part of this project.

**Exact or approximate.** For stationary reliability, Beta(α0 + Σy,
β0 + Σ(1 - y)) is the *exact* posterior over ρ given the audit labels under
two conditions:

1. each answer's correctness is an independent Bernoulli(ρ) draw. The
   simulator does this (V10);
2. the choice of *which* records get audited is independent of their
   correctness, given what the policy has observed.

The number of audits may depend on earlier labels, as in B3's adaptive
auditing. A stopping rule that depends only on observed data does not change
the Bernoulli posterior. Condition 2 is what recent-first selection may
violate (see "Selection bias"). Where it fails, the Beta posterior is an
approximation, and the pilot measures how far off it is. The policy assumes
only the posterior *mean*, which is a plug-in. Only B3's rollouts will use
the full posterior (step 04).

B2's windowed counts are *not* an exact posterior when reliability changes.
They are a heuristic that discards old evidence. The proposal says so.

**Selection bias.** Correctness is drawn independently of the module, the
inputs, and whether the policy queried. So within one reliability level,
*which module or task* a policy asks about does not bias the labels. One
selection effect remains, and the pilot measures it:

- *Most recent first.* With a budget of k audits per task, the audited
  records are the last answers of the previous task. A task usually ends at
  a successful execution, and the answer given just before it helped that
  success. So the last answer of a task is more often right than an average
  answer. Recent-first auditing can then *overestimate* ρ.
  `protocol.label_selection` compares, per reliability level, the share of
  right answers among audited records with the share among all records.
  This comparison uses hidden fields and is for evaluation only.
- *Windows under drift.* B2 weighs a task by how many of its records were
  audited. With k audits per task and at least k records per task, every
  task in the window has the same weight. A task with fewer than k records
  has less weight.
- *Policy-dependent records.* In the end-to-end run, which records exist
  depends on the method's own queries. The controlled run removes this: all
  methods see the same labels.

If the pilot shows a clear bias, the team should decide on D26.

## Two experiment types

**End-to-end** (`protocol.run_stream`). All methods meet the same task
stream with the same external randomness: graphs, expert-noise streams and
reliability schedule (D21). Each method makes its own queries, so it
produces its own records and buys its own audits, and it pays its own cost.
The answer draws use common random numbers: the n-th answer in task k uses
the same noise draw for every method. Different query sequences still lead
to different answers. This run answers: *what does a method cost when it
pays for its own information?*

**Controlled** (`protocol.collect_audits`, `run_stream(..., replay=...)`).

1. A *collector* runs the stream end to end with tuned B0's decisions and
   B1's audit schedule. Its querying does not depend on labels, so its audit
   history is the same whichever belief is under test.
2. Each method runs the same stream again. Its belief reads the collector's
   audit results at the tasks the collector made them. It does not audit
   and pays no audit cost.
3. The collector's audit cost is the same for every method and is reported
   once.

The methods' own answers are recorded for evaluation but never audited.
Matched audit histories are therefore built from one common record set, not
from each method's records. The labels come from the collector's answers,
which have the same reliability schedule. Within a reliability level, labels
are exchangeable across records, so the labels are as informative for each
method as its own would be. This run answers: *given the same information,
do the decisions differ in cost?* It is the H2 test for B1 and B2 (D15), and
it will be the H3 planning ablation for B3.

## Comparison matrix

Responsible members follow roadmap step 05. Rows marked *step 04* need B3.

| # | Hypothesis | Comparison | Run | What it isolates | Audit cost | Responsible |
|---|---|---|---|---|---|---|
| C1 | H1 | B1 − tuned B0 | end-to-end | learning from audits, at its information cost | B1 pays, B0 none | Furkan |
| C2 | H1 | B1 − B0 at each fixed value | end-to-end | learning against values that are too high or too low | as C1 | Furkan |
| C3 | H1 (diagnostic) | B1 − best B0, B1 − oracle | end-to-end | distance to privileged references | as C1 | Furkan |
| C4 | H2 (plug-in) | B2 − B1 | controlled | the window, with the same labels | none (collector's reported once) | Alperen |
| C5 | H2 (plug-in) | B2 − B1 | end-to-end | the window, including its effect on later records | both pay the same schedule | Alperen |
| C6 | H2 (main, D15) | windowed B3 − stationary B3 | controlled | drift adaptation in a cost-aware rule | none | Alperen (*step 04*) |
| C7 | H3 | B3 with adaptive audits − B3 with the fixed schedule | end-to-end | audit timing, at equal belief and planner | both pay their own | İbrahim (*step 04*) |
| C8 | H3 | B3 rollout − posterior-mean rule | controlled | planning, at equal audits | none | İbrahim (*step 04*) |
| C9 | ablation | B3 with sampled ρ − B3 with the posterior mean in rollouts | controlled | belief representation (uncertainty versus point estimate) | none | İbrahim (*step 04*) |
| C10 | control | C1 and C4 with Workload-Aware | both | sanity check: learning should barely matter | as above | Alperen |

C1 and C2 compare information regimes: B0 has no audits at all. C1 holds
because B0 does not pay for audits it cannot use. A win for B1 there means
that learning repays its audits. It does not mean that B1 decides better
with the same information. C4 tests that.

**Support and contradiction.** These are proposed for the frozen evaluation
(step 05; D25). All tests are paired differences of mean cost per task,
over master seeds, with 95% cluster-bootstrap intervals.

- **H1 supported** if in C2, B1 is significantly cheaper than B0 at a
  misspecified value in at least one scenario, *and* in C1 B1 is not
  significantly worse than tuned B0 by more than the audit cost it paid.
  **Contradicted** if B1 is significantly worse than tuned B0 by more than
  its audit cost, or never better than any misspecified B0. A difference
  below 0.5 per task is reported as "no practical difference".
- **H2 supported** if in C6 (C4 while B3 is not ready), windowed minus
  stationary is significantly negative after a change in at least one
  direction, and not significantly positive in stationary scenarios beyond
  0.5 per task. **Contradicted** if it is significantly positive after
  changes. The plug-in version (C4) is expected to depend on the direction
  of the change (D15). A result in only one direction is reported as such.
- **H3 supported** if in C7, B3 choosing when to audit is significantly
  cheaper than B3 on a fixed schedule in at least one cost regime, at
  success not significantly lower. **Contradicted** if it is never cheaper
  in any regime. C8 (query planning) and C9 are secondary (D37; this
  replaces "C7 or C8").

## Cost accounting

- **Task index and decision step.** A stream has a fixed number of tasks,
  the same for every method. Within a task, every query, audit and execution
  is one decision step (`timesteps`), and the cap H counts all three. Rows
  give `task` (the task index) and `timesteps` (the decision steps) separately.
- **Cost of a task.** 1 per failed execution, plus Σq for queries, plus v per
  audit, plus λ_T = 10 if the task hits the cap unsolved. The penalty is
  added even when the last step was a failed execution (D17). Rows give
  success, timeouts, failed executions, query cost and audit cost
  separately, so the total can be decomposed.
- **Budgets.** All methods get the same stream length, step cap and audit
  cap. There is no global query or audit budget: queries and audits are
  priced. A method that does not audit has more steps left for queries.
  The cap is the same, so this is a consequence of its choice, not an unfair
  advantage.
- **Computation.** `cpu_s` is the process time of a task, including the
  decision rule. It is reported per method next to cost. It is not part of
  the objective. B3's rollouts will be measured the same way.

## Seeds, splits and statistics

- Every random draw comes from (project seed 406, split, master seed,
  scenario, stream, task, purpose). Split 0 is development and split 1 is
  test (D22). Tuning and pilots use only the development split. The test
  split is run once, after the settings are frozen (step 05).
- Within the development split, *tuning seeds* (0-9) and *pilot seeds*
  (10-19) are disjoint, so a tuned value is not judged on the streams it was
  tuned on.
- The independent unit is the master seed (D23). Per method and scenario,
  costs are first averaged over a seed's tasks and streams (`per_seed`).
  The bootstrap then resamples master seeds with replacement and keeps every
  method's result for a drawn seed together (`paired_cluster_bootstrap`).
  Tasks within a stream are not independent, because the belief carries
  over, so they are never resampled on their own.
- Each run writes the commit (marked dirty if files were changed), the
  settings, the split and the seeds to `chosen.json`.

## Development pilot

### Question

Do B0-B2 run as specified, and what do the tuned settings look like? Before
B3 exists, does plug-in learning help in the main rule (C1-C5), and how
large is the selection bias of recent-first auditing?

### Design

| Item | Value |
|---|---|
| Rule | Query-Until-Confident, combined answers, H = 40, GraphQuery |
| Tasks | 10-module all-AND graphs, 3 failing modules, module confidences 1.0/0.1 |
| Costs | q = 0.32 per query, v = 0.16 per audit, audit cap 3 per task, λ_T = 10 |
| Scenarios (60 tasks, change before task 30) | stationary 0.9; stationary 0.7; drop 0.9 to 0.7; rise 0.7 to 0.9; drop 0.9 to 0.6; drift 0.9 to 0.6, linear over tasks 20-40 |
| Split | development only: tuning seeds 0-9, pilot seeds 10-19, one stream per seed and scenario |
| Tuning, in order | B0 value from {1.0, 0.9, 0.8, 0.7, 0.6}; B1 prior strength from {2, 10} × audits per task from {1, 2, 3}; B2 window from {5, 10, 20} with B1's choices. Each minimizes mean cost pooled over scenarios; ties go to the higher B0 value or the first listed option. |
| Pilot runs | end-to-end: every B0 value, the oracle, B1, B2; controlled: the collector, then B1 and B2 on its audits |
| Outputs | `tuning.csv`, `pilot_summary.csv`, `comparisons.csv`, `recovery.csv`, `label_selection.csv`, `assumed_reliability.png/.pdf`, `chosen.json` |

The cost values are pilot values. The cost regimes of the main experiment
are set in step 05 (D25).

### Predictions (recorded before the full run)

These come from the step 01 grid (combined-40, q = 0.32, 100 tasks per cell)
and the regime-check streams. A smoke test (`--quick`: 2 seeds, 34 tasks) was
run to check the script first. It chose B0 = 0.9, n0 = 10, k = 1 and W = 5.
No other smoke-test numbers were looked at.

1. **Tuned B0.** At q = 0.32, 0.8 and 0.9 make identical decisions (both
   above 0.794, and 1 − c < q for both) and tie. By the tie rule, the tuned value is 0.9. 0.7 is within 0.5 per
   task of 0.9 pooled; 0.6 and 1.0 are clearly worse.
2. **Tuned B1/B2.** Tuning picks the settings that move the assumed value
   least: k = 1, n0 = 10, a short window. Under this rule, a lower assumed
   value raises cost (D14), and audits only add cost.
3. **C1, B1 − tuned B0.** In no scenario is B1 significantly cheaper. In
   stationary 0.9 the difference is about the audit cost (≈ 0.16 per task),
   because B1's value stays above 0.794. In the scenarios at 0.7 or 0.6 the
   difference is between 0 and +1.0.
4. **C2, B1 − worst fixed B0.** B1 is much cheaper than B0 at 1.0, the
   expected worst value, by more than 5 per task in every scenario. Against
   B0 at 0.6, B1 is cheaper in the scenarios dominated by 0.9.
5. **C3.** The oracle is not the cheapest: B1 − oracle is ≤ 0 in drop 0.9
   to 0.6 and in the drift scenario.
6. **C4/C5, B2 − B1 after the change.** In every scenario, |B2 − B1| < 0.5
   per task. The sign is negative after the rise (B2 cheaper) and zero or
   positive after the drops, as in D14.
7. **Recovery.** With the tuned prior strength, neither belief gets within
   0.05 of 0.6 within 30 tasks after the drop to 0.6. B2's assumed value is
   closer to the truth than B1's after the changes.
8. **Selection bias.** At every reliability below 1, the share of right
   answers among audited records is above the share among all records.
   The gap is larger at 0.6-0.7 than at 0.9. Size not predicted.
9. **Computation.** B1 and B2 take less than 10% more CPU time per task
   than B0.

If 3 and 6 hold, plug-in learning does not pay off under this rule, as the
step 01 pilots suggested. H1 then rests on C2, and H2/H3 need the
cost-aware B3, as planned in D15.

### Results

The full run took about 2 minutes on 8 cores: 50,400 tuning tasks, then
28,800 end-to-end and 10,800 controlled tasks. It ran at commit `39c1790`.
Per-task rows are in `experiments/results/pilot_baselines/recent/` (not
tracked). The tables and the figure are in `recent/`: since D28 this first
run is the recent-first (D16) variant, reproduced with
`python -m experiments.pilot_baselines --selection recent`.

**Tuned settings** (`recent/chosen.json`, `recent/tuning.csv`): B0 = 0.9; B1 prior mean
0.9, n0 = 10, k = 1 audit per task; B2 window W = 10.

![Assumed reliability, recent-first](recent/assumed_reliability.png)

#### Predictions checked

| # | Prediction | Result |
|---|---|---|
| 1 | Tuned B0 = 0.9 (tie with 0.8); 0.7 within 0.5 of it; 0.6 and 1.0 clearly worse | Mostly. 0.8 and 0.9 tie exactly (6.151) and the rule picks 0.9. 0.7 is 0.74 worse pooled, not within 0.5. 0.6 (8.75) and 1.0 (14.79) are clearly worse. |
| 2 | Tuning picks k = 1, n0 = 10 and a short window | Partly. k = 1 and n0 = 10 are picked. The window is 10, not 5, but all three windows are within 0.03 of each other. k matters most: each extra audit per task adds about 0.13. |
| 3 | C1: B1 never significantly cheaper than tuned B0; about +0.16 at stationary 0.9; between 0 and +1.0 elsewhere | Confirmed. +0.157 at stationary 0.9 (exactly the audit cost: same decisions). +0.09 to +0.14 in the other five scenarios, all intervals above 0. |
| 4 | C2: B1 cheaper than B0(1.0) by more than 5 in every scenario; cheaper than B0(0.6) where 0.9 dominates | Confirmed. B1 − B0(1.0) ranges from −7.1 to −10.7. B1 also has a lower mean cost than B0(0.6) in every scenario (no interval computed). |
| 5 | C3: B1 − oracle ≤ 0 after the drop to 0.6 and in the drift | Confirmed. −2.63 [−3.35, −1.97] and −1.56 [−2.05, −1.12]. |
| 6 | C4/C5: \|B2 − B1\| < 0.5 everywhere; ≤ 0 after the rise, ≥ 0 after the drops | Confirmed in size, and the signs hold only trivially. Differences are within ±0.04 except after the drop to 0.6: +0.39 [−0.07, 0.98] end to end, +0.20 [−0.08, 0.49] controlled. No interval excludes 0. |
| 7 | Neither belief gets within 0.05 of 0.6; B2 is closer to the truth than B1 after the changes | First part confirmed: no seed recovers after the drops. Second part only after the drops and the drift (B2's error after the change is 0.05-0.07 lower). After the rise, B2 is further off than B1 (0.046 vs 0.030), because it overshoots (see below). |
| 8 | Audited labels are right more often than all labels, at every level below 1; more so at 0.6-0.7 than at 0.9 | Confirmed, and large: see the next table. |
| 9 | B1/B2 add less than 10% CPU per task over B0 | Mostly. B1 takes 4-9% more than B0(0.9) in five scenarios and 11% more in drop 0.9 to 0.7. These measurements are noisy, because 8 processes ran at once. All methods take 5-33 ms per task. Most of it is querying, so the cost depends on the number of queries, not on the belief. |

#### Selection bias of recent-first auditing (D26)

`recent/label_selection.csv`, B1, pooled over pilot seeds and scenarios:

| True reliability | Share right, all answers | Share right, audited answers | Bias |
|---|---|---|---|
| 0.9 | 0.900 | 0.994 | +0.094 |
| 0.7 | 0.696 | 0.866 | +0.170 |
| 0.6 | 0.612 | 0.740 | +0.128 |
| drift ramp (0.6-0.9) | 0.749 | 0.947 | +0.198 |

All answers are right at the scheduled rate, but the audited ones are not.
The most recent answer of a task is usually the one just before the
successful execution, so it is usually right. This makes condition 2 of the
Beta posterior fail. B1 and B2 *overestimate* reliability: in stationary 0.9
B1 ends near 0.98, and in stationary 0.7 near 0.87. The figure shows this.
The collector has the same bias, so the controlled run inherits it.

#### What the pilot says

- **Plug-in learning barely changes decisions here.** Biased labels keep
  B1's assumed value above 0.794 in 99% of tasks, where it makes the same
  decisions as B0 at 0.8 or 0.9. B1 therefore costs tuned B0 plus its
  audits. The pilot cannot tell whether unbiased labels would help a
  plug-in. The step 01 pilots suggest they would not: under
  Query-Until-Confident a lower, correct value makes the rule ask more
  (D14).
- **H1 in its misspecified form holds already.** B1 is far cheaper than B0
  at 1.0, and cheaper than B0 at 0.6 and 0.7. Against tuned B0, B1 is
  slightly worse, by about its audit cost. It does not decide better.
- **The oracle is not the right reference for cost.** At 0.6, assuming the
  truth is 2.6 per task more expensive than B1. A rule that ignores costs
  turns a calibrated belief into over-asking.
- **H2 for plug-ins is near zero.** B2 tracks drops faster, but its value
  rarely crosses a decision threshold. The only visible effect is after the
  drop to 0.6, where tracking *raises* cost (+0.2 to +0.4, not significant).
  This is the direction D15 expected. After the rise, B2 overshoots to
  0.95, because the labels of the 0.9 regime are 99% right.
- **These results are for one cost regime** (q = 0.32, v = 0.16) and for
  development seeds only. They describe the baselines, not the hypotheses.

#### Consequences for later steps

1. **D26 has to be decided before the main runs.** With recent-first
   selection, every belief, including B3's, learns a biased reliability.
   Picking a uniformly random record of the most recent task would remove
   the "last answer before success" effect. The fix is a small change to
   `TaskStream.audit` and needs a rerun of this pilot.
2. **B3 (step 04) should use the full posterior and price queries.** The
   plug-in rule cannot benefit from learning in this regime. The two places
   where B3 could gain are not asking too much at low reliability (oracle
   vs B1 at 0.6) and auditing only when a belief could cross a threshold.
3. **Cost regimes for step 05.** At q = 0.16, 0.8 and 0.9 make different
   decisions (see "The common recovery rule"). Including q = 0.16 gives
   learning a threshold it can cross. Workload-Aware (C10) remains the
   control.

## Rerun with uniform audit selection (D28)

D28 replaces recent-first selection (D16) by a uniform draw from the
unaudited records of the last 5 tasks (`TaskStream(selection="uniform")`,
`StreamSettings.audit_selection`). The draw uses a stream-level generator
seeded by (406, split, master seed, scenario, stream, 2). It does not
depend on hidden fields, and V8 is repeated with it
(`test_b1_b2_pass_v8[uniform-...]`). Within a reliability level, all
answers are right at the scheduled rate (first run: 0.900 / 0.696 / 0.612).
A record-level uniform draw is therefore unbiased. Drawing one record per
task would not be, because short, successful tasks would count as much as
long ones. Five tasks keep the labels recent enough for B2's window.

Everything else is unchanged: same seeds, tuning grid and pilot. Outputs
are in this folder. B0 does not audit, so its rows must repeat the first
run exactly.

### Predictions (recorded before the rerun)

Only one 40-task stream of a unit test was seen under the new rule. There,
B1 fell from 0.96 to 0.70 within 25 tasks after a drop from 0.95 to 0.6.

1. **Bias.** At 0.6, 0.7 and 0.9, the share of right answers among audited
   records is within 0.05 of the share among all records.
2. **Tuning.** B0 = 0.9 again, with identical B0 rows. B1 keeps k = 1. With
   unbiased labels, a moving belief raises cost (D14), so n0 = 10 is kept.
3. **Beliefs.** B1's assumed value stays above 0.794 in stationary 0.9. It
   falls below it in stationary 0.7 and after the drops.
4. **C1, B1 − tuned B0.** About +0.16 in stationary 0.9. Positive in
   stationary 0.7: between +0.2 and +0.8, from the tuning table's
   B0(0.7) − B0(0.9) = +0.44 plus audits. Above +0.5 and significant after
   the drop to 0.6 and in the drift. Learning the true value makes
   Query-Until-Confident ask more.
5. **C4/C5, B2 − B1 after the change.** Positive after the drop to 0.6: B2
   tracks faster, which costs more under this rule. Within ±0.3 after the
   rise.
6. **C3.** B1 − oracle is closer to 0 than in the first run in every
   scenario: B1 now learns what the oracle knows.

### Results of the rerun

Same size and run time as the first run, at commit `35fca21`. The tables
and the figure in this folder are from this run. The B0 rows of the tuning
table repeat the first run exactly. Tuned: B0 = 0.9; B1 n0 = 10, k = 1; B2
W = 5.

![Assumed reliability, uniform selection](assumed_reliability.png)

| # | Prediction | Result |
|---|---|---|
| 1 | Bias within 0.05 at 0.6, 0.7 and 0.9 | Confirmed. B1: +0.003 / +0.012 / +0.017; B2: +0.030 / +0.032 / +0.023; collector: −0.004 / +0.021 / +0.019 (first run: +0.13 / +0.17 / +0.09). A small positive gap remains, about the size of the sampling error with 450-1,700 labels. |
| 2 | B0 = 0.9 with identical rows; B1 keeps k = 1 and n0 = 10 | Confirmed. B2's window changed from 10 to 5. |
| 3 | B1 stays above 0.794 at 0.9 and falls below it at 0.7 and after the drops | Partly. Above it in 100% of stationary-0.9 tasks. Below it in 58% of the second half of stationary 0.7, but only 11-20% of the tasks after the drops. With n0 = 10 and one label per task, 30 tasks are not enough to move far. |
| 4 | C1: +0.16 at 0.9; +0.2 to +0.8 at 0.7; above +0.5 and significant after the drop to 0.6 and in the drift | Mostly wrong. +0.158 at 0.9 holds. Stationary 0.7: +0.02 [−0.36, 0.34]. Drop to 0.6: +0.15 [0.04, 0.31]. Drift: +0.05 [−0.02, 0.12]. The largest is the rise: +0.33 [0.06, 0.62]. There B1 learns 0.7 first and is slow to unlearn it (below 0.794 in half of the tasks after the rise). B1 moves too slowly for the cost of tracking to show. |
| 5 | B2 − B1 after the change: positive after the drop to 0.6; within ±0.3 after the rise | Confirmed. Drop to 0.6: +0.46 [0.21, 0.73] end to end, +0.30 [−0.41, 0.88] controlled. Drift: +0.27 [0.01, 0.57] and +0.37 [0.05, 0.74]. Rise: −0.03 and −0.11. |
| 6 | B1 − oracle closer to 0 than in the first run, in every scenario | Not confirmed. It is closer in two scenarios, further in three, and equal at 0.9. Still −2.6 after the drop to 0.6 and −1.6 in the drift. |

**What changed and what did not.**

- **The labels are now usable.** Without the selection bias, B1 learns
  the true level at the rate the prior allows. In stationary 0.7 its error
  in the second half falls from 0.17 to 0.08.
- **Learning still does not pay under the plug-in rule.** B1 is never
  significantly cheaper than tuned B0. Where B1 tracks a drop, B2 tracks it
  faster and pays more: +0.46 per task after the drop to 0.6, now
  significant. This is the cost-blind stopping effect of D14, and the
  reason D15 tests H2 mainly in B3.
- **Tuning on cost picks beliefs that barely move.** The tuned B2
  (W = 5, n0 = 10) counts about 5 labels against a prior worth 10. In
  stationary 0.7 it stays near 0.85, so its error (0.16) is twice B1's.
  The B1 tuning table shows the same effect: n0 = 2 costs 0.25 more
  pooled. For the plug-in rule, the cheapest belief is the one closest to
  "assume 0.9". A tuned B2 therefore cannot show recency sensitivity.
  D29 adds an adaptive B2 (n0 = 2, W = 10) for H2.
- **The oracle remains a poor cost reference**, for the same reason
  (−2.6 per task after the drop to 0.6).

**Consequences.** D29 freezes these choices for step 04/05. B3 (step 04)
uses D28's selection, the full posterior and priced queries. The main runs
include q = 0.16, where 0.8 and 0.9 decide differently.
