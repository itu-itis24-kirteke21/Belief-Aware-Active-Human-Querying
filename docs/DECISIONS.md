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
- **Status:** agreed (pending team). Furkan, 2026-12-06.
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
- **Status:** agreed (pending team). Furkan, 2026-12-17. İbrahim, owner of
  the planner and H3, is to confirm.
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

## D40. B3's horizon is one task and its prior strength 2 (2026-12-17)

- **Decision (TASKS.md, I6):** `RolloutSettings.tasks` is now 1 (it was
  2). B3's prior strength is now 2 (`B3_PRIOR_STRENGTH` in
  `experiments/final_evaluation.py`); before, B3 took B2's tuned strength,
  10. B3 keeps B2's tuned prior mean and window. Samples (16), simulated
  decisions per task (8) and query candidates (3) are unchanged. All five
  B3 arms use these settings.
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
- **Status:** agreed (pending team). Furkan, 2026-12-17. İbrahim, owner of
  the planner and H3, and Alperen, who shares I6, are to confirm.
- **Why:** The pilots showed C7's sign depending on the horizon and the
  prior strength (−2.27 to +2.75). These tests settle both on the 10-module
  benchmark, as the proposal planned for December 14-18.
- **Caveats for the team:**
  - With strength 2, B3's belief no longer equals B2's (strength 10).
    C8 then compares planning together with a weaker prior. The effect of
    the strength on fixed-schedule B3 is about +0.2 per task, small next to
    C8's −2.
  - The rule favors the adaptive arm because it is the full method. A rule
    that weighs both arms equally gives a tie between all settings. A tie
    broken by CPU and by keeping B2's belief gives horizon 1 with strength
    10, where C7 is positive at q = 0.16. The team should choose between the
    two rules before the freeze.
  - The settings were chosen at q = 0.16 only. The validation run below
    covers the full grid.
- **Validation:** A full-grid development run with the new defaults
  (seeds 0-9) checks the gate, C6-C9 and the CPU budget again; see D41.
- **Evidence:** `docs/final_evaluation/development/sweep-*/`;
  `experiments/rollout.py` (`RolloutSettings`);
  `experiments/final_evaluation.py` (`B3_PRIOR_STRENGTH`).
