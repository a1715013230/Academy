# Gear API 详细参考

## 1. SingleGear — 单齿轮

**类路径**: `+gear/@SingleGear/SingleGear.m`
**Demo**: `Testing/001_Demo/046_SingleGear/`

### 构造函数
```matlab
obj = gear.SingleGear(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `mn` | 数值 | 法向模数 [mm] |
| `alphan` | 数值 | 法向压力角 [°]，通常 20 |
| `beta` | 数值 | 螺旋角 [°]，直齿轮为 0 |
| `Z` | 整数 | 齿数 |
| `b` | 数值 | 齿宽 [mm] |
| `x` | 数值 | 变位系数，标准齿轮为 0 |
| `ID` | 数值 | 内孔直径 [mm] |
| `Tool` | struct | 刀具参数（可用默认值） |

**Tool 默认值**（不设则自动使用标准刀具）：
```matlab
input.Tool = struct();  % 使用默认标准刀具
```

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `h_fp` | 数值 | 1.25 | 刀具齿根高系数 |
| `rho_fp` | 数值 | 0.38 | 刀具齿根圆角系数 |
| `h_ap` | 数值 | 1.0 | 刀具齿顶高系数 |
| `Type` | int | 1 | 齿轮类型：1=外齿轮，2=内齿轮 |
| `Lsize1` | 数值 | 自动 | 齿廓网格尺寸 |
| `Lsize2` | 数值 | 自动 | 齿根网格尺寸 |
| `MeshNTooth` | int | 全部 | 建模齿数（减少可加速） |
| `NWidth` | int | 3 | 齿宽方向单元层数 |
| `Helix` | int | 1 | 螺旋齿处理：1=扭转，0=直接拉伸 |
| `NMaster` | int | 1 | 主节点数 |
| `Material` | struct | 钢材 | 材料属性 |
| `Order` | int | 1 | 单元阶次 |
| `Echo` | int | 1 | 打印信息 |

### 输出（obj.output）

| 字段 | 说明 |
|------|------|
| `SolidMesh` | 3D 实体网格 |
| `ShellMesh` | 壳网格 |
| `Assembly` | 实体装配 |
| `GearParam` | 齿轮几何参数（分度圆、基圆、齿顶圆等） |

### 完整示例

```matlab
clc; clear; close all;

%% 标准直齿轮
input.mn = 3;          % 模数 3mm
input.alphan = 20;     % 压力角 20°
input.beta = 0;        % 直齿轮
input.Z = 25;          % 25 齿
input.b = 30;          % 齿宽 30mm
input.x = 0;           % 标准齿轮
input.ID = 20;         % 内孔直径 20mm
input.Tool = struct(); % 默认刀具

params = struct();
params.MeshNTooth = 3; % 只建 3 个齿（加速）
params.Name = 'Gear_m3_Z25';

obj = gear.SingleGear(params, input);
obj = obj.solve();

Plot2D(obj);
Plot3D(obj);
OutputSTL(obj);
```

```matlab
%% 斜齿轮
input.mn = 4;
input.alphan = 20;
input.beta = 15;       % 螺旋角 15°
input.Z = 30;
input.b = 40;
input.x = 0.2;         % 正变位
input.ID = 25;
input.Tool = struct();

params.Helix = 1;      % 扭转处理螺旋齿
obj = gear.SingleGear(params, input);
obj = obj.solve();
```

---

## 2. WormGear — 蜗杆蜗轮副

**类路径**: `+gear/@WormGear/WormGear.m`
**Demo**: `Testing/001_Demo/062_WormGear/`

### 构造函数
```matlab
obj = gear.WormGear(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `mx` | 数值 | 轴向模数 [mm] |
| `alphan` | 数值 | 法向压力角 [°] |
| `Z1` | 整数 | 蜗杆头数 |
| `Z2` | 整数 | 蜗轮齿数 |
| `b1` | 数值 | 蜗杆齿宽 [mm] |
| `b2H` | 数值 | 蜗轮齿宽（半宽）[mm] |
| `x` | 数值 | 变位系数 |
| `a` | 数值 | 中心距 [mm] |
| `ID1` | 数值 | 蜗杆内孔直径 [mm] |
| `ID2` | 数值 | 蜗轮内孔直径 [mm] |
| `Tool` | struct | 刀具参数 |
| `P1` | 数值 | 蜗杆输入功率 [W] |
| `n1` | 数值 | 蜗杆转速 [rpm] |

### 完整示例

```matlab
clc; clear; close all;

input.mx = 4;
input.alphan = 20;
input.Z1 = 2;          % 双头蜗杆
input.Z2 = 40;         % 蜗轮 40 齿，传动比 20
input.b1 = 60;
input.b2H = 20;        % 蜗轮半齿宽
input.x = 0;
input.a = 100;         % 中心距 100mm
input.ID1 = 20;
input.ID2 = 30;
input.Tool = struct();
input.P1 = 5000;       % 5kW
input.n1 = 1500;       % 1500rpm

params = struct();
params.Name = 'WormGear_mx4_i20';

obj = gear.WormGear(params, input);
obj = obj.solve();

Plot2D(obj);
Plot3D(obj);
```

---

## 注意事项

1. `MeshNTooth` 设小一点（如 3）可以大幅加速，用于验证几何
2. 全齿建模（`MeshNTooth = Z`）用于精确 FEA 分析
3. 斜齿轮 `beta > 0` 时必须设 `Helix = 1`
4. 蜗杆蜗轮内部会调用 `gear.SingleGear` 分别建蜗杆和蜗轮
5. 齿轮的 `GearParam` 字段包含所有几何参数，可用于后续装配定位
