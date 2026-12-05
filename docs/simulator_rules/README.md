# Simulator rules (roadmap step 02)

This document covers what the simulator does at each decision, what a policy
sees, and what is charged. Each rule comes from one of three places:

- the released code (*source*);
- `proposal/Proposal.tex` (*proposal*);
- new for step 02, decided in D16-D18 of `docs/DECISIONS.md` (*new*). The
  proposal reflects them since D19.

Step 02 is done by Furkan and reviewed by İbrahim.

Code:

- `experiments/task_stream.py`: the stream, answer records and audits;
- `experiments/task_runner.py`: one task and its costs;
- the answer hook in `src/modular_query/module_graph.py`.

Validation scenarios V1-V12: `tests/test_task_stream.py`.

## Terms

- **Stream:** a sequence of tasks answered by one simulated human.
- **Task:** one recovery episode on a newly drawn graph. It ends at the first
  successful execution or at the step cap H (40 for 10-module graphs, D12).
- **Step:** one decision: a query, an audit or an execution. Each uses one
  step of the current task's cap.
- **Record:** one human answer. It holds the module, the module's inputs when
  it was asked (input snapshot), the answer, and the task in which it was
  given (acquisition time).
- **Pool:** the records that can be audited now.

## What the policy sees

| The policy sees | Hidden, evaluation only |
|---|---|
| the graph, query costs q_i, audit cost v, step cap H | each task's true reliability ρ_k and when it changes |
| every module's output and confidence in its own forward pass | which modules are wrong; the correct action |
| its records: module, inputs, answer, task | whether each answer was right, until it is audited |
| audit results: the record and its label y_j | |
| whether each execution succeeded | |
| the task index and the steps used | |

In code, a policy may read `StreamView` and its own `ModularPolicy` state.
`TaskStream.evaluator_records()` and `evaluator_schedule()` are for
evaluation only. ρ is `ModuleGraph.expert_true_accuracy`; the value a policy
assumes is `expert_query_confidence`.

## State transition table

| Event | Available when | Cost | Steps | What changes | Policy observes |
|---|---|---|---|---|---|
| Start of task k | the stream has tasks left | 0 | 0 | New graph. ρ is set to the schedule's value for task k and stays fixed for the task (*new*). Records from earlier tasks become eligible. Task answers start empty; the reliability belief carries over (*proposal*). | the new graph |
| Query(i) | steps < H | q_i | 1 | The human answers about module i, given its current inputs. The answer is right with probability ρ_k, otherwise it is the opposite value. Whether it is right is fixed now (*new*). A record is added, and outputs and confidences are recomputed (see Query). | the answer and the recomputed outputs |
| Execute | steps < H | 1 if wrong, 0 if right | 1 | If the action equals the correct action, the task ends with success. | success or failure |
| Audit(j) | pool not empty, audit cap not reached, steps < H | v | 1 | Record j, drawn uniformly from the last 5 tasks' unaudited records (D28), is marked as audited. | y_j: whether j's answer was right for its saved inputs |
| Cap reached | H steps used without success | λ_T, added | – | The task ends as a timeout. | that the task ended |

## Execute

- The correct action is what the graph outputs when every module is answered
  correctly. It is fixed for the task. The robot's modules are deterministic,
  so the same action always gives the same result.
- The policy observes only success or failure. A failure is not a correctness
  label for any record (*proposal*). Neither the source code nor our rules
  update module confidences or the reliability belief from it.
- Each failed execution costs 1 (*source*). A task that reaches the cap also
  pays λ_T (D17). The cap counts queries, audits and executions.

## Query(i): what is recorded and recomputed

**Recording, both mechanisms.** Every answer creates a record. The record
stores the module's inputs as the policy computed them at that moment. The
answer's correctness is drawn with the task's ρ (V10) and stays hidden. The
noise-free pass that defines the correct action creates no record (V11).

**Combined answers (main mechanism, D12).** Every decision recomputes the
whole graph in topological order. A module uses the answers given for its
*current* inputs, combined by majority, with confidence 1/(1+((1-c)/c)^m).
Here c is the reliability the policy assumes and m is the majority's margin.
A module with no such answers uses its own output and confidence. As a
result:

- after an answer about module i, only i's descendants can change;
- a descendant's answer stops applying when its inputs change, and applies
  again if they change back (V3);
- asking about an upstream module without changing its value leaves the
  descendants' answers in force (V4);
- when the assumed c changes, for example after an audit under B1 or B2,
  every answered module's confidence is recomputed at the next decision.

**Original mechanism (B0's source protocol, D7).** The code caches the latest
answer per module, whatever the inputs. When module i is asked, cached answers
of i's descendants that were asked before are dropped, even if i's value does
not change (V4).

A module asked a second time also loses its own answers. The action at that
step still uses the answer, but from the next decision on the module returns
to its own output (V4). Asking the same module repeatedly alternates: the
2nd, 4th, ... answers are used only at their own step, and the 3rd, 5th, ...
are kept. This is the released behavior, and we keep it for B0's source
protocol. It adds to the step 01 finding that in this mechanism asking again
never raises an answer's confidence.

## The A → B example

The chain is state → A → B → action, all AND gates. A is wrong: it outputs
False with robot confidence 0.1. B and the action are right, with confidence
1.0. The correct action is True. The policy assumes reliability 0.9 and
combines answers (V3, V5). Each cell gives the output and its confidence:

| Step | Event | A | B | Action | P̂ |
|---|---|---|---|---|---|
| 0 | start | False, 0.1 | False, 1.0 | False, 1.0 | 0.10 |
| 1 | Query(B): False, given A = False (right) | False, 0.1 | False, 0.9 | False, 1.0 | 0.09 |
| 2 | Query(A): True (right) | True, 0.9 | True, 1.0: B's own output; its answer no longer applies | True, 1.0 | 0.90 |
| 3 | Query(A): False (wrong); a tie keeps the latest answer | False, 0.5 | False, 0.9: B's answer applies again | False, 1.0 | 0.45 |

- B's correction from step 1 stops applying at step 2, when A's value
  changes, not when A is asked.
- The record of B's answer is kept and can be audited after the task. It gets
  y = 1, because False was right for its saved inputs (A = False).
- If B had answered True, wrong for A = False, the audit would return y = 0.
  This holds even though True is B's value once the task is solved (V5).

## Audit(j)

- **Eligible.** A record becomes eligible when its task has ended, so from
  the next task on. Records of the current task are never eligible (V1, V2).
  When the pool is empty, Audit is not available and `TaskStream.audit()`
  refuses (V1).
- **Which record (D28, replacing part of D16).** The experiments use a
  uniform draw from the unaudited records acquired in the last 5 tasks
  (`selection="uniform"`). The draw comes from a stream-level generator that
  reads no hidden field. Older records cannot be picked, so the pool is
  empty when none of the last 5 tasks has an unaudited record.
- **Why not recent-first.** Step 02 first chose the most recent eligible
  record. That record is often the last answer before a successful
  execution, so its label is biased upward: at reliability 0.7 such labels
  were right 87% of the time (D27). Recent-first stays the default of
  `TaskStream` (`selection="recent"`) and is what V2 tests.
- **Uniform-draw tests.** `test_uniform_selection_*` in
  `tests/test_baselines.py`.
- **Who decides what.** Either way, the policy decides whether to audit, not
  which record.
- **When (*new*).** At any decision step of a running task, including the
  first, before the next query or execution. Each audit costs v and one step
  of the current task, as the proposal states for every query and audit. An
  auditor can therefore run a task out of steps (V7). A per-task audit cap
  applies; step 03 set it to 3 (D24).
- **Label.** y_j = 1 if the answer equals the right value for the saved
  inputs. The label refers to those inputs, not to the task's final state or
  the correct action (V5). It is fixed when the answer is given, so an audit
  after a reliability change reports the old regime (V6). Each record is
  audited at most once (V2).
- **No effect on finished tasks.** An audit cannot change a finished task.
  Every task has a new graph, so the revealed value does not help later tasks
  either.
- **Acquisition time.** Each record stores the task in which the answer was
  given (`AnswerRecord.task`) and its order (`record_id`). Under
  recent-first the order picks the record; under the uniform draw the task
  sets the 5-task pool. B2's window uses the task: a windowed belief counts audited
  records *acquired* in the last W tasks, whenever they were audited. In V6,
  a record from task 0 is audited during task 3.

## Task success probability

The policy estimates P̂(success) as the product of c_i over all modules
except the state. In code, `task_cost_proxy` returns 1 - P̂ for all-AND
graphs. Query-Until-Confident stops asking once P̂ exceeds 0.5 (D14).

The product rests on four assumptions:

1. **Meaning of c_i.** c_i is the probability that module i's output is
   right, given right inputs. For a robot module, this is the probability
   that its function is right. For an answered module, it is the combined
   posterior.
2. **Independence.** These events are independent across modules. Human
   errors are independent of each other and of module errors. This holds in
   the simulator, where each module and each answer has its own random draw.
   Combining repeated answers also assumes that asking again about the same
   inputs gives a new independent draw. A real human who repeats a mistake
   would break this.
3. **Graph shape.** Every module is an AND gate on a path to the action. In
   500 generated 10-module graphs, every module reached the action.
4. **Calibration.** The confidences are calibrated. For robot modules this
   holds by construction in the (1.0, 0.1) setting. For answers it holds only
   when the assumed reliability equals ρ; B0 breaks it on purpose.

If every module is right, the action is right. Under these assumptions P̂ is
therefore a lower bound, not an exact value, because two errors can cancel
(D8). In the chain, a wrong answer True about B (given A = False) makes the
action right, while P̂ = 0.1 × 0.9 × 1.0 = 0.09 (V12).

## Costs and timeout

The cost of one task is:

```
cost = 1 × (failed executions) + Σ q_i (queries) + v × (audits) + λ_T × [timed out]
```

In code, this is `TaskOutcome.cost(λ_T)`. Execution failures cost 1, as in
the source. λ_T = 10, with 5 and 20 as a sensitivity check (D17).

When the cap is reached by a failed execution, both the failure and λ_T are
charged (V7). The proposal's objective (Eq. 2) has a separate timeout term
for this (D17, D19).

## What policies must not exploit (D18)

- **The action gives itself away.** In the all-AND graphs with state True,
  the correct action is always True (in all 500 generated graphs). Since the
  action is one bit, a failed execution reveals the correct action. The
  released algorithms do not use this. Our policies, including B1-B3 and the
  rollout's model, must treat the action as opaque: they may not invert a
  failed action or learn the action's value across tasks.
- **Modules are black boxes.** The human's answer equals the module's gate
  function (the AND of its inputs). A policy that knew the gate types could
  compute every answer itself, so policies may not use them.
- **No labels from executions.** Execution outcomes are not reliability
  labels (*proposal*).

## Validation scenarios

| | Scenario | Expected | Test |
|---|---|---|---|
| V1 | Empty pool (first task) | The auditor is never offered Audit; no cost, no step; `audit()` refuses. | `test_v1_no_audit_in_the_first_task` |
| V2 | Eligibility and order | Records can be audited from the next task on, most recent first (default selection), once each; the audit cap holds. | `test_v2_records_become_eligible_after_their_task` |
| V3 | Upstream correction, combined | B's answer applies only for its saved inputs, is kept, and applies again when the inputs change back. | `test_v3_upstream_correction_with_combined_answers` |
| V4 | Upstream correction, original | B's answer is dropped when A is asked; a module asked twice loses its answers. | `test_v4_*` |
| V5 | Audit of a superseded record | The label refers to the saved inputs. | `test_v5_label_is_for_the_saved_inputs` |
| V6 | Delayed audit | The audit reports the old regime's label and keeps the acquisition task. | `test_v6_delayed_audit_reports_the_old_regime` |
| V7 | Timeout | Cap reached by a query: q + λ_T; by a failed execution: 1 + λ_T; by audits: 2v + λ_T. A success pays no penalty. | `test_v7_*` |
| V8 | Hidden reliability and change time | Four schedules that give the same answers give the same decisions, records and audits. | `test_v8_decisions_do_not_depend_on_hidden_reliability` |
| V9 | Hidden correctness | Records carry no correctness; labels appear only after an audit. | `test_v9_labels_visible_only_after_audit` |
| V10 | Human reliability | The share of right answers is within 0.03 of ρ in each regime (2000 answers each). | `test_v10_answers_are_right_at_the_scheduled_rate` |
| V11 | The stream changes nothing | Outcomes are the same with and without a stream; each paid query is one record. | `test_v11_stream_without_auditor_changes_nothing` |
| V12 | Success probability | P̂ is the product of confidences; with cancelling errors, P̂ = 0.09 while the action is right. | `test_v12_success_probability_and_cancelling_errors` |

We checked that V8 catches a leak: a policy that copies the hidden
reliability into its assumed confidence fails it.

## Left to later steps

- **Step 03:** belief updates (B1, B2) and audit schedules. They plug in
  through `run_task`'s `auditor` and the assumed confidence. B1 and B2 must
  also pass V8 and V9. Done in `docs/baselines/README.md`; B1 and B2
  set the assumed confidence through `run_task`'s `belief`.
- **Step 04:** the rollout's model of outcomes. It must follow D18.
- **Other graph shapes:** OR and mixed graphs, where `task_cost_proxy` adds
  an OR term, are not validated here.
