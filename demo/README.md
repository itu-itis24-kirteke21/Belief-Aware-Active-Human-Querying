# Live demo

A Streamlit page that runs two methods of the final evaluation side by side
on one stream of 60 recovery tasks, and shows what each did, step by step
(D48 in `docs/DECISIONS.md`).

- Both methods meet the same tasks, graphs and answer errors, as in the
  evaluation (common random numbers).
- Every step shows the hidden truth the robot does not see: whether the
  person's answer was right.
- The page runs the development split, seeds 0-9. The test seeds 20-39 were
  used once, by the final run, and are not offered.
- One stream is an example, not evidence. The presets quote the final
  test's numbers next to the stream's.

Choose **Fetch physics** from the **Experiment** selector to view side-by-side
videos of the same robot scene with different target offsets and inspect the
paired A/B/C pilot by human reliability scenario and initial trust. The videos
and pilot results are bundled. To rerun the physics experiment or regenerate
its clips, see [the Fetch guide](../docs/fetch_abc/README.md).

Choose **Interactive feeding** from the **Experiment** selector to play the
human operator live on a 10-module robot-assisted feeding pipeline: answer
queries correctly or incorrectly, watch failed executions and audits shift the
robot's Beta belief in real time, and replay B0–B3 on your played tasks.

## Run it

From the repository root, on Windows PowerShell:

```powershell
pip install "streamlit>=1.51" plotly  # or: pip install -e ".[demo]"
$env:PYTHONPATH = "src;."
python -m demo                        # once before the talk, about 3 minutes
streamlit run demo/app.py
```

On Linux or macOS, set `PYTHONPATH="src:."` instead.

- `python -m demo` computes the four presets' streams into `demo/.cache`.
  Afterwards they open at once.
- Any other choice in the sidebar is computed when it is first opened:
  - a few seconds for B0, B1 and B2;
  - about a minute for each B3 stream.

## What the page shows

- **Sidebar.** The four presets; the scenario, the prices q and v, the seed
  and the two methods. Each method appears in one version (D52):
  - B0 assumes the fixed reliability that was cheapest on development streams;
  - B1 learns from all audits, B2 from audits of the last 5 tasks;
  - B3 plans with rollouts and chooses when to audit.
- **Summary.** Cost per task and the per-task means of both methods.
- **Stream.** The cumulative cost and the cost of every task; the shaded
  band is where the reliability changes. The table lists the tasks where
  the methods differ most.
- **Reliability.** The true reliability and the value each method assumed
  at the start of each task, and how many tasks after the change the
  estimate needed to get back within 0.1 of the truth.
- **Task.** One task, step by step. *Replay the steps* plays both methods
  at once. Each chip is one step:
  - `Q m3 ✓`: the person was asked about module 3 and was right; `Q m3 ✗`:
    the answer was wrong. The robot learns this only if it audits it.
  - `A t12 ✓`: an audit of an answer given in task 12, which was right.
  - `E ✗`: a failed execution; `E ✓`: the execution that solved the task.

  Below the chips:
  - The graph shows the task's modules: orange modules have low robot
    confidence, and ×n is how often that method asked about the module.
  - The last chart shows each method's Beta belief after the task's audits.

## A three-minute script

| Preset | Tab and task | What to say |
|---|---|---|
| **1 · Execution loop** (B0 vs B3, drop 0.9 → 0.6, q = v = .32, seed 1) | *Stream* | The costs separate after the drop at task 30. |
| | *Task* 41, Replay | B0 accepts a wrong answer about m7, executes, fails, and repeats until the 40-step limit: 17 failed executions. B3 treats a failed execution as evidence that an answer was wrong, asks again and solves the task in 9 steps. |
| **2 · Tracking a drop** (B1 vs B2, drop 0.9 → 0.7, q = .16, v = .08, seed 4) | *Reliability* | B2 counts only answers from the last 5 tasks and is back near 0.7 within 3 tasks. B1 counts every audit and stays near 0.9. |
| | *Task* 38 | B1 still assumes 0.88 and fails 9 executions. B2 assumes 0.77 and asks until the answers agree. Caveat from the final test: inside B3, the windowed belief cost more after the drop (H2 contradicted). Better tracking means more questions, which is not always cheaper. |
| **3 · Cheap audits**, then **3 · Dear audits** (B2 vs B3, drop 0.9 → 0.6, q = .32, seed 1) | Summary table | B2 always buys one audit per task; B3 chooses. With v = .08 it buys 2.5 and costs as much as B2. With v = .32 it buys 0.35 and costs 1.85 less, mostly thanks to its planning. For H3, quote the final test: choosing when to audit instead of auditing once per task cost B3 0.45 more at v = .08 and saved 0.23 at v = .32. |

If the page cannot run during the talk, show the screenshots in
`demo/screenshots/`.

## Files

- `trace.py`: `run_traced` repeats `experiments.protocol.run_stream` with
  the same seeds and calls, and keeps each task's steps. It reads:
  - `TaskOutcome.decisions`;
  - the stream's evaluator records, for whether each answer was right.

  `build` makes each method as `experiments.final_evaluation.evaluate`
  does, from the final run's `manifest.json`. `tests/test_demo_trace.py`
  checks every method against `evaluate`. No experiment code changed.
- `app.py`: the page.
- `__main__.py`: `python -m demo`, which fills the cache.
- `../.streamlit/config.toml`: the page's colors, as in the slides.
