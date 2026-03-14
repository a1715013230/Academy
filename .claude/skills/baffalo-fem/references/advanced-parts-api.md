# Advanced Parts API 详细参考

## 1. ToothShaft — 齿形轴 / 花键轴

**类路径**: `+shaft/@ToothShaft/ToothShaft.m`
**Demo**: `Testing/001_Demo/055_ToothShaft/`

### 构造函数
```matlab
obj = shaft.ToothShaft(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Outline` | Line2D | 轴截面轮廓（用 Line2D 定义） |
| `Meshsize` | 数值 | 网格尺寸 [mm] |
| `ToothNum` | 整数 | 齿/槽数量 |
| `ToothPos` | 1x2 向量 | 齿的轴向位置 [起始, 结束] [mm] |
| `ToothWidth` | 数值 | 齿宽 [mm] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `ToothType` | int | 1 | 齿形类型 |
| `SlotType` | int | 1 | 槽形类型 |
| `ToothSlice` | int | 10 | 齿方向网格层数 |
| `SlotSlice` | int | 10 | 槽方向网格层数 |
| `LeftLimit` | 数值 | 自动 | 左侧限制位置 |
| `Material` | struct | 钢材 | 材料属性 |
| `Order` | int | 1 | 单元阶次 |
| `Echo` | int | 1 | 打印信息 |

### 完整示例

```matlab
clc; clear; close all;

%% 定义轴截面轮廓（圆形截面）
center = Point2D('Center');
center = AddPoint(center, 0, 0);
outline = Line2D('ToothShaft');
outline = AddCircle(outline, 25, center, 1);  % 半径 25mm

%% 输入参数
input.Outline = outline;
input.Meshsize = 2;
input.ToothNum = 6;              % 6 个齿
input.ToothPos = [20, 80];       % 齿从 20mm 到 80mm
input.ToothWidth = 5;            % 齿宽 5mm

params = struct();
params.ToothSlice = 8;
params.Name = 'ToothShaft_Z6';

obj = shaft.ToothShaft(params, input);
obj = obj.solve();

Plot2D(obj);
Plot3D(obj);
OutputSTL(obj);
```

---

## 2. ShaftSupport — 轴支座

**类路径**: `+shaft/@ShaftSupport/ShaftSupport.m`
**Demo**: `Testing/001_Demo/013_ShaftSupport/`

### 构造函数
```matlab
obj = shaft.ShaftSupport(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `N` | 数值 | 支座宽度 [mm] |
| `L` | 数值 | 支座长度 [mm] |
| `D` | 数值 | 轴孔直径 [mm] |
| `H` | 数值 | 支座高度 [mm] |
| `T` | 数值 | 壁厚 [mm] |
| `d1` | 数值 | 螺栓孔直径 [mm] |
| `P` | 数值 | 螺栓孔间距 [mm] |
| `NH` | 整数 | 螺栓孔数量 |
| `K` | 数值 | 加强筋厚度 [mm] |
| `W` | 数值 | 底板宽度 [mm] |
| `F` | 数值 | 底板厚度 [mm] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Type` | int | 1 | 支座拓扑：1=圆底，2=方底，3=矩形底，4=自定义 |
| `E_Revolve` | int | 40 | 圆周分段数 |
| `Material` | struct | 钢材 | 材料属性 |
| `Order` | int | 1 | 单元阶次 |
| `Echo` | int | 1 | 打印信息 |

### 完整示例

```matlab
clc; clear; close all;

input.N = 80;    % 支座宽度
input.L = 100;   % 支座长度
input.D = 50;    % 轴孔直径
input.H = 60;    % 支座高度
input.T = 8;     % 壁厚
input.d1 = 13;   % 螺栓孔直径（M12）
input.P = 60;    % 螺栓孔间距
input.NH = 4;    % 4 个螺栓孔
input.K = 6;     % 加强筋厚度
input.W = 120;   % 底板宽度
input.F = 12;    % 底板厚度

params = struct();
params.Type = 1;  % 圆底支座
params.Name = 'ShaftSupport_D50';

obj = shaft.ShaftSupport(params, input);
obj = obj.solve();

Plot3D(obj);
OutputSTL(obj);
```

---

## 3. SlotHousing — 开槽壳体 / 定子

**类路径**: `+housing/@SlotHousing/SlotHousing.m`
**Demo**: `Testing/001_Demo/056_SlotHousing/`

### 构造函数
```matlab
obj = housing.SlotHousing(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Outline` | Line2D | 壳体截面轮廓 |
| `Meshsize` | 数值 | 网格尺寸 [mm] |
| `SlotNum` | 整数 | 槽数量 |
| `SlotPos` | Nx2 矩阵 | 每个槽的 [内边界, 外边界] 半径 [mm] |
| `SlotWidth` | 数值 | 槽宽 [mm] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `ToothType` | int | 1 | 齿形类型 |
| `SlotType` | int | 1 | 槽形类型 |
| `ToothSlice` | int | 10 | 齿方向网格层数 |
| `SlotSlice` | int | 10 | 槽方向网格层数 |
| `LeftLimit` | 数值 | 自动 | 左侧限制 |
| `RightLimit` | 数值 | 自动 | 右侧限制 |
| `Material` | struct | 钢材 | 材料属性 |
| `Order` | int | 1 | 单元阶次 |

### 完整示例

```matlab
clc; clear; close all;

%% 定义壳体截面（圆环）
center = Point2D('Center');
center = AddPoint(center, 0, 0);
outline = Line2D('SlotHousing');
outline = AddCircle(outline, 60, center, 1);  % 外径 120mm

input.Outline = outline;
input.Meshsize = 3;
input.SlotNum = 12;                    % 12 个槽
input.SlotPos = [45, 58];              % 槽从 r=45 到 r=58
input.SlotWidth = 8;                   % 槽宽 8mm

params = struct();
params.SlotSlice = 6;
params.Name = 'Stator_12Slot';

obj = housing.SlotHousing(params, input);
obj = obj.solve();

Plot2D(obj);
Plot3D(obj);
```

---

## 4. PolygonHousing — 多边形壳体

**类路径**: `+housing/@PolygonHousing/PolygonHousing.m`
**Demo**: `Testing/001_Demo/057_PolygonHousing/`

### 构造函数
```matlab
obj = housing.PolygonHousing(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Outline` | Line2D | 截面轮廓 |
| `Meshsize` | 数值 | 网格尺寸 [mm] |
| `r` | 数值 | 多边形外接圆半径 [mm] |
| `EdgeNum` | 整数 | 多边形边数 |

### 完整示例

```matlab
clc; clear; close all;

center = Point2D('Center');
center = AddPoint(center, 0, 0);
outline = Line2D('PolygonHousing');
outline = AddCircle(outline, 50, center, 1);

input.Outline = outline;
input.Meshsize = 3;
input.r = 50;
input.EdgeNum = 6;   % 六边形

params = struct();
params.Slice = 36;
params.Name = 'HexHousing';

obj = housing.PolygonHousing(params, input);
obj = obj.solve();

Plot3D(obj);
```

---

## 5. CompositeRing — 复合材料层合环

**类路径**: `+housing/@CompositeRing/CompositeRing.m`
**Demo**: `Testing/001_Demo/022_CompositeRing/`

### 构造函数
```matlab
obj = housing.CompositeRing(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Di` | 数值 | 内径 [mm] |
| `Thickness` | 向量 | 各层厚度 [mm]，如 `[2, 3, 2]` |
| `Angle` | 向量 | 各层铺层角 [°]，如 `[0, 90, 0]` |
| `MatNum` | 向量 | 各层材料编号，如 `[1, 1, 1]` |
| `Height` | 数值 | 环高度 [mm] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `NRot` | int | 36 | 圆周方向单元数 |
| `NHeight` | int | 3 | 高度方向单元层数 |
| `T` | 数值 | 20 | 参考温度 [℃] |
| `Material` | struct 数组 | 必填 | 复合材料属性（必须提供） |
| `Order` | int | 1 | 单元阶次 |

### 材料定义（复合材料必填）

```matlab
% 碳纤维复合材料
mat.E1 = 135000;   % 纤维方向弹性模量 [MPa]
mat.E2 = 10000;    % 横向弹性模量 [MPa]
mat.G12 = 5000;    % 剪切模量 [MPa]
mat.v12 = 0.3;     % 泊松比
mat.Dens = 1.6e-3; % 密度 [kg/mm³]
mat.a1 = 0.5e-6;   % 纤维方向热膨胀系数 [/K]
mat.a2 = 30e-6;    % 横向热膨胀系数 [/K]
```

### 完整示例

```matlab
clc; clear; close all;

%% 复合材料属性
mat.E1 = 135000; mat.E2 = 10000; mat.G12 = 5000;
mat.v12 = 0.3; mat.Dens = 1.6e-3;
mat.a1 = 0.5e-6; mat.a2 = 30e-6;

%% 铺层设计：[0/90/0] 对称铺层
input.Di = 100;                    % 内径 100mm
input.Thickness = [2; 3; 2];       % 各层厚度
input.Angle = [0; 90; 0];          % 铺层角
input.MatNum = [1; 1; 1];          % 全用材料 1
input.Height = 50;                 % 环高 50mm

params = struct();
params.Material = mat;
params.NRot = 48;
params.Name = 'CompositeRing_0_90_0';

obj = housing.CompositeRing(params, input);
obj = obj.solve();

Plot3D(obj);
ANSYS_Output(obj.output.Assembly);
```

---

## 6. WindTurbineTower — 风机塔筒

**类路径**: `+housing/@WindTurbineTower/WindTurbineTower.m`
**Demo**: `Testing/001_Demo/016_WindturbineTower/`

### 构造函数
```matlab
obj = housing.WindTurbineTower(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Length` | 向量 | 各段累积高度 [mm] |
| `Diameter` | Nx2 矩阵 | 各段直径 [起始, 结束] [mm] |
| `Thickness` | Nx2 矩阵 | 各段壁厚 [起始, 结束] [mm] |
| `Meshsize` | 数值 | 网格尺寸 [mm] |

### 完整示例

```matlab
clc; clear; close all;

%% 3 段塔筒（从底到顶直径递减）
input.Length = [20000; 40000; 60000];       % 高度 20/40/60m
input.Diameter = [[4000,4000]; [3500,3500]; [3000,3000]];  % 直径 [mm]
input.Thickness = [[25,25]; [20,20]; [18,18]];              % 壁厚 [mm]
input.Meshsize = 500;

params = struct();
params.N_Slice = 36;
params.Name = 'WindTower_60m';

obj = housing.WindTurbineTower(params, input);
obj = obj.solve();

Plot3D(obj);
OutputSTL(obj);
```

---

## 7. Dome — 穹顶壳

**类路径**: `+dome/@Dome/Dome.m`
**Demo**: `Testing/001_Demo/015_Dome/`

### 构造函数
```matlab
obj = dome.Dome(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Curve` | Line2D | 穹顶母线轮廓（旋转生成穹顶） |
| `Thickness` | 数值 | 壳厚度 [mm] |
| `Meshsize` | 数值 | 网格尺寸 [mm] |

### 完整示例

```matlab
clc; clear; close all;

%% 半球形穹顶，半径 500mm
pts = Point2D('DomeCurve');
pts = AddPoint(pts, [0; 500], [500; 0]);   % 从顶点到赤道

curve = Line2D('Dome');
curve = AddLine(curve, pts, 1);

input.Curve = curve;
input.Thickness = 10;
input.Meshsize = 20;

params = struct();
params.E_Revolve = 48;
params.Name = 'HalfSphere_R500';

obj = dome.Dome(params, input);
obj = obj.solve();

Plot3D(obj);
```

---

## 8. CommonBody — 通用实体

**类路径**: `+body/@CommonBody/CommonBody.m`
**Demo**: `Testing/001_Demo/014_Body/`

### 构造函数
```matlab
obj = body.CommonBody(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `GeometryData` | struct | 几何数据，内容取决于 Type |
| `Meshsize` | 数值 | 网格尺寸 [mm] |
| `Marker` | 向量 | 边界标记数组 |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Type` | int | 1 | 几何类型：1=长方体，2=圆柱，3=球，4=棱柱，5=棱锥 |
| `ConnectionType` | int | 1 | 连接类型 |
| `Material` | struct | 钢材 | 材料属性 |
| `Order` | int | 1 | 单元阶次 |

### 几何数据（按 Type）

```matlab
%% Type=1: 长方体
geom.Lx = 100; geom.Ly = 80; geom.Lz = 50;

%% Type=2: 圆柱
geom.R = 30; geom.H = 60;

%% Type=3: 球
geom.R = 40;
```

### 完整示例

```matlab
clc; clear; close all;

%% 长方体
geom.Lx = 100; geom.Ly = 80; geom.Lz = 50;

input.GeometryData = geom;
input.Meshsize = 5;
input.Marker = [101, 102, 103, 104, 105, 106];  % 6 个面

params = struct();
params.Type = 1;
params.Name = 'Box_100x80x50';

obj = body.CommonBody(params, input);
obj = obj.solve();

Plot3D(obj);
```

---

## 9. STLBody — STL 导入体

**类路径**: `+body/@STLBody/STLBody.m`
**Demo**: `Testing/001_Demo/063_STLBody/`

### 构造函数
```matlab
obj = body.STLBody(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `STLFile` | string | STL 文件路径（绝对路径或相对路径） |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Position` | 1x6 向量 | `[0,0,0,0,0,0]` | 位置和旋转 [x,y,z,rx,ry,rz] [mm/°] |
| `Material` | struct | 钢材 | 材料属性 |
| `Echo` | int | 1 | 打印信息 |

### 完整示例

```matlab
clc; clear; close all;

input.STLFile = 'MyPart.stl';   % STL 文件路径

params = struct();
params.Position = [0, 0, 0, 0, 0, 0];  % 原点，无旋转
params.Name = 'ImportedPart';

obj = body.STLBody(params, input);
obj = obj.solve();

Plot3D(obj);
% 导入后可加入 Assembly 进行 FEA
asm = Assembly('MyAssembly');
asm = AddPart(asm, obj.output.SolidMesh.Meshoutput);
```

---

## 10. 型钢梁 — IBeam / CBeam / LBeam

**类路径**: `+beam/@IBeam/`, `+beam/@CBeam/`, `+beam/@LBeam/`

### 通用构造模式
```matlab
obj = beam.IBeam(paramsStruct, inputStruct);
obj = beam.CBeam(paramsStruct, inputStruct);
obj = beam.LBeam(paramsStruct, inputStruct);
```

### inputStruct（I 型钢示例）

| 参数 | 类型 | 说明 |
|------|------|------|
| `H` | 数值 | 截面高度 [mm] |
| `B` | 数值 | 翼缘宽度 [mm] |
| `tw` | 数值 | 腹板厚度 [mm] |
| `tf` | 数值 | 翼缘厚度 [mm] |
| `Length` | 数值 | 梁长度 [mm] |
| `Meshsize` | 数值 | 网格尺寸 [mm] |

### 完整示例

```matlab
clc; clear; close all;

%% I 型钢梁
input.H = 200;       % 截面高 200mm
input.B = 100;       % 翼缘宽 100mm
input.tw = 8;        % 腹板厚 8mm
input.tf = 12;       % 翼缘厚 12mm
input.Length = 3000; % 梁长 3000mm
input.Meshsize = 20;

params = struct();
params.Name = 'IBeam_200x100';

obj = beam.IBeam(params, input);
obj = obj.solve();

Plot3D(obj);
OutputSTL(obj);
```

---

## 11. Bracket — 支架梁系

**类路径**: `+structure/@Bracket/Bracket.m`
**Demo**: `Testing/001_Demo/047_Bracket/`

### 构造函数
```matlab
obj = structure.Bracket(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Layer` | struct 数组 | 各层梁的定义（节点坐标、连接关系） |
| `SectionNum` | 向量 | 各梁的截面编号 |
| `Meshsize` | 数值 | 网格尺寸 [mm] |
| `Rotate` | 数值 | 旋转角度 [°] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Section` | struct 数组 | 必填 | 截面属性（面积、惯性矩等） |
| `Material` | struct | 钢材 | 材料属性 |

---

## 12. Grid — 网格结构

**类路径**: `+structure/@Grid/Grid.m`
**Demo**: `Testing/001_Demo/048_Grid/`

### 构造函数
```matlab
obj = structure.Grid(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `lx` | 数值 | x 方向总长 [mm] |
| `ly` | 数值 | y 方向总长 [mm] |
| `lz` | 数值 | z 方向总长 [mm] |
| `nx` | 整数 | x 方向格数 |
| `ny` | 整数 | y 方向格数 |
| `PLoad` | 数值 | 面载荷 [N/mm²] |
| `VLoad` | 数值 | 体载荷（重力等）[N/mm³] |

### 完整示例

```matlab
clc; clear; close all;

input.lx = 5000;   % 5m
input.ly = 3000;   % 3m
input.lz = 200;    % 高度 200mm
input.nx = 5;      % x 方向 5 格
input.ny = 3;      % y 方向 3 格
input.PLoad = 0.005;  % 5kPa 面载荷
input.VLoad = 0;

params = struct();
params.Type = 1;
params.JointType = 1;
params.Name = 'Grid_5x3';

obj = structure.Grid(params, input);
obj = obj.solve();

Plot3D(obj);
```

---

## 13. OilSeal — 油封摩擦计算（工程计算件，无网格）

**类路径**: `+shaft/@OilSeal/OilSeal.m`
**Demo**: `Testing/001_Demo/036_OilSeal/`

### 构造函数
```matlab
obj = shaft.OilSeal(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Length` | 数值 | 油封宽度 [mm] |
| `ID` | 数值 | 内径（轴径）[mm] |
| `OD` | 数值 | 外径 [mm] |
| `Rot_Speed` | 数值 | 转速 [rpm] |
| `Fr` | 数值 | 径向力 [N] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Pressure` | 数值 | 0 | 密封压力 [MPa] |
| `Rou` | 数值 | 850 | 润滑油密度 [kg/m³] |
| `Vis` | 数值 | 0.05 | 动力粘度 [Pa·s] |
| `Method` | int | 1 | 计算方法：1=经验公式，2=详细计算 |
| `Name` | string | `'OilSeal1'` | 名称 |

### 完整示例

```matlab
clc; clear; close all;

input.Length = 10;       % 油封宽度 10mm
input.ID = 50;           % 轴径 50mm
input.OD = 70;           % 外径 70mm
input.Rot_Speed = 3000;  % 3000rpm
input.Fr = 500;          % 径向力 500N

params = struct();
params.Pressure = 0.1;   % 0.1MPa 密封压力
params.Method = 1;

obj = shaft.OilSeal(params, input);
obj = obj.solve();

% 输出摩擦扭矩
fprintf('摩擦扭矩: %.2f N·mm\n', obj.output.Mf);
fprintf('线速度: %.2f m/s\n', obj.output.v);
```
