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
- **Status:** agreed (pending team). Furkan.
- **Why:** The proposal builds on this simulator, and pinning the commit makes
  every result reproducible.

## D2. Track the proposal in this repository (2026-12-03)

- **Decision:** `proposal/Proposal.tex` and `proposal/Proposal.pdf` live in the
  repository, so every team member edits the same file. The PDF stays at 5
  pages.
- **Status:** agreed (pending team). Furkan.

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
- **Status:** agreed (pending team). Furkan.
- **Why:** In F.6 a single parameter sets both values, so a misspecified
  confidence is never tested. The shared noise also hid the effect of accuracy:
  at 0.8, success is 1.0 with shared noise and 0.66-0.89 with redrawn noise.
- **Evidence:** `docs/pilot_fixed_confidence/README.md`, Part A.

## D5. Record predictions before running a pilot (2026-12-03)

- **Decision:** Commit each pilot's design and predictions before its full run,
  and report deviations openly.
- **Status:** agreed (pending team). Furkan.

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
- **Status:** agreed (pending team). Furkan.
- **Why:** In the original algorithms, the correct value is often not B0's best
  fixed value.
- **Evidence:** `docs/pilot_fixed_confidence/README.md`.

## D8. Wrong answers may cancel; state it (2026-12-03)

- **Decision:** Keep the source's behavior: the expert answers about a module
  given its current inputs, so two wrong answers can cancel. Say so in the
  proposal.
- **Status:** agreed (pending team). Furkan.
- **Why:** It matches the proposal's audit definition (correct "for its saved
  inputs") and the source code. It makes low reliability cheaper: with every
  answer wrong, 24% of tasks still succeed.

## D9. Penalty for an unfinished task; report success next to cost (2026-12-03)

- **Decision:** Charge a penalty when a task hits the step limit, and report
  success next to cost in every table. Step 02 sets the value; pilots use 10.
- **Status:** agreed (pending team). Furkan.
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
- **Status:** open. The first candidate is being piloted.
- **Evidence:** `docs/pilot_answer_mechanisms/README.md`.

## D11. Low-reliability setting around 0.6, not 0.4 (2026-12-03)

- **Decision:** Test low reliability at about 0.6.
- **Status:** proposed.
- **Why:** In Boolean modules, an accuracy below 0.5 makes the opposite of an
  answer more informative than the answer itself.
