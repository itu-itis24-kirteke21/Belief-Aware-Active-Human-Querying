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

Pending the full run.
