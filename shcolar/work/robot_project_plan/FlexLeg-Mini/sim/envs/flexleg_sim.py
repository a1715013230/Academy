"""Reusable PyBullet simulation core for FlexLeg-Mini."""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import pybullet as p
import pybullet_data


DEFAULT_STAND_POSE = {
    "left_hip_joint": -0.25,
    "left_knee_joint": 0.50,
    "right_hip_joint": -0.25,
    "right_knee_joint": 0.50,
}

DEFAULT_LEG_CMD = 0.0
LEG_CMD_TO_HIP_GAIN = 0.10
LEG_CMD_TO_KNEE_GAIN = -0.20


@dataclass
class FlexLegSimConfig:
    sim_dt: float = 1.0 / 240.0
    gravity: float = -9.81
    base_z: float = 0.185
    wheel_force: float = 20.0
    gui: bool = True
    leg_force: float = 20.0
    leg_position_gain: float = 0.3
    leg_velocity_gain: float = 0.1


class FlexLegSim:
    def __init__(self, urdf_path: str | None = None, config: FlexLegSimConfig | None = None):
        self.config = config or FlexLegSimConfig()
        self.urdf_path = urdf_path or os.path.join(
            os.path.dirname(__file__),
            "..",
            "urdf",
            "flexleg_simple.urdf",
        )
        self.client_id: int | None = None
        self.plane_id: int | None = None
        self.robot_id: int | None = None
        self.joint_name_to_id: dict[str, int] = {}
        self.target_x: float = 0.0
        self.stand_pose = dict(DEFAULT_STAND_POSE)
        self.current_leg_cmd: float = DEFAULT_LEG_CMD

    def connect(self):
        if self.client_id is not None:
            return self.client_id
        mode = p.GUI if self.config.gui else p.DIRECT
        self.client_id = p.connect(mode)
        p.setGravity(0, 0, self.config.gravity, physicsClientId=self.client_id)
        p.setTimeStep(self.config.sim_dt, physicsClientId=self.client_id)
        p.setAdditionalSearchPath(pybullet_data.getDataPath(), physicsClientId=self.client_id)
        self.plane_id = p.loadURDF("plane.urdf", physicsClientId=self.client_id)
        return self.client_id

    def reset(self, fixed_base: bool = False, base_z: float | None = None, stand_pose=None):
        self.connect()
        if self.robot_id is not None:
            p.removeBody(self.robot_id, physicsClientId=self.client_id)

        self.robot_id = p.loadURDF(
            self.urdf_path,
            basePosition=[0, 0, base_z if base_z is not None else self.config.base_z],
            useFixedBase=fixed_base,
            physicsClientId=self.client_id,
        )
        self.joint_name_to_id = self._build_joint_map()

        if stand_pose is not None:
            self.stand_pose = dict(stand_pose)
        else:
            self.stand_pose = dict(DEFAULT_STAND_POSE)
        self.current_leg_cmd = self._infer_leg_cmd_from_pose(self.stand_pose)

        for name, angle in self.stand_pose.items():
            p.resetJointState(
                self.robot_id,
                self.joint_name_to_id[name],
                angle,
                physicsClientId=self.client_id,
            )

        pos, _ = p.getBasePositionAndOrientation(self.robot_id, physicsClientId=self.client_id)
        self.target_x = pos[0]
        return self.get_state()

    def leg_pose_from_command(self, leg_cmd: float) -> dict[str, float]:
        leg_cmd = float(np.clip(leg_cmd, -1.0, 1.0))
        hip = DEFAULT_STAND_POSE["left_hip_joint"] + LEG_CMD_TO_HIP_GAIN * leg_cmd
        knee = DEFAULT_STAND_POSE["left_knee_joint"] + LEG_CMD_TO_KNEE_GAIN * leg_cmd
        hip = float(np.clip(hip, -0.40, -0.10))
        knee = float(np.clip(knee, 0.25, 0.75))
        return {
            "left_hip_joint": hip,
            "left_knee_joint": knee,
            "right_hip_joint": hip,
            "right_knee_joint": knee,
        }

    def set_leg_command(self, leg_cmd: float):
        self.current_leg_cmd = float(np.clip(leg_cmd, -1.0, 1.0))
        self.stand_pose = self.leg_pose_from_command(self.current_leg_cmd)

    def _infer_leg_cmd_from_pose(self, stand_pose: dict[str, float]) -> float:
        hip = float(stand_pose.get("left_hip_joint", DEFAULT_STAND_POSE["left_hip_joint"]))
        raw = (hip - DEFAULT_STAND_POSE["left_hip_joint"]) / LEG_CMD_TO_HIP_GAIN
        return float(np.clip(raw, -1.0, 1.0))

    def _build_joint_map(self):
        mapping = {}
        for i in range(p.getNumJoints(self.robot_id, physicsClientId=self.client_id)):
            info = p.getJointInfo(self.robot_id, i, physicsClientId=self.client_id)
            mapping[info[1].decode("utf-8")] = i
        return mapping

    def hold_leg_pose(self):
        for name, target in self.stand_pose.items():
            p.setJointMotorControl2(
                bodyUniqueId=self.robot_id,
                jointIndex=self.joint_name_to_id[name],
                controlMode=p.POSITION_CONTROL,
                targetPosition=target,
                force=self.config.leg_force,
                positionGain=self.config.leg_position_gain,
                velocityGain=self.config.leg_velocity_gain,
                physicsClientId=self.client_id,
            )

    def lock_wheels(self):
        self.set_wheel_velocity(0.0, 0.0, force=5.0)

    def set_wheel_velocity(self, left_vel: float, right_vel: float, force: float | None = None):
        applied_force = self.config.wheel_force if force is None else force
        for name, vel in (("left_wheel_joint", left_vel), ("right_wheel_joint", right_vel)):
            p.setJointMotorControl2(
                bodyUniqueId=self.robot_id,
                jointIndex=self.joint_name_to_id[name],
                controlMode=p.VELOCITY_CONTROL,
                targetVelocity=vel,
                force=applied_force,
                physicsClientId=self.client_id,
            )

    def step(self, left_wheel_vel: float, right_wheel_vel: float, leg_cmd: float | None = None):
        if leg_cmd is not None:
            self.set_leg_command(leg_cmd)
        self.hold_leg_pose()
        self.set_wheel_velocity(left_wheel_vel, right_wheel_vel)
        p.stepSimulation(physicsClientId=self.client_id)
        return self.get_state()

    def get_state(self):
        pos, orn = p.getBasePositionAndOrientation(self.robot_id, physicsClientId=self.client_id)
        lin_vel, ang_vel = p.getBaseVelocity(self.robot_id, physicsClientId=self.client_id)
        euler = p.getEulerFromQuaternion(orn)
        left_wheel_vel = p.getJointState(
            self.robot_id,
            self.joint_name_to_id["left_wheel_joint"],
            physicsClientId=self.client_id,
        )[1]
        right_wheel_vel = p.getJointState(
            self.robot_id,
            self.joint_name_to_id["right_wheel_joint"],
            physicsClientId=self.client_id,
        )[1]
        left_hip = p.getJointState(
            self.robot_id,
            self.joint_name_to_id["left_hip_joint"],
            physicsClientId=self.client_id,
        )[0]
        left_knee = p.getJointState(
            self.robot_id,
            self.joint_name_to_id["left_knee_joint"],
            physicsClientId=self.client_id,
        )[0]
        return {
            "x": pos[0],
            "y": pos[1],
            "z": pos[2],
            "x_dot": lin_vel[0],
            "y_dot": lin_vel[1],
            "z_dot": lin_vel[2],
            "roll": euler[0],
            "pitch": euler[1],
            "yaw": euler[2],
            "roll_dot": ang_vel[0],
            "pitch_dot": ang_vel[1],
            "yaw_dot": ang_vel[2],
            "left_wheel_vel": left_wheel_vel,
            "right_wheel_vel": right_wheel_vel,
            "left_hip": left_hip,
            "left_knee": left_knee,
            "leg_cmd": self.current_leg_cmd,
            "target_x": self.target_x,
        }

    def close(self):
        if self.client_id is not None:
            p.disconnect(self.client_id)
            self.client_id = None
            self.plane_id = None
            self.robot_id = None
            self.joint_name_to_id = {}
