"""Command-conditioned wheel-legged environment for FlexLeg-Mini."""

from __future__ import annotations

import os
import sys
from dataclasses import asdict

import gymnasium as gym
import numpy as np
from gymnasium import spaces
import pybullet as p


if __package__ in (None, ""):
    sys.path.append(os.path.dirname(__file__))
    from flexleg_sim import FlexLegSim, FlexLegSimConfig
else:
    from .flexleg_sim import FlexLegSim, FlexLegSimConfig


class FlexLegStandEnv(gym.Env):
    """Wheel-legged balance environment with velocity and height commands."""

    metadata = {"render_modes": ["human", "none"], "render_fps": 240}

    def __init__(
        self,
        render_mode: str | None = None,
        max_episode_steps: int = 2000,
        wheel_vel_limit: float = 20.0,
        sim_dt: float = 1.0 / 240.0,
        leg_cmd_limit: float = 1.0,
    ):
        super().__init__()
        self.render_mode = "none" if render_mode is None else render_mode
        self.max_episode_steps = max_episode_steps
        self.wheel_vel_limit = wheel_vel_limit
        self.leg_cmd_limit = leg_cmd_limit
        self.sim_dt = sim_dt
        self.command_x = 0.0
        self.command_z_offset = 0.0

        self.sim = FlexLegSim(
            config=FlexLegSimConfig(
                sim_dt=sim_dt,
                gui=self.render_mode == "human",
                base_z=0.185,
                wheel_force=20.0,
                leg_force=20.0,
                leg_position_gain=0.3,
                leg_velocity_gain=0.1,
            )
        )

        # Observation:
        # [command_x, command_z_offset, x_rel, x_dot, pitch, pitch_dot,
        #  yaw, yaw_dot, z_track_err, z_dot, left_wheel_vel, right_wheel_vel]
        obs_high = np.array([np.inf] * 12, dtype=np.float32)
        self.observation_space = spaces.Box(-obs_high, obs_high, dtype=np.float32)

        # Action:
        # [left wheel, right wheel, leg height command], all normalized to [-1, 1].
        self.action_space = spaces.Box(
            low=np.array([-1.0, -1.0, -1.0], dtype=np.float32),
            high=np.array([1.0, 1.0, 1.0], dtype=np.float32),
            dtype=np.float32,
        )

        self._step_count = 0
        self._last_action = np.zeros(3, dtype=np.float32)
        self._nominal_z = 0.185

    def _state_to_obs(self, state: dict) -> np.ndarray:
        z_target = self._nominal_z + self.command_z_offset
        return np.array(
            [
                self.command_x,
                self.command_z_offset,
                state["x"] - state["target_x"],
                state["x_dot"],
                state["pitch"],
                state["pitch_dot"],
                state["yaw"],
                state["yaw_dot"],
                state["z"] - z_target,
                state["z_dot"],
                state["left_wheel_vel"],
                state["right_wheel_vel"],
            ],
            dtype=np.float32,
        )

    def _compute_reward(self, obs: np.ndarray, action: np.ndarray) -> float:
        (
            command_x,
            _command_z_offset,
            x_rel,
            x_dot,
            pitch,
            pitch_dot,
            yaw,
            yaw_dot,
            z_track_err,
            z_dot,
            left_wheel_vel,
            right_wheel_vel,
        ) = obs
        left_cmd, right_cmd, leg_cmd = [float(v) for v in action]

        vel_err = x_dot - command_x
        reward = 1.0
        reward -= 20.0 * pitch * pitch
        reward -= 1.5 * pitch_dot * pitch_dot
        reward -= 6.0 * vel_err * vel_err
        reward -= 0.05 * x_rel * x_rel
        reward -= 1.5 * yaw * yaw
        reward -= 0.05 * yaw_dot * yaw_dot
        reward -= 2.0 * z_track_err * z_track_err
        reward -= 0.05 * z_dot * z_dot
        reward -= 0.0005 * (left_wheel_vel * left_wheel_vel + right_wheel_vel * right_wheel_vel)
        reward -= 0.0005 * (left_cmd * left_cmd + right_cmd * right_cmd)
        reward -= 0.0002 * leg_cmd * leg_cmd
        return float(reward)

    def _action_to_commands(self, action: np.ndarray) -> tuple[float, float, float]:
        left = float(action[0]) * self.wheel_vel_limit
        right = float(action[1]) * self.wheel_vel_limit
        leg = float(np.clip(action[2], -self.leg_cmd_limit, self.leg_cmd_limit))
        return left, right, leg

    def _check_terminated(self, obs: np.ndarray) -> bool:
        _, _, x_rel, _, pitch, _, yaw, _, z_track_err, _, _, _ = obs
        if abs(float(pitch)) > 0.78:
            return True
        if abs(float(x_rel)) > 1.5:
            return True
        if abs(float(yaw)) > 0.7:
            return True
        if abs(float(z_track_err)) > 0.08:
            return True
        return False

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        self._step_count = 0
        self._last_action[:] = 0.0

        self.command_x = self.np_random.uniform(-0.2, 0.2)
        self.command_z_offset = self.np_random.uniform(-0.01, 0.01)
        command_leg = float(np.clip(self.command_z_offset / 0.01, -1.0, 1.0))
        base_z = self._nominal_z + self.command_z_offset + self.np_random.uniform(-0.003, 0.003)

        stand_pose = self.sim.leg_pose_from_command(command_leg)
        stand_pose["left_hip_joint"] += self.np_random.uniform(-0.02, 0.02)
        stand_pose["left_knee_joint"] += self.np_random.uniform(-0.03, 0.03)
        stand_pose["right_hip_joint"] += self.np_random.uniform(-0.02, 0.02)
        stand_pose["right_knee_joint"] += self.np_random.uniform(-0.03, 0.03)

        state = self.sim.reset(
            fixed_base=False,
            base_z=base_z,
            stand_pose=stand_pose,
        )

        robot_id = self.sim.robot_id
        base_pos, _ = p.getBasePositionAndOrientation(
            robot_id,
            physicsClientId=self.sim.client_id,
        )

        pitch_offset = self.np_random.uniform(-0.03, 0.03)
        new_orn = p.getQuaternionFromEuler([0.0, pitch_offset, 0.0])

        p.resetBasePositionAndOrientation(
            robot_id, 
            base_pos, 
            new_orn,
            physicsClientId=self.sim.client_id,
        )
        state = self.sim.get_state()

        obs = self._state_to_obs(state)
        info = {
            "state": state,
            "sim_config": asdict(self.sim.config),
        }
        return obs, info

    def step(self, action):
        action = np.asarray(action, dtype=np.float32).reshape(-1)
        clipped = np.clip(action, self.action_space.low, self.action_space.high)
        left_wheel_cmd, right_wheel_cmd, leg_cmd = self._action_to_commands(clipped)

        state = self.sim.step(left_wheel_cmd, right_wheel_cmd, leg_cmd=leg_cmd)
        obs = self._state_to_obs(state)
        reward = self._compute_reward(obs, clipped)

        self._step_count += 1
        terminated = self._check_terminated(obs)
        truncated = self._step_count >= self.max_episode_steps

        info = {
            "state": state,
            "normalized_action": clipped.copy(),
            "left_wheel_cmd": left_wheel_cmd,
            "right_wheel_cmd": right_wheel_cmd,
            "leg_cmd": leg_cmd,
            "command_x": self.command_x,
            "command_z_offset": self.command_z_offset,
        }

        self._last_action = clipped.copy()
        return obs, reward, terminated, truncated, info

    def render(self):
        # PyBullet GUI handles rendering itself.
        return None

    def close(self):
        self.sim.close()
