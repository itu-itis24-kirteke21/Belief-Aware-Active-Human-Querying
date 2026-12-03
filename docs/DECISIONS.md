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
