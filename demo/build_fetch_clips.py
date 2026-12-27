"""Render the Fetch demonstration clips with MuJoCo and FFmpeg."""

import argparse
import json
import subprocess
from pathlib import Path

import gymnasium as gym
import gymnasium_robotics

from experiments.fetch_abc import ENV_ID, LIFT_THRESHOLD, FetchExecution

WIDTH, HEIGHT = 640, 480
REPLAY_SEED = 6
OFFSETS_CM = (0, 2, 5, 8)


def build_clips(output: Path) -> None:
    gym.register_envs(gymnasium_robotics)
    env = gym.make(
        ENV_ID,
        max_episode_steps=120,
        render_mode="rgb_array",
        width=WIDTH,
        height=HEIGHT,
    )
    physics = FetchExecution(env)
    output.mkdir(parents=True, exist_ok=True)
    clips = []
    try:
        obs, _ = env.reset(seed=REPLAY_SEED)
        x, y = map(float, obs["achieved_goal"][:2])
        for offset in OFFSETS_CM:
            filename = f"offset_{offset}cm.mp4"
            temporary = output / f"offset_{offset}cm.tmp.mp4"
            command = [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "rawvideo",
                "-pixel_format",
                "rgb24",
                "-video_size",
                f"{WIDTH}x{HEIGHT}",
                "-framerate",
                "25",
                "-i",
                "-",
                "-an",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(temporary),
            ]
            try:
                with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
                    pipe = encoder.stdin
                    assert pipe is not None

                    def write_frame() -> None:
                        pipe.write(env.render().tobytes())

                    try:
                        lift = physics.lift(
                            REPLAY_SEED,
                            (x + offset / 100, y),
                            on_frame=write_frame,
                        )
                    finally:
                        pipe.close()
                    if encoder.wait() != 0:
                        raise RuntimeError(f"FFmpeg could not encode {filename}")
                temporary.replace(output / filename)
            finally:
                temporary.unlink(missing_ok=True)
            clips.append(
                {
                    "offset_cm": offset,
                    "filename": filename,
                    "lift_cm": round(100 * lift, 2),
                    "success": lift >= LIFT_THRESHOLD,
                }
            )
    finally:
        env.close()
    (output / "clips.json").write_text(
        json.dumps(
            {
                "scene_seed": REPLAY_SEED,
                "lift_threshold_cm": 100 * LIFT_THRESHOLD,
                "clips": clips,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).parent / "fetch_clips"
    )
    build_clips(parser.parse_args().output)
