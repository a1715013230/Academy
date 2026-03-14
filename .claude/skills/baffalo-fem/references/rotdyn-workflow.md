# RotDyn 转子动力学工作流

## 概述

`solve.RotDyn` 是 Baffalo 的转子动力学全流程求解器，支持：
- FRF（频率响应函数）
- 模态分析（Campbell 图、临界转速）
- 谐响应分析
- 稳态响应
- 变速瞬态（Speedup/Rundown）

**Demo**: `Testing/001_Demo/006_RotDyn/`（22 个案例）

---

## 构造函数

```matlab
rd = solve.RotDyn(paramsStruct, inputStruct);
```

---

## inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Shaft` | Commonshaft 对象 | 已 solve 的轴对象（必须） |
| `Housing` | Housing 对象 | 壳体对象（可选，不加则轴承直接接地） |
| `Speed` | 数值 | 单一转速 [rpm]（稳态/FRF 用） |
| `SpeedRange` | 1x2 向量 | 转速范围 [min, max] [rpm]（Campbell/变速用） |
| `Bearing` | struct 数组 | 轴承定义（见下方） |
| `Discs` | struct 数组 | 盘/集中质量定义（可选） |
| `PointMass` | struct 数组 | 点质量定义（可选） |
| `BCNode` | struct | 边界条件节点（可选） |

## paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Type` | int | 1 | 分析类型：1=FRF，2=Modal，3=Harmonic，4=Stationary，5=Speedup |
| `Solver` | string | `'Local'` | 求解器：`'Local'`=本地，`'ANSYS'`=ANSYS |
| `NMode` | int | 10 | 提取模态数 |
| `Freq` | 1x2 向量 | `[0, 500]` | 频率范围 [Hz] |
| `Rayleigh` | 1x2 向量 | `[0, 0]` | Rayleigh 阻尼系数 [α, β] |
| `Coriolis` | int | 1 | 是否考虑 Coriolis 效应：0=否，1=是 |
| `ShaftTorsion` | int | 0 | 是否考虑扭转：0=否，1=是 |
| `PStress` | int | 0 | 是否考虑预应力：0=否，1=是 |
| `ey` | 数值 | 0 | y 方向偏心距 [mm] |
| `ez` | 数值 | 0 | z 方向偏心距 [mm] |
| `Echo` | int | 1 | 打印信息 |

---

## 轴承定义（inputStruct.Bearing）

```matlab
%% 线性各向同性轴承
bearing.Type = 'Linear';
bearing.Node = 5;           % 轴承所在轴节点编号
bearing.Kyy = 1e7;          % y 方向刚度 [N/m]
bearing.Kzz = 1e7;          % z 方向刚度 [N/m]
bearing.Cyy = 1000;         % y 方向阻尼 [N·s/m]
bearing.Czz = 1000;         % z 方向阻尼 [N·s/m]

%% 各向异性轴承（交叉刚度）
bearing.Type = 'Linear';
bearing.Node = 5;
bearing.Kyy = 1e7; bearing.Kzz = 8e6;
bearing.Kyz = 1e5; bearing.Kzy = -1e5;  % 交叉刚度
bearing.Cyy = 1000; bearing.Czz = 800;

%% 速度相关轴承（LUT 查表）
bearing.Type = 'LUT';
bearing.Node = 5;
bearing.SpeedTable = [0, 1000, 2000, 3000, 6000];  % rpm
bearing.KyyTable = [1e6, 2e6, 3e6, 4e6, 5e6];      % N/m
bearing.KzzTable = [1e6, 2e6, 3e6, 4e6, 5e6];
bearing.CyyTable = [500, 600, 700, 800, 1000];
bearing.CzzTable = [500, 600, 700, 800, 1000];
```

---

## 盘/集中质量定义（inputStruct.Discs）

```matlab
%% 刚性盘
disc.Node = 10;             % 盘所在轴节点编号
disc.Mass = 5;              % 质量 [kg]
disc.Ip = 0.02;             % 极转动惯量 [kg·m²]
disc.Id = 0.01;             % 直径转动惯量 [kg·m²]
disc.ey = 0.001;            % y 方向偏心距 [mm]
disc.ez = 0;                % z 方向偏心距 [mm]
```

---

## 分析类型详解

### Type=1: FRF（频率响应函数）

```matlab
rdParams.Type = 1;
rdParams.Freq = [0, 300];   % 0~300Hz
rdInput.Speed = 3000;       % 工作转速 3000rpm

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotBode(rd);               % Bode 图
PlotFRF(rd);                % FRF 曲线
```

### Type=2: Modal（模态 + Campbell 图）

```matlab
rdParams.Type = 2;
rdParams.NMode = 6;
rdInput.SpeedRange = [0, 6000];  % 0~6000rpm

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotCampbell(rd);                % Campbell 图
CalculateCriticalSpeed(rd);      % 计算临界转速
PlotMode(rd, 1);                 % 第 1 阶模态振型
PlotMode(rd, 2);                 % 第 2 阶模态振型
```

### Type=3: Harmonic（谐响应）

```matlab
rdParams.Type = 3;
rdParams.Freq = [0, 200];
rdInput.Speed = 3000;

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotHarmonic(rd);
```

### Type=4: Stationary（稳态响应）

```matlab
rdParams.Type = 4;
rdInput.Speed = 3000;

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotStationary(rd);
```

### Type=5: Speedup（变速瞬态）

```matlab
rdParams.Type = 5;
rdInput.SpeedRange = [0, 6000];  % 从 0 升速到 6000rpm
rdInput.TimeSeries = timeData;   % 时间序列数据

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotTimeSeriesResult(rd);
PlotCampbell(rd);
```

---

## 完整工作流示例

### 示例 1：简单转子 FRF 分析

```matlab
clc; clear; close all;

%% Step 1: 建轴
shaftInput.Length = [50; 200; 350; 400];
shaftInput.ID = [[0,0]; [0,0]; [0,0]; [0,0]];
shaftInput.OD = [[30,30]; [50,50]; [50,50]; [30,30]];
shaftParams.Name = 'Rotor';
shaftParams.N_Slice = 50;

shaftObj = shaft.Commonshaft(shaftParams, shaftInput);
shaftObj = shaftObj.solve();

%% Step 2: 定义轴承（两端支撑）
bearing1.Type = 'Linear';
bearing1.Node = 1;           % 左端节点
bearing1.Kyy = 5e7; bearing1.Kzz = 5e7;
bearing1.Cyy = 2000; bearing1.Czz = 2000;

bearing2.Type = 'Linear';
bearing2.Node = 51;          % 右端节点（N_Slice+1）
bearing2.Kyy = 5e7; bearing2.Kzz = 5e7;
bearing2.Cyy = 2000; bearing2.Czz = 2000;

%% Step 3: 定义盘（中间位置）
disc1.Node = 26;             % 中间节点
disc1.Mass = 3;              % 3kg
disc1.Ip = 0.015;
disc1.Id = 0.008;
disc1.ey = 0.005;            % 5μm 偏心

%% Step 4: 组装 RotDyn
rdInput.Shaft = shaftObj;
rdInput.Speed = 3000;
rdInput.Bearing = [bearing1, bearing2];
rdInput.Discs = disc1;

rdParams.Type = 1;           % FRF 分析
rdParams.Freq = [0, 200];
rdParams.NMode = 6;
rdParams.Coriolis = 1;
rdParams.Rayleigh = [0, 1e-5];

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

%% Step 5: 后处理
PlotBode(rd);
fprintf('完成 FRF 分析\n');
```

### 示例 2：Campbell 图 + 临界转速

```matlab
clc; clear; close all;

%% 建轴（同上）
shaftInput.Length = [50; 200; 350; 400];
shaftInput.ID = [[0,0]; [0,0]; [0,0]; [0,0]];
shaftInput.OD = [[30,30]; [50,50]; [50,50]; [30,30]];
shaftObj = shaft.Commonshaft(struct(), shaftInput);
shaftObj = shaftObj.solve();

%% 轴承
bearing1.Type = 'Linear'; bearing1.Node = 1;
bearing1.Kyy = 5e7; bearing1.Kzz = 5e7;
bearing1.Cyy = 2000; bearing1.Czz = 2000;

bearing2.Type = 'Linear'; bearing2.Node = 51;
bearing2.Kyy = 5e7; bearing2.Kzz = 5e7;
bearing2.Cyy = 2000; bearing2.Czz = 2000;

%% 盘
disc1.Node = 26; disc1.Mass = 3;
disc1.Ip = 0.015; disc1.Id = 0.008;
disc1.ey = 0.005; disc1.ez = 0;

%% RotDyn — Modal 分析
rdInput.Shaft = shaftObj;
rdInput.SpeedRange = [0, 9000];   % 0~9000rpm
rdInput.Bearing = [bearing1, bearing2];
rdInput.Discs = disc1;

rdParams.Type = 2;                % Modal
rdParams.NMode = 8;
rdParams.Coriolis = 1;

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

%% 后处理
PlotCampbell(rd);                 % Campbell 图
critSpeed = CalculateCriticalSpeed(rd);
fprintf('一阶临界转速: %.0f rpm\n', critSpeed(1));
fprintf('二阶临界转速: %.0f rpm\n', critSpeed(2));

PlotMode(rd, 1);                  % 一阶振型
PlotMode(rd, 2);                  % 二阶振型
```

### 示例 3：带壳体的转子系统

```matlab
clc; clear; close all;

%% 建轴
shaftInput.Length = [100; 300; 500];
shaftInput.ID = [[0,0]; [0,0]; [0,0]];
shaftInput.OD = [[40,40]; [60,60]; [40,40]];
shaftObj = shaft.Commonshaft(struct(), shaftInput);
shaftObj = shaftObj.solve();

%% 建壳体（轴承座）
center = Point2D('C'); center = AddPoint(center, 80, 0);
outline = Line2D('H'); outline = AddCircle(outline, 15, center, 1);
housingInput.Outline = outline;
housingParams.Axis = 'x'; housingParams.Degree = 360;
housingObj = housing.Housing(housingParams, housingInput);
housingObj = housingObj.solve();

%% 速度相关轴承（LUT）
bearing1.Type = 'LUT';
bearing1.Node = 1;
bearing1.SpeedTable = [0, 3000, 6000, 9000];
bearing1.KyyTable = [2e7, 3e7, 4e7, 5e7];
bearing1.KzzTable = [2e7, 3e7, 4e7, 5e7];
bearing1.CyyTable = [1000, 1200, 1400, 1600];
bearing1.CzzTable = [1000, 1200, 1400, 1600];

bearing2 = bearing1; bearing2.Node = 31;

%% 盘
disc1.Node = 16; disc1.Mass = 5;
disc1.Ip = 0.025; disc1.Id = 0.013;
disc1.ey = 0.003; disc1.ez = 0;

%% RotDyn
rdInput.Shaft = shaftObj;
rdInput.Housing = housingObj;
rdInput.SpeedRange = [0, 9000];
rdInput.Bearing = [bearing1, bearing2];
rdInput.Discs = disc1;

rdParams.Type = 2;
rdParams.NMode = 10;
rdParams.Coriolis = 1;

rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

PlotCampbell(rd);
CalculateCriticalSpeed(rd);
```

---

## 后处理方法汇总

| 方法 | 说明 | 适用 Type |
|------|------|-----------|
| `PlotCampbell(rd)` | Campbell 图（频率 vs 转速） | 2, 5 |
| `CalculateCriticalSpeed(rd)` | 计算并输出各阶临界转速 | 2 |
| `PlotMode(rd, n)` | 第 n 阶模态振型 | 2 |
| `PlotBode(rd)` | Bode 图（幅频/相频） | 1 |
| `PlotFRF(rd)` | FRF 曲线 | 1 |
| `PlotHarmonic(rd)` | 谐响应结果 | 3 |
| `PlotStationary(rd)` | 稳态响应轨迹 | 4 |
| `PlotTimeSeriesResult(rd)` | 时域响应曲线 | 5 |
| `PlotOrbit(rd)` | 轴心轨迹 | 4, 5 |

---

## 常见问题

| 问题 | 原因 | 解决方法 |
|------|------|---------|
| 临界转速计算不收敛 | 轴承刚度过低或过高 | 检查 Kyy/Kzz 量级（通常 1e6~1e8 N/m） |
| Campbell 图频率线混乱 | NMode 太少 | 增大 NMode（如 10→20） |
| 模态振型显示异常 | 节点编号错误 | 检查 bearing.Node 和 disc.Node 是否在 [1, N_Slice+1] 范围内 |
| 变速分析时间过长 | 时间步太小 | 增大时间步或减小转速范围 |
| Coriolis 效应不明显 | 转速太低 | 高速转子（>3000rpm）才需要开启 |

---

## 节点编号规则

轴的节点编号从 1 到 `N_Slice+1`（左端到右端）：

```
节点 1 ←————————————————→ 节点 N_Slice+1
轴左端                        轴右端
  |                              |
bearing.Node = 1          bearing.Node = N_Slice+1
```

中间节点位置：
```matlab
% 获取节点位置
nodePos = shaftObj.output.Node;  % 各节点的轴向坐标 [mm]

% 找最近节点
targetPos = 200;  % 目标位置 200mm
[~, nodeIdx] = min(abs(nodePos - targetPos));
disc.Node = nodeIdx;
```
