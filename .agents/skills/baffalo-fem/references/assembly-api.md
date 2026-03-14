# Assembly API 详细参考

## 类信息

- **类名**: `Assembly`
- **继承**: `handle & matlab.mixin.Copyable`
- **路径**: `dep/framework/@Assembly/Assembly.m`

## 构造函数

```matlab
asm = Assembly('名称');
asm = Assembly('名称', 'Echo', 1, 'T_Ref', 20);
```

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Name` | string | 必需 | 装配体名称 |
| `Echo` | int | 1 | 打印信息 |
| `T_Ref` | 数值 | 20 | 参考温度 [℃] |

---

## 完整工作流

```matlab
%% 1. 创建装配体
asm = Assembly('MyAssembly');

%% 2. 添加零件
asm = AddPart(asm, obj.output.SolidMesh.Meshoutput);
% 带位置和旋转
asm = AddPart(asm, meshOutput, 'position', [x,y,z,rx,ry,rz], 'Seq', 'ZYX');

%% 3. 添加材料
matOpts.Name = 'Steel';
matOpts.table = [200e3, 0.3, 7850];  % [E, v, density]
asm = AddMaterial(asm, matOpts);
asm = SetMaterial(asm, 1, 1);  % 零件1用材料1

%% 4. 设置边界条件
asm = AddBoundary(asm, 1, 'No', 301);           % 通过边界标记
asm = AddBoundary(asm, 1, 'locx', 0);           % 通过坐标
asm = SetBoundaryType(asm, 1, [1,1,1,0,0,0]);   % UX,UY,UZ固定，RX,RY,RZ自由
asm = SetBoundaryType(asm, 'ALL', 0);            % 全部固定

%% 5. 添加载荷
asm = AddLoad(asm, 1, 'No', 302);
asm = SetLoad(asm, 1, 'amp', [Fx,Fy,Fz,Mx,My,Mz], 'type', 'Force');

%% 6. 添加单元类型
ET.Type = 'SOLID185';  % 或 'SOLID186'
asm = AddET(asm, ET);
asm = SetET(asm, 1, 1);  % 零件1用单元类型1

%% 7. 添加传感器
asm = AddSensor(asm, 'U', 'Set', 1, 'Name', 'Displacement');
asm = AddSensor(asm, 'Stress', 1, 'Set', 1, 'Name', 'Stress');

%% 8. 添加求解设置
asm = AddSolu(asm, struct('ANTYPE', 0));  % 0=静力分析

%% 9. 导出与求解
ANSYS_Output(asm);       % 导出 ANSYS 输入文件
% ANSYSSolve(asm);       % 需要 ANSYS 环境

%% 10. 可视化
asm.Plot();
asm.Plot('load', 1, 'boundary', 1, 'connection', 1);
```

---

## 添加类方法

### AddPart — 添加零件

```matlab
asm = AddPart(asm, meshOutput);
asm = AddPart(asm, meshOutput, 'position', [x,y,z,rx,ry,rz], 'Seq', 'ZYX');
```

### AddMaterial — 添加材料

```matlab
matOpts.Name = 'Steel';
matOpts.table = [200e3, 0.3, 7850];  % [E, v, density]
asm = AddMaterial(asm, matOpts);
```

温度相关材料：
```matlab
matOpts.TBlab = [20, 100, 200];  % 温度点
matOpts.TBtable = [...];          % 各温度下的属性
```

### AddBoundary — 添加边界

```matlab
% 通过边界标记号
asm = AddBoundary(asm, partNum, 'No', boundaryMarker);

% 通过坐标
asm = AddBoundary(asm, partNum, 'locx', xValue);
asm = AddBoundary(asm, partNum, 'locy', [yMin, yMax]);
asm = AddBoundary(asm, partNum, 'locz', zValue);
```

### SetBoundaryType — 设置边界类型

```matlab
% 6 自由度：[UX, UY, UZ, RX, RY, RZ]
% 1 = 固定，0 = 自由
asm = SetBoundaryType(asm, boundaryNum, [1,1,1,0,0,0]);  % 固定平动
asm = SetBoundaryType(asm, 'ALL', 0);                     % 全部固定
asm = SetBoundaryType(asm, boundaryNum, [1,1,1,1,1,1]);   % 完全固定
```

### AddLoad — 添加载荷

```matlab
asm = AddLoad(asm, partNum, 'No', nodeOrBoundary);
asm = SetLoad(asm, loadNum, 'amp', [Fx,Fy,Fz,Mx,My,Mz], 'type', 'Force');
```

载荷类型：
- `'Force'` — 力 + 力矩
- `'SF'` — 面载荷（压力）
- `'Displacement'` — 强制位移

### AddSF — 添加面载荷

```matlab
asm = AddSF(asm, partNum, 'No', boundaryNum, 'amp', [Px,Py,Pz], 'type', 'SF');
```

---

## 连接方法

### RBE2/RBE3

```matlab
asm = AddMaster(asm, [part1, part2], [node1, node2]);
asm = SetRbe3(asm, masterNum, slaveNodes);  % 柔性连接
asm = SetRbe2(asm, masterNum, slaveNodes);  % 刚性连接
```

### 弹簧

```matlab
asm = AddSpring(asm, node1, node2, part1, part2);
asm = SetSpring(asm, springNum, 'K', [kx,ky,kz], 'C', [cx,cy,cz], 'Krot', [krx,kry,krz]);
```

### 旋转关节

```matlab
asm = AddRevoluteJoint(asm, part1, part2, node1, node2, 'axis', [0,0,1]);
```

### 滑动连接

```matlab
asm = AddSlider(asm, part1, part2, node1, node2, 'axis', [1,0,0]);
```

---

## 传感器

```matlab
% 位移
asm = AddSensor(asm, 'U', 'Set', 1, 'Name', 'Disp');

% 应力
asm = AddSensor(asm, 'Stress', partNum, 'Set', 1, 'Name', 'Stress');

% 应变
asm = AddSensor(asm, 'Strain', partNum, 'Set', 1);

% 失效
asm = AddSensor(asm, 'FAIL', partNum, 'Set', 1, 'Part', partNum);

% 模态频率
asm = AddSensor(asm, 'Freq', [1, 2, 3]);

% 模态应变能
asm = AddSensor(asm, 'SENE', partNum, 'Mode', modeNum);
```

---

## 可视化

```matlab
asm.Plot();                                          % 基本绘制
asm.Plot('load', 1, 'load_scale', 0.9);             % 显示载荷
asm.Plot('boundary', 1);                             % 显示边界
asm.Plot('dis', 1, 'dis_scale', 1);                  % 显示位移
asm.Plot('connection', 1);                            % 显示连接
asm.Plot('load', 1, 'boundary', 1, 'connection', 1); % 组合显示
asm.PlotExplod();                                     % 爆炸视图
asm.PlotSensor(sensorNum);                            % 传感器数据
```

Plot 参数：
- `Part` — 指定零件编号
- `Group` — 指定组名
- `grid` — 显示网格（默认 0）
- `equal` — 等比例（默认 1）
- `alpha` — 透明度
- `view` — 视角 `[-37.5, 30]`

---

## 导出

```matlab
ANSYS_Output(asm);          % 导出 ANSYS CDB 文件
asm.VTKWriteParts();        % 导出 VTK 格式
asm.VTKWriteSensor();       % 导出传感器 VTK
```

---

## 求解

```matlab
% 添加求解设置
asm = AddSolu(asm, struct('ANTYPE', 0));  % 0=静力，2=模态

% ANSYS 求解（需要 ANSYS 环境）
asm.ANSYSSolve();
asm.ANSYSSolve('Name', 'MyModel');

% 导入结果
asm = ImportResult(asm);
asm.PlotResult();
```

---

## Summary 统计

```matlab
asm.Summary.Total_Part       % 零件总数
asm.Summary.Total_Node       % 节点总数
asm.Summary.Total_El         % 单元总数
asm.Summary.Total_Boundary   % 边界总数
asm.Summary.Total_Load       % 载荷总数
asm.Summary.Total_Sensor     % 传感器总数
asm.Summary.Total_Material   % 材料总数
asm.Summary.Total_Connection % 连接总数
asm.Summary.Total_Spring     % 弹簧总数
```
