"""Build the presentation slides (HTML, then PDF through headless Chrome).

Writes the ten slides of the talk and, in a separate file, the backup slides.

Run from the repository root of the `project` branch:
    python slides/build_slides.py

Charts are drawn from docs/final_evaluation/final/, docs/fetch_abc/,
report/ieee/no_audit_check.csv and report/ieee/wrong_start_check.csv; no policy
is rerun.
"""

import json
import re
import subprocess
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FINAL = ROOT / "docs/final_evaluation/final"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MAIN = 10  # slides in the talk; the rest go to a separate file for questions

INK, INK2, GRID = "#14213D", "#4A5268", "#DEDACF"
BLUE, ORANGE, GREEN, YELLOW, GREY = (
    "#257de0",
    "#d95a1a",
    "#0a9c7f",
    "#c98500",
    "#7d8799",
)
SURFACE = "#FBFAF6"

SCENARIOS = [
    ("stationary 0.9", "Constant .9"),
    ("stationary 0.7", "Constant .7"),
    ("drop 0.9-0.7", "Drop .9 to .7"),
    ("rise 0.7-0.9", "Rise .7 to .9"),
    ("drop 0.9-0.6", "Drop .9 to .6"),
    ("drift 0.9-0.6", "Drift .9 to .6"),
]

comparisons = pd.read_csv(FINAL / "comparisons.csv")
tasks = pd.read_csv(FINAL / "tasks.csv.gz")
summary = pd.read_csv(FINAL / "summary.csv")
no_audit = pd.read_csv(ROOT / "report/ieee/no_audit_check.csv")
wrong_start = pd.read_csv(ROOT / "report/ieee/wrong_start_check.csv")


# ---------------------------------------------------------------- data
def contrast(name, q, v, scenario="pooled", metric="cost", right=None):
    c = comparisons
    m = (
        (c["contrast"] == name)
        & (c["q"] == q)
        & (c["v"] == v)
        & (c["scenario"] == scenario)
        & (c["metric"] == metric)
    )
    if right:
        m &= c["right"] == right
    rows = c[m]
    assert len(rows) == 1, (name, q, v, scenario, metric, right, len(rows))
    r = rows.iloc[0]
    return r["mean_diff"], r["low"], r["high"]


def num(x):
    return f"{x:+.2f}".replace("-", "−")


def interval(r):
    return f"{num(r[0])} [{num(r[1])}, {num(r[2])}]"


# -------------------------------------------------------------- charts
def text(x, y, s, size=17, anchor="start", fill=INK, weight=500):
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
        f'fill="{fill}" font-weight="{weight}">{s}</text>'
    )


def svg(w, h, body, label):
    return (
        f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{label}">{"".join(body)}</svg>'
    )


def forest(
    rows, lo, hi, ticks, w, label_w, value_w, label, step=44, margin=None, dot_r=7.5
):
    """rows: (name, [(mean, low, high, colour, dy)], text on the right)."""
    left, right = label_w, w - value_w
    top, bottom = 14, 14 + step * len(rows)

    def x(v):
        return left + (v - lo) / (hi - lo) * (right - left)

    out = []
    for i, (name, marks, value) in enumerate(rows):
        y = top + step * (i + 0.5)
        out.append(
            f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="{GRID}"/>'
        )
        out.append(text(left - 14, y + 6, name, anchor="end", weight=600))
        if value:
            out.append(text(right + 18, y + 6, value, size=16))
    out.append(
        f'<line x1="{x(0)}" x2="{x(0)}" y1="{top - 8}" y2="{bottom + 4}" '
        f'stroke="{INK2}" stroke-width="1.5"/>'
    )
    if margin is not None:
        out.append(
            f'<line x1="{x(margin)}" x2="{x(margin)}" y1="{top - 8}" '
            f'y2="{bottom + 4}" stroke="{INK2}" stroke-width="1.5" '
            f'stroke-dasharray="6 4"/>'
        )
    for i, (_, marks, _) in enumerate(rows):
        for mean, low, high, colour, dy in marks:
            y = top + step * (i + 0.5) + dy
            out.append(
                f'<line x1="{x(low)}" x2="{x(high)}" y1="{y}" y2="{y}" '
                f'stroke="{colour}" stroke-width="5" stroke-linecap="round"/>'
            )
            out.append(
                f'<circle cx="{x(mean)}" cy="{y}" r="{dot_r}" fill="{colour}" '
                f'stroke="{SURFACE}" stroke-width="2"/>'
            )
    for t in ticks:
        s = "0" if t == 0 else f"{t:+g}".replace("-", "−")
        out.append(text(x(t), bottom + 26, s, size=15, anchor="middle", fill=INK2))
    return svg(w, bottom + 36, out, label)


def polarity(r):
    if r[2] < 0:
        return BLUE
    return ORANGE if r[1] > 0 else GREY


def bars(rows, w, label_w, vmax, label, step=48, thick=24):
    """rows: (name, value, colour, shown)."""
    out = []
    for i, (name, value, colour, shown) in enumerate(rows):
        y = 6 + step * i + (step - thick) / 2
        length = value / vmax * (w - label_w - 60)
        out.append(text(label_w - 14, y + thick / 2 + 6, name, anchor="end", weight=600))
        out.append(
            f'<path d="M{label_w},{y} h{length - 4:.1f} q4,0 4,4 v{thick - 8} '
            f'q0,4 -4,4 h-{length - 4:.1f} z" fill="{colour}"/>'
        )
        out.append(
            text(label_w + length + 10, y + thick / 2 + 6, shown, weight=600)
        )
    h = 12 + step * len(rows)
    out.append(
        f'<line x1="{label_w}" x2="{label_w}" y1="4" y2="{h - 4}" stroke="{INK2}"/>'
    )
    return svg(w, h, out, label)


def h1_chart():
    rows = []
    for key, name in SCENARIOS:
        wrong = "B0(0.6)" if key == "stationary 0.7" else "B0(0.7)"
        a = contrast("C2", 0.32, 0.08, key, right=wrong)
        b = contrast("C1", 0.32, 0.08, key, "beyond_audit_cost")
        rows.append((name, [(*a, BLUE, -9), (*b, ORANGE, 9)], ""))
    return forest(
        rows, -2.6, 0.75, [-2, -1, 0, 0.5], 700, 145, 10,
        "C1 and C2 by scenario", step=51, margin=0.5,
    )


def h2_chart():
    rows = []
    for key, name in SCENARIOS:
        r = contrast("C6", 0.16, 0.08, key)
        rows.append((name, [(*r, polarity(r), 0)], interval(r)))
    return forest(
        rows, -0.7, 0.95, [-0.5, 0, 0.5], 730, 145, 190,
        "C6 by scenario", step=50, margin=0.5,
    )


SETTINGS = [(0.16, 0.08), (0.16, 0.32), (0.32, 0.08), (0.32, 0.32)]


def dot(x):
    return f"{x:.2f}".lstrip("0")


def h3_chart():
    rows = []
    for q, v in SETTINGS:
        r = contrast("C7", q, v)
        rows.append(
            (f"q = {dot(q)}, v = {dot(v)}", [(*r, polarity(r), 0)], interval(r))
        )
    return forest(
        rows, -0.5, 0.65, [-0.4, 0, 0.4], 590, 150, 190,
        "C7 in the four price settings", step=50,
    )


def no_audit_chart():
    t = no_audit[(no_audit["q"] == 0.32) & (no_audit["v"] == 0.32)]
    cost = t.groupby("method")["cost"].mean()
    names = {
        "never": "No audits",
        "adaptive": "When B3 chooses",
        "fixed-every-2": "Every second task",
        "fixed": "Every task",
    }
    rows = [
        (names[m], cost[m], BLUE if m == "adaptive" else GREY, f"{cost[m]:.2f}")
        for m in names
    ]
    return bars(rows, 480, 160, 4.6, "Cost per task by audit schedule", step=50)


def start_chart():
    t = wrong_start[wrong_start["q"] == 0.32]
    cost = (t["cost_without_audits"] + 0.32 * t["n_audits"]).groupby(
        [t["start"], t["method"]]
    ).mean()
    rows = [
        (f"{m} from {dot(start).rstrip('0')}", cost[start, m],
         BLUE if m == "B1" else GREY, f"{cost[start, m]:.2f}")
        for start in (0.6, 0.7, 0.8, 0.9)
        for m in ("B0", "B1")
    ]
    return bars(rows, 700, 130, 10, "Cost per task by start value", step=44)


BREAK = [
    ("B0-tuned", "B0"),
    ("B1", "B1"),
    ("B2", "B2"),
    ("B3-adaptive", "B3"),
]


def breakdown_chart():
    t = tasks[tasks["run"] == "end-to-end"]
    w, left, vmax, step, thick = 660, 70, 6.6, 74, 30
    out = []
    parts = [
        ("query_cost", 1, BLUE, "questions"),
        ("audit_cost", 1, ORANGE, "audits"),
        ("failed_executions", 1, GREEN, "failed executions"),
        ("timed_out", 10, YELLOW, "timeouts"),
    ]
    lx = left
    for _, _, colour, name in parts:
        out.append(
            f'<rect x="{lx}" y="4" width="13" height="13" rx="3" fill="{colour}"/>'
        )
        out.append(text(lx + 19, 16, name, size=15, fill=INK2))
        lx += 34 + len(name) * 8.1
    for i, (m, name) in enumerate(BREAK):
        rows = t[t["method"] == m]
        y, x = 34 + step * i, left
        out.append(text(left - 14, y + thick / 2 + 6, name, anchor="end", weight=600))
        for column, k, colour, _ in parts:
            size = k * rows[column].mean() / vmax * (w - left - 50)
            if size <= 0:
                continue
            out.append(
                f'<rect x="{x:.1f}" y="{y}" width="{max(size - 2, 1):.1f}" '
                f'height="{thick}" fill="{colour}"/>'
            )
            x += size
        out.append(
            text(x + 8, y + thick / 2 + 6, f"{rows['cost'].mean():.2f}", weight=600)
        )
    return svg(w, 34 + step * len(BREAK), out, "Cost per task by component")


def same_audits_chart():
    t = tasks[tasks["run"] == "controlled"]
    w, left, vmax, thick = 660, 130, 7.0, 34
    parts = [
        ("query_cost", 1, BLUE, "questions"),
        ("failed_executions", 1, GREEN, "failed executions"),
        ("timed_out", 10, YELLOW, "timeouts"),
    ]
    out, lx = [], left
    for _, _, colour, name in parts:
        out.append(
            f'<rect x="{lx}" y="4" width="13" height="13" rx="3" fill="{colour}"/>'
        )
        out.append(text(lx + 19, 16, name, size=15, fill=INK2))
        lx += 34 + len(name) * 8.1
    y = 48
    for q in (0.16, 0.32):
        for m, name in (("B2", "B2"), ("B3-windowed", "B3")):
            rows = t[(t["method"] == m) & (t["q"] == q)]
            x = left
            label = f"{name}, q = {dot(q)}"
            out.append(text(left - 14, y + thick / 2 + 6, label, anchor="end", weight=600))
            for column, k, colour, _ in parts:
                size = k * rows[column].mean() / vmax * (w - left - 50)
                out.append(
                    f'<rect x="{x:.1f}" y="{y}" width="{max(size - 2, 1):.1f}" '
                    f'height="{thick}" fill="{colour}"/>'
                )
                x += size
            shown = f"{rows['cost'].mean():.2f}"
            out.append(text(x + 8, y + thick / 2 + 6, shown, weight=600))
            y += 62
        y += 34
    return svg(w, y - 30, out, "Cost per task with the same audits")


def scenario_chart(cls=""):
    curves = {
        "Constant .9": [(0, 0.9), (60, 0.9)],
        "Constant .7": [(0, 0.7), (60, 0.7)],
        "Rise .7 to .9": [(0, 0.7), (30, 0.7), (30, 0.9), (60, 0.9)],
        "Drop .9 to .7": [(0, 0.9), (30, 0.9), (30, 0.7), (60, 0.7)],
        "Drop .9 to .6": [(0, 0.9), (30, 0.9), (30, 0.6), (60, 0.6)],
        "Drift .9 to .6": [(0, 0.9), (20, 0.9), (40, 0.6), (60, 0.6)],
    }
    cells = []
    for name, points in curves.items():
        out = []
        for level in (0.9, 0.7, 0.6):
            y = 12 + (0.9 - level) * 220
            out.append(
                f'<line x1="30" x2="196" y1="{y}" y2="{y}" stroke="{GRID}"/>'
            )
            out.append(
                text(24, y + 4.5, dot(level).rstrip("0"), 13, "end", INK2)
            )
        d = " ".join(
            f"{30 + k / 60 * 166:.1f},{12 + (0.9 - r) * 220:.1f}" for k, r in points
        )
        out.append(
            f'<polyline points="{d}" fill="none" stroke="{BLUE}" stroke-width="3" '
            f'stroke-linejoin="round" stroke-linecap="round"/>'
        )
        cells.append(
            f'<div class="card mini"><b>{name}</b>{svg(200, 88, out, name)}</div>'
        )
    return f'<div class="minis {cls}">' + "".join(cells) + "</div>"


CONTRASTS = {
    "C1": "C1: B1 − B0",
    "C2": "C2: B1 − fixed value .7",
    "C3": "C3: B1 − best fixed value",
    "C4": "C4: B2 − B1, controlled*",
    "C5": "C5: B2 − B1, end to end*",
    "C6": "C6: B3, windowed − all audits*",
    "C7": "C7: B3 − fixed schedule",
    "C8": "C8: B3 − B2, controlled",
    "C9": "C9: B3, sampled ρ − mean",
}


def fetch_table():
    data = json.loads((ROOT / "docs/fetch_abc/summary.json").read_text())["results"]
    names = {"stationary_090": "Constant .9", "drop_090_to_070": "Drop .9 to .7"}
    get = {(r["scenario"], r["prior"], r["arm"]): r for r in data}
    body = ""
    for key, name in names.items():
        for prior in (0.6, 0.9):
            cells = "".join(
                f"<td>{get[key, prior, arm]['cost']:.2f}</td>" for arm in "ABC"
            )
            for pair in ("A-B", "A-C"):
                d = get[key, prior, pair]["cost"]
                cells += f"<td>{interval((d['mean'], d['low'], d['high']))}</td>"
            start = dot(prior).rstrip("0")
            body += f"<tr><th>{name}, start {start}</th>{cells}</tr>"
    return (
        '<table class="nums"><thead><tr><th>Reliability</th><td>A: audit, learn</td>'
        "<td>B: audit, ignore</td><td>C: no audit</td><td>A − B</td><td>A − C</td>"
        f"</tr></thead><tbody>{body}</tbody></table>"
    )


def contrast_rows():
    """The contrast figure's data, with C3 against the best fixed value (D60)."""
    data = pd.read_csv(FINAL / "analysis/contrasts_figure.csv")
    c = comparisons
    best = c[
        (c["contrast"] == "C3")
        & (c["right"] == "B0-best")
        & (c["scenario"] == "pooled")
        & (c["metric"] == "cost")
    ].set_index(["q", "v"])
    for i in data.index[data["contrast"] == "C3"]:
        row = best.loc[(data.loc[i, "q"], data.loc[i, "v"])]
        for column in ("mean_diff", "low", "high"):
            data.loc[i, column] = row[column]
    return data


def contrasts_panels():
    data = contrast_rows()
    panels = []
    for i, ((q, v), rows) in enumerate(data.groupby(["q", "v"])):
        items = []
        for _, r in rows.iterrows():
            t = (r["mean_diff"], r["low"], r["high"])
            name = CONTRASTS[r["contrast"]] if i == 0 else ""
            items.append((name, [(*t, polarity(t), 0)], ""))
        label_w = 272 if i == 0 else 6
        chart = forest(
            items, -2.6, 0.8, [-2, -1, 0], label_w + 209, label_w, 6,
            f"C1 to C9 at q {q}, v {v}", step=42, dot_r=5.5,
        )
        panels.append(
            f'<div><p class="panel" style="padding-left:{label_w}px">'
            f"q = {dot(q)}, v = {dot(v)}</p>{chart}</div>"
        )
    return '<div class="row" style="gap:18px">' + "".join(panels) + "</div>"


def cost_table():
    e = summary[summary["run"] == "end-to-end"]
    rate = e.groupby("method")[["success", "timed_out"]].mean()
    cost = e.groupby(["method", "q", "v"])["cost"].mean()
    names = [
        ("B0-tuned", "B0"),
        ("B1", "B1"),
        ("B2", "B2"),
        ("B3-adaptive", "B3"),
    ]
    best = {s: min(cost[(m, *s)] for m, _ in names) for s in SETTINGS}
    body = ""
    for m, name in names:
        cells = ""
        for s in SETTINGS:
            c = cost[(m, *s)]
            shown = f"{c:.2f}"
            cells += f"<td>{'<b>' + shown + '</b>' if c == best[s] else shown}</td>"
        body += (
            f"<tr><th>{name}</th>{cells}<td>{dot(rate.loc[m, 'success'])}</td>"
            f"<td>{dot(rate.loc[m, 'timed_out'])}</td></tr>"
        )
    head = "".join(f"<td>q {dot(q)}, v {dot(v)}</td>" for q, v in SETTINGS)
    return (
        f'<table class="nums"><thead><tr><th>Method</th>{head}<td>Success</td>'
        f"<td>Timeouts</td></tr></thead><tbody>{body}</tbody></table>"
    )


# -------------------------------------------------------------- slides
SLIDES = []


def slide(kicker, title, body, speaker="", cls=""):
    n = len(SLIDES) + 1
    number = n if n <= MAIN else f"Backup {n - MAIN}"
    foot = (
        f'<footer><span>{speaker}</span><span>{number}</span></footer>' if n > 1 else ""
    )
    head = f'<p class="kicker">{kicker}</p><h1>{title}</h1>' if title else ""
    SLIDES.append(f'<section class="{cls}">{head}{body}{foot}</section>')


def card(title, body, tag=""):
    t = f'<p class="tag">{tag}</p>' if tag else ""
    h = f"<h3>{title}</h3>" if title else ""
    return f'<div class="card">{t}{h}{body}</div>'


def stat(value, body, colour=BLUE):
    return (
        f'<div class="stat" style="border-color:{colour}"><strong>{value}</strong>'
        f"<p>{body}</p></div>"
    )


F, I, A = "Furkan Kırteke", "İbrahim Bancar", "Alperen Sağlam"

slide(
    "", "",
    """<div class="cover"><div><p class="kicker">YZV406E Robotics · Fall 2026 · Final
project</p><h1>Belief-aware active human querying</h1>
<p class="sub">for modular robot failure recovery</p>
<p class="names"><b>İbrahim Bancar · Furkan Kırteke · Alperen Sağlam</b><br>
Istanbul Technical University, AI and Data Engineering</p></div>
<div class="stack"><p class="kicker">Introduction and motivation</p>
<h2>A failing robot can try again, ask, or check</h2>"""
    + card("Execute", "<p>Try the task again. A failure costs 1.</p>")
    + card("Query", "<p>Ask the person, such as where the food is.</p>")
    + card("Audit", "<p>Pay to check whether an earlier answer was right.</p>")
    + """<p>The person's reliability is hidden and may change.</p></div></div>""",
    F, "dark",
)

slide(
    "Background and related work · Research gap and objectives",
    "How far should a robot trust a person it cannot measure?",
    '<div class="cols3">'
    + card("", "<p>Banerjee et al., HRI 2026: a robot made of modules chooses which "
           "module to ask a person about. The person's reliability is fixed and "
           "known.</p>", "Our main reference")
    + card("", "<p><b>Asking for help</b> (LinUCB-QG, KnowNo): doubt about the action, "
           "not the person.</p><p><b>Unreliable people</b> (Dawid and Skene, Beck et "
           "al., Seo and Kia): estimate labels or locations.</p>", "Related work")
    + card("", "<p>We found no method that learns a changing reliability from paid "
           "checks, and lets them compete with questions and executions.</p>",
           "Research gap")
    + """</div><p class="kicker" style="margin:26px 0 12px">Objectives: three
hypotheses</p><div class="cols3">"""
    + card("", "<p>Learning reliability from audits costs less than a wrong fixed "
           "value.</p>", "H1 · Furkan")
    + card("", "<p>Weighting recent audits more helps after reliability "
           "changes.</p>", "H2 · Alperen")
    + card("", "<p>In some price settings, choosing when to audit costs less than a "
           "fixed schedule.</p>", "H3 · İbrahim")
    + "</div>",
    F, "dark dense",
)

slide(
    "Methodology · Simulator", "Every action takes a step and has a price",
    '<div class="cols2">'
    + card("", "<ul><li>the module graph, outputs and confidences</li>"
           "<li>the prices and the steps left</li>"
           "<li>the person's answers and its audit results</li></ul>",
           "The robot sees")
    + card("", "<ul><li>the true reliability ρ and when it changes</li>"
           "<li>the correct module outputs</li>"
           "<li>whether an unaudited answer was right</li></ul>",
           "Only the evaluator sees")
    + """</div><div class="strip"><p class="formula">cost = failures + q · queries +
v · audits + 10 · timeouts</p><p>A task times out after 40 steps. An audit checks a
random unaudited answer from the previous five tasks, at most three per task. The
robot chooses when to audit, not what.</p></div>""",
    F,
    cls="roomy tight",
)

slide(
    "Methodology and experimental setup", "Three baselines on 480 paired streams",
    """<div class="row" style="gap:36px"><table class="words" style="width:640px">
<thead><tr><th>Method</th><th>Reliability it assumes</th><th>Audits</th></tr></thead>
<tbody><tr><th>B0</th><td>A fixed value, the cheapest on development data</td>
<td>Never</td></tr><tr><th>B1</th><td>Learned from all audits, starting from B0's
value</td><td class="nw">Each task</td></tr><tr><th>B2</th><td>Learned from audits of the last five
tasks</td><td class="nw">Each task</td></tr></tbody></table><div class="stack">"""
    + stat("6 × 4 × 20 = 480", "scenarios, price settings and test seeds; 60 tasks per "
           "stream, the same for every method")
    + stat("Fixed first, run once", "settings and criteria; 95% intervals from a paired "
           "bootstrap over seeds", ORANGE)
    + "</div></div><div style=\"margin-top:26px\">" + scenario_chart("six")
    + """<p class="note" style="margin-top:12px">True reliability over the 60 tasks. In
end-to-end runs each method buys its own audits; in controlled runs all read the same
ones.</p></div>""",
    A,
)

c2_ok = sum(
    contrast("C2", 0.32, 0.08, k,
             right="B0(0.6)" if k == "stationary 0.7" else "B0(0.7)")[2] < 0
    for k, _ in SCENARIOS
)
assert c2_ok == 6
c1_top = max(
    contrast("C1", 0.32, 0.08, k, "beyond_audit_cost")[2] for k, _ in SCENARIOS
)
pooled = [contrast("C1", *s)[0] for s in SETTINGS]

slide(
    "Results · H1 supported · q = .32, v = .08",
    "Learning beat a wrong value, not a tuned one",
    f"""<div class="row"><div class="card chart"><p class="legend"><span
style="background:{BLUE}"></span>B1 − plausible wrong value <span
style="background:{ORANGE}"></span>B1 − B0, beyond audit spend</p>{h1_chart()}
</div><div class="stack">"""
    + stat("6 of 6", "scenarios where B1 beat a plausible wrong value")
    + stat(f"{num(min(pooled))} to {num(max(pooled))}",
           "cost over B0, audits included, in the four price settings: no saving over "
           "a tuned value",
           ORANGE)
    + stat("−2.19", "against B0 when both start too low, at .6: audits as insurance "
           "(exploratory check)", GREY)
    + """</div></div><p class="note">B1 starts from B0's tuned value, so much of its
win comes from a good starting point. Dashed line: the +0.5 margin; the
highest upper end is {top}. The check used development seeds, after the final
test.</p>""".replace("{top}", num(c1_top)),
    A,
)

slide(
    "Results · H2 contradicted · q = .16, controlled",
    "Forgetting old audits helped after a rise and hurt after a drop",
    f'<div class="row"><div class="card chart">{h2_chart()}</div><div class="stack">'
    + stat("6 vs over 29", "tasks until the estimate is back within .1 of the truth "
           "after the drop to .7, windowed vs all audits")
    + stat("+0.22", "of the +0.31 comes from timeouts: a lower estimate makes the "
           "planner ask more", ORANGE)
    + """</div></div><p class="note">B3 with a five-task window minus B3 with all
audits, after the change; both read the same audits. Blue: below 0. Orange: above 0. Grey:
the interval includes 0.</p>""",
    A,
)

slide(
    "Methodology · Our planner", "B3 simulates each action before it chooses",
    '<div class="flow">'
    + card("State", "<p>the task and the belief about the person</p>")
    + '<i></i>'
    + card("Candidates", "<p>Execute, Audit and up to three queries</p>")
    + '<i></i>'
    + card("Futures", "<p>16 per action, from the same sampled worlds</p>")
    + '<i></i>'
    + card("Choice", "<p>the lowest average cost</p>")
    + '</div><div class="cols2">'
    + card("", "<p>After a failed execution, at least one output was wrong. Every "
           "simulated future respects that, so B3 does not simply execute "
           "again.</p>", "Failures are evidence")
    + card("", "<p>B3 looks ahead to the end of the current task. It does not count "
           "what an audit teaches for later tasks.</p>", "Limited horizon")
    + "</div>",
    I,
    cls="roomy",
)

c8 = {q: contrast("C8", q, 0.32) for q in (0.16, 0.32)}
slide(
    "Results · Same audits, controlled runs",
    "With the same audits, B3 cost about 40% less than B2",
    f'<div class="row"><div class="card chart">{same_audits_chart()}</div>'
    '<div class="stack">'
    + stat(num(c8[0.16][0]), f"per task at q = .16, {interval(c8[0.16])[6:]}")
    + stat(num(c8[0.32][0]), f"per task at q = .32, {interval(c8[0.32])[6:]}")
    + card("Where it saves", "<p>B2 can trust a wrong answer and keep failing. B3 has "
           "fewer failed executions and timeouts.</p>")
    + """</div></div><p class="note">Cost per task without audit prices, mean of the six
scenarios. Both methods read the same audits, so this gap does not come from auditing. We
did not test which part of B3 brings it.</p>""",
    I,
)

slide(
    "Results · H3 supported · q = v = .32",
    "Choosing when to audit won, probably by auditing less",
    f"""<div class="row" style="gap:32px"><div class="card chart"><p class="tag">Final
test: B3 − B3 on a fixed schedule</p>{h3_chart()}</div><div class="card chart"><p
class="tag">Exploratory: cost per task, development seeds</p>{no_audit_chart()}</div>
</div><div class="cols2 facts">"""
    + stat(".62 vs .98", "audits per task, B3 vs the fixed schedule, at q = v = .32")
    + stat("No audits: cheapest", "in a check we added after the final test. It is not "
           "part of the frozen plan.", GREY)
    + """</div><p class="note">Left: pooled over the six scenarios; the H3 test is the
last row. Right: q = v = .32, ten development seeds.</p>""",
    I,
)

slide(
    "Discussion · Conclusion and future work",
    "A planner that uses its own failures cut the cost by about a third",
    '<div class="cols3">'
    + card("", "<ul><li><b>H1 supported:</b> learning beat a wrong value, not a tuned "
           "one</li><li><b>H2 contradicted:</b> recent audits tracked faster, but cost "
           "more after a drop</li><li><b>H3 supported:</b> choosing when to audit won, "
           "probably by auditing less</li></ul>", "Conclusion")
    + card("", "<ul><li>Audits are insurance against a bad guess, not a free gain</li>"
           "<li>Use free evidence, such as failures, before paid checks</li><li>A better "
           "estimate is not always a better decision</li></ul>", "Discussion: lessons")
    + card("", "<ul><li>One simulated person and a perfect checker</li><li>Main tests on "
           "AND graphs only</li><li>B3 tested at one timeout cost</li></ul>",
           "Discussion: limits")
    + """</div><p class="lead"><b>Next:</b> a stopping rule that weighs the next question
against the steps left, audits valued over many tasks, and a study with real people.</p>""",
    I, "dark dense",
)

slide(
    "Backup · Team", "Roles and individual contributions",
    '<div class="cols3 tall">'
    + card("İbrahim Bancar", "<ul><li>Planner B3 and its revision</li><li>Cost model "
           "and computation time</li><li>Horizon and prior tests, with Alperen</li>"
           "<li>Physical Fetch pilot</li>"
           "<li>Analysis of C7 to C9</li></ul>", "H3 · Planner")
    + card("Furkan Kırteke", "<ul><li>Reproduction of the reference figure</li>"
           "<li>Simulator, audit pool and leakage tests</li><li>Fallback planner and "
           "live demo</li><li>Analysis of C1 to C3</li></ul>", "H1 · Simulator")
    + card("Alperen Sağlam", "<ul><li>Baselines B0 to B2 and the protocol</li>"
           "<li>Statistics and sensitivity runs</li><li>Final test run</li>"
           "<li>Analysis of C4 to C6 and C10</li></ul>", "H2 · Baselines and protocol")
    + """</div><p class="note">Shared: design decisions, failure analysis, report and
presentation.</p>""",
    cls="backup roomy",
)

slide(
    "Backup · Related work", "Earlier work covers parts of this problem",
    """<table class="words"><thead><tr><th>Topic</th><th>Work</th>
<th>How our problem differs</th></tr></thead><tbody>
<tr><th>Modular recovery</th><td>Banerjee et al., HRI 2026, our primary reference:
which module to ask about, and when to stop asking</td>
<td>There the person's reliability is fixed and known</td></tr>
<tr><th>Asking for help</th><td>LinUCB-QG (2025), KnowNo (2023)</td>
<td>Their doubt is about the robot's action, not the person</td></tr>
<tr><th>Unreliable people</th><td>Dawid and Skene (1979), Yan et al. (2011),
Hemmer et al. (2023), Beck et al. (2024), Seo and Kia (2025)</td>
<td>They estimate labels, models or locations; we check an answer whose task is
over</td></tr>
<tr><th>Value of information</th><td>Howard (1966), Huan and Marzouk (2016)</td>
<td>We use a cheaper rollout, in which audits compete for the robot's steps</td></tr>
</tbody></table>""",
    cls="backup",
)

slide(
    "Backup · Exploratory · q = v = .32",
    "Audits are insurance against a bad first guess",
    f"""<div class="row"><div class="card chart"><p class="legend"><span
style="background:{GREY}"></span>B0, no audits <span
style="background:{BLUE}"></span>B1, one audit per task</p>{start_chart()}
</div><div class="stack">"""
    + stat("−1.95", "per task when both start at .6, which is too low")
    + stat("+0.27 to +0.30", "per task when the start is good (.8 or .9): the price "
           "of the insurance", ORANGE)
    + stat("No gain for B3", "from .6, audits changed its cost by +0.06, "
           "interval −0.11 to +0.25", GREY)
    + """</div></div><p class="note">Cost per task, ten development seeds, run after the
final test and not part of the frozen plan. At q = .16 B1 saved less from .6 (0.37 to
0.61). B0 from .9 is still cheaper than B1 from .6.</p>""",
    cls="backup",
)

slide(
    "Backup · Failure analysis", "B3 saves on failed executions and timeouts",
    f'<div class="row"><div class="card chart">{breakdown_chart()}</div>'
    '<div class="stack">'
    + card("Execution loop", "<p>B0 to B2 trust a wrong answer: about 25 questions and "
           "15 failed executions until the step limit.</p>")
    + card("Query loop", "<p>With a low estimate the robot is never sure enough. At "
           "reliability .6, B3 times out in 19% of tasks.</p>")
    + """</div></div><p class="note">Cost per task, end to end, mean of all 24 cells.
With the same audits B3 cost 1.93 and 2.32 less than B2 at q = .16 and .32, so this gap is
not evidence for auditing.</p>""",
    cls="backup",
)

slide(
    "Backup · Criteria", "Each hypothesis had one test, fixed before the run",
    """<table class="words"><thead><tr><th>Test</th><th>Supported if</th>
<th>Contradicted if</th></tr></thead><tbody>
<tr><th>H1<br>q = .32, v = .08</th><td>B1 is cheaper than a plausible wrong value in at
least one scenario (C2 below 0), and its cost beyond audit spend stays under +0.5 of
B0 in all six (C1)</td><td>No such C2 is below 0, or C1 is above +0.5 in some
scenario</td></tr>
<tr><th>H2<br>q = .16</th><td>Windowed minus stationary B3 (C6) is below 0 after the rise
and below +0.5 at both constant reliabilities</td><td>C6 is above 0 after any
change</td></tr>
<tr><th>H3<br>q = v = .32</th><td>B3 minus B3 on a fixed schedule (C7), pooled over the
scenarios, is below 0 and success is not lower</td><td>C7 is below 0 in none of the four
price settings</td></tr></tbody></table><p class="note">Below or above means that the
whole 95% interval is. A plausible wrong value is not 1, differs from B0's and is
within .2 of the true reliability. For H2 both conditions held; the analysis script,
written before the run, gives priority to the contradiction.</p>""",
    cls="backup roomy",
)

slide(
    "Backup · Costs", "End-to-end cost per task in every price setting",
    cost_table() + """<p class="note">Mean of the six scenarios; success and timeout
rates over all 24 cells. Bold: lowest in the column.</p>""",
    cls="backup",
)

slide(
    "Backup · Contrasts", "All contrasts in the four price settings",
    contrasts_panels() + """<p class="note">Difference in cost per task, mean over seeds
and 95% interval, pooled over the scenarios. * Tasks after the change in the four change
scenarios. Blue: below 0. Orange: above 0. Grey: the interval includes 0.</p>""",
    cls="backup",
)

slide(
    "Backup · Physical pilot", "Audits did not pay off when tasks were easy",
    """<p class="lead top">A simulated Fetch arm lifts a cube (MuJoCo). A synthetic
sensor and person suggest where it is. A simple rule, not B3, asks or executes.</p>"""
    + fetch_table() + """<p class="note">Cost per task with 95% intervals; eight seeds,
24 tasks per stream, q = v = .32. At least 98% of tasks succeeded in every case, so there
was little to save. Small and exploratory, run after the final test.</p>""",
    cls="backup",
)

slide(
    "Backup · Development of B3", "The first planner failed; two fixes repaired it",
    '<div class="row even">'
    + stat("10.8", "cost per task of the first version; B0 cost 5.4", ORANGE)
    + stat("3.5 to 3.6", "after the fixes, with a two-task horizon and strength 10")
    + """</div><div class="row" style="gap:36px"><div class="stack" style="flex:1">"""
    + card("", "<p>It repeated failed executions. Futures now respect the failures "
           "already seen.</p>", "Fix 1")
    + card("", "<p>It asked about modules it was sure of when gains tied. A new "
           "reference rule values each query.</p>", "Fix 2")
    + """</div><table class="nums small"><thead><tr><th>Horizon, strength</th>
<td>B3 v .08</td><td>B3 v .32</td><td>Fixed v .08</td><td>Fixed v .32</td></tr>
</thead><tbody>
<tr><th>1 task, 2 (chosen)</th><td><b>3.02</b></td><td><b>2.85</b></td><td>3.05</td><td>3.29</td></tr>
<tr><th>1 task, 10</th><td>3.16</td><td>3.15</td><td><b>2.84</b></td><td><b>3.07</b></td></tr>
<tr><th>2 tasks, 2</th><td>3.14</td><td>3.06</td><td>2.89</td><td>3.11</td></tr>
<tr><th>2 tasks, 10</th><td>3.05</td><td>3.10</td><td>2.88</td><td>3.11</td></tr>
<tr><th>4 tasks, 2</th><td>3.21</td><td>3.10</td><td>3.01</td><td>3.22</td></tr>
</tbody></table></div><p class="note">Table: cost per task at q = .16, development seeds 0
to 4. Fixed: B3 on a fixed audit schedule, which was cheaper with strength 10.</p>""",
    cls="backup",
)

slide(
    "Backup · Planner details", "How B3 estimates the cost of an action",
    '<div class="cols2 tall">'
    + card("", "<p>With P the product of module confidences, n the steps left and "
           "L = 1 + 10/n, it compares</p><p class=\"formula\">C<sub>E</sub> = L(1 − "
           "P)</p><p class=\"formula\">C<sub>i</sub> = q + L(1 − P · "
           "r<sub>i</sub>/c<sub>i</sub>)</p><p>and takes the cheaper action. "
           "r<sub>i</sub> is the belief's mean if module i has no answer yet, else the "
           "larger of c<sub>i</sub> and that mean.</p>", "Reference policy")
    + card("", "<ul><li>Repeated answers vote. A lead of m votes gives confidence "
           "<span class=\"nw\">[1 + ((1 − c)/c)<sup>m</sup>]<sup>−1</sup></span>.</li><li>Each future draws ρ and "
           "one hidden correct value per module input.</li><li>Draws respect answers, "
           "audits and this task's failures.</li><li>At most 8 simulated decisions; then "
           "min(C<sub>E</sub>, C<sub>i</sub>) stands for the rest.</li></ul>",
           "Simulated world")
    + "</div>",
    cls="backup roomy",
)

slide(
    "Backup · Reproducibility and robustness", "One run, from one frozen commit",
    """<table class="words"><tbody>
<tr><th>Reproduction</th><td>All 160 plotted values of Fig. 11 in the reference paper
matched, run time excluded</td></tr>
<tr><th>Data split</th><td>B0 to B2 tuned on a separate split; B3 developed on seeds 0 to
19; final test on seeds 20 to 39. Seeds 0 to 19 were a test set first and became
development data when we changed B3.</td></tr>
<tr><th>Final run</th><td>Commit 3ca81ec, 4 h 34 min on 8 workers, 33.2 CPU-hours of
decisions. B3 needs about 1 s per task, the baselines .04 s.</td></tr>
<tr><th>Timeout cost 5 or 20</th><td>No contrast of B0 to B2 changed sign. B3 was not run
at these values.</td></tr>
<tr><th>Workload-Aware rule</th><td>No decision depended on the assumed reliability, and
43% of tasks timed out for every method.</td></tr>
<tr><th>Tests</th><td>123 tests, including checks that no decision uses hidden
information</td></tr></tbody></table>""",
    cls="backup",
)

slide(
    "References", "Cited work",
    """<ol class="refs">
<li>R. Banerjee et al., “A human-in-the-loop confidence-aware failure recovery framework
for modular robot policies,” HRI, 2026.</li>
<li>R. Banerjee et al., “To ask or not to ask: Human-in-the-loop contextual bandits with
applications in robot-assisted feeding” (LinUCB-QG), ICRA, 2025.</li>
<li>A. Z. Ren et al., “Robots that ask for help: Uncertainty alignment for large language
model planners” (KnowNo), CoRL, 2023.</li>
<li>A. P. Dawid and A. M. Skene, “Maximum likelihood estimation of observer error-rates
using the EM algorithm,” J. Roy. Statist. Soc. C, 1979.</li>
<li>Y. Yan et al., “Active learning from crowds,” ICML, 2011.</li>
<li>P. Hemmer et al., “Learning to defer with limited expert predictions,” AAAI, 2023.</li>
<li>N. Beck et al., “Beyond active learning: Leveraging the full potential of human
interaction via auto-labeling, human correction, and human verification,” WACV, 2024.</li>
<li>M.-W. Seo and S. S. Kia, “Bayesian online learning for human-assisted target
localization,” Automatica, 2025.</li>
<li>R. A. Howard, “Information value theory,” IEEE Trans. Syst. Sci. Cybern., 1966.</li>
<li>X. Huan and Y. M. Marzouk, “Sequential Bayesian optimal experimental design via
approximate dynamic programming,” arXiv:1604.08320, 2016.</li></ol>""",
    cls="backup",
)

CSS = f"""
@page {{ size: 1280px 720px; margin: 0 }}
* {{ box-sizing: border-box; margin: 0; padding: 0 }}
body {{ font-family: "Avenir Next", "Helvetica Neue", Arial, sans-serif; color: {INK};
  -webkit-print-color-adjust: exact; print-color-adjust: exact; background: #888 }}
section {{ width: 1280px; height: 720px; padding: 58px 80px 56px; background: #F7F5F0;
  position: relative; overflow: hidden; break-after: page; display: flex;
  flex-direction: column; font-size: 21px; line-height: 1.42 }}
section:last-child {{ break-after: auto }}
.backup {{ background: #ECE8DF }}
.dark {{ background: {INK}; color: #F7F5F0 }}
.kicker {{ font-size: 17px; font-weight: 600; color: #1D62B5; margin-bottom: 6px }}
.dark .kicker {{ color: #8DB8F0 }}
h1 {{ font-size: 39px; line-height: 1.18; font-weight: 700; margin-bottom: 28px;
  text-wrap: balance }}
h3 {{ font-size: 24px; line-height: 1.25; font-weight: 700; margin-bottom: 10px }}
footer {{ position: absolute; left: 80px; right: 80px; bottom: 22px; display: flex;
  justify-content: space-between; font-size: 14px; color: {INK2} }}
.dark footer {{ color: #B9C3D9 }}
.cols2, .cols3 {{ display: grid; gap: 24px }}
.cols2 {{ grid-template-columns: 1fr 1fr }}
.cols3 {{ grid-template-columns: 1fr 1fr 1fr }}
.card {{ background: {SURFACE}; border: 1px solid {GRID}; border-radius: 10px;
  padding: 24px 26px }}
.dark .card {{ background: #1F2D52; border-color: #3A4A75 }}
.card p, .card li, .stat p {{ color: {INK2} }}
.dark .card p, .dark .card li {{ color: #DCE3F2 }}
.card b, .card li b {{ color: {INK} }}
.tag {{ font-size: 17px; font-weight: 700; color: #A8420F !important; margin-bottom: 10px }}
.dark .tag {{ color: #FF9A62 !important }}
.ok {{ color: #1D62B5 }} .no {{ color: #A8420F }}
.price {{ font-weight: 600; color: {INK} !important }}
ul {{ padding-left: 22px }} li {{ margin-bottom: 9px }}
.lead {{ font-size: 25px; line-height: 1.4; font-weight: 500; margin-top: 36px }}
.lead.top {{ margin: 0 0 32px }}
.note {{ font-size: 16px; color: {INK2}; margin-top: 18px; line-height: 1.4 }}
.strip {{ background: #ECE8DF; border-radius: 10px; padding: 20px 26px; margin-top: 24px }}
.strip p + p {{ margin-top: 8px }}
.formula {{ font-size: 27px; font-weight: 500; color: {INK} !important; margin: 4px 0 }}
.row {{ display: flex; gap: 40px; align-items: stretch }}
.stack {{ flex: 1; display: flex; flex-direction: column; gap: 22px;
  justify-content: center }}
.stat {{ border-left: 5px solid; padding-left: 20px }}
.stat strong {{ display: block; font-size: 33px; line-height: 1.2; font-weight: 700 }}
.stat p {{ font-size: 19px; line-height: 1.38 }}
.even {{ margin-bottom: 24px }} .even > * {{ flex: 1 }}
.facts {{ margin-top: 24px }}
.chart {{ padding: 18px 20px }}
.legend {{ font-size: 17px; margin-bottom: 6px }}
.legend span {{ display: inline-block; width: 13px; height: 13px; border-radius: 50%;
  margin: 0 8px 0 4px }}
.legend span + span {{ margin-left: 26px }}
.minis {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px }}
.mini {{ padding: 16px 14px 10px; font-size: 18px }}
.mini b {{ display: block; margin: 0 0 12px 8px }}
.flow {{ display: flex; align-items: stretch; margin-bottom: 26px }}
.flow .card {{ flex: 1; padding: 20px 20px }}
.flow i {{ width: 34px; align-self: center; height: 0; margin: 0 4px;
  border-top: 9px solid transparent; border-bottom: 9px solid transparent;
  border-left: 16px solid {BLUE}; width: 0; margin: 0 10px }}
table {{ border-collapse: collapse; width: 100% }}
th, td {{ text-align: left; vertical-align: top; padding: 12px 16px;
  border-bottom: 1px solid #D5D0C3; font-size: 19px; line-height: 1.36 }}
thead th, thead td {{ background: {INK}; color: #F7F5F0; font-weight: 600 }}
tbody th {{ font-weight: 700; white-space: nowrap }}
tbody td {{ color: {INK2} }} td b {{ color: {INK} }}
.nums td {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap }}
.nums.small {{ width: auto; align-self: center }}
.nums.small th, .nums.small td {{ font-size: 16px; padding: 10px 11px }}
.roomy {{ font-size: 25px }}
.roomy .cols2, .roomy .cols3 {{ gap: 28px }}
.roomy .card {{ padding: 30px 30px }}
.roomy h1 {{ margin-bottom: 34px }}
.roomy h3 {{ font-size: 28px }}
.roomy .tag {{ font-size: 20px }}
.roomy .lead {{ font-size: 29px }}
.roomy .note {{ font-size: 18px }}
.roomy th, .roomy td {{ font-size: 22px; padding: 15px 16px }}
.roomy .flow .card {{ padding: 24px 22px; font-size: 23px }}
.roomy .formula {{ font-size: 32px }}
.roomy .strip {{ font-size: 23px; padding: 16px 26px; margin-top: 20px }}
.roomy .cols2 li {{ margin-bottom: 7px }}
.roomy .cols3 .card {{ display: flex; flex-direction: column }}
.tight .card {{ padding: 22px 28px 14px }}
.price {{ margin-top: auto; padding-top: 18px }}
sub, sup {{ line-height: 0; font-size: 70% }}
.nw {{ white-space: nowrap }}
.panel {{ font-size: 17px; font-weight: 600 }}
.refs {{ font-size: 17px; line-height: 1.35; padding-left: 28px }}
.refs li {{ margin-bottom: 8px }}
.minis.six {{ grid-template-columns: repeat(6, 1fr); gap: 12px }}
.six .mini {{ padding: 12px 10px 8px; font-size: 16px }}
.cover {{ display: grid; grid-template-columns: 1.1fr 1fr; gap: 70px; height: 100%;
  align-items: center }}
.cover h1 {{ font-size: 56px; margin: 0 0 10px }}
.cover .sub {{ font-size: 27px }}
.cover .names {{ margin-top: 90px }}
.cover h2 {{ text-wrap: balance; font-size: 29px; line-height: 1.25; margin-top: -14px }}
.cover .stack {{ gap: 18px }}
.cover .card {{ padding: 18px 24px }}
.cover .card h3 {{ margin-bottom: 4px }}
.cover .card p {{ margin: 0 }}
.dark .card b, .dark .card li b {{ color: #F7F5F0 }}
.dense .lead {{ font-size: 23px; margin-top: 26px }}
.dense .card {{ padding: 20px 22px; font-size: 19px; line-height: 1.36 }}
.dense .card p + p + p {{ margin-top: 8px }}
svg text {{ font-family: "Avenir Next", "Helvetica Neue", Arial, sans-serif;
  font-variant-numeric: tabular-nums }}
svg {{ display: block; max-width: 100%; height: auto }}
"""



def build(name, slides):
    page = (
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        "<title>Belief-aware active human querying</title>"
        f"<style>{CSS}</style></head><body>{''.join(slides)}</body></html>"
    )
    page = re.sub(r"(?<=\w)'(?=\w)|(?<=s)'(?= )", "’", page)
    html = HERE / f"{name}.html"
    html.write_text(page, encoding="utf-8")
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={HERE / (name + '.pdf')}", html.as_uri()],
        check=True, capture_output=True, timeout=90,
    )
    print(name, len(slides), "slides")


if __name__ == "__main__":
    build("YZV406E_Slides", SLIDES[:MAIN])
    build("YZV406E_Backup_Slides", SLIDES[MAIN:])
