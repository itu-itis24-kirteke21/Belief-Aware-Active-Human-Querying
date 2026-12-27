# Decision log

Project decisions, in order. Each entry gives its status, who decided, why,
and where the evidence is.

**Status:**
- *decided*: the team agreed.
- *agreed (pending team)*: agreed in a working session, still to be confirmed
  by the whole team.
- *proposed*: suggested, not yet agreed.
- *open*: still to be decided.
- *withdrawn*: replaced by a later entry.

To change a decision, add a new entry that replaces the old one; do not edit
old entries. Add a decision to this log when it is made.

## D1. Build on the paper's code (2026-12-03)

- **Decision:** Fork empriselab/modular-query and work on the `project` branch,
  starting from `feature/noisy-experts` at f787f44, the only branch that
  simulates noisy experts. `main` and `feature/noisy-experts` stay as upstream.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** The proposal builds on this simulator, and pinning the commit makes
  every result reproducible.

## D2. Track the proposal in this repository (2026-12-03)

- **Decision:** `proposal/Proposal.tex` and `proposal/Proposal.pdf` live in the
  repository, so every team member edits the same file. The PDF stays at 5
  pages.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.

## D3. Step 01 reference experiment: App. F.6 / Fig. 11 (2026-12-03)

- **Decision:** Reproduce Fig. 11 with the unmodified code, using acceptance
  criteria agreed before the run.
- **Result:** Accepted. All non-timing values match; computation time is
  hardware-dependent.
- **Status:** decided. Furkan approved the criteria and the result.
- **Evidence:** `docs/reproduction_f6/README.md`.

## D4. Separate true accuracy from assumed confidence; redraw noise (2026-12-03)

- **Decision:**
  - `ModuleGraph.expert_true_accuracy` holds the expert's real accuracy,
    hidden from the policy.
  - Our experiments draw expert noise per task instead of reusing one sequence.
  - By default the code behaves as released.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** In F.6 a single parameter sets both values, so a misspecified
  confidence is never tested. The shared noise also hid the effect of accuracy:
  at 0.8, success is 1.0 with shared noise and 0.66-0.89 with redrawn noise.
- **Evidence:** `docs/pilot_fixed_confidence/README.md`, Part A.

## D5. Record predictions before running a pilot (2026-12-03)

- **Decision:** Commit each pilot's design and predictions before its full run,
  and report deviations openly.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.

## D6. Main querying algorithm: Query-Until-Confident (2026-12-03)

- **Status:** withdrawn, replaced by D10.
- **Why withdrawn:** The stream pilot showed that below about 0.8 assumed
  confidence, Query-Until-Confident never executes.
- **Evidence:** `docs/pilot_fixed_confidence/README.md`, addendum.

## D7. Compare against B0 at several fixed values (2026-12-03)

- **Decision:**
  - Report B0 at preset values that are too high and too low, since often only
    one direction hurts.
  - Report the best fixed value per condition, chosen on separate seeds, as an
    information-privileged reference next to the true-reliability oracle.
  - Report B0 also under the original mechanism (source protocol).
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** In the original algorithms, the correct value is often not B0's best
  fixed value.
- **Evidence:** `docs/pilot_fixed_confidence/README.md`.

## D8. Wrong answers may cancel; state it (2026-12-03)

- **Decision:** Keep the source's behavior: the expert answers about a module
  given its current inputs, so two wrong answers can cancel. Say so in the
  proposal.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** It matches the proposal's audit definition (correct "for its saved
  inputs") and the source code. It makes low reliability cheaper: with every
  answer wrong, 24% of tasks still succeed.

## D9. Penalty for an unfinished task; report success next to cost (2026-12-03)

- **Decision:** Charge a penalty when a task hits the step limit, and report
  success next to cost in every table. Step 02 sets the value; pilots use 10.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** The repository charges only the queries of an unfinished task, so
  never executing looked cheap and hid a 0% success rate.

## D10. How a reliability below 1 enters decisions (2026-12-04)

- **Question:** Asking again never raises an answer's confidence in the
  original code, so neither original algorithm can use a confidence below about
  0.8-0.9. This blocks H1.
- **Candidates:**
  - combine repeated answers, and let Workload-Aware skip unworthy queries;
  - stop re-asking answered modules;
  - use B3 as the decision rule.
- **Status:** open at the time; decided in D12.
- **Evidence:** `docs/pilot_answer_mechanisms/README.md`.

## D11. Low-reliability setting around 0.6, not 0.4 (2026-12-03)

- **Decision:** Test low reliability at about 0.6.
- **Status:** proposed at the time; adopted in D13.
- **Why:** In Boolean modules, an accuracy below 0.5 makes the opposite of an
  answer more informative than the answer itself.

## D12. Combine repeated answers; Query-Until-Confident with 40 steps (2026-12-04)

Replaces D10.

- **Decision:**
  - Repeated answers to a module with the same inputs are combined by
    majority. With margin m between the two values, the answer's confidence is
    1/(1+((1-c)/c)^m); a single answer keeps c, a tie gives 0.5.
  - Workload-Aware skips a module whose query is not worth its cost and checks
    the next one, instead of stopping.
  - Both are options of `ModularPolicy`, off by default.
  - Main querying algorithm: Query-Until-Confident with combined answers and a
    step cap of 40 for 10-module graphs.
  - Workload-Aware with skipping is a small-difference control: a learned
    reliability should neither help nor hurt it.
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Why:** In this setting at accuracy 0.7-1.0, the correct value is within 1.0
  of the best fixed value in all 16 conditions, and the worst fixed value costs
  at least 1.0 more in all 16. With Workload-Aware, a wrong value matters in
  only 3 of 24 conditions. With 20 steps, Query-Until-Confident times out more
  often and fails one of the 16 conditions.
- **Evidence:** `docs/pilot_answer_mechanisms/README.md`.

## D13. Proposal updated with the step 01 results (2026-12-04)

- **Decision:** The proposal now states:
  - the released mechanism's limit and the change in D12;
  - reliability levels: high 0.9-1.0, moderate 0.7-0.8, low about 0.6
    (replaces D11);
  - the step cap of 40 and that two wrong answers can cancel (D8);
  - B0 at values above and below the truth, under both mechanisms, and the
    best fixed value as a privileged reference (D7);
  - the expected weak spot of plug-in learning (D14).
- **Status:** decided. Agreed with Furkan; the team confirmed on 2026-12-04.
- **Evidence:** `proposal/Proposal.tex`, Experimental Design.

## D14. H2 under a cost-blind stopping rule (2026-12-04)

- **Question:** Query-Until-Confident stops when estimated success reaches 0.5,
  whatever the costs. A lower, correct belief therefore makes it ask more. In
  pilots, switching to the new true value after a drop raised cost: by 4.57 per
  task from 0.9 to 0.6 (20 steps) and by 0.48 from 0.9 to 0.7 (40 steps). After
  a rise it lowered cost by 2.46 and 0.45. So B2 may beat B1 only after rises.
- **Options:**
  - keep H2 as written and report the direction-dependent result;
  - test H2 with B3, whose rule prices queries;
  - narrow H2 to changes in one direction.
- **Status:** open at the time; decided in D15.
- **Evidence:** `docs/pilot_answer_mechanisms/README.md`, both stream sections.

## D15. Test H2 in two decision rules (2026-12-04)

Replaces D14.

- **Decision:**
  - The wording of H2 stays unchanged.
  - Main H2 test: B3 with its recency window against B3 with a stationary
    belief. This is the drift-adaptation ablation already in the plan.
  - Second H2 test: B2 against B1 under query-until-confident. Our advance
    expectation is gains only after reliability rises; after drops, tracking
    the change may raise cost.
  - Scenarios include changes as large as 0.9 to 0.6. Between 0.7 and 0.9, the
    pilot effects were below 0.5 per task.
  - If B3 falls back to its reduced form, run the same comparison on that
    form. If no cost-aware rule is available, H2 rests on B2 against B1, and
    we report the direction-dependent result.
- **Status:** decided. Furkan relayed the team's agreement on 2026-12-04.
- **Why:**
  - The negative plug-in result comes from the cost-blind stopping rule, not
    from recency sensitivity. Testing only plug-ins would mix the two.
  - For a rule that weighs costs, more accurate information should not hurt in
    expectation; for a fixed-threshold rule it can.
  - Narrowing H2 after seeing the pilot would look like choosing the
    hypothesis from the data. Drops, such as a tiring human, are a central
    case.
- **Evidence:** `docs/pilot_answer_mechanisms/README.md`; `proposal/Proposal.tex`,
  Analysis.

## D16. Simulator rules for Execute, Query and Audit (2026-12-04)

- **Decision:** Follow the rules in `docs/simulator_rules/README.md`. Beyond
  what the proposal already states:
  - True reliability is fixed within a task and changes only between tasks.
    Gradual drift is a per-task schedule.
  - Whether an answer is right is decided when it is given. An audit reveals
    it and never redraws it.
  - Every answer is recorded with the module's inputs at that moment, under
    both answer mechanisms.
  - Audits happen at decision steps of a running task, on records from
    earlier tasks, most recent first. Each costs v and one step of the
    current task's cap. An optional per-task audit cap applies; step 03 sets
    its value.
  - The acquisition time is the task in which the answer was given. A
    windowed belief counts audited records by this time, not by audit time.
  - With combined answers, a descendant's answer stops applying when its
    inputs change, not when an upstream module is asked.
- **Status:** decided. Furkan did step 02; Furkan relayed the team's review on
  2026-12-04. The record-selection rule (recent-first) was replaced by D28.
- **Why:** The roadmap asks step 02 to fix these points, and the proposal
  leaves them open.
- **Evidence:** `docs/simulator_rules/README.md`; validation scenarios V1-V12
  in `tests/test_task_stream.py`.

## D17. Timeout cost and value (2026-12-04)

Sets the value that D9 left to step 02.

- **Decision:**
  - Each failed execution costs 1. A task that reaches the step cap without
    success also pays λ_T, even when its last step was a failed execution.
  - λ_T = 10 in the main runs, with 5 and 20 as a sensitivity check.
- **Status:** decided. Furkan accepted on 2026-12-04 and relayed the team's
  review the same day.
- **Why:**
  - The proposal says a timeout "replaces, rather than duplicates, a final
    failure penalty". Read per step, a timed-out task would pay 1 less when
    the cap falls on an execution than when it falls on a query. Adding the
    penalty instead charges every failed execution the same. The two
    readings differ by at most 1 per timed-out task.
  - All step 01 pilots used this rule and value, so the evidence for D12 and
    D14 holds under it.
  - The value is a cost-regime choice, like q and v. The sensitivity check
    shows whether conclusions depend on it.
- **Follow-up:** reword the proposal sentence. Done in D19.
- **Evidence:** `docs/simulator_rules/README.md`, "Costs and timeout"; V7.

## D18. What policies may use (2026-12-04)

- **Decision:**
  - Policies read only:
    - their own forward passes and records;
    - audit results and whether each execution succeeded;
    - the task and step counters (`StreamView`).
  - The reliability schedule and the correctness of unaudited answers are
    for evaluation only.
  - Policies treat the action and the modules as black boxes. They may not:
    - invert a failed action;
    - use the action's value across tasks;
    - use gate types.
  - Execution outcomes are not used as reliability labels.
  - Every new policy, including B1-B3, must pass V8 and V9.
- **Status:** decided. Furkan relayed the team's review on 2026-12-04.
- **Why:** In the all-AND graphs the correct action is always True (500 of
  500 generated graphs), and the action is one bit. A failed execution
  therefore reveals the correct action. Likewise, the human's answer is the
  module's gate function. The released algorithms use neither, and our
  policies must not either.
- **Evidence:** `docs/simulator_rules/README.md`, "What policies must not
  exploit". V8 fails for a policy that copies the hidden reliability into its
  assumed confidence.

## D19. Proposal updated with the step 02 results (2026-12-04)

- **Decision:** The proposal now states:
  - reliability is constant within a task (D16);
  - the objective has a separate timeout term λ_T T_t, charged together with
    a failed execution at the cap, with λ_f = 1 and λ_T = 10 (sensitivity: 5,
    20). This replaces the sentence "a timeout replaces, rather than
    duplicates, a final failure penalty" (D17);
  - policies treat actions and modules as black boxes, and tests check that
    decisions do not change with the hidden schedule (D18);
  - the audit pool and hidden reliability schedules are implemented and
    tested; belief updates and the rollout controller remain.
- **Space:** The PDF stays at 5 pages. To make room, two sentences were cut:
  - "Reliability schedules are hidden from policies", already stated in the
    information model;
  - "not a verified repository feature", which no longer holds now that our
    code has audits.
- **Status:** decided. Furkan asked for the update after the team's review.
- **Evidence:** `proposal/Proposal.tex`, Proposed Method and Experimental
  Design.

## D20. B0, B1 and B2 (2026-12-04)

- **Decision:**
  - All three use the main recovery rule (D12): GraphQuery,
    Query-Until-Confident, combined answers, 40 steps. Workload-Aware is the
    control. They differ only in the reliability c that the rule assumes and
    in the audits they buy.
  - B0 assumes a fixed c and never audits, so it pays no audit cost. It is
    reported as *tuned B0*, at every value of the grid {1.0, 0.9, 0.8, 0.7,
    0.6}, and as *best B0* per scenario (privileged, D7). Tuned B0 is the
    single value with the lowest mean cost on development streams, pooled
    over all scenarios.
  - B1 assumes the posterior mean of Beta(α0, β0) over every audit label,
    clipped to [0.5, 1]. Its prior mean is the tuned B0 value, so it
    differs from tuned B0 only by learning. The prior strength n0 is tuned.
  - B2 is B1 counting only audits of records acquired in the last W tasks
    (acquisition time, D16). W is tuned.
  - B1 and B2 audit on the same fixed schedule: k audits at the start of
    each task. k is tuned.
  - The oracle (true reliability) is a diagnostic only.
  - Only audit labels update beliefs. Unaudited answers, agreement with
    robot outputs and task outcomes are excluded for every method.
- **Status:** decided. Alperen, step 03; agreed as written in D29, which
  Furkan confirmed on 2026-12-05.
- **Why:** Feedback item 6 asks for a reasonably tuned fixed-confidence
  baseline and no audit costs for methods that cannot use labels. Tying
  B1's prior to tuned B0 isolates learning. The exclusions follow the
  proposal and D18; feedback item 3 asks for them to be stated.
- **Evidence:** `docs/baselines/README.md`; `experiments/baselines.py`;
  `tests/test_baselines.py`.

## D21. End-to-end and controlled runs (2026-12-04)

- **Decision:**
  - End-to-end: every method meets the same streams (graphs, noise,
    schedules) and produces its own records, audits and cost.
  - Controlled: a collector (tuned B0's decisions with B1's audit schedule)
    runs the stream first. Every method then runs it again with its belief
    reading the collector's audit results at the same tasks, without
    auditing. The collector's audit cost is reported once.
- **Status:** decided. Alperen, step 03; agreed as written in D29, which
  Furkan confirmed on 2026-12-05.
- **Why:** Roadmap step 03 asks for both. Feedback item 6 asks how matched
  audit histories are built when policies collect different records. The
  collector's querying does not depend on labels, so the history is the
  same for every method under test.
- **Evidence:** `docs/baselines/README.md`, "Two experiment types";
  `test_controlled_run_replays_the_collector_audits`.

## D22. Development and test splits (2026-12-04)

- **Decision:** Every draw is seeded by (406, split, master seed, scenario,
  stream, task, purpose). Split 0 (development) is for tuning and pilots:
  tuning seeds 0-9 and pilot seeds 10-19 are disjoint. Split 1 (test) is
  run once, after step 05 freezes the settings.
- **Status:** decided. Alperen, step 03; agreed as written in D29, which
  Furkan confirmed on 2026-12-05.
- **Why:** Feedback item 7 asks for parameters chosen on development data.

## D23. Bootstrap unit: the master seed (2026-12-04)

- **Decision:** Costs are averaged per method, scenario and master seed
  first. A paired cluster bootstrap (10,000 resamples, 95% percentile
  interval) resamples master seeds and keeps all methods of a seed
  together. Tasks are never resampled on their own.
- **Status:** decided. Alperen, step 03; agreed as written in D29, which
  Furkan confirmed on 2026-12-05.
- **Why:** The proposal names the master seed as the independent unit.
  Tasks within a stream share the belief and are not independent.

## D24. Audit cap and pilot audit price (2026-12-04)

- **Decision:** At most 3 audits per task for every method (D16 left the
  value to step 03). The development pilot uses v = 0.16 (half a query at
  q = 0.32). The cost regimes of the main experiment are set in step 05.
- **Status:** decided. Alperen, step 03; agreed as written in D29, which
  Furkan confirmed on 2026-12-05.

## D25. Criteria for H1-H3 (2026-12-04)

- **Decision:** Use the support and contradiction criteria of
  `docs/baselines/README.md`, "Comparison matrix", for the frozen
  evaluation. A difference below 0.5 per task counts as no practical
  difference.
- **Status:** decided as refined in D29. Alperen, step 03; Furkan, owner of
  H1, confirmed on 2026-12-05. The H3 row was to be confirmed by its owner,
  İbrahim; no separate confirmation is recorded.
- **Why:** Feedback item 7 asks for measurable criteria that would support
  or contradict each hypothesis.

## D26. Which record an audit picks (2026-12-04)

- **Question:** Recent-first auditing (D16) picks the last answer of the
  previous task. That answer often came just before a successful execution,
  so its label may be right more often than average, and the Beta belief
  may overestimate reliability.
- **Options:** keep recent-first and report the bias; pick a uniformly
  random record among those of the most recent task; or pick uniformly
  among all eligible records in the window.
- **Status:** open at the time; decided in D28. The development pilot
  measured the bias (`docs/baselines/label_selection.csv`).

## D27. Step 03 pilot results; D26 needs a decision before step 05 (2026-12-04)

- **Result:** Tuned on development seeds: B0 = 0.9; B1 n0 = 10 and one
  audit per task; B2 window 10. Recent-first audits are biased upward.
  Audited answers were right in 99% of cases at reliability 0.9, 87% at
  0.7 and 74% at 0.6, while all answers were right at the scheduled rate.
  So B1 and B2 overestimate reliability, and their decisions match B0(0.9)
  in 99% of tasks. B1 − tuned B0 is +0.09 to +0.16 per task (its audit
  cost); B2 − B1 is within ±0.4 and never significant.
- **Proposal for D26:** audit a uniformly random record among those of the
  most recent task that has eligible records. Rerun the step 03 pilot with
  it before freezing the settings.
- **Status:** proposed at the time; adopted as D28 (D29).
- **Evidence:** `docs/baselines/README.md`, "Results";
  `docs/baselines/label_selection.csv`, `comparisons.csv`.

## D28. Audit a uniformly drawn recent record (2026-12-04)

Replaces the record-selection part of D16 and decides D26.

- **Decision:** An audit picks a record uniformly at random from the
  unaudited records acquired in the last 5 tasks. The draw uses a
  stream-level generator that does not read hidden fields. Audit is
  available when that pool is not empty. D16's recent-first rule stays
  available (`selection="recent"`) and is the default of `TaskStream`, so
  the step 02 tests are unchanged.
- **Status:** decided. Alperen decided it in a working session on
  2026-12-04, after the step 03 pilot (D27); Furkan confirmed on 2026-12-05.
- **Why:**
  - Recent-first labels were right 99% / 87% / 74% of the time at
    reliability 0.9 / 0.7 / 0.6. All answers were right at 90% / 70% / 61%.
  - A record-level uniform draw is unbiased, because correctness does not
    depend on which record it is. One record per task is not: short,
    successful tasks would count as much as long ones.
  - Five tasks keep the labels recent for B2's window and for drift.
  - The proposal's principle holds: the policy decides whether to audit,
    not which answer content to favor.
- **Evidence:** `docs/baselines/README.md`, "Rerun with uniform audit
  selection"; `test_uniform_selection_*`.

## D29. Step 03 decisions settled; configuration for step 05 (2026-12-04)

Settles D20-D25 and D27, and refines D25.

- **Decision:**
  - D20-D24 are agreed as written. D27's proposal is adopted as D28.
  - **H1 criteria (refines D25).** "Misspecified" means a fixed value other
    than tuned B0. The support criterion also needs a win against a value
    within 0.2 of the truth, not only against the degenerate 1.0.
  - **H2 plug-in test (refines D25).** C4/C5 report the tuned B2 and an
    adaptive B2 (n0 = 2, W = 10). The tuned B2 barely moves (see Evidence),
    so it cannot test recency sensitivity. The main H2 test stays
    C6 in B3 (D15).
  - **Mandatory configuration for the frozen evaluation:**
    - 10-module all-AND graphs from the source generator (edge probability
      0.3, 3 failing modules, module confidences 1.0/0.1);
    - the six pilot scenarios: 60 tasks, abrupt changes before task 30,
      drift over tasks 20-40;
    - q ∈ {0.16, 0.32} × v ∈ {0.08, 0.32}; λ_T = 10, with 5 and 20 as
      sensitivity; audit cap 3; H = 40;
    - test split, 20 master seeds, one stream per seed and scenario;
    - B0-B2 tuned per cost regime on development seeds 0-9, as in the
      pilot.
  - **Optional:** 5-module graphs, OR and mixed graphs (their success
    estimate is not validated, step 02), module-specific reliability.
  - **Workload.** B0-B2 in the mandatory configuration: about 10 methods ×
    6 scenarios × 4 cost regimes × 20 seeds × 60 tasks ≈ 290,000 tasks,
    under 10 minutes on 8 cores at the pilot's rate. B3's rollouts set
    the real budget; step 04 measures them.
- **Status:** decided. Alperen, 2026-12-04; Furkan confirmed on 2026-12-05.
- **Why:** Feedback item 7 asks for concrete configurations and
  measurable criteria, chosen on development data. Item 9 asks for a
  realistic workload estimate.
- **Evidence:** `docs/baselines/README.md`, "Results of the rerun"; the
  tuned B2 stays near 0.85 in stationary 0.7 (error 0.16 against B1's
  0.08).

## D30. Proposal updated with the step 03 results (2026-12-04)

- **Decision:** The proposal now states:
  - only audit labels update the belief, and unaudited answers, agreement
    with robot outputs and task outcomes are excluded. The belief is the
    exact posterior for stationary reliability if the audited record is
    chosen independently of its correctness. Recent-first selection was
    biased, so audits draw uniformly from the last five tasks (D28). This
    replaces "a fixed recent-first rule selects the record";
  - B0 is tuned on development streams and pays no audit cost. B1 and B2
    start from tuned B0's value with tuned prior strength, audit count and
    window. H2 also uses an adaptive B2. End-to-end and controlled runs
    (replayed collector labels) and the contrasts they isolate (D20, D21,
    D29);
  - the mandatory scenarios and costs (D29), with 5-module, OR and mixed
    graphs optional;
  - development and test seeds, and the master seed as the bootstrap unit
    (D22, D23);
  - the pilot result: B1 never significantly cheaper than tuned B0, and
    B2 +0.46 [0.21, 0.73] per task after the drop to 0.6;
  - beliefs and B0-B2 are implemented; the rollout controller remains.
- **Space:** The PDF stays at 5 pages; tectonic build checked. To make
  room, three things were cut:
  - the list of Python dependencies;
  - the ablation list in Analysis, now covered by the contrasts sentence;
  - "Simulated correctness draws are exchangeable ...", replaced by the
    selection condition.
- **Status:** decided. Alperen, 2026-12-04; Furkan confirmed on 2026-12-05.
- **Evidence:** `proposal/Proposal.tex`, Proposed Method and Experimental
  Design.

## D31. The first held-out run becomes development data; new test seeds (2026-12-05)

- **Decision:**
  - The step 05 run is reclassified as development data. It used split 1,
    master seeds 0-19 and ran at `a3c5aac`, which is not in this
    repository. Its published source is `2b6e69e`, and its results are in
    `docs/final_evaluation/results/`. These results may guide B3's
    revision and the choice of prespecified regimes.
  - The final evaluation uses new test master seeds: split 1, master seeds
    20-39, which have never been run. They run once, after the settings
    are frozen. `experiments/final_evaluation.py` still runs seeds 0-19 and
    must be changed before then.
  - The proposal no longer reports held-out results. It describes this run
    as a development run and plans the remaining work (D32).
- **Status:** decided. Furkan, 2026-12-05; the whole team confirmed on
  2026-12-05.
- **Why:** The proposal is not yet submitted, and the reviewers' answer will
  probably change the method. Any change made after seeing these results
  is tuned to these seeds, so they can no longer serve as a clean held-out
  test. Feedback item 7 asks for tuning on development data. Feedback
  item 1 places the complete framework after the proposal.
- **Evidence:** `docs/final_evaluation/results/manifest.json` (split `test`,
  master seeds 0-19).

## D32. Proposal rewritten as a plan (2026-12-05)

- **Decision:** The proposal (`proposal/Proposal.tex`, 5 pages, built with
  XeLaTeX) changes as follows:
  - **Held-out results are removed.** The 20-seed grid run appears in
    Section 3 as a development run (D31). Its findings are counted as cells
    whose paired interval excludes zero:
    - B1 beats B0(0.9) only at stationary 0.7 with q = 0.16;
    - C6 never favors windowing;
    - C7 favors adaptive timing in 5 of 24 cells;
    - B3 costs 10.8 per task against 5.4 for tuned B0, and C8 favors the
      plug-in rule in all 24 cells.
  - **H1-H3 are restated** in the wording of the reviewed version
    (`5b57938`). The criteria follow D25 as refined by D29: H3 is supported
    by C7 or C8. Regimes are prespecified at the freeze.
  - **Additions:**
    - C1-C10 are defined;
    - the step 01 numbers (feedback item 1);
    - one contrast per related work (item 2);
    - why each kind of indirect evidence is excluded (item 3);
    - the rollout's transition and observation model, reference policy and
      horizon justification (item 4);
    - the label gap as a reported metric.
  - **Correction:** the code pin is now `2b6e69e`, which contains the
    rollout and the evaluation driver. `5b57938` does not.
  - **Restored:**
    - responsibilities per member, merged into the hypothesis table;
    - a schedule from Dec 7 to Dec 30, with a gate on Dec 13: fixed-schedule
      B3 within 0.5 per task of B2 in C8;
    - a fallback: if B3 misses the gate, the rollout decides only when to
      audit, and the plug-in rule chooses queries and executions. A fixed
      schedule alone is not a fallback.
  - **Limitations are restored** in short form.
- **Status:** decided. Furkan, 2026-12-05; the whole team confirmed on
  2026-12-05, including İbrahim for the H3 wording and criterion, the gate
  and the fallback, and Alperen for the schedule.
- **Why:** The previous version reported final results. A proposal should
  leave the main experiment for after review (D31). Feedback item 10 asks to
  keep the distribution of responsibilities, and item 7 asks to retain
  H1-H3.
- **Evidence:** `proposal/Proposal.tex`. The numbers come from
  `docs/final_evaluation/results/comparisons.csv` and `summary.csv`,
  `docs/pilot_answer_mechanisms/README.md` and
  `docs/pilot_fixed_confidence/README.md`.

## D33. Final-test plan and compute in the proposal; new seeds in the driver (2026-12-05)

Replaces the part of D32 that put the development run in Section 3, and
settles the driver change that D31 left open.

- **Decision:**
  - **Proposal** (`proposal/Proposal.tex`, still 5 pages with XeLaTeX):
    - The development-run paragraph is removed. Its results stay in
      `docs/final_evaluation/`.
    - The final test is stated as 480 paired streams: 20 master seeds × 6
      scenarios × 4 price cells. Each cell has one stream, and every method
      runs every stream.
    - B3 uses B2's tuned windowed belief (prior and window).
    - The compute needed is stated: about 42 CPU-hours, 40 of them for B3's
      five arms. This is about 5-6 hours on 8 workers. It replaces "C7: 7-8
      CPU-hours". The rollout's runtime is now given as about 1.5 s per task
      for the adaptive arm and 1.1 s for the fixed arm.
    - Wording: "paired cluster bootstrap with the master seed as the
      independent unit". The step 01 rise effect (.45 per task saved) now
      appears next to the drop (.48 more).
    - Attribution:
      - Section 2 states that the simulator, GraphQuery and
        Query-Until-Confident (with its Workload-Aware variant) come from
        Banerjee et al., and that we build on their public code.
      - Section 3 cites them for Fig. 11 of their Appendix F.6.
      - "Upstream commit" becomes "the authors' commit".
      - Before this, the body never cited the paper after Section 2, and
        "Fig. 11" could be read as a figure of the proposal.
    - Related work is unchanged. Furkan judged an extra citation (Bragg et
      al., AAMAS 2016) unnecessary for a course project.
  - **Driver** (`experiments/final_evaluation.py`):
    - `--final` runs master seeds 20-39 of the test split (D31).
    - It refuses to run unless HEAD is committed and pushed, and the manifest
      records that commit.
- **Status:** decided. Furkan, 2026-12-05; the whole team confirmed on
  2026-12-05.
- **Why:**
  - The proposal is a plan, so development results belong in the repository
    (Furkan).
  - Feedback items 7-9 ask for:
    - task-stream counts;
    - prior and window values;
    - the resampling unit;
    - a realistic compute estimate.
  - The earlier projection used 10-module pilot rates (0.49-0.54 s per task,
    two scenarios). A development run of the same grid measured C7 at 20.5
    CPU-hours, about 2.7 times the projection, and 42.2 CPU-hours in total.
    It counted `cpu_s`, the process time.
  - The earlier run's manifest names a local commit (`a3c5aac`) that is not
    in the repository.
- **Evidence:**
  - `docs/final_evaluation/README.md`, Compute;
  - `docs/final_evaluation/results/summary.csv`;
  - the stream table in `docs/pilot_answer_mechanisms/README.md`;
  - `tests/test_final_evaluation.py`.

## D34. Plain-language proposal (2026-12-05)

- **Decision:** The proposal (`proposal/Proposal.tex`) is reworded for
  readers outside the project. It is still 5 pages with XeLaTeX. The plan,
  numbers, contrasts and criteria are unchanged.
  - **Introduction:** Furkan's version, with the feeding-robot example. It
    defines "audit" as a paid check of an old answer. The contribution and
    status sentences stay at the end.
  - **Terms:** "audit" replaces "verification" throughout, and "price
    setting" replaces "cost regime" (one of the four q × v cells).
    "Regimes prespecified at the freeze" becomes "price settings fixed at
    the freeze". The text now explains "plug-in" (the belief's mean used as
    if it were the true reliability) and "label gap" (accuracy of audited
    answers minus accuracy of all answers).
  - **H1-H3** are restated in plain words with the same meaning. They
    replace the 5b57938 wording that D32 restored.
  - **Cut to stay at 5 pages** (each is still in the repository or implied
    elsewhere):
    - the list of what the source simulator varies;
    - in related work, "not their observation model" (Seo and Kia) and the
      full title of Hemmer et al. (cited);
    - why agreement with robot outputs is excluded: "it depends on
      simulator calibration" (module internals remain the stated reason);
    - "CPU time is reported beside J" in Objective (Statistics still lists
      CPU time).
- **Status:** decided. Furkan, 2026-12-05; the whole team confirmed on
  2026-12-05.
- **Why:** Furkan asked for a proposal that is easier to read, and gave the
  introduction as the model.
- **Evidence:** `proposal/Proposal.tex`, all sections.
- **Correction (2026-12-06):** The reworded Methods said the controlled
  runs' audits were "collected once by tuned B0 on a fixed schedule". That
  contradicts "B0 never audits" and D21. It now reads "collected by a
  separate run that queries like tuned B0 and audits on B1's schedule",
  which is the collector of D21 (`experiments/final_evaluation.py`).

## D35. The Beta belief is an approximate posterior (2026-12-06)

- **Decision:** Section 4 no longer calls the Beta belief the exact
  posterior. It now says the belief is an approximate posterior. It would be
  exact for constant reliability only if each audited answer were right with
  probability ρ however it was chosen. Two things break this:
  - the audit pool depends on correctness: wrong answers prompt more
    questions;
  - B3's audit timing uses observations the belief ignores (failures, steps
    left, confidences), and these depend on ρ.
  The claim that adaptive timing "is a data-dependent stopping rule and keeps
  it exact" is removed. That argument holds only when timing depends on the
  audit labels alone. Methods, code and the label-gap report are unchanged.
- **Status:** decided. Furkan, 2026-12-06; the team confirmed on 2026-12-17 (reported by Furkan).
- **Why:** A reviewer noted that adaptive auditing can cause selection bias,
  so the exact-posterior claim is not mathematically correct. The proposal
  already reported a label gap, which contradicted the claim. Uniform
  selection leaves a small positive gap: B1 +0.003 / +0.012 / +0.017 and
  B2 +0.023 to +0.032 at 0.6, 0.7 and 0.9, about the size of the sampling
  error.
- **Evidence:** `docs/baselines/README.md` (bias check); `proposal/Proposal.tex`,
  Proposed Method, Belief.

## D36. One hidden correct value per input snapshot in B3's audit simulation (2026-12-06)

- **Decision:** When B3 simulates an audit of a real answer, it no longer
  draws that answer's correctness on its own, with probability ρ. All
  answers about one module at one input tuple in one task share one hidden
  correct value:
  - a real audit of any answer there fixes it;
  - otherwise it is drawn given all answers there and the task's
    reliability draw (the window's belief for the windowed model).

  Each label is whether the answer equals that value. Answers from the
  current task are judged against the sampled current world, whose outcome
  the rollout already simulated. Code: `experiments/rollout.py`
  (`_snapshot_target`, `_old_label`, `_hidden_label`). Tests:
  `tests/test_rollout.py`, the three D36 tests.
- **Status:** decided. Furkan, 2026-12-06; İbrahim, owner of the planner,
  confirmed on 2026-12-06.
- **Why:** A reviewer noted that drawing past answers' correctness
  independently can give contradictory results. This was a real error.
  Answers at one input tuple are common, because votes accumulate by
  asking again. Two answers that disagreed could both come out right, and
  each of them should be right with probability 1/2, not ρ. The bug only
  affects B3's planning; the simulator and B0-B2 are unchanged. The
  development run (`2b6e69e`) used the old rule.
- **Evidence:** `docs/rollout/README.md`, "Historical audits and drift";
  `proposal/Proposal.tex`, Section 5.

## D37. Proposal response to the second review (2026-12-06)

- **Decision:**
  - **H3's main test is C7.** C7 compares B3 choosing when to audit with
    B3 on a fixed schedule, using the same planner and belief. C8 (query
    planning) and C9 are secondary. H3 now reads: "in some price settings,
    choosing when to audit by the audit's effect on later decisions costs
    less than auditing on a fixed schedule". This replaces "supported by
    C7 or C8" (D25, D29, D32).
  - **Fallback:** if B3 misses the gate, C8 is "not evaluated", not
    "reported as negative". In the fallback, controlled B3 does not audit
    and uses the plug-in rule for queries, so C8 would be zero by
    construction.
  - **Clarifications:**
    - Controlled runs: methods neither audit nor pay for audits, and the
      collector's audit cost is reported once.
    - Downstream modules use their fixed confidence c_i when no answer
      applies.
    - Section 5 now gives:
      - the immediate cost c(s, a, o_n);
      - the reference rule's costs, C_E = L(1 − P̂) and
        C_i = q_i + L(1 − P̂ max(c_i, ρ̂)/c_i) with L = 1 + λ/n;
      - the truncation cost min(C_E, min_i C_i).
    - The reproduction names its four metrics and its criterion (plotted
      precision, fixed in advance).
    - Limitations: results cover all-AND graphs; OR and mixed graphs stay
      optional (their success estimate is not validated).
  - **Not adopted:** tuning Query-Until-Confident's stopping threshold or
    adding a cost-aware plug-in baseline. B0-B2 share the same rule and
    threshold, so H1 and H2 compare like with like. The rule's cost
    blindness is already documented (D14). With C7 as H3's main test, B3's
    cost-aware queries no longer confound H3.
  - **Not adopted:** a results table in Section 3. It does not fit in
    5 pages, and the values are in `docs/reproduction_f6/README.md`.
  - To stay at 5 pages:
    - "These are hypotheses, not results" was cut;
    - the owner sentence in Section 7 is shorter;
    - Section 5's simulation paragraph was merged.
- **Status:** decided. Furkan, 2026-12-06; İbrahim, owner of H3, confirmed
  on 2026-12-06.
- **Why:** The second review's items. Furkan asked to address those that
  matter and to skip the rest.
- **Evidence:** `proposal/Proposal.tex`, Sections 3-7;
  `docs/baselines/README.md`, H3 criterion.

## D38. The fallback in code: B3 decides only when to audit (2026-12-10)

- **Decision:** The fallback of D34 and D37 is now code, ready in case B3
  misses the December 13 gate.
  - **Mode.** `RolloutPlanner(audit_mode="audit-only")`. Its
    `wants_audit` takes the auditor's place in B2's own loop in `run_task`
    (new argument `audit_planner`). Before each of the plug-in rule's
    decisions, while Audit is available, it says whether to audit now; B2's
    code makes every query and execution.
  - **Simulated futures.** The reference policy is the plug-in rule
    (GraphQuery with Query-Until-Confident or its Workload-Aware variant),
    not the cost-aware rule. It reproduces the real rule exactly on the
    all-AND graphs. The terminal cost at a truncated search is unchanged.
  - **Decision rule.** Audit now only if, over the samples, auditing and
    then following the rule costs strictly less than following the rule.
    The two branches share every simulated draw (keyed by snapshot), so
    their difference comes only from the audit. An audit does not use up
    one of the rule's simulated decisions.
  - **Evaluation.** `final_evaluation.py --fallback` runs "B3-audit-only"
    instead of the full B3 arms. C7 compares it with B2: same rule, same
    belief, fixed schedule. C6, C8 and C9 are not run: methods do not audit
    in controlled runs, so there audit-only B3 equals B2.
    `pilot_rollout.py --audit-only` pilots the same C7 on development
    seeds. The manifest records which B3 ran.
- **Status:** decided. Furkan, 2026-12-10; İbrahim, owner of the planner
  and H3, confirmed on 2026-12-10 (TASKS.md, I4). He also agreed that his
  gate result becomes D39. Switching to the fallback after the gate is a
  separate decision.
- **Why:** The fallback was in the proposal but not in the code (TASKS.md,
  F0). Running the real rule inside B2's loop, rather than copying it into
  a controller, makes the query and execution decisions equal to B2's by
  construction. Common random numbers were needed: without them the
  planner bought audits almost at random, about 2 per task at v = 0.08 and
  still 1 per task at v = 0.5, where the audit was worth about nothing.
  With them, 0.86 and 0.03 audits per task (development seeds 0-2, 10
  modules, drop 0.9 to 0.6).
- **Unchanged:** B0-B2 and the full B3 arms give bit-identical results
  (checked against 8547bb2 on development seeds).
- **Open:** At 16 samples the audit decision is still noisy (standard
  deviation of the score difference 0.13-0.18 per decision, against
  v = 0.08). The mode is cheap, so more samples are affordable; N belongs
  to the tuning step (TASKS.md, I6).
- **Evidence:** `experiments/rollout.py` (`plug_in_action`,
  `graph_query_pick`, `workload_pick`, `RolloutPlanner.wants_audit`,
  `_World.keyed`); `experiments/task_runner.py` (`audit_planner`);
  `tests/test_rollout.py`, the fallback tests; `docs/rollout/README.md`,
  "Fallback: audit-only mode (D38)".

## D39. B3's recovery repaired; B3 passes the gate (2026-12-17)

- **Decision:**
  - **Repair (TASKS.md, I1-I2).** B3 now uses the current task's failed
    executions as evidence, and its reference rule no longer asks about
    modules the robot is sure of. Details in `docs/rollout/README.md`,
    "Repair after the development run (D39)"; code in `b44ad65`:
    - `run_task` gives the planner the outputs at each failed execution
      (`PlanningView.failed_outputs`);
    - the simulated hidden values are drawn given these failures (exact
      sequential draw for the latest one, rejection for earlier ones), so
      executing again with unchanged outputs fails in every simulated
      future;
    - in the reference rule a first answer counts with quality ρ̂ (an
      answered module with max(c_i, ρ̂)), ties go to the less confident
      module, and after a failure at the current outputs executing costs
      the full loss and confidences become (c_i − P̂)/(1 − P̂).

    The truncation cost and the timeout cost were checked and left as
    they were.
  - **Gate (I3).** We measured it with the evaluation driver
    (`final_evaluation.py --development`). Data: development seeds 0-9 of
    the test split (D31), all 24 cells (4 price settings × 6 scenarios).
    Settings: default `RolloutSettings` (16 samples, horizon 2 tasks,
    8 simulated decisions per task, 3 query candidates), with the B0-B2
    tuning of `docs/final_evaluation/results/manifest.json`. Tuning again
    reproduces that tuning exactly (`6bfc5cb`).
    C8, controlled windowed B3 minus controlled B2:
    - **−2.18 per task** on average over the cells;
    - significantly below zero in 20 of 24 cells;
    - significantly above zero in 2, the stationary 0.9 pair at q = 0.16:
      +0.13 [+0.01, +0.25]. That is the largest value and below the
      +0.5 threshold, as is every other cell.

    Controlled runs do not depend on v, so the 24 cells are 12 distinct
    pairs.
  - **Fallback not activated (I4).** The final test runs the full B3
    arms, and C8 is evaluated as a secondary contrast (D37). The
    audit-only mode (D38) stays in the code, unused.
- **Status:** decided. Furkan, 2026-12-17; the team confirmed on 2026-12-17 (reported by Furkan).
- **Why:** In the development run of `2b6e69e`, B3 lost C8 in all 24
  cells (+5.6 per task). Decision traces showed two causes:
  - after a failed execution, B3 executed again with the same outputs,
    because every simulated future drew the current task afresh;
  - when all one-step query gains were tied, B3 asked about modules the
    robot was sure of, in index order.
- **Results** (end-to-end means over the 24 cells, development seeds 0-9;
  description, not tests):

  | Method | Cost/task | Success | Timeout | Failed executions | Audits |
  |---|---|---|---|---|---|
  | B0 (tuned) | 5.40 | 0.91 | 0.09 | 2.56 | 0 |
  | B2 | 5.66 | 0.91 | 0.09 | 2.55 | 0.98 |
  | B3 (adaptive) | 3.62 | 0.96 | 0.04 | 0.70 | 1.73 |
  | B3 (fixed) | 3.50 | 0.96 | 0.04 | 0.70 | 0.98 |

  B0 and B2 agree with the earlier run (5.43 and 5.67 there, over 20 seeds).
  Other contrasts on these data:
  - **C7, adaptive minus fixed:** +0.12 on average; significantly above
    zero in 5 cells and below zero in none. At v = 0.08 the adaptive arm
    buys 2.5 audits per task against the schedule's 0.98, and they do not
    pay. Each audit costs v and one decision step, so it also adds
    timeouts. At v = 0.32 it buys about as many audits as the schedule
    (C7 between −0.32 and +0.21, no cell significant).
  - **C6, windowed minus stationary:** −0.07 on average; below zero in 8
    cells (rise in both q, stationary 0.7 at q = 0.32, drift at q = 0.16),
    above zero in none.
  - **C9:** no cell differs significantly.

  I6 tests the horizon and the prior strength against C7.
- **Run note:** The run was stopped by a tool time limit after 190 of its
  240 jobs. The completed jobs are complete; the driver writes a job only
  when it finishes. The 50 missing jobs (q = 0.32, v = 0.32, scenarios 1-5,
  seeds 0-9) ran separately at `fb3947d`, which changes only lint (smoke
  outputs identical to `6bfc5cb`), and were merged. The merged manifest
  names both parts.
- **Evidence:** `docs/final_evaluation/development/main-b3repair/`
  (manifest, comparisons, summary, labels); `tests/test_rollout.py`, the
  D39 tests; `docs/rollout/README.md`.

## D40. B3's horizon is one task; its C7 arms use prior strength 2 (2026-12-17)

- **Decision (TASKS.md, I6):** `RolloutSettings.tasks` is now 1 (it was
  2). The prior strength of B3's two end-to-end arms (C7) is now 2
  (`B3_PRIOR_STRENGTH` in `experiments/final_evaluation.py`); before, B3
  took B2's tuned strength, 10. These arms keep B2's tuned prior mean and
  window. The controlled variants (C6, C8, C9) use B2's tuned belief
  exactly, as before (`b9ed8b9`; see D41). Samples (16), simulated
  decisions per task (8) and query candidates (3) are unchanged.
- **How it was chosen:** We set the rule before the runs: take the
  setting with the lowest end-to-end cost of B3 with adaptive audits, the
  method as it would be used, and break ties by CPU.

  The fixed arm is the C7 ablation of that method, so it shares the
  setting, as B0-B2 share their tuned settings with their own variants.

  Data: development seeds 0-4 of the test split, q = 0.16,
  v ∈ {0.08, 0.32}, all six scenarios, horizon {1, 2, 4} × prior strength
  {2, 10}. Horizon 2 with strength 10 comes from the D39 run, same seeds.
  Cost per task, mean over the six scenarios:

  | Horizon, strength | Adaptive v=.08 | Adaptive v=.32 | Fixed v=.08 | Fixed v=.32 | C7 v=.08 | C7 v=.32 | Adaptive s/task |
  |---|---|---|---|---|---|---|---|
  | 1, 2 | **3.02** | **2.85** | 3.05 | 3.29 | −0.04 [−0.12, +0.05] | **−0.44 [−0.53, −0.36]** | 1.0-1.3 |
  | 1, 10 | 3.16 | 3.15 | 2.84 | 3.07 | +0.32 [+0.16, +0.48] | +0.07 [−0.10, +0.29] | 1.1-1.3 |
  | 2, 2 | 3.14 | 3.06 | 2.89 | 3.11 | +0.25 [+0.00, +0.50] | −0.05 [−0.29, +0.12] | 2.2-2.7 |
  | 2, 10 (D39) | 3.05 | 3.10 | 2.88 | 3.11 | +0.17 [+0.07, +0.26] | −0.01 [−0.25, +0.18] | 2.3-2.6 |
  | 4, 2 | 3.21 | 3.10 | 3.01 | 3.22 | +0.20 [−0.04, +0.41] | −0.12 [−0.29, +0.06] | 4.2-5.2 |

  C7 is pooled over the six scenarios (D43), with 95% cluster-bootstrap
  intervals over the 5 seeds. The CPU times were measured with 15 processes
  on 8 cores.
  - Horizon 1 with strength 2 is cheapest for adaptive B3 at both audit
    prices.
  - Fixed-schedule B3 is costlier there (3.05 and 3.29) than at strength 10,
    so the mean over both arms is about the same for every setting
    (3.03-3.10).
  - Fixed-schedule B3 stays far below B2 in every setting (−1.72 to −1.93
    per task, end to end).
  - Horizon 4 with strength 10 was not run. Strength 10 was the worse
    strength for adaptive B3 at horizon 1 and no better at horizon 2.
    Horizon 4 was no cheaper than horizon 1 at strength 2, and it needs
    about four times the CPU (I7).
- **Status:** decided. Furkan, 2026-12-17; the team confirmed on
  2026-12-17 (reported by Furkan), with the rule that favors the adaptive
  arm (see the caveats).
- **Why:** The pilots showed C7's sign depending on the horizon and the
  prior strength (−2.27 to +2.75). These tests settle both on the 10-module
  benchmark, as the proposal planned for December 14-18.
- **Caveats for the team:**
  - The controlled variants keep B2's belief, so C8 still compares planning
    alone. The first validation run used strength 2 in every arm. There C6
    became worse after drops, so strength 2 now applies only to the C7 arms
    (D41).
  - The rule favors the adaptive arm because it is the full method. A rule
    that weighs both arms equally gives a tie between all settings. A tie
    broken by CPU and by keeping B2's belief gives horizon 1 with strength
    10, where C7 is positive at q = 0.16. The team should choose between the
    two rules before the freeze.
  - The settings were chosen at q = 0.16 only. The validation run below
    covers the full grid.
- **Validation:** D41 checks the gate, C6-C9 and the CPU budget again on
  the full grid.
- **Evidence:** `docs/final_evaluation/development/sweep-*/`;
  `experiments/rollout.py` (`RolloutSettings`);
  `experiments/final_evaluation.py` (`B3_PRIOR_STRENGTH`).

## D41. The D40 settings on the full grid: gate, C6-C9 and compute (2026-12-17)

- **Decision:** The D40 settings pass the gate and fit the compute budget.
  Their checks on the full grid (development seeds 0-9 of the test split)
  are recorded here. Two runs:
  - `main-d40` (`1f7e82f`): every arm, strength 2 in every B3 arm;
  - `controlled-d40` (`b9ed8b9`): the controlled variants with B2's belief,
    which is the final configuration (D40).

  Controlled runs do not depend on v, so `controlled-d40` ran v = 0.08
  only.
  - **Gate (I3, again).** C8 with B2's belief at horizon 1:
    - −1.85 per task at q = 0.16 and −2.37 at q = 0.32, pooled over the
      scenarios;
    - significantly below zero in 10 of 12 cells;
    - at most +0.16 [+0.09, +0.23], at stationary 0.9 and q = 0.16.

    So B3 still passes.
  - **C7 (H3).** C7 pooled over the six scenarios, with the C7 arms at
    strength 2:

    | q, v | C7 pooled | Success | Adaptive audits/task |
    |---|---|---|---|
    | 0.16, 0.08 | +0.01 [−0.06, +0.09] | +0.007 | 2.5 |
    | 0.16, 0.32 | **−0.37 [−0.47, −0.27]** | +0.011 | 0.6 |
    | 0.32, 0.08 | +0.25 [+0.04, +0.43] | −0.005 | 2.4 |
    | 0.32, 0.32 | **−0.38 [−0.50, −0.28]** | +0.002 | 0.6 |

    Seeds 5-9 were not used to choose D40. On them, C7 at v = 0.32 is
    −0.30 [−0.46, −0.15] (q = 0.16) and −0.33 [−0.43, −0.22] (q = 0.32).
    At v = 0.32 the adaptive arm buys 0.6 audits per task instead of 0.98
    and saves more than their price: about 0.12 per task comes from audit
    spend, and the rest from later decisions.
  - **C6 (H2)** at horizon 1 with B2's belief (windowed minus stationary,
    after the change):
    - q = 0.16: rise −0.15 [−0.29, −0.01] is the only interval below zero;
      drift is −0.34 [−0.87, +0.22]; the drops and both stationary
      scenarios span zero. The stationary upper ends are +0.27 (0.7) and
      +0.25 (0.9).
    - q = 0.32: drift +1.47 [+0.77, +2.12] is above zero; rise is −0.16
      [−0.30, +0.01]; stationary 0.7 and 0.9 are below zero.
    - With strength 2 in the windowed variant (`main-d40`), C6 was worse:
      +0.15 and +0.18 on average, above zero after both drops. That is why
      the controlled variants keep B2's belief (D40).
  - **C9:** pooled −0.00; one cell differs (rise at q = 0.32, −0.34).
  - **Compute (I7).** Measured CPU per task:
    - B3 adaptive 1.11 s and fixed 0.85 s, from `main-d40`;
    - windowed, stationary and mean 0.65 s each, from `controlled-d40`;
    - all other methods 0.76 s summed.

    The final test runs 28,800 tasks per method (480 streams × 60), so it
    needs about 37 CPU-hours plus about 3 for tuning, 40 in all. The
    proposal said 42.
    These times were measured with 15 processes on 8 cores and 16
    threads. Processes that share a core run slower, so an 8-worker run
    should need less. No budget cut is needed: samples, candidates and
    simulated decisions stay as they are. Expect 4-5 hours on 8 workers,
    or about 3 hours on 14.
- **Status:** decided. Furkan, 2026-12-17; the team confirmed on 2026-12-17 (reported by Furkan).
- **Why:** D40 changed the horizon and, for the C7 arms, the prior
  strength. The gate (D39) and the compute estimate were measured at the
  old settings.
- **Evidence:** `docs/final_evaluation/development/main-d40/`,
  `controlled-d40/`; `docs/final_evaluation/README.md`, "Compute".

## D42. Timeout penalty 5 and 20, the Workload-Aware control (C10), and the label gap (2026-12-17)

- **Decision:** These are reported as development checks (TASKS.md, A1,
  A2, F1). They change no setting of the final test.
  - **Timeout penalty (A1, D17).** B0-B2 ran at λ_T = 5 and 20
    (`--timeout-penalty`) on the development streams of D31: test split,
    seeds 0-19, full grid. B0-B2 were tuned again for each penalty, because
    tuning minimizes cost and cost includes timeouts.
    - **Decisions do not change.** B0-B2 do not use prices, so a policy
      makes the same decisions at every λ_T. Success and timeout rates
      are identical, and only the cost weights move.
    - **Tuning.** At λ_T = 20 every choice equals λ_T = 10. At λ_T = 5 only
      B2's window at q = 0.16 changes, from 5 to 20.
    - **Contrasts.** No contrast changes sign in its mean over the cells.
      Contrasts driven by timeouts scale with λ_T: C2 against B0(1) is
      −6.3, −7.8 and −10.7, and C4 with adaptive B2 is +0.55, +1.00 and
      +1.90, at λ_T = 5, 10 and 20. C1 stays small (+0.20, +0.22, +0.25),
      and so do C4 and C5 for tuned B2 (between −0.03 and +0.17).
    - **H1's criterion** at the price setting chosen in D43 (q = 0.32,
      v = 0.08) holds at λ_T = 5, 10 and 20. C1 net of audit spend has no
      cell above zero, and B1 beats B0(0.7) significantly in several
      scenarios.
  - **C10 (A2).** B0-B2 ran with Workload-Aware (`--rule balanced-2`,
    combined answers and skipping as in D12) and were tuned again for this
    rule. Workload-Aware is about ten times slower per stream, so the run
    covers two price settings (q = 0.16 and 0.32, both at v = 0.08) and
    seeds 0-9, without B3.
    - **No decision depends on the reliability.** A failing module
      (confidence 0.1) gains ρ̂ − 0.1 from a query, which exceeds its price
      for every assumed ρ̂ ≥ 0.5. Once a module has an answer, asking again
      gains 0. So every method asks each failing module once and never
      again. That holds for every fixed B0, B1, B2, adaptive B2 and the
      oracle. All have the same success (0.567) and the same timeouts
      (0.433): a wrong answer is never corrected, and the task runs to the
      40-step limit. Tuning ties and picks c = 1.0, strength 2 and three
      audits per task.
    - **C4 and C5 are exactly 0** in every cell: B2 and adaptive B2 make
      B1's decisions.
    - **C1 is −1.05 [−1.10, −1.00]** at both q, and below zero in all 12
      cells, **without any learning.** B1's audits take 2.95 of the 40
      steps per task. In the 43% of tasks that time out, those steps would
      otherwise be failed executions at 1 each. 0.433 × 2.95 = 1.28 is
      exactly the difference in `non_audit_cost`. The audit price
      (2.95 × 0.08 = 0.24) brings it to −1.05.
    - **Conclusion.** C10 confirms D12: under Workload-Aware a learned
      reliability neither helps nor hurts decisions. Its C1 must not be
      read as support for H1. The same step effect exists under
      Query-Until-Confident, smaller, and it matters for H1's C1 test
      (D43, "Caveat for the team").
  - **Label gap (F1).** The driver now writes `label_counts.csv` and
    `labels.csv` (`b44ad65`). The gap is audited minus overall accuracy,
    end to end, pooled over the 24 cells of the D39 run, seeds 0-9. At the
    three main reliability levels:

    | Method | 0.6 | 0.7 | 0.9 |
    |---|---|---|---|
    | B1 | +0.025 | +0.016 | +0.017 |
    | B2 | −0.003 | +0.008 | +0.010 |
    | adaptive B2 | +0.009 | −0.008 | +0.016 |
    | B3 adaptive | +0.016 | +0.010 | +0.006 |
    | B3 fixed | +0.008 | +0.000 | +0.006 |
    | collector | +0.030 | +0.018 | +0.012 |

    The standard errors of the audited accuracy are about 0.011, 0.006 and
    0.003. The gap is small and positive, as in D35 (+0.003 to +0.032).
    B3's adaptive audit timing does not widen it. The drift levels between
    0.6 and 0.9 have 20-100 audits each, so their gaps are noise
    (±0.3).
- **Status:** decided. Furkan, 2026-12-17, with Alperen's items A1 and
  A2 (Furkan supported A1, F2); the team confirmed on 2026-12-17 (reported by Furkan).
- **Why:** The proposal promised the timeout sensitivity, the Workload-Aware
  control and a label-gap report for every setting.
- **Run note:** The first λ_T = 5 run was stopped by hand after its
  tuning, because the tool that launched it would have cut it off at two
  hours. The rerun reused that tuning (`--choices-from`, the first run's
  manifest), and its manifest records the choices.
- **Evidence:** `docs/final_evaluation/development/timeout-5/`,
  `timeout-20/`, `c10-balanced/`; `main-b3repair/labels.csv`.

## D43. The price setting and the exact test of each hypothesis (2026-12-17)

- **Decision (TASKS.md, A3):** Each hypothesis is decided in one price
  setting. The rows below are those of the final run's `comparisons.csv`.
  Every other cell is reported as description. Intervals are the driver's
  95% paired cluster-bootstrap intervals (D23), 20 master seeds.
  - **H1: q = 0.32, v = 0.08.**
    - *A qualifying B0* is a fixed value that differs from tuned B0's
      value, is at most 0.2 from the true reliability throughout the
      stream, and is not 1.0. D29 excludes the degenerate 1.0. At this
      setting tuned B0 is 0.9, so the qualifying values are 0.7 and 0.8,
      plus 0.6 for stationary 0.7.
    - *Supported* if both hold:
      - C2: in at least one scenario, B1 minus a qualifying B0 has an
        interval below zero;
      - C1: in no scenario does `non_audit_cost` have an interval above
        zero.
    - *Contradicted* if `non_audit_cost` has an interval above zero in
      some scenario, or if no C2 row with a qualifying B0 is below zero.
  - **H2: q = 0.16, the rise (0.7 → 0.9).** Controlled runs do not depend
    on v, so the rows with v = 0.08 are read.
    - *Supported* if both hold:
      - C6 in `rise 0.7-0.9` (tasks 30-59) has an interval below zero;
      - in both stationary scenarios, C6 is not significantly above +0.5,
        that is, the lower end of its interval is below +0.5. This is the
        wording of `docs/baselines/README.md` (D25).
    - *Contradicted* if C6 has an interval above zero after the change in
      any of the four change scenarios.
  - **H3: q = 0.32, v = 0.32, C7 pooled over the six scenarios** (scenario
    `pooled`, `0526b01`).
    - *Supported* if pooled C7 cost has an interval below zero and pooled
      C7 success has no interval below zero.
    - *Contradicted* if pooled C7 is below zero in none of the four price
      settings. The per-scenario C7 rows are description.
- **Caveat for the team (H1; found with C10, D42):** An audit uses one of
  the task's 40 steps. In a task that times out, that step would otherwise
  be a failed execution, which costs 1. `non_audit_cost` therefore credits
  B1 with the audit steps of its timed-out tasks: about 0.09 per task at
  q = 0.32, and up to 0.14 in the drift, the drop to 0.6 and stationary
  0.7.
  - Charge each such step as a failed execution, that is
    `cost − audit_cost + timed_out × n_audits`, computed from `tasks.csv`.
    Then C1 at q = 0.32, v = 0.08 is above zero in three scenarios:
    - drift +0.10 [+0.004, +0.20];
    - drop to 0.6 +0.11 [+0.05, +0.19];
    - drop to 0.7 +0.05 [+0.004, +0.10].

    At q = 0.16 the drift is above zero under both counts.
  - The adjusted count is an approximation. The step could also have been
    a query, or the step that saves the task.
  - So H1's C1 condition depends on how the audit's step is counted. The
    team should decide before the freeze which count the test uses:
    `non_audit_cost` as above, the step-adjusted cost, or both. Both can
    be computed from the final `tasks.csv` without code changes.
  - This draft recommends both, the stricter reading. "Beyond its audit
    spend" should also exclude what the audit's step saves. Furkan, as
    H1's owner, has not decided yet.
  - H3 is robust to the same adjustment. Pooled C7 at q = 0.32,
    v = 0.32 stays −0.33 [−0.46, −0.21].
  - **Resolved in D45:** H1's C1 test charges the audit's step and uses
    the 0.5 margin of D25.
- **Status:** decided, as amended by D45 (H1) and D46 (H2). Furkan,
  2026-12-17, for Alperen's item A3; the team confirmed on 2026-12-17
  (reported by Furkan). H3 is unchanged.
- **Why each setting** (development seeds 0-9; B0-B2 from the D39 run,
  B3 from D41):
  - **H1.** At q = 0.32, v = 0.08:
    - `non_audit_cost` spans zero in all six scenarios (−0.07 to +0.08),
      and so it does at λ_T = 5 and 20 (D42);
    - B1 beats a qualifying B0 in four scenarios: B0(0.7) after the drop to
      0.6 (−1.62 [−2.08, −1.18]), the rise (−0.28) and stationary 0.9
      (−0.31), and B0(0.6) in stationary 0.7 (−2.03).

    At q = 0.16 the second condition fails: after the drift B1 costs
    +0.31 [+0.08, +0.57] beyond its audit spend. At v = 0.32, B1's
    audits make C2 weaker, while `non_audit_cost` does not depend on v.
  - **H2.** At horizon 1, only the rise at q = 0.16 has an interval below
    zero (−0.15 [−0.29, −0.01]). Both stationary scenarios stay below +0.5
    (upper ends +0.27 and +0.25), and no change scenario is above zero. At
    q = 0.32, C6 is +1.47 [+0.77, +2.12] after the drift, which would
    contradict H2. The development result at q = 0.16 is weak: its upper
    end is −0.01.
  - **H3.** At v = 0.32, pooled C7 is −0.38 [−0.50, −0.28] at q = 0.32 and
    −0.37 [−0.47, −0.27] at q = 0.16, with no success loss. At v = 0.08
    the adaptive arm buys 2.5 audits per task and C7 is ≥ 0. We chose
    q = 0.32 because D40's sweep did not use it: its estimate is not biased
    by that choice. On seeds 5-9 it is −0.33 [−0.43, −0.22]. Pooling the
    six scenarios gives one test per setting instead of six unadjusted
    ones. The proposal states H3 per price setting, with no scenario.
- **Evidence:** `docs/final_evaluation/development/main-b3repair/`,
  `main-d40/`, `controlled-d40/`, `timeout-5/`, `timeout-20/`; the
  `non_audit_cost` metric (`4ed610f`).

## D44. Freeze record (2026-12-17)

- **Decision:** This record freezes the final test (TASKS.md, A4). From
  here on nothing in `experiments/` or `src/` changes before the final run,
  and the run happens once.
  - **Code.** `experiments/` and `src/` as of `d15e8e4` (D45's C1 metric,
    on top of `b9ed8b9`). Commits after it change only documents and the
    report. The final run starts from the pushed HEAD of `project`; its
    manifest records the commit, and its `experiments/` and `src/` must
    equal `d15e8e4`'s.
  - **Benchmark (D29).** 10-module all-AND graphs from the source
    generator (edge probability 0.3, 3 failing modules, confidences
    1.0/0.1); the six scenarios of 60 tasks; q ∈ {0.16, 0.32} ×
    v ∈ {0.08, 0.32}; λ_T = 10; 40 steps per task; audit cap 3; uniform
    audit pick among the unaudited answers of the last 5 tasks (D28);
    Query-Until-Confident with combined answers.
  - **B0-B2.** The final run tunes them itself on development-split seeds
    0-9. The tuning is deterministic and reproduces these choices of
    `docs/final_evaluation/results/manifest.json`, all with B1/B2 prior
    strength 10, one audit per task and window 5:
    - q = 0.16: tuned B0 = prior mean 0.8; best B0 0.8 (0.9 after the
      drop to 0.6);
    - q = 0.32: tuned B0 = prior mean 0.9; best B0 0.9.
  - **B3 (D39-D41).** `RolloutSettings()`: 16 samples, a one-task horizon,
    8 simulated decisions per task, 3 query candidates, sampled ρ. The C7
    arms use prior strength 2 with B2's prior mean and window; the
    controlled variants use B2's belief. The full B3 runs, not the fallback
    (D39).
  - **Seeds.** Test split, master seeds 20-39, one stream per seed,
    scenario and price setting (480 paired streams). They are used once.
  - **Tests of the hypotheses.** D43 as amended by D45 (H1) and D46 (H2);
    contrasts and bootstrap as in D23, D25, D29 and D37. In short:
    - H1 at q = 0.32, v = 0.08: C2 below zero against a qualifying B0 in
      at least one scenario, and C1 `beyond_audit_cost` with an upper end
      below +0.5 in every scenario;
    - H2 at q = 0.16: C6 after the rise below zero, and C6 with an upper
      end below +0.5 in both stationary scenarios;
    - H3 at q = 0.32, v = 0.32: pooled C7 cost below zero, and pooled C7
      success not below zero.
  - **Run.** `PYTHONPATH=src python -m experiments.final_evaluation
    --final --workers 8 --output experiments/results/final-step05`.
    - Start it so that it outlives the terminal (for example `nohup`). The
      driver cannot resume a stopped run; if it stops, start again in a
      new folder at the same commit, without opening `tasks.csv`, and
      record this here.
    - Expected compute: about 40 CPU-hours, 4-5 hours on 8 workers (D41).
  - **Outputs.** Commit `manifest.json`, `comparisons.csv`, `summary.csv`
    and `labels.csv` to `docs/final_evaluation/final/`; `tasks.csv` too
    if its size allows (about 80 MB for the final grid). Do not run
    again.
- **Checklist (A4, F5)**, at `d15e8e4`:
  - [x] Tests: 105 of 106 pass in Python 3.12. `test_modular_policy` needs
    the SCIP executable, which this machine lacks; CI installs it. The
    leak tests (`tests/test_task_stream.py`, V8/V9) pass.
  - [x] `final_evaluation.py --smoke --workers 2` finishes and writes all
    six files. Its B0-B2 rows equal those of the smoke run at `6bfc5cb`;
    only B3's rows differ, as D40 intends.
  - [x] B3 and fallback decisions decided (D38-D41).
  - [x] Price settings and tests decided (D43, D45, D46). D35 decided.
  - [x] Working tree clean and HEAD pushed. `--final` checks this again
    when it starts.
- **Run note (A5, A6):** The final run started on 2026-12-17 at 13:11:43
  from HEAD `3ca81ec`, whose `experiments/` and `src/` equal `d15e8e4`'s;
  its manifest records `checkout_has_changes: false`. It ran once, on 8
  workers, and ended at 17:45:40 with exit code 0 (4 h 34 min). Tuning
  reproduced the choices above. The task table records 33.2 CPU-hours of
  decisions, three quarters of them B3's. The outputs are in
  `docs/final_evaluation/final/`, `tasks.csv` as `tasks.csv.gz` (81 MB as
  text, 5.8 MB compressed). Results: D47.
- **Status:** decided. Furkan, 2026-12-17; the team approved the draft on
  2026-12-17 (reported by Furkan). The draft named `b9ed8b9`; the code
  moved to `d15e8e4` for D45, under the authority Furkan gave for H1's and
  H2's tests. Alperen runs the final test (TASKS.md, A5).
- **Why:** The proposal and TASKS.md ask for one record of the frozen
  settings, commit and seeds before the final run.

## D45. H1's C1 test charges the audit's step and uses the 0.5 margin (2026-12-17)

- **Decision (amends D43, H1):**
  - **Metric.** C1's condition uses `beyond_audit_cost` (`d15e8e4`):
    cost − audit cost + timed_out × n_audits. Each audit in a task that
    timed out is charged as one failed execution, the most its step could
    have cost otherwise (a query costs q < 1). `non_audit_cost` stays as
    a reported metric.
  - **Margin.** D25 counts a difference below 0.5 per task as no practical
    difference. C1 becomes a non-inferiority test with this margin. It
    holds if, at q = 0.32 and v = 0.08, the upper end of the C1
    `beyond_audit_cost` interval is below +0.5 in every scenario.
  - **H1 is supported** if that holds and C2 is below zero against a
    qualifying B0 in at least one scenario (C2 unchanged from D43).
  - **H1 is contradicted** if either:
    - the lower end of C1 `beyond_audit_cost` is above +0.5 in some
      scenario, so B1 costs significantly more than 0.5 per task beyond
      its audit spend; or
    - no C2 row with a qualifying B0 is below zero.

    Otherwise H1 is reported as not supported, without a contradiction.
  - The price setting stays q = 0.32, v = 0.08. D43's zero-margin
    reading, with `non_audit_cost`, is reported as description.
- **Status:** decided. Furkan, owner of H1, delegated the choice of H1's
  and H2's tests on 2026-12-17, before the freeze. Recorded here for the
  team.
- **Why:**
  - **Step charge.** C10 showed the effect (D42). An audit takes one of
    the task's 40 steps, and in a task that times out that step would
    otherwise be a failed execution. Without the charge, C1 credits B1
    with up to 0.14 per task that comes from audits taking steps, not
    from learning. "Beyond its audit spend" should exclude both the
    audit's price and its step.
  - **Margin.**
    - The charge is an upper bound, so with a zero margin H1 would be
      contradicted over differences of +0.05 per task. D25 and the
      proposal call such differences small.
    - A zero-margin "not significantly costlier" test also passes
      whenever the interval is wide. The non-inferiority test needs
      enough precision to show that the excess is small.
    - H2's constant-reliability condition uses the same margin and the
      same form (D46).
  - **C2** uses total cost. The audit's step is a real consequence of
    auditing there (`docs/baselines/README.md`, "Cost accounting"), so C2
    is unchanged.
- **Development check** (seeds 0-9, the D39 run). C1 at q = 0.32,
  v = 0.08:

  | Scenario | `non_audit_cost` | `beyond_audit_cost` |
  |---|---|---|
  | stationary 0.9 | +0.00 [+0.00, +0.00] | +0.00 [+0.00, +0.00] |
  | stationary 0.7 | +0.08 [−0.14, +0.29] | +0.22 [−0.01, +0.44] |
  | drop 0.9-0.7 | −0.02 [−0.05, +0.03] | +0.05 [+0.004, +0.10] |
  | rise 0.7-0.9 | −0.07 [−0.25, +0.10] | −0.01 [−0.18, +0.16] |
  | drop 0.9-0.6 | −0.02 [−0.08, +0.05] | +0.11 [+0.05, +0.19] |
  | drift 0.9-0.6 | −0.04 [−0.14, +0.05] | +0.10 [+0.004, +0.20] |

  - Every upper end of `beyond_audit_cost` is below +0.5 (largest +0.44,
    stationary 0.7), so the C1 condition holds there.
  - At q = 0.16 it fails: drift +0.47 [+0.23, +0.72], and the drop to 0.7
    has its upper end at +0.54. So the price setting does not change.
  - With 20 seeds the final intervals should be about 1/√2 as wide.
- **Deviation from the proposal:** The proposal's H1 reads "not
  significantly costlier than tuned B0 beyond its audit spend". This
  decision adds the step charge and D25's margin. The report states the
  deviation and also gives the proposal's reading.
- **Evidence:** `experiments/final_evaluation.py` (`comparisons`,
  `beyond_audit_cost`); `tests/test_final_evaluation.py`
  (`test_c1_charges_audit_steps_of_timed_out_tasks`); D42, C10.

## D46. H2's constant-reliability test is strict; the belief stays (2026-12-17)

- **Decision (amends D43, H2):**
  - **Constant reliability.** "Costs at most .5/task more" is tested as
    non-inferiority. In both stationary scenarios at q = 0.16, the upper
    end of C6's interval must be below +0.5. D43, following D25, asked
    only that the lower end be below +0.5, and a wide interval passes
    that.
  - **After the change: unchanged.** C6 after the rise at q = 0.16 must
    have an interval below zero. H2 is contradicted if C6 is above zero
    after any of the four changes at q = 0.16.
  - **No change to the beliefs or the analysis window.** Windowed B3 keeps
    B2's tuned windowed belief, as the proposal states, and stationary B3
    keeps the same prior without the window.
- **Status:** decided. Furkan delegated the choice of H1's and H2's tests
  on 2026-12-17, before the freeze. Recorded here for Alperen, owner of H2,
  and the team.
- **Why the test changed:** It now has the same form as H1's C1 condition
  (D45). It is also closer to the proposal's "costs at most .5/task
  more", which a strict test shows with confidence.
- **Why nothing else changed.** The weak development result comes from
  the data, not from a bug. Means over the tasks after the change, from
  `controlled-d40`:

  | q | Scenario | True ρ | Belief, windowed / stationary | Cost, windowed / stationary | Queries, windowed / stationary |
  |---|---|---|---|---|---|
  | 0.16 | rise 0.7-0.9 | 0.9 | 0.82 / 0.77 | 1.37 / 1.52 | 7.2 / 7.5 |
  | 0.16 | drop 0.9-0.7 | 0.7 | 0.79 / 0.87 | 3.48 / 3.34 | 13.3 / 12.1 |
  | 0.32 | drift 0.9-0.6 | 0.6 | 0.84 / 0.84 | 8.13 / 6.66 | 15.2 / 13.2 |

  - **After the rise**, the windowed belief is closer to the truth, and
    windowed B3 asks less and costs less.
  - **After a drop**, the windowed belief is also closer to the truth. But
    a lower assumed reliability makes the planner ask more, and at these
    prices more questions do not repay their cost.
  - **At q = 0.32** the prior (mean 0.9, strength 10) outweighs the
    window's five or so audits, so the windowed belief hardly moves. Its
    spread from task to task raises timeouts after the drift.
  - **A faster-adapting belief** (strength 2) made C6 worse after both
    drops (D41).
  - **Changing the belief or the window** to improve C6 would tune H2's
    own test on its development data and depart from the proposal.
- **Development check** (seeds 0-9, `controlled-d40`, q = 0.16):
  - after the rise, −0.15 [−0.29, −0.01];
  - stationary upper ends +0.27 (0.7) and +0.25 (0.9), both below +0.5;
  - no change scenario above zero.

  With 20 seeds the rise's interval should be about ±0.10 instead of
  ±0.14, so H2 can still miss its first condition. That is a risk of the
  result, not of the test.
- **Evidence:** `docs/final_evaluation/development/controlled-d40/`; D41,
  C6.

## D47. Results of the final test (2026-12-17)

- **Decision:** The frozen tests (D43 as amended by D45 and D46) applied to
  the final run (D44's run note) give: **H1 supported, H2 contradicted, H3
  supported.** `experiments/analyze_final.py` reads the rows of
  `comparisons.csv` that the tests name and writes
  `docs/final_evaluation/final/analysis/results.md` and `verdicts.json`;
  `experiments/analyze_failures.py` writes `failures.md` from the task
  table. Neither reruns a policy, and no setting changed after the run.
  Intervals are 95% paired cluster-bootstrap intervals over the 20 master
  seeds; negative favors the first method.
- **H1 (q = 0.32, v = 0.08; tuned B0 = 0.9): supported.**
  - C2: B1 is cheaper than a qualifying B0 in all six scenarios: B0(0.7)
    in five (stationary 0.9 −0.42 [−0.49, −0.34], drop to 0.7 −0.61,
    rise −0.46, drop to 0.6 −1.46, drift −1.32), B0(0.6) under constant
    0.7 (−1.95 [−2.48, −1.39]). Against B0(0.8), the other qualifying
    value, B1 is never cheaper (above zero after the drop to 0.7 and under
    constant 0.9, by at most +0.09).
  - C1 beyond audit spend: every upper end is below +0.5 (largest +0.38,
    constant 0.7); two intervals lie above zero but inside the margin
    (drop to 0.7 +0.08 [+0.03, +0.14], drop to 0.6 +0.14 [+0.06, +0.24]).
  - The proposal's zero-margin reading (net of the audit price only) is
    met too: no C1 `non_audit_cost` interval lies above zero.
  - Description: pooled, B1 costs as much as tuned B0 (C1 +0.05
    [−0.01, +0.12]) with slightly lower success (−0.003 [−0.005, −0.001]),
    and much less than the oracle (C3 −0.91 [−1.04, −0.78]), whose true low
    reliability makes Query-Until-Confident ask until the step limit.
    Learning protects against a wrong fixed value; it does not beat a
    well-tuned one.
- **H2 (q = 0.16, controlled): contradicted.**
  - C6 after the rise is −0.12 [−0.20, −0.04], below zero, and both
    constant scenarios have upper ends below +0.5 (0.9: +0.09 [+0.04,
    +0.14]; 0.7: −0.11 [−0.26, +0.05]). Both conditions for support hold.
  - But C6 after the drop to 0.7 is +0.31 [+0.04, +0.57], above zero, and
    D46 makes any change scenario above zero a contradiction, which takes
    precedence. The drop to 0.6 (−0.00 [−0.59, +0.63]) and the drift
    (+0.19 [−0.53, +0.84]) are undecided.
  - Why (`failures.md`): after the drop to 0.7 the windowed belief is
    closer to the truth (mean error 0.128 against 0.159) and comes back
    within 0.1 of it after 6 tasks, while the stationary belief does not
    within the 30 tasks. But B3 with the lower estimate asks more and times
    out more often (+0.22 of the +0.31 is timeouts, success −0.022
    [−0.038, −0.005]). A better estimate led to worse decisions.
  - Description: the plug-in contrasts show no gain from the window
    either. B2 minus B1 has no interval above or below zero, controlled
    (C4) or end to end (C5), except end to end under constant 0.9 at
    q = 0.16 (−0.08 [−0.16, −0.00]); the fast-adapting
    B2 (strength 2, W = 10) costs more than B1 in most cells (C4 +0.64 and
    +1.42 on average at q = 0.16 and 0.32).
- **H3 (q = 0.32, v = 0.32): supported.**
  - Pooled C7 is −0.23 [−0.36, −0.10]; pooled success differs by −0.001
    [−0.006, +0.004]. Adaptive B3 bought 0.62 audits per task instead of
    0.98 and asked fewer questions (−0.15/task in queries, −0.12 in
    audits). All six scenario means are negative; only constant 0.9 is
    significant alone (−0.27 [−0.38, −0.16]).
  - Description: C7 is also below zero at q = 0.16, v = 0.32 (−0.18
    [−0.25, −0.12]) and above zero at both v = 0.08 settings (+0.24 and
    +0.45), where adaptive B3 buys about 2.5 audits per task and each takes
    a step. Audit timing pays when audits are dear, not when they are
    cheap.
  - Secondary: controlled B3 minus B2 (C8) is −1.93 [−2.08, −1.76] and
    −2.32 [−2.44, −2.20] pooled at q = 0.16 and 0.32, below zero in 10 of
    12 cells and above it only under constant 0.9 at q = 0.16 (+0.08),
    with success +0.05; most of it is fewer failed executions
    (−1.88/task) and timeouts (−0.52). Sampling ρ instead of using the mean
    (C9) is −0.04 and −0.07 pooled, below zero in 2 cells of 12 and above
    it in none.
- **Failure analysis (`failures.md`):**
  - About half of B0-B2's cost comes from the 9% of tasks that time out
    (31 per task on average, against 2.9 for solved tasks). In those
    tasks a wrong answer persists and the robot alternates questions
    (about 25) and failed executions (about 15).
  - The oracle and the fast B2 time out more (15-16%) in query loops
    (33-34 questions per timed-out task): with a low assumed reliability
    Query-Until-Confident cannot reach its threshold.
  - B3 halves the timeouts (4.3-4.7%) and cuts failed executions from
    2.6 to 0.7 per task, because its futures treat a failed execution as
    evidence (D39). Its remaining timeouts are query loops at reliability
    0.6-0.7 (about 35 questions each).
  - Label gap: audited answers were 0.2-2.7 points more accurate than all
    answers; adaptive B3's gap is the smallest (0.2-0.8 points).
- **Deviations:** none from D44's protocol. The analysis code was written
  before the run (on the smoke run's files) and committed after it, with
  the outputs, in `3baba24`; it changed after the run only in style and
  in which change scenario the recovery figure shows (the drop to 0.7,
  which decides H2, instead of the drop to 0.6).
- **Status:** decided. Recorded by Furkan, 2026-12-17, under the authority
  the team gave for the remaining work. H1's analysis is Furkan's (F6),
  H2's Alperen's (A7), H3's İbrahim's (I8); each owner should read their
  part.
- **Evidence:** `docs/final_evaluation/final/` and its `analysis/`
  folder.

## D48. A live demo of the methods, outside the evaluation (2026-12-17)

- **Decision:** `demo/` adds a Streamlit page for the talk
  (`streamlit run demo/app.py`, `demo/README.md`). It runs two methods of
  the final evaluation side by side on one stream and shows:
  - each task's steps, with the hidden truth behind them (whether each
    answer was right);
  - the reliability each method assumed and its Beta belief;
  - the costs.
- **How:**
  - `demo/trace.py` repeats `experiments.protocol.run_stream` with the same
    seeds and calls and keeps each task's steps. The steps come from
    `TaskOutcome.decisions`, and whether each answer was right from the
    stream's evaluator records. `build` makes each method as `evaluate`
    does, from the final run's `manifest.json`.
  - No experiment code changed. The hook in `run_task` that we had planned
    in chat was not needed.
  - `tests/test_demo_trace.py` checks, for all 13 end-to-end methods, B3
    included, that the traced costs, counts and assumed reliability equal
    `evaluate`'s rows.
- **Seeds:** the development split, seeds 0-9. The test seeds 20-39 are not
  offered; they were used once, by the final run (D44).
- **Presets:** chosen after running seeds 0-9 of each preset's setting, to
  show each mechanism clearly. Each preset quotes the final test's number
  beside the stream's.
  - *Execution loop*, drop 0.9-0.6, q = v = 0.32, seed 1: B0-tuned 5.55 vs
    B3-adaptive 3.84 per task. Over the ten seeds the difference ranged
    from −0.56 to +5.85, median +2.0; task 41 shows B0's loop.
  - *Tracking a drop*, drop 0.9-0.7, q = 0.16, v = 0.08, seed 4: B2 is
    back within 0.1 of the truth after 3 tasks, B1 never. B2's recovery
    over the ten seeds ranged from 0 to 18 tasks, and once it never
    recovered; B1 never recovered in seven seeds.
  - *Cheap and dear audits*, drop 0.9-0.6, q = 0.32, seed 1: adaptive minus
    fixed B3 is +0.48 at v = 0.08 and −1.34 at v = 0.32. The second value
    is larger than usual: over the ten seeds it ranged from −1.74 to
    +0.68. The page quotes the final test's +0.45 and −0.23.
- **Why:** The talk should show the mechanisms behind the numbers:
  - the execution loop;
  - a belief tracking a drop;
  - the price of audits.

  One stream is an example, not evidence; the page says so.
- **Also:**
  - `pyproject.toml` gains a `demo` extra (streamlit, plotly) and a mypy
    override for plotly, which has no type stubs.
  - `.streamlit/config.toml` sets the slides' colors.
  - `demo/screenshots/` holds a fallback for the talk.
- **Status:** decided. Recorded by Furkan, 2026-12-17, under the authority
  the team gave for the remaining work; the team rehearses with it.
- **Evidence:** `demo/`, `tests/test_demo_trace.py`.

## D49. Report and slide corrections after the review of 2026-12-25 (2026-12-25)

- **Decision:** The team received a review of the final report on
  2026-12-25. Its four points were checked against the repository and the
  final run, and all four hold:
  1. **H1 in the abstract.** "In every scenario" held only in H1's setting
     (q = 0.32, v = 0.08), but the sentence spoke of all 480 streams. In the
     other settings H1's conditions fail in several scenarios. At q = 0.16,
     B1 beats no qualifying B0 significantly in four scenarios (v = 0.08)
     and in all six (v = 0.32), and C1's upper end under drift is +0.63. At
     q = v = 0.32, the rise has no significant C2. The abstract now says
     that each hypothesis was tested in one of the four settings.
  2. **Horizon.** The B3 section said the reference policy buys the
     fixed-schedule audit at the next task's start. With the one-task
     horizon (D40), no simulated future reaches the next task:
     `future_count` is 0 in `experiments/rollout.py`. The sentence now says
     that the reference policy never audits. The section adds that the
     proposal planned two tasks, and that the planner does not count an
     audit's value for later tasks. In the abstract and the introduction,
     "later decisions" became "the rest of the task".
  3. **B3's lead is not evidence for auditing.** C8 and B3's lead over
     every baseline come from failed executions and timeouts, not from
     audits:
     - C8 (controlled, same audits), at q = 0.16 and 0.32: questions +0.21
       and +0.32, failed executions −1.62 and −2.13, timeouts −0.52 and
       −0.51.
     - End to end, at q = v = 0.32 against tuned B0: −2.07 in total, made
       of failed executions −2.19, timeouts −0.45, questions +0.37 and
       audits +0.20.

     The abstract, the C8 paragraph and the conclusion now say so. Only C7,
     where both arms use failed executions as evidence, isolates auditing.
  4. **Individual contributions.** The report named only an owner per
     hypothesis. A new section, "Individual Contributions", before
     Reproducibility, gives each member's items as TASKS.md lists them,
     says that most commits after 5 December were made from Furkan's
     account, and names who presents which slides. The team confirmed the
     division of work in TASKS.md on 2026-12-25. The draft it came from
     (`report/contributions_draft.md`, commit `a6d5f3c`) was removed.
  5. **Timeout penalties 5 and 20 for B3.** A second note listed where the
     report did less than the proposal promised. The one-task horizon and
     the horizon and prior tests on 5 seeds and one query price were
     already stated. The penalties 5 and 20 were run for B0-B2 only (D42),
     and the report did not say that B3 was not run. B3 weighs the penalty
     when it plans (`timeout_penalty` in `experiments/rollout.py`), so its
     decisions would change. The report now says that B3's results, H2 and
     H3 included, hold for a penalty of 10 only.
  6. **Signals the belief ignores.** The report said that no method uses
     unaudited answers, agreement with robot outputs or task outcomes. B3's
     futures do use the person's answers and the current task's failed
     executions to draw the hidden values, so the sentence now says that
     the belief uses none of them. The reliability belief is still updated
     by audit results only.
- **Slides:** the overview, contrasts, lessons and conclusion slides changed
  in the same way: H1's setting, the cause of B3's lead, and "the rest of
  the task".
- **Status:** decided. Furkan, 2026-12-25; the team confirmed all six
  points and the division of work on 2026-12-25 (reported by Furkan).
- **Evidence:** `report/Report.tex` and `report/Report.pdf` (12 pages with
  the references), `TASKS.md`, `docs/final_evaluation/final/tasks.csv.gz`
  and `comparisons.csv`.

## D50. Report and slides for submission (2026-12-26)

- **Context.** The course asks for a report of 5 to 8 pages in its IEEE
  template, with a section on each member's contributions, and for slides as a
  PDF. `report/Report.tex` has 12 pages and another layout.
- **Decision.**
  1. `report/ieee/YZV406E_Report.tex` (8 pages) is the report to submit.
     `report/Report.tex` stays as the longer version.
  2. **Exploratory check.** The report adds a check that was not planned:
     B3 without audits, and with an audit at every second task
     (`report/ieee/no_audit_check.py`, results in `no_audit_check.csv`). It
     ran after the final test, on development seeds 0-9 only. At q = v = 0.32
     B3 without audits was the cheapest arm: 3.59, against 3.98 with adaptive
     audits, 4.01 at every second task and 4.36 at every task. The verdicts of
     D47 do not change, but the report now says that H3's gain probably comes
     from auditing less, not from better timing.
  3. **Wording.** B1 starts from tuned B0's value, so the report no longer
     calls it insurance against a wrong value. It gives the pooled C1 in all
     four price settings, names the conditions of the pilot numbers, says that
     seeds 0-19 were first a test set (D31), and calls the use of failed
     executions the likely, not the proven, cause of B3's lead.
  4. **Contributions** follow the proposal's division of work and TASKS.md.
  5. **Slides** (`slides/build_slides.py`) follow the new report. The script
     draws the charts from `docs/final_evaluation/final/`.
  6. This repository is public, so e-mail addresses and student numbers are
     only in the submitted PDF (`report/ieee/contact.tex`, not in git).
  7. `tabulate` is now a dependency, because `analyze_final.py` needs it.
- **Status:** prepared by Alperen, 2026-12-26. İbrahim and Furkan have not
  reviewed it yet.
- **Evidence:** `report/ieee/`, `slides/`.

## D51. The demo starts without Streamlit's e-mail question (2026-12-27)

- **Decision:** `.streamlit/config.toml` sets `showEmailPrompt = false`
  under `[server]`.
- **Why:** on its first run Streamlit asks for an e-mail address and saves
  the answer in the user's home folder. On Furkan's computer that write was
  denied and the demo did not start. The demo needs neither the question nor
  the folder.
- **Status:** agreed with Furkan, 2026-12-27 (pending team).
- **Evidence:** `.streamlit/config.toml`; with the setting, the server
  started on the same computer without the question.

## D52. One version of each method in the demo and the report (2026-12-27)

- **Decision:** the demo and `report/ieee/` show B0, B1, B2 and B3 as one
  method each:
  - B0 is the fixed value that was cheapest on development streams (tuned B0);
  - B1 learns from all audits;
  - B2 learns from audits of the last 5 tasks;
  - B3 chooses when to audit (adaptive B3).
- **Comparison runs:** H1 and H3 were tested against other settings, so the
  report still names these where a test needs them: the wrong fixed values, the
  oracle, and B3 on a fixed audit schedule. They no longer have rows in the
  method table or bars in the cost figure, and the text does not give their
  costs. The H3 section and the contrast figure still show that B3 cost more
  than the fixed schedule at v = 0.08 (C7: +0.24 and +0.45).
- **Demo:** the menus offer the four methods. The two audit presets now compare
  B2 with B3, because they compared two versions of B3. The screenshots are new.
- **Why:** the versions (tuned, best, fast, adaptive, fixed) confused readers.
- **Not changed:** no experiment, result, criterion or verdict. The result files
  and `METHODS` in `demo/trace.py` keep every version. The slides and the older
  `report/Report.tex` still use the old names.
- **Status:** agreed with Furkan, 2026-12-27 (pending team).
- **Evidence:** `demo/`, `report/ieee/`.

## D53. Audits as insurance against a bad start (2026-12-27)

- **Decision:** the report and the slides present audits as insurance for B1:
  they rarely pay off when the first guess about the person is good, and they
  avoid a large loss when it is too low. This replaces point 3 of D50 where it
  dropped the word insurance, because the wrong start is now tested.
- **Check (exploratory, development seeds 0-9, after the final test):**
  1. `report/ieee/wrong_start_check.py`: B0 and B1 start from the same value
     (.6, .7, .8 or .9). From .6, B1 was cheaper in all four price settings:
     -2.19 and -1.95 per task at q = 0.32, -0.61 and -0.37 at q = 0.16. From .8
     and .9 the difference was between -0.14 and +0.32.
  2. `report/ieee/no_audit_check.py --start 0.6`: B3 with and without audits at
     q = v = 0.32. Audits did not help: +0.06 [-0.11, +0.25].
- **Limits the text must keep:** B0 from .9 without audits is cheaper than B1
  from .6, so audits do not replace a good guess. The effect was not seen for
  B3. A small pilot on seeds 0-4 (B1) and 0-2 (B3) came first, so the check was
  not planned blind.
- **Not changed:** the final test, its seeds (20-39, not read), the criteria and
  the verdicts of D47.
- **Slides:** one new slide after H1; the H1, discussion and conclusion slides
  follow it. The PDF was printed on Windows, so its font is Arial, not Avenir
  Next; `slides/build_slides.py` on a Mac gives the old font.
- **Status:** agreed with Furkan, 2026-12-27 (pending team).
- **Evidence:** `report/ieee/wrong_start_check.csv`,
  `report/ieee/wrong_start_b3.csv`, `report/ieee/`, `slides/`.

## D54. The physical Fetch pilot in the report, and one set of names (2026-12-27)

- **Context.** `experiments/fetch_abc.py` and its results (`2c4942a`, İbrahim)
  were in the repository but not in the report or in this log. Its result
  bears on D53: audits did not pay off there, even from a low start.
- **Decision.**
  1. The report has a short section on the pilot, and names it in the
     limitations, the conclusion and the contributions. The slides have a
     backup slide.
  2. **Result.** With audits (arm A) a task cost 0.22 to 0.38 more than without
     them (arm C) in all four cases, with every interval above 0. The audit's
     information alone (A - B) lowered the cost clearly in one case,
     constant 0.9 from a start of 0.6: -0.09 [-0.22, -0.01]. At least 98% of
     tasks succeeded, so there was little to save.
  3. The report lists the exploratory checks among the contributions: without
     audits (Alperen), start values (Furkan), Fetch pilot (İbrahim).
  4. The slides now use the method names of D52.
- **Check:** a rerun of the pilot on another computer gave the recorded
  `summary.json` exactly.
- **Status:** prepared by Alperen, 2026-12-27. İbrahim and Furkan have not
  reviewed it yet.
- **Evidence:** `docs/fetch_abc/`, `report/ieee/`, `slides/`.

## D55. Ten slides in the talk (2026-12-27)

- **Context.** The deck had 17 main slides and the script ran to 6:55 of the
  7 minutes allowed.
- **Decision.** Ten main slides: Furkan 1-3 (problem; related work, gap and
  hypotheses; simulator and costs), Alperen 4-6 (baselines and setup, H1, H2),
  İbrahim 7-10 (planner, B3 against B2 on the same audits, H3, discussion and
  conclusion). The simulator and the setup come before the first result. The
  other slides are in a separate file, `YZV406E_Backup_Slides`, for questions. The report's sentence on who presents
  what follows this order; the division of work does not change.
- **New chart:** slide 8 shows the cost parts of B2 and B3 in the controlled runs
  of the final test (C8). Nothing was rerun.
- **Status:** order chosen by Alperen, 2026-12-27. İbrahim and Furkan have not
  reviewed it yet.
- **Evidence:** `slides/`, `report/ieee/`.

## D56. What a perfect estimate is worth to B3 (2026-12-27)

- **Question.** Should the audits be improved? An upper reference: B3 is told the
  true reliability of every task for free and never audits (arm `known` of
  `report/ieee/no_audit_check.py`). It reads the hidden schedule, so it is a
  diagnostic, not a method (D18). Development seeds 0-9, q = v = 0.32.
- **Result.** It cost 4.34 per task: 0.75 [0.60, 0.90] more than B3 at its tuned
  start without audits (3.59), with 9.8 questions per task instead of 7.9, and
  0.56 [0.40, 0.74] less than B3 from 0.6
  without audits (4.91).
- **Decision.** The audits and B3 stay as they are. From a good start a better
  estimate does not lower this planner's cost; the decision rule is the limit,
  and it stays future work. Changing the method after the final test would also
  need a new final test on new seeds. The report has one paragraph on this.
- **Limits.** Exploratory, planned after the final test, one price setting, no
  final seeds read.
- **Status:** prepared by Alperen, 2026-12-27. İbrahim and Furkan have not
  reviewed it yet.
- **Evidence:** `report/ieee/known_reliability_b3.csv`, `report/ieee/`.

## D57. A simpler methodology section (2026-12-27)

- **Decision:** the methodology section of `report/ieee/` starts with a table of
  the four methods and explains B3 in plain words. The comparison runs (wrong
  fixed values, oracle, fixed audit schedule) moved to the protocol section. The
  formula for sampling after a failure, the list of source files and the reasons
  for what the belief ignores were cut; the code still has them.
- **Why:** the section was too crowded for a first reading.
- **Not changed:** no method, setting or result.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `report/ieee/YZV406E_Report.tex`, `report/ieee/YZV406E_Report.pdf`.

## D58. Interactive robot-assisted feeding mode in the live demo (2026-12-27)

- **Decision:** `demo/app.py` adds a third `Experiment` option, **Interactive
  feeding** (`demo/feeding_engine.py`, `demo/feeding_page.py`), where a live
  presenter or audience member answers queries (correct or wrong) on a fixed
  10-module robot-assisted feeding DAG while running B0, B1, B2 or B3 with the
  project's real belief, audit-pool, plug-in recovery and rollout planner code.
  A comparison tab replays all four methods on the played tasks and answers.
- **Why:** makes the recovery loop, failed-execution evidence and audit-driven
  Beta belief updates directly interactive during the live demonstration without
  changing any frozen experiment code or test seeds.
- **Not changed:** no experiment, result, criterion or verdict; `Boolean
  recovery` and `Fetch physics` keep their existing behavior.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `demo/feeding_engine.py`, `demo/feeding_page.py`, `demo/app.py`,
  `tests/test_demo_feeding.py` (10 tests, including Streamlit `AppTest`).

## D59. Four methods in the longer report and the backup slides too (2026-12-27)

- **Decision:** `report/Report.tex` and the cost table of the backup slides now
  follow D52: tables and the cost figure show only B0, B1, B2 and B3. The rows
  for the best fixed value, the oracle, B2 with a weaker prior and B3 on a fixed
  schedule are gone. The text still names them where a test needs them.
- **Figures:** `report/make_figures.py` draws the longer report's cost and
  contrast figures. `experiments/analyze_final.py` only centers the bars for any
  number of methods; the files of the final run did not change.
- **Not changed:** no experiment, result, criterion or verdict. The report still
  says that B3 cost more than the fixed schedule at v = 0.08.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `report/`, `slides/`.

## D60. The oracle is out of the reports and the slides (2026-12-27)

- **Decision:** both reports and the backup slides no longer mention the oracle
  (B0 with the true reliability). C3 there compares B1 only with the best fixed
  value per scenario, and the contrast figures show that comparison.
- **Left out by this:** B1 cost 0.91 [0.78, 1.04] less per task than the oracle at
  q = 0.32, v = 0.08, and the oracle timed out in 66% of tasks at reliability
  0.6. No criterion used the oracle, so no verdict changes. D47 and the files of
  the final run keep these numbers.
- **Correction:** B3 times out in 19% of tasks at reliability 0.6 (0.186), not
  18%.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `report/`, `slides/`.

## D61. A PowerPoint deck for the talk (2026-12-27)

- **Decision:** `slides/YZV406E_Talk.pptx`, with a PDF copy, is a new ten-slide
  deck. Furkan set its titles, order and content and gave the cover: cover;
  motivation and related work; problem and hypotheses; methods; setup; H1; how B3
  decides; H2; H3; conclusion, limitations and future work.
- **D55:** the order differs from D55. `YZV406E_Slides` stays in `slides/` until
  the team picks one deck.
- **Speakers:** Furkan 1-3, Alperen 4-6 and 8, İbrahim 7, 9 and 10. This keeps
  the split in the report, and the speaker notes follow it.
- **Shown data:** the results come from the files of the final run (D47). The
  task graph on slide 5 and the B3 decision on slide 7 are one development task
  (scenario 2, seed 4, task index 10). Nothing was run on the test seeds.
- **H2 wording:** slide 8 says "not supported" where the report says
  "contradicted". The numbers are the same.
- **Not changed:** no experiment, result, criterion or verdict.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `slides/YZV406E_Talk.pptx`, `slides/YZV406E_Talk.pdf`. The
  editable slide sources are in `presentation/ppt_master/`, which is not in git.

## D62. Slide 7 redrawn, and H2 is "contradicted" on slide 8 (2026-12-27)

- **Decision:** slide 7 of `YZV406E_Talk` is now one flow from left to right,
  with a picture under each of its five steps. The first version was too hard to
  follow. The steps appear one by one, with four clicks.
- **H2 wording:** slide 8 and its speaker note now say "contradicted", like the
  report. This replaces the H2 wording in D61.
- **New example on slide 7:** the same development task as before (scenario 2,
  seed 4, task index 10), but one step earlier. In the first example the audit
  was cheapest (0.59) only by the luck of the 16 draws: with 4,000 worlds it
  costs 0.60 and Execute 0.30. In the new example asking is cheapest with 16
  worlds (0.65) and with 4,000 (0.60), and the order of all five actions is the
  same.
- **Not changed:** no experiment, result, criterion or verdict. Nothing was run
  on the test seeds.
- **Status:** asked for by Furkan, 2026-12-27 (pending team).
- **Evidence:** `slides/YZV406E_Talk.pptx`, `slides/YZV406E_Talk.pdf`.
