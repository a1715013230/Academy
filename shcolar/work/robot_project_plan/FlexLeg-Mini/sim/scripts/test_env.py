"""Smoke test for the command-conditioned wheel-legged environment."""

from __future__ import annotations

import os
import sys

import numpy as np

SCRIPT_DIR = os.path.dirname(__file__)
SIM_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if SIM_ROOT not in sys.path:
    sys.path.append(SIM_ROOT)

from envs.flexleg_env import FlexLegStandEnv


def main():
    env = FlexLegStandEnv(render_mode="human", max_episode_steps=1000)
    obs, info = env.reset()
    print("Initial obs:", obs)
    print("Initial state keys:", sorted(info["state"].keys()))

    total_reward = 0.0
    for step in range(240 * 5):
        action = np.array([0.0, 0.0, 0.0], dtype=np.float32)
        obs, reward, terminated, truncated, info = env.step(action)
        total_reward += reward

        if step % 240 == 0:
            print(
                f"t={step/240:.1f}s  "
                f"cmd_x={obs[0]:+.4f}  cmd_z={obs[1]:+.4f}  "
                f"x_rel={obs[2]:+.4f}  x_dot={obs[3]:+.4f}  "
                f"pitch={obs[4]:+.4f}  yaw={obs[6]:+.4f}  "
                f"z_err={obs[8]:+.4f}  "
                f"reward={reward:+.4f}"
            )

        if terminated or truncated:
            print(f"Episode ended at step={step}, terminated={terminated}, truncated={truncated}")
            break

    print("Total reward:", total_reward)
    input("Press Enter to exit...")
    env.close()


if __name__ == "__main__":
    main()
