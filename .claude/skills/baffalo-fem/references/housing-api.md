# Housing API 详细参考

## 类信息

- **类名**: `housing.Housing`
- **继承**: `Component`
- **路径**: `+housing/@Housing/Housing.m`

## 构造函数

```matlab
obj = housing.Housing(paramsStruct, inputStruct);
```

## inputStruct（必需参数）

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `Outline` | Line2D | 是 | 截面轮廓，使用 Line2D 类创建 |
| `Hole` | Line2D 数组 | 否 | 截面上的孔 |
| `Meshsize` | 标量 | 否 | 网格尺寸 [mm]，不设则自动计算 |

## paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Material` | struct | `[]`（钢材） | 材料属性 |
| `N_Slice` | int | 36 | 圆周方向分段数 |
| `Degree` | 数值 | 360 | 旋转角度 [°] |
| `Axis` | string | `'x'` | 旋转轴：`'x'` 或 `'y'` |
| `Name` | string | `'Housing_1'` | 壳体名称 |
| `Echo` | int | 1 | 打印信息 |
| `Order` | int | 1 | 单元阶次：1=一阶(185)，2=二阶(186) |

## 输出（obj.output）

| 字段 | 类型 | 说明 |
|------|------|------|
| `Surface` | Surface2D | 截面表面 |
| `SolidMesh` | Mesh | 3D 实体网格 |
| `Assembly` | Assembly | 实体模型装配 |

## 方法

| 方法 | 签名 | 说明 |
|------|------|------|
| `solve` | `obj = obj.solve()` | 主求解器 |
| `Plot2D` | `obj.Plot2D()` | 绘制 2D 截面 |
| `Plot3D` | `Plot3D(obj)` | 绘制 3D 模型 |
| `Plot3D` | `Plot3D(obj, 'faceno', N)` | 高亮第 N 个面 |
| `Plot3D` | `Plot3D(obj, 'face_normal', 1)` | 显示面法向量 |
| `OutputSTL` | `OutputSTL(obj)` | 导出 STL |
| `MoveFace` | `obj = MoveFace(obj, faceNo, [dx,dy,dangle])` | 移动指定面 |
| `GetNFace` | `n = GetNFace(obj)` | 获取面数 |

## 边界标记

| 标记 | 说明 |
|------|------|
| 101, 102, ... | 侧面（第 1/2/... 条轮廓线旋转形成的面） |
| 11 | 非 360° 旋转时的起始面 |
| 12 | Degree=180 时的结束面 |
| 200+ | SubOutline=1 时的子轮廓标记 |

## 完整示例

### 1. 简单环形体（圆截面绕 x 轴旋转）

```matlab
clc; clear; close all;

% 截面圆心在 (50, 0)，半径 10
center = Point2D('Center');
center = AddPoint(center, 50, 0);

outline = Line2D('Housing');
outline = AddCircle(outline, 10, center, 1);

inputhousing.Outline = outline;
inputhousing.Meshsize = 2;

params = struct();
params.Axis = 'x';
params.Degree = 360;
params.N_Slice = 36;
params.Name = 'Torus_R50_r10';

obj = housing.Housing(params, inputhousing);
obj = obj.solve();

obj.Plot2D();
Plot3D(obj);
OutputSTL(obj);
```

### 2. 带孔的环形体

```matlab
clc; clear; close all;

center = Point2D('Center');
center = AddPoint(center, 50, 0);

% 外轮廓
outline = Line2D('Housing');
outline = AddCircle(outline, 10, center, 1);

% 截面上的孔
holeCenter = Point2D('HoleCenter');
holeCenter = AddPoint(holeCenter, 50, 0);
hole = Line2D('Hole');
hole = AddCircle(hole, 3, holeCenter, 1);

inputhousing.Outline = outline;
inputhousing.Hole = hole;
inputhousing.Meshsize = 2;

params = struct();
params.Axis = 'x';
obj = housing.Housing(params, inputhousing);
obj = obj.solve();
```

### 3. 绕 y 轴旋转

```matlab
center = Point2D('Center');
center = AddPoint(center, 0, 50);  % 注意：绕 y 轴时，截面在 xz 平面

outline = Line2D('Housing');
outline = AddCircle(outline, 10, center, 1);

inputhousing.Outline = outline;

params = struct();
params.Axis = 'y';
params.Degree = 360;
obj = housing.Housing(params, inputhousing);
obj = obj.solve();
```

### 4. 半圆环（180° 旋转）

```matlab
center = Point2D('Center');
center = AddPoint(center, 50, 0);

outline = Line2D('Housing');
outline = AddCircle(outline, 10, center, 1);

inputhousing.Outline = outline;

params = struct();
params.Degree = 180;
params.N_Slice = 18;
obj = housing.Housing(params, inputhousing);
obj = obj.solve();

% 此时有起始面(11)和结束面(12)
Plot3D(obj);
```

### 5. 二阶单元

```matlab
center = Point2D('Center');
center = AddPoint(center, 50, 0);

outline = Line2D('Housing');
outline = AddCircle(outline, 10, center, 1);

inputhousing.Outline = outline;

params = struct();
params.Order = 2;
params.N_Slice = 36;
obj = housing.Housing(params, inputhousing);
obj = obj.solve();
```

### 6. 面移动（创建特征）

```matlab
% 先创建基础壳体
obj = housing.Housing(params, inputhousing);
obj = obj.solve();

% 移动第 1 个面
obj = MoveFace(obj, 1, [10, 0, 0]);  % x 方向移动 10mm

% 重复移动（创建阵列特征）
obj = MoveFace(obj, 1, [5, 0, 10], 'num', 3);  % 重复 3 次
```

## 与其他零件类的对比

| 特性 | Housing | Commonshaft | Commonplate |
|------|---------|-------------|-------------|
| 创建方式 | 截面轮廓旋转 | 长度/内外径 | 轮廓拉伸 |
| 适用场景 | 复杂截面旋转体 | 阶梯轴 | 平板 |
| 输入参数 | Outline (Line2D) | Length, ID, OD | Outline (Line2D), Thickness |
| 旋转角度 | 可调 (0-360°) | 固定 360° | 不旋转 |
| 旋转轴 | x 或 y | x（固定） | 无 |

## 注意事项

1. 截面轮廓不能穿过旋转轴（否则会自交）
2. `Axis = 'x'` 时截面在 yz 平面定义，`Axis = 'y'` 时在 xz 平面
3. 非 360° 旋转会产生额外的起始/结束面
4. `N_Slice` 越大圆周越光滑，但计算量也越大
