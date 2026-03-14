# -*- coding: utf-8 -*-
from abaqus import *
from abaqusConstants import *
import mesh, random

# 1. 获取当前 Assembly 中的第一个 Instance 名
myModel = mdb.models['Model-1']
myAssembly = myModel.rootAssembly
if not myAssembly.instances.keys():
    raise ValueError("请先在 Assembly 模块里 Create Instance！")

inst_name = myAssembly.instances.keys()[0]
myInst = myAssembly.instances[inst_name]
# 找到对应的 Part 对象
myPart = myModel.parts[myInst.partName]

# 2. 检查并读取节点坐标
if not myPart.nodes:
    raise ValueError("该 Part 里没有网格节点！请先在 Mesh 模块划分网格。")

coords = [n.coordinates for n in myPart.nodes]
min_x, max_x = min([c[0] for c in coords]), max([c[0] for c in coords])
min_y, max_y = min([c[1] for c in coords]), max([c[1] for c in coords])
min_z, max_z = min([c[2] for c in coords]), max([c[2] for c in coords])

# 3. 10x10x10 映射逻辑
N = 10
dx, dy, dz = (max_x-min_x)/N, (max_y-min_y)/N, (max_z-min_z)/N
tol = dx * 0.1

soft_labels, hard_labels = [], []
for i in range(N):
    for j in range(N):
        for k in range(N):
            v_elems = myPart.elements.getByBoundingBox(
                min_x+i*dx-tol, min_y+j*dy-tol, min_z+k*dz-tol,
                min_x+(i+1)*dx+tol, min_y+(j+1)*dy+tol, min_z+(k+1)*dz+tol
            )
            if v_elems:
                labels = [e.label for e in v_elems]
                if random.random() > 0.5: soft_labels.extend(labels)
                else: hard_labels.extend(labels)

# 4. 指派属性：
all_cells = myPart.cells if hasattr(myPart, 'cells') else myPart.elements
myPart.setElementType(regions=(all_cells,), elemTypes=(mesh.ElemType(elemCode=C3D8H, elemLibrary=STANDARD),))

if soft_labels:
    s_set = myPart.Set(elements=myPart.elements.sequenceFromLabels(soft_labels), name='Set-Soft')
    myPart.SectionAssignment(region=s_set, sectionName='Section-Soft')

if hard_labels:
    h_set = myPart.Set(elements=myPart.elements.sequenceFromLabels(hard_labels), name='Set-Hard')
    myPart.SectionAssignment(region=h_set, sectionName='Section-Hard')

print("Success: 10x10x10 Material mapping is DONE!")