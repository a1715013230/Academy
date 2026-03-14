# -*- coding: utf-8 -*-
from abaqus import *
from abaqusConstants import *

myModel = mdb.models['Model-1']
myAssembly = myModel.rootAssembly

# --- 修复：极其稳定的安全清理机制 ---
print("Cleaning old PBC equations and RPs...")
# 清理旧的方程 (存在 constraints 库里)
for c_name in myModel.constraints.keys():
    del myModel.constraints[c_name]

# 清理旧的参考点特征 (防止重复生成导致 RP 满天飞)
for feat_name in myAssembly.features.keys():
    if feat_name.startswith('RP') or feat_name.startswith('Ref'):
        try:
            del myAssembly.features[feat_name]
        except:
            pass
# ----------------------------------------

# 1. 动态获取当前装配体中的实例名称
if not myAssembly.instances.keys():
    raise ValueError("Assembly is empty! Please create instance first.")
inst_name = myAssembly.instances.keys()[0]
myInstance = myAssembly.instances[inst_name]

# 2. 读取真实网格边界
print("Reading Assembly nodes...")
nodes = myInstance.nodes
coords = [n.coordinates for n in nodes]
min_x, max_x = min([c[0] for c in coords]), max([c[0] for c in coords])
min_y, max_y = min([c[1] for c in coords]), max([c[1] for c in coords])
min_z, max_z = min([c[2] for c in coords]), max([c[2] for c in coords])

# 【核心参数】：10x10x10
N = 10
dx = (max_x - min_x) / N
dy = (max_y - min_y) / N
dz = (max_z - min_z) / N

# 3. 建立拓扑映射字典
print("Building topology mapping dictionary for 10x10x10...")
node_dict = {}
for n in nodes:
    i = int(round((n.coordinates[0] - min_x) / dx))
    j = int(round((n.coordinates[1] - min_y) / dy))
    k = int(round((n.coordinates[2] - min_z) / dz))
    node_dict[(i, j, k)] = n.label

# 4. 创建 3 个独立的参考点 (RP)
rp_x_feature = myAssembly.ReferencePoint(point=(max_x + 2 * dx, min_y, min_z))
rp_y_feature = myAssembly.ReferencePoint(point=(min_x, max_y + 2 * dy, min_z))
rp_z_feature = myAssembly.ReferencePoint(point=(min_x, min_y, max_z + 2 * dz))

rp_keys = myAssembly.referencePoints.keys()
myAssembly.Set(referencePoints=(myAssembly.referencePoints[rp_keys[-3]],), name='RP_X')
myAssembly.Set(referencePoints=(myAssembly.referencePoints[rp_keys[-2]],), name='RP_Y')
myAssembly.Set(referencePoints=(myAssembly.referencePoints[rp_keys[-1]],), name='RP_Z')

# 5. 生成 3D PBC 约束方程
print("Generating 3D PBC Equations... Please wait.")
eq_count = 0

for i in range(N + 1):
    for j in range(N + 1):
        for k in range(N + 1):
            if i == N or j == N or k == N:
                m_i = 0 if i == N else i
                m_j = 0 if j == N else j
                m_k = 0 if k == N else k

                slave_label = node_dict[(i, j, k)]
                master_label = node_dict[(m_i, m_j, m_k)]

                slave_set_name = 'PBC_Slave_{}_{}_{}'.format(i, j, k)
                master_set_name = 'PBC_Master_{}_{}_{}'.format(m_i, m_j, m_k)

                if slave_set_name not in myAssembly.sets.keys():
                    myAssembly.Set(nodes=myInstance.nodes.sequenceFromLabels((slave_label,)), name=slave_set_name)
                if master_set_name not in myAssembly.sets.keys():
                    myAssembly.Set(nodes=myInstance.nodes.sequenceFromLabels((master_label,)), name=master_set_name)

                for dof in [1, 2, 3]:
                    terms = [(1.0, slave_set_name, dof), (-1.0, master_set_name, dof)]
                    if i == N: terms.append((-1.0, 'RP_X', dof))
                    if j == N: terms.append((-1.0, 'RP_Y', dof))
                    if k == N: terms.append((-1.0, 'RP_Z', dof))

                    eq_name = 'Eq_{}_{}_{}_dof{}'.format(i, j, k, dof)
                    myModel.Equation(name=eq_name, terms=terms)
                    eq_count += 1

print("Success! Created {} PBC equations for 10x10x10 model.".format(eq_count))

# 6. 创建原点固定集合
origin_label = node_dict[(0, 0, 0)]
myAssembly.Set(nodes=myInstance.nodes.sequenceFromLabels((origin_label,)), name='Fix_Origin')
print("PBC is READY! You can now proceed to Load Step.")