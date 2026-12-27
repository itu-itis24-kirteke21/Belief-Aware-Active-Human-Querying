"""Paired audit-information pilot on the MuJoCo Fetch grasp-and-lift task."""

import argparse
import csv
import json
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from typing import Callable

import gymnasium as gym
import gymnasium_robotics
import numpy as np

ARMS = ("A", "B", "C")
SCENARIOS = ("stationary_090", "drop_090_to_070")
PRIORS = (0.6, 0.9)
MACRO_STEPS = 8
MAX_QUERIES = 4
QUERY_COST = 0.32
AUDIT_COST = 0.32
TIMEOUT_COST = 10.0
PRIOR_STRENGTH = 2.0
SENSOR_RELIABILITY = 0.75
INLIER_RADIUS = 0.014
OUTLIER_RADII = (0.045, 0.085)
GRID_STEP = 0.004
GRASP_WINDOW = 0.02
EXECUTE_THRESHOLD = 0.65
TABLE_CUBE_CENTER_Z = 0.425
LIFT_THRESHOLD = 0.10
ENV_ID = "FetchPickAndPlace-v4"


@dataclass(frozen=True)
class Reply:
    xy: tuple[float, float]
    correct: bool


@dataclass(frozen=True)
class Scene:
    seed: int
    sensor: tuple[float, float]
    replies: tuple[Reply, ...]


@dataclass(frozen=True)
class Outcome:
    success: bool
    steps: int
    queries: int
    audits: int
    failed_executions: int
    cost: float
    audit_label: bool | None
    assumed_reliability: float
    actions: tuple[str, ...]
    executed_targets: tuple[tuple[float, float], ...]


def sample_reply(
    true_xy: np.ndarray, reliability: float, rng: np.random.Generator
) -> Reply:
    correct = bool(rng.random() < reliability)
    low, high = (0.0, INLIER_RADIUS) if correct else OUTLIER_RADII
    radius = np.sqrt(rng.uniform(low**2, high**2))
    angle = rng.uniform(0.0, 2 * np.pi)
    xy = true_xy + radius * np.array([np.cos(angle), np.sin(angle)])
    return Reply((float(xy[0]), float(xy[1])), correct)


def make_scene(env: gym.Env, seed: int, rho: float) -> Scene:
    obs, _ = env.reset(seed=seed)
    true_xy = obs["achieved_goal"][:2].copy()
    rng = np.random.default_rng([811, seed])
    sensor = sample_reply(true_xy, SENSOR_RELIABILITY, rng).xy
    replies = tuple(sample_reply(true_xy, rho, rng) for _ in range(MAX_QUERIES))
    return Scene(seed, sensor, replies)


class PositionEstimator:
    """A position belief on the public workspace grid, with no simulator state."""

    def __init__(self, workspace_center: np.ndarray):
        offsets = np.arange(-40, 41) * GRID_STEP
        self.x, self.y = np.meshgrid(
            workspace_center[0] + offsets, workspace_center[1] + offsets, indexing="ij"
        )
        self.radius = round(GRASP_WINDOW / GRID_STEP)
        self.width = 2 * self.radius + 1

    def likelihood(self, xy: tuple[float, float], reliability: float) -> np.ndarray:
        distance = (self.x - xy[0]) ** 2 + (self.y - xy[1]) ** 2
        low, high = OUTLIER_RADII
        return (
            1e-5
            + reliability * (distance <= INLIER_RADIUS**2) / (np.pi * INLIER_RADIUS**2)
            + (1 - reliability)
            * ((distance >= low**2) & (distance <= high**2))
            / (np.pi * (high**2 - low**2))
        )

    def target(
        self,
        sensor: tuple[float, float],
        replies: list[tuple[float, float]],
        reliability: float,
        failures: list[tuple[float, float]],
    ) -> tuple[tuple[float, float], float]:
        belief = self.likelihood(sensor, SENSOR_RELIABILITY)
        for reply in replies:
            belief *= self.likelihood(reply, reliability)
        for x, y in failures:
            near_failure = (abs(self.x - x) <= GRASP_WINDOW) & (
                abs(self.y - y) <= GRASP_WINDOW
            )
            belief[near_failure] *= 0.02
        belief /= belief.sum()
        grid = np.pad(belief, self.radius)
        integral = np.pad(grid, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        w = self.width
        mass = (
            integral[w:, w:]
            - integral[:-w, w:]
            - integral[w:, :-w]
            + integral[:-w, :-w]
        )
        row, col = np.unravel_index(mass.argmax(), mass.shape)
        return (float(self.x[row, col]), float(self.y[row, col])), float(mass[row, col])


class FetchExecution:
    """Reset to the same scene for each attempt and score physical cube motion."""

    def __init__(self, env: gym.Env):
        self.env = env
        self.cache: dict[tuple[int, tuple[float, float]], float] = {}

    def lift(
        self,
        seed: int,
        xy: tuple[float, float],
        on_frame: Callable[[], None] | None = None,
    ) -> float:
        key = (seed, xy)
        if on_frame is None and key in self.cache:
            return self.cache[key]
        obs, _ = self.env.reset(seed=seed)
        initial_z = float(obs["achieved_goal"][2])
        if on_frame is not None:
            on_frame()
        for height, gripper, steps in (
            (0.12, 1, 24),
            (0.003, 1, 30),
            (0.003, -1, 20),
            (0.16, -1, 24),
        ):
            waypoint = np.array([*xy, TABLE_CUBE_CENTER_Z + height])
            for _ in range(steps):
                velocity = np.clip(25 * (waypoint - obs["observation"][:3]), -1, 1)
                action = np.append(velocity, gripper).astype(np.float32)
                obs, _, terminated, truncated, _ = self.env.step(action)
                if terminated or truncated:
                    raise RuntimeError("Fetch ended during the scripted lift.")
                if on_frame is not None:
                    on_frame()
        lift = float(obs["achieved_goal"][2] - initial_z)
        self.cache[key] = lift
        return lift


def run_task(
    estimator: PositionEstimator,
    sensor: tuple[float, float],
    query: Callable[[int], tuple[float, float]],
    execute: Callable[[tuple[float, float]], bool],
    reliability: float,
    audit_label: bool | None,
) -> Outcome:
    # The first query is shared by every arm, making its record eligible next task.
    actions = ["Audit"] if audit_label is not None else []
    actions.append("Query")
    answers = [query(0)]
    failures = []
    executed_targets = []
    success = False
    while len(actions) < MACRO_STEPS:
        target, confidence = estimator.target(sensor, answers, reliability, failures)
        if (
            confidence < EXECUTE_THRESHOLD
            and len(answers) < MAX_QUERIES
            and len(actions) < MACRO_STEPS - 1
        ):
            actions.append("Query")
            answers.append(query(len(answers)))
            continue
        actions.append("Execute")
        executed_targets.append(target)
        if execute(target):
            success = True
            break
        failures.append(target)
    audits = int(audit_label is not None)
    cost = QUERY_COST * len(answers) + AUDIT_COST * audits + len(failures)
    cost += 0 if success else TIMEOUT_COST
    return Outcome(
        success,
        len(actions),
        len(answers),
        audits,
        len(failures),
        cost,
        audit_label,
        reliability,
        tuple(actions),
        tuple(executed_targets),
    )


def run_stream(
    scenes: list[Scene],
    estimator: PositionEstimator,
    physics: FetchExecution,
    prior: float,
    arm: str,
    label_flip: bool = False,
) -> list[Outcome]:
    alpha, beta = prior * PRIOR_STRENGTH, (1 - prior) * PRIOR_STRENGTH
    rows = []
    for task, scene in enumerate(scenes):
        audited = None
        if task and arm in ("A", "B"):
            audited = scenes[task - 1].replies[0].correct != label_flip
            if arm == "A":
                alpha += int(audited)
                beta += int(not audited)
        rows.append(
            run_task(
                estimator,
                scene.sensor,
                lambda i: scene.replies[i].xy,
                lambda xy: physics.lift(scene.seed, xy) >= LIFT_THRESHOLD,
                alpha / (alpha + beta),
                audited,
            )
        )
    return rows


def summarize(rows: list[dict], masters: int) -> list[dict]:
    resamples = np.random.default_rng(24057).integers(0, masters, size=(10000, masters))
    result = []
    for scenario in SCENARIOS:
        for prior in PRIORS:
            subset = [
                r for r in rows if r["scenario"] == scenario and r["prior"] == prior
            ]
            metrics = (
                "cost",
                "success",
                "queries",
                "audits",
                "failed_executions",
                "abs_error",
            )
            values = {
                arm: np.array(
                    [
                        [
                            np.mean(
                                [
                                    r[m]
                                    for r in subset
                                    if r["arm"] == arm and r["master"] == s
                                ]
                            )
                            for m in metrics
                        ]
                        for s in range(masters)
                    ]
                )
                for arm in ARMS
            }
            for arm in ARMS:
                result.append(
                    dict(
                        scenario=scenario,
                        prior=prior,
                        arm=arm,
                        **dict(zip(metrics, values[arm].mean(0).tolist())),
                    )
                )
            for other in ("B", "C"):
                delta = values["A"] - values[other]
                bounds = np.quantile(delta[resamples].mean(1), [0.025, 0.975], axis=0)
                result.append(
                    dict(
                        scenario=scenario,
                        prior=prior,
                        arm=f"A-{other}",
                        **{
                            m: dict(
                                mean=float(delta[:, i].mean()),
                                low=float(bounds[0, i]),
                                high=float(bounds[1, i]),
                            )
                            for i, m in enumerate(metrics)
                        },
                    )
                )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=8)
    parser.add_argument("--tasks", type=int, default=24)
    args = parser.parse_args()
    if args.seeds < 2 or args.tasks < 2:
        parser.error("Use at least two master seeds and two tasks per stream.")
    if args.output.exists():
        parser.error("Choose a new output directory.")
    start = perf_counter()
    gym.register_envs(gymnasium_robotics)
    env = gym.make(ENV_ID, max_episode_steps=120)
    env.reset(seed=73000)
    physics = FetchExecution(env)
    estimator = PositionEstimator(env.unwrapped.initial_gripper_xpos[:2].copy())
    rows = []
    try:
        for master in range(args.seeds):
            for scenario_index, scenario in enumerate(SCENARIOS):
                rhos = [
                    0.9 if scenario_index == 0 or k < args.tasks // 2 else 0.7
                    for k in range(args.tasks)
                ]
                scenes = [
                    make_scene(
                        env, 74000 + 10000 * master + 1000 * scenario_index + k, rho
                    )
                    for k, rho in enumerate(rhos)
                ]
                for prior in PRIORS:
                    arms = {
                        arm: run_stream(scenes, estimator, physics, prior, arm)
                        for arm in ARMS
                    }
                    for a, b in zip(arms["A"], arms["B"], strict=True):
                        assert (a.audits, a.audit_label) == (b.audits, b.audit_label)
                    assert all(out.audits == 0 for out in arms["C"])
                    if master == 0:
                        flipped = run_stream(
                            scenes, estimator, physics, prior, "B", label_flip=True
                        )
                        for observed, changed in zip(arms["B"], flipped, strict=True):
                            assert (
                                observed.actions,
                                observed.executed_targets,
                                observed.cost,
                            ) == (
                                changed.actions,
                                changed.executed_targets,
                                changed.cost,
                            )
                    for arm, outcomes in arms.items():
                        for k, (scene, rho, outcome) in enumerate(
                            zip(scenes, rhos, outcomes, strict=True)
                        ):
                            rows.append(
                                dict(
                                    master=master,
                                    scenario=scenario,
                                    prior=prior,
                                    arm=arm,
                                    task=k,
                                    scene_seed=scene.seed,
                                    true_reliability=rho,
                                    abs_error=abs(outcome.assumed_reliability - rho),
                                    **asdict(outcome),
                                )
                            )
            print(f"Completed {master+1}/{args.seeds} paired seeds", flush=True)
    finally:
        env.close()
    args.output.mkdir(parents=True)
    with (args.output / "tasks.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows, args.seeds)
    manifest = dict(
        environment=ENV_ID,
        mujoco=version("mujoco"),
        gymnasium_robotics=version("gymnasium-robotics"),
        seeds=args.seeds,
        tasks_per_stream=args.tasks,
        switch_task=args.tasks // 2,
        macro_steps=MACRO_STEPS,
        max_queries=MAX_QUERIES,
        query_cost=QUERY_COST,
        audit_cost=AUDIT_COST,
        timeout_cost=TIMEOUT_COST,
        prior_strength=PRIOR_STRENGTH,
        sensor_reliability=SENSOR_RELIABILITY,
        lift_threshold_m=LIFT_THRESHOLD,
        scene_seed_formula="74000 + 10000 * master + 1000 * scenario_index + task",
        physics_attempts=len(physics.cache),
        task_rows=len(rows),
        elapsed_seconds=round(perf_counter() - start, 3),
        results=summary,
    )
    (args.output / "summary.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"{len(rows)} task rows, {len(physics.cache)} physics attempts, "
        f"{manifest['elapsed_seconds']:.2f}s"
    )


if __name__ == "__main__":
    main()
