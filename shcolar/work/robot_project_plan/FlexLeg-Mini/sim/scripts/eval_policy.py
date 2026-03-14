"""Evaluate a trained PPO policy on the command-conditioned wheel-legged environment."""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
from stable_baselines3 import PPO

SCRIPT_DIR = os.path.dirname(__file__)
SIM_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if SIM_ROOT not in sys.path:
    sys.path.append(SIM_ROOT)

from envs.flexleg_env import FlexLegStandEnv


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model-path",
        type=str,
        default=os.path.join(SIM_ROOT, "logs", "ppo_stand", "ppo_flexleg_stand.zip"),
    )
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--max-episode-steps", type=int, default=2000)
    return parser.parse_args()


def main():
    args = parse_args()
    render_mode = "human" if args.render else "none"

    env = FlexLegStandEnv(
        render_mode=render_mode,
        max_episode_steps=args.max_episode_steps,
    )
    model = PPO.load(args.model_path, device="cpu")

    rewards = []
    lengths = []
    command_values = []
    command_z_values = []
    mean_xdot_values = []
    mean_vel_err_values = []
    mean_z_err_values = []


    for episode_idx in range(args.episodes):
        obs, info = env.reset()
        done = False
        command_x = float(obs[0])
        command_z = float(obs[1])
        xdot_sum = 0.0
        vel_err_sum = 0.0
        z_err_sum = 0.0
        episode_reward = 0.0
        episode_length = 0
        final_info = info

        while not done:
            action, _ = model.predict(obs, deterministic=True)
            obs, reward, terminated, truncated, info = env.step(action)
            x_dot = float(obs[3])
            vel_err = abs(x_dot - command_x)
            z_track_err = abs(float(obs[8]))
            xdot_sum += x_dot
            vel_err_sum += vel_err
            z_err_sum += z_track_err
        
            episode_reward += float(reward)
            episode_length += 1
            done = terminated or truncated
            final_info = info

        state = final_info["state"]

        mean_xdot = xdot_sum / max(episode_length, 1)
        mean_vel_err = vel_err_sum / max(episode_length, 1)
        mean_z_err = z_err_sum / max(episode_length, 1)

        command_values.append(command_x)
        command_z_values.append(command_z)
        mean_xdot_values.append(mean_xdot)
        mean_vel_err_values.append(mean_vel_err)
        mean_z_err_values.append(mean_z_err)

        rewards.append(episode_reward)
        lengths.append(episode_length)
        print(
            f"Episode {episode_idx + 1}: "
            f"cmd_x={command_x:+.3f}, cmd_z={command_z:+.3f}, "
            f"mean_x_dot={mean_xdot:+.3f}, mean_abs_vel_err={mean_vel_err:.3f}, "
            f"mean_abs_z_err={mean_z_err:.4f}, "
            f"length={episode_length}, reward={episode_reward:.2f}, "
            f"x={state['x']:+.3f}, pitch={state['pitch']:+.3f}, z={state['z']:.4f}"
        )

    print(
        f"Mean over {args.episodes} episodes: "
        f"length={np.mean(lengths):.1f}, "
        f"reward={np.mean(rewards):.2f}, "
        f"mean_cmd_x={np.mean(command_values):+.3f}, "
        f"mean_cmd_z={np.mean(command_z_values):+.3f}, "
        f"mean_x_dot={np.mean(mean_xdot_values):+.3f}, "
        f"mean_abs_vel_err={np.mean(mean_vel_err_values):.3f}, "
        f"mean_abs_z_err={np.mean(mean_z_err_values):.4f}"
    )
    env.close()


if __name__ == "__main__":
    main()
