"""PPO training entry for the command-conditioned wheel-legged task."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from datetime import datetime

import matplotlib
import numpy as np
from stable_baselines3 import PPO
from stable_baselines3.common.env_checker import check_env
from stable_baselines3.common.vec_env import DummyVecEnv, VecMonitor
from stable_baselines3.common.callbacks import EvalCallback
from stable_baselines3.common.monitor import Monitor


matplotlib.use("Agg")
import matplotlib.pyplot as plt

SCRIPT_DIR = os.path.dirname(__file__)
SIM_ROOT = os.path.abspath(os.path.join(SCRIPT_DIR, ".."))
if SIM_ROOT not in sys.path:
    sys.path.append(SIM_ROOT)

from envs.flexleg_env import FlexLegStandEnv


def make_env(render_mode: str = "none", max_episode_steps: int = 2000, with_monitor: bool = False):
    def _factory():
        env = FlexLegStandEnv(render_mode=render_mode, max_episode_steps=max_episode_steps)
        if with_monitor:
            env = Monitor(env)
        return env

    return _factory


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--timesteps", type=int, default=20_000)
    parser.add_argument("--max-episode-steps", type=int, default=2000)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--check-env", action="store_true")
    parser.add_argument(
        "--log-dir",
        type=str,
        default=os.path.join(SIM_ROOT, "logs", "ppo_motion"),
    )
    parser.add_argument(
        "--save-name",
        type=str,
        default="ppo_flexleg_motion",
    )
    parser.add_argument("--run-name", type=str, default=None)
    parser.add_argument("--smooth-window", type=int, default=10)
    parser.add_argument("--eval-freq", type=int, default=5000)
    parser.add_argument("--n-eval-episodes", type=int, default=5)
    return parser.parse_args()


def moving_average(values: list[float], window: int) -> np.ndarray:
    if window <= 1 or len(values) < window:
        return np.asarray(values, dtype=np.float32)
    kernel = np.ones(window, dtype=np.float32) / float(window)
    return np.convolve(np.asarray(values, dtype=np.float32), kernel, mode="valid")


def plot_training_curves(monitor_path: str, output_path: str, smooth_window: int):
    rewards = []
    lengths = []
    steps = []
    total_steps = 0

    with open(monitor_path, "r", encoding="utf-8") as f:
        rows = [line for line in f if not line.startswith("#")]

    reader = csv.DictReader(rows)
    for row in reader:
        ep_reward = float(row["r"])
        ep_length = int(float(row["l"]))
        total_steps += ep_length
        rewards.append(ep_reward)
        lengths.append(ep_length)
        steps.append(total_steps)

    if not rewards:
        print("No episode data found in monitor.csv, skip plotting.")
        return

    fig, axes = plt.subplots(2, 1, figsize=(10, 8), sharex=True)

    axes[0].plot(steps, rewards, color="tab:blue", linewidth=1.0, alpha=0.35, label="raw")
    reward_smooth = moving_average(rewards, smooth_window)
    if len(reward_smooth) < len(steps):
        reward_steps = steps[smooth_window - 1 :]
    else:
        reward_steps = steps
    axes[0].plot(reward_steps, reward_smooth, color="tab:blue", linewidth=2.2, label=f"ma{smooth_window}")
    axes[0].set_ylabel("Episode Reward")
    axes[0].set_title("FlexLeg-Mini PPO Training Curves")
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()

    axes[1].plot(steps, lengths, color="tab:orange", linewidth=1.0, alpha=0.35, label="raw")
    length_smooth = moving_average(lengths, smooth_window)
    if len(length_smooth) < len(steps):
        length_steps = steps[smooth_window - 1 :]
    else:
        length_steps = steps
    axes[1].plot(length_steps, length_smooth, color="tab:orange", linewidth=2.2, label=f"ma{smooth_window}")
    axes[1].set_xlabel("Environment Steps")
    axes[1].set_ylabel("Episode Length")
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()

    fig.tight_layout()
    fig.savefig(output_path, dpi=160)
    plt.close(fig)
    print(f"Training curves saved to: {output_path}")


def summarize_monitor(monitor_path: str) -> dict[str, float]:
    rewards = []
    lengths = []

    with open(monitor_path, "r", encoding="utf-8") as f:
        rows = [line for line in f if not line.startswith("#")]

    reader = csv.DictReader(rows)
    for row in reader:
        rewards.append(float(row["r"]))
        lengths.append(float(row["l"]))

    if not rewards:
        return {
            "episodes": 0,
            "mean_reward": 0.0,
            "mean_length": 0.0,
            "best_reward": 0.0,
            "best_length": 0.0,
            "last_reward": 0.0,
            "last_length": 0.0,
        }

    return {
        "episodes": len(rewards),
        "mean_reward": float(np.mean(rewards)),
        "mean_length": float(np.mean(lengths)),
        "best_reward": float(np.max(rewards)),
        "best_length": float(np.max(lengths)),
        "last_reward": float(rewards[-1]),
        "last_length": float(lengths[-1]),
    }


def append_run_registry(registry_path: str, row: dict[str, object]):
    file_exists = os.path.exists(registry_path)
    fieldnames = [
        "created_at",
        "run_name",
        "timesteps",
        "max_episode_steps",
        "eval_freq",
        "n_eval_episodes",
        "run_dir",
        "final_model",
        "best_model",
        "monitor_csv",
        "curve_png",
        "episodes",
        "mean_reward",
        "mean_length",
        "best_reward",
        "best_length",
        "last_reward",
        "last_length",
    ]
    with open(registry_path, "a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)


def main():
    args = parse_args()
    os.makedirs(args.log_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_name = args.run_name or f"{args.save_name}_{timestamp}"
    run_dir = os.path.join(args.log_dir, run_name)
    os.makedirs(run_dir, exist_ok=True)

    monitor_path = os.path.join(run_dir, "monitor.csv")
    curve_path = os.path.join(run_dir, "training_curves.png")
    best_model_dir = os.path.join(run_dir, "best_model")
    eval_log_dir = os.path.join(run_dir, "eval_logs")
    tb_log_dir = os.path.join(run_dir, "tb")
    registry_path = os.path.join(args.log_dir, "run_registry.csv")
    os.makedirs(best_model_dir, exist_ok=True)
    os.makedirs(eval_log_dir, exist_ok=True)
    os.makedirs(tb_log_dir, exist_ok=True)

    render_mode = "human" if args.render else "none"

    if args.check_env:
        check_env(
            FlexLegStandEnv(render_mode="none", max_episode_steps=args.max_episode_steps),
            warn=True,
            skip_render_check=True,
        )
        print("Environment check passed.")

    vec_env = DummyVecEnv([make_env(render_mode=render_mode, max_episode_steps=args.max_episode_steps)])
    vec_env = VecMonitor(vec_env, filename=monitor_path)

    eval_env = DummyVecEnv(
        [make_env(render_mode="none", max_episode_steps=args.max_episode_steps, with_monitor=False)]
    )
    eval_env = VecMonitor(eval_env, filename=os.path.join(eval_log_dir, "monitor.csv"))
    eval_callback = EvalCallback(
        eval_env,
        best_model_save_path=best_model_dir,
        log_path=eval_log_dir,
        eval_freq=args.eval_freq,
        deterministic=True,
        render=False,
        n_eval_episodes=args.n_eval_episodes,
    )

    model = PPO(
        policy="MlpPolicy",
        env=vec_env,
        device="cpu",
        learning_rate=3e-4,
        n_steps=512,
        batch_size=64,
        n_epochs=10,
        gamma=0.99,
        gae_lambda=0.95,
        clip_range=0.2,
        ent_coef=0.0,
        vf_coef=0.5,
        max_grad_norm=0.5,
        verbose=1,
        tensorboard_log=tb_log_dir,
        policy_kwargs=dict(net_arch=[64, 64]),
    )

    model.learn(total_timesteps=args.timesteps, progress_bar=True, callback=eval_callback)

    save_path = os.path.join(run_dir, args.save_name)
    model.save(save_path)
    print(f"Model saved to: {save_path}.zip")

    vec_env.close()
    eval_env.close()
    plot_training_curves(
        monitor_path=monitor_path,
        output_path=curve_path,
        smooth_window=args.smooth_window,
    )
    monitor_summary = summarize_monitor(monitor_path)
    best_model_path = os.path.join(best_model_dir, "best_model.zip")
    append_run_registry(
        registry_path,
        {
            "created_at": timestamp,
            "run_name": run_name,
            "timesteps": args.timesteps,
            "max_episode_steps": args.max_episode_steps,
            "eval_freq": args.eval_freq,
            "n_eval_episodes": args.n_eval_episodes,
            "run_dir": run_dir,
            "final_model": f"{save_path}.zip",
            "best_model": best_model_path if os.path.exists(best_model_path) else "",
            "monitor_csv": monitor_path,
            "curve_png": curve_path,
            **monitor_summary,
        },
    )
    print(f"Run registry updated: {registry_path}")


if __name__ == "__main__":
    main()
