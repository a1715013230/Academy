import pybullet as p
import pybullet_data
import time
import os

# === 1. 连接 PyBullet ===
# 提示：p.connect() 有两种模式 —— p.GUI（有窗口）和 p.DIRECT（无窗口）
# 我们要看到机器人，所以用哪个？
physics_client = p.connect(p.GUI)  # 或者 p.DIRECT

# === 2. 设置仿真参数 ===
p.setGravity(0, 0, -9.81)
p.setAdditionalSearchPath(pybullet_data.getDataPath())

# === 3. 加载地面 ===
# PyBullet 自带一个 plane.urdf，直接用
plane_id = p.loadURDF("plane.urdf")

# === 4. 加载我们的机器人 ===
# 提示：需要用绝对路径或相对路径指向 flexleg_simple.urdf
# useFixedBase=False 表示机身不固定（自由浮动）
urdf_path = os.path.join(os.path.dirname(__file__), "..", "urdf", "flexleg_simple.urdf")
robot_id = p.loadURDF(urdf_path, basePosition=[0, 0, 0.19], useFixedBase=False)

# === 5. 打印关节信息 ===
num_joints = p.getNumJoints(robot_id)
print(f"\n机器人共有 {num_joints} 个关节：")
print(f"{'索引':<6}{'名称':<25}{'类型':<10}{'下限':<10}{'上限':<10}")
print("-" * 60)
for i in range(num_joints):
    info = p.getJointInfo(robot_id, i)
    joint_name = info[1].decode('utf-8')
    joint_type = info[2]  # 0=revolute, 1=prismatic, 2=spherical, 3=planar, 4=fixed
    lower_limit = info[8]
    upper_limit = info[9]
    type_name = {0: "revolute", 1: "prismatic", 4: "continuous"}.get(joint_type, str(joint_type))
    print(f"{i:<6}{joint_name:<25}{type_name:<10}{lower_limit:<10.3f}{upper_limit:<10.3f}")

# === 6. 运行仿真 ===
print("\n开始仿真，观察 5 秒...")
for step in range(5 * 240):  # 240Hz 仿真频率，5 秒
    p.stepSimulation()
    time.sleep(1.0 / 240.0)
    
    # 每秒打印一次机身位置和姿态
    if step % 240 == 0:
        pos, orn = p.getBasePositionAndOrientation(robot_id)
        euler = p.getEulerFromQuaternion(orn)
        print(f"  t={step/240:.1f}s  pos=({pos[0]:.3f}, {pos[1]:.3f}, {pos[2]:.3f})  "
              f"roll={euler[0]:.2f} pitch={euler[1]:.2f} yaw={euler[2]:.2f}")

print("\n仿真结束，按 Enter 退出...")
input()
p.disconnect()
