"""
FlexLeg-Mini standing test

Phase 1:
  Fixed base. Check whether the leg joints can hold a reasonable standing pose.

Phase 2:
  Free base. Use a minimal LQR baseline on the state:
    [x, x_dot, pitch, pitch_dot]

This is not the final physical model of the robot.
It is the first interpretable state-feedback baseline between hand-tuned PD
and the later full control / RL pipeline.
"""

import os
import time

import numpy as np
import pybullet as p
import pybullet_data
from scipy.linalg import solve_continuous_are


SIM_DT = 1.0 / 240.0

PHASE1_BASE_Z = 0.30
PHASE2_BASE_Z = 0.185

STAND_POSE = {
    "left_hip_joint": -0.25,
    "left_knee_joint": 0.50,
    "right_hip_joint": -0.25,
    "right_knee_joint": 0.50,
}

HIP_OK_THRESHOLD = 0.01
KNEE_OK_THRESHOLD = 0.02

WHEEL_FORCE = 20.0
WHEEL_VEL_LIMIT = 40.0
LQR_L_EFF = 0.16
WHEEL_RADIUS = 0.03
SERVO_ALPHA = 25.0

# LQR cost:
#   - pitch is the highest-priority state
#   - pitch_dot is the second priority
#   - x and x_dot keep the robot from drifting away
Q = np.diag([60, 10.0, 260.0, 24.0])
R = np.array([[0.15]])


def build_joint_map(robot_id):
    joint_name_to_id = {}
    for i in range(p.getNumJoints(robot_id)):
        info = p.getJointInfo(robot_id, i)
        joint_name_to_id[info[1].decode("utf-8")] = i
    return joint_name_to_id


def hold_leg_pose(robot_id, joint_name_to_id, stand_pose):
    for name, target in stand_pose.items():
        p.setJointMotorControl2(
            bodyUniqueId=robot_id,
            jointIndex=joint_name_to_id[name],
            controlMode=p.POSITION_CONTROL,
            targetPosition=target,
            force=20.0,
            positionGain=0.3,
            velocityGain=0.1,
        )


def lock_wheels(robot_id, joint_name_to_id):
    for wheel_name in ("left_wheel_joint", "right_wheel_joint"):
        p.setJointMotorControl2(
            bodyUniqueId=robot_id,
            jointIndex=joint_name_to_id[wheel_name],
            controlMode=p.VELOCITY_CONTROL,
            targetVelocity=0.0,
            force=5.0,
        )


def set_wheel_velocity(robot_id, joint_name_to_id, target_velocity):
    for wheel_name in ("left_wheel_joint", "right_wheel_joint"):
        p.setJointMotorControl2(
            bodyUniqueId=robot_id,
            jointIndex=joint_name_to_id[wheel_name],
            controlMode=p.VELOCITY_CONTROL,
            targetVelocity=target_velocity,
            force=WHEEL_FORCE,
        )


def compute_lqr_gain():
    g = 9.81
    l = LQR_L_EFF
    a = SERVO_ALPHA
    r = WHEEL_RADIUS

    # Small-angle linear surrogate with velocity-command input:
    # x_dot     = vx
    # vx_dot    = -a * vx + a * r * u
    # th_dot    = th_rate
    # th_ddot   = (g/l) * th + (a/l) * vx - (a*r/l) * u
    #
    # u is treated as wheel angular velocity command (rad/s),
    # matching the PyBullet VELOCITY_CONTROL interface more directly.
    A = np.array(
        [
            [0.0, 1.0, 0.0, 0.0],
            [0.0, -a, 0.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
            [0.0, a / l, g / l, 0.0],
        ]
    )
    B = np.array(
        [
            [0.0],
            [a * r],
            [0.0],
            [-(a * r) / l],
        ]
    )

    P = solve_continuous_are(A, B, Q, R)
    K = np.linalg.inv(R) @ B.T @ P
    return K


def main():
    p.connect(p.GUI)
    p.setGravity(0, 0, -9.81)
    p.setAdditionalSearchPath(pybullet_data.getDataPath())
    p.setTimeStep(SIM_DT)

    p.loadURDF("plane.urdf")
    urdf_path = os.path.join(os.path.dirname(__file__), "..", "urdf", "flexleg_simple.urdf")

    print("=" * 60)
    print("Phase 1: fixed base, validate leg pose control")
    print("=" * 60)

    robot_id = p.loadURDF(urdf_path, basePosition=[0, 0, PHASE1_BASE_Z], useFixedBase=True)
    joint_name_to_id = build_joint_map(robot_id)
    print("Joint map:", joint_name_to_id)

    for name, angle in STAND_POSE.items():
        p.resetJointState(robot_id, joint_name_to_id[name], angle)

    print("\nHold the bent-leg pose for 1 second...")
    for _ in range(240):
        hold_leg_pose(robot_id, joint_name_to_id, STAND_POSE)
        lock_wheels(robot_id, joint_name_to_id)
        p.stepSimulation()
        time.sleep(SIM_DT)

    print("\nJoint check:")
    phase1_ok = True
    for name, target in STAND_POSE.items():
        actual = p.getJointState(robot_id, joint_name_to_id[name])[0]
        error = abs(actual - target)
        threshold = KNEE_OK_THRESHOLD if "knee" in name else HIP_OK_THRESHOLD
        status = "OK" if error < threshold else "CHECK"
        if error >= threshold:
            phase1_ok = False
        print(
            f"  {name:<20} target={target:+.3f}  actual={actual:+.3f}  "
            f"error={error:.4f}  {status}"
        )

    if phase1_ok:
        print("\nPhase 1 passed: leg pose control is basically working.")
    else:
        print("\nPhase 1 has noticeable error. Continue anyway to inspect Phase 2 behavior.")

    input("\nPress Enter to enter Phase 2...")

    p.removeBody(robot_id)

    print("\n" + "=" * 60)
    print("Phase 2: free base, LQR baseline")
    print("=" * 60)
    print(
        "State = [x, x_dot, pitch, pitch_dot]\n"
        "Control = direct wheel angular velocity command from LQR state feedback."
    )

    robot_id = p.loadURDF(urdf_path, basePosition=[0, 0, PHASE2_BASE_Z], useFixedBase=False)
    joint_name_to_id = build_joint_map(robot_id)

    for name, angle in STAND_POSE.items():
        p.resetJointState(robot_id, joint_name_to_id[name], angle)

    init_pos, _ = p.getBasePositionAndOrientation(robot_id)
    target_x = init_pos[0]
    K = compute_lqr_gain()

    print("\nLQR gain K:")
    print(K)

    print("\nBalance test starts...")
    print(f"{'time':>6}  {'height':>8}  {'pitch':>8}  {'cmd_vel':>8}  {'state':>8}")
    print("-" * 72)

    fallen = False
    for step in range(15 * 240):
        pos, orn = p.getBasePositionAndOrientation(robot_id)
        euler = p.getEulerFromQuaternion(orn)
        lin_vel, ang_vel = p.getBaseVelocity(robot_id)

        x_pos = pos[0]
        x_vel = lin_vel[0]
        pitch = euler[1]
        pitch_rate = ang_vel[1]

        if abs(pitch) > 0.78:
            print(f"  {step/240:5.2f}s  robot fell  pitch={pitch:+.3f} rad")
            fallen = True
            break

        state_vec = np.array(
            [
                x_pos - target_x,
                x_vel,
                pitch,
                pitch_rate,
            ]
        )
        wheel_vel_cmd = float((-K @ state_vec.reshape(-1, 1)).item())
        wheel_vel_cmd = max(min(wheel_vel_cmd, WHEEL_VEL_LIMIT), -WHEEL_VEL_LIMIT)

        hold_leg_pose(robot_id, joint_name_to_id, STAND_POSE)
        set_wheel_velocity(robot_id, joint_name_to_id, wheel_vel_cmd)

        p.stepSimulation()
        time.sleep(SIM_DT)

        if step % 24 == 0 and step < 240:
            left_actual_vel = p.getJointState(robot_id, joint_name_to_id["left_wheel_joint"])[1]
            right_actual_vel = p.getJointState(robot_id, joint_name_to_id["right_wheel_joint"])[1]
            print(
                f"  t={step/240:.2f}s  x={x_pos:+.3f}  vx={x_vel:+.3f}  "
                f"pitch={pitch:+.3f}  pitch_rate={pitch_rate:+.3f}  "
                f"u={wheel_vel_cmd:+.2f}  target={wheel_vel_cmd:+.2f}  "
                f"actual_l={left_actual_vel:+.2f}  actual_r={right_actual_vel:+.2f}"
            )

        if step % 240 == 0:
            state_name = "stable" if abs(pitch) < 0.05 else "correcting"
            print(
                f"  {step/240:5.1f}s  {pos[2]:7.4f}m  x={x_pos:+.3f}m  "
                f"{pitch:+7.3f}rad  {wheel_vel_cmd:+7.2f}  {state_name}"
            )

    if not fallen:
        print("\nRobot survived the full 15 seconds.")

    input("\nPress Enter to exit...")
    p.disconnect()


if __name__ == "__main__":
    main()
