# Commonplate API 详细参考

## 类信息

- **类名**: `plate.Commonplate`
- **继承**: `Component`
- **路径**: `+plate/@Commonplate/Commonplate.m`

## 构造函数

```matlab
obj = plate.Commonplate(paramsStruct, inputStruct);
```

## inputStruct（必需参数）

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `Outline` | Line2D | 是 | 板的外轮廓 |
| `Hole` | Line2D 数组 | 否 | 孔几何，每个孔一个 Line2D 对象 |
| `Thickness` | 标量 | 是 | 板厚度 [mm] |
| `Meshsize` | 标量 | 否 | 网格尺寸 [mm]，不设则自动计算 |

## paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Material` | struct | `[]`（钢材） | 材料属性 |
| `N_Slice` | int | 3 | 厚度方向单元层数 |
| `Name` | string | `'Commonplate1'` | 板名称 |
| `Order` | int | 1 | 单元阶次：1=一阶，2=二阶 |
| `Offset` | string | `"Mid"` | 壳单元偏移：`"Mid"` / `"Top"` / `"Bottom"` |
| `Echo` | int | 1 | 打印信息 |

## 输出（obj.output）

| 字段 | 类型 | 说明 |
|------|------|------|
| `Surface` | Surface2D | 板截面表面 |
| `SolidMesh` | Mesh | 3D 实体网格 |
| `ShellMesh` | Mesh | 3D 壳网格 |
| `Assembly` | Assembly | 实体模型装配 |
| `Assembly1` | Assembly | 壳模型装配 |

## 方法

| 方法 | 签名 | 说明 |
|------|------|------|
| `solve` | `obj = obj.solve()` | 主求解器 |
| `Plot2D` | `obj.Plot2D()` | 绘制 2D 截面 |
| `Plot3D` | `Plot3D(obj)` | 绘制 3D 模型 |
| `Plot3D` | `Plot3D(obj, 'faceno', N)` | 高亮第 N 个面 |
| `DeformFace` | `obj = DeformFace(obj, f, faceNo)` | 面变形 |
| `OutputSTL` | `OutputSTL(obj)` | 导出 STL |

## 轮廓创建方法

### Point2D — 创建点

```matlab
pts = Point2D('名称');
pts = AddPoint(pts, x_col, y_col);  % x, y 必须是列向量！
```

**关键**：`AddPoint` 的 x, y 参数必须是列向量（用分号 `;` 分隔），每次调用添加一对点（一条线段的两个端点）。

### Line2D — 创建线

```matlab
line = Line2D('名称');

% 添加直线段
line = AddLine(line, pointObj, curveId);

% 添加圆弧
line = AddCircle(line, radius, centerPoint, curveId);
line = AddCircle(line, radius, centerPoint, curveId, 'sang', startAngle, 'ang', sweepAngle);

% 创建圆角
line = CreateRadius(line, curveId, radius);

% 快速创建圆角多边形
line = AddRoundPolygon(line, size, numSides, radius, 'sang', startAngle);
```

## 完整示例

### 1. 圆形板

```matlab
clc; clear; close all;

% 创建中心点
center = Point2D('Center');
center = AddPoint(center, 0, 0);

% 创建圆轮廓
outline = Line2D('Round Plate');
outline = AddCircle(outline, 50, center, 1);

% 设置输入
inputplate.Outline = outline;
inputplate.Thickness = 5;

% 创建板件
params = struct();
params.Name = 'RoundPlate_R50_T5';
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();

% 绘图
obj.Plot2D();
Plot3D(obj);
```

### 2. 带中心孔的圆板

```matlab
clc; clear; close all;

center = Point2D('Center');
center = AddPoint(center, 0, 0);

% 外轮廓
outline = Line2D('Outer');
outline = AddCircle(outline, 100, center, 1);

% 中心孔
hole = Line2D('CenterHole');
hole = AddCircle(hole, 20, center, 1);

inputplate.Outline = outline;
inputplate.Hole = hole;
inputplate.Thickness = 10;

params = struct();
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();
```

### 3. 矩形板

```matlab
clc; clear; close all;

% 创建 4 对点（4 条边）
% 注意：x, y 必须是列向量（分号分隔）
pts = Point2D('Rect');
pts = AddPoint(pts, [-250; 250], [-150; -150]);   % 底边：左下→右下
pts = AddPoint(pts, [250; 250], [-150; 150]);      % 右边：右下→右上
pts = AddPoint(pts, [250; -250], [150; 150]);       % 顶边：右上→左上
pts = AddPoint(pts, [-250; -250], [150; -150]);     % 左边：左上→左下

% 创建轮廓
outline = Line2D('RectPlate');
outline = AddLine(outline, pts, 1);  % 底边
outline = AddLine(outline, pts, 2);  % 右边
outline = AddLine(outline, pts, 3);  % 顶边
outline = AddLine(outline, pts, 4);  % 左边

inputplate.Outline = outline;
inputplate.Thickness = 10;

params = struct();
params.Name = 'RectPlate_500x300_T10';
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();
```

### 4. 矩形板带多个孔

```matlab
clc; clear; close all;

% 外轮廓（同上矩形）
pts = Point2D('Rect');
pts = AddPoint(pts, [-250; 250], [-150; -150]);
pts = AddPoint(pts, [250; 250], [-150; 150]);
pts = AddPoint(pts, [250; -250], [150; 150]);
pts = AddPoint(pts, [-250; -250], [150; -150]);

outline = Line2D('RectPlate');
outline = AddLine(outline, pts, 1);
outline = AddLine(outline, pts, 2);
outline = AddLine(outline, pts, 3);
outline = AddLine(outline, pts, 4);

% 创建 4 个孔
holeRadius = 15;
holePositions = [-100, -50; 100, -50; -100, 50; 100, 50];

for i = 1:4
    hCenter = Point2D(sprintf('Hole%d', i));
    hCenter = AddPoint(hCenter, holePositions(i,1), holePositions(i,2));
    holes(i) = Line2D(sprintf('Hole%d', i));
    holes(i) = AddCircle(holes(i), holeRadius, hCenter, 1);
end

inputplate.Outline = outline;
inputplate.Hole = holes;
inputplate.Thickness = 8;
inputplate.Meshsize = 5;

params = struct();
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();
```

### 5. 二阶单元板

```matlab
inputplate.Outline = outline;
inputplate.Thickness = 10;

params = struct();
params.Order = 2;
params.N_Slice = 5;  % 厚度方向 5 层
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();
```

## 矩形板快速参数化模板

用户说"矩形板 W×H 厚 T"时，直接套用：

```matlab
% 参数
W = 500;  % 宽度 [mm]
H = 300;  % 高度 [mm]
T = 10;   % 厚度 [mm]

% 创建矩形轮廓
pts = Point2D('Rect');
pts = AddPoint(pts, [-W/2; W/2], [-H/2; -H/2]);
pts = AddPoint(pts, [W/2; W/2], [-H/2; H/2]);
pts = AddPoint(pts, [W/2; -W/2], [H/2; H/2]);
pts = AddPoint(pts, [-W/2; -W/2], [H/2; -H/2]);

outline = Line2D('RectPlate');
outline = AddLine(outline, pts, 1);
outline = AddLine(outline, pts, 2);
outline = AddLine(outline, pts, 3);
outline = AddLine(outline, pts, 4);

inputplate.Outline = outline;
inputplate.Thickness = T;

params = struct();
obj = plate.Commonplate(params, inputplate);
obj = obj.solve();
```

## 注意事项

1. `AddPoint` 的 x, y 必须是列向量（`;` 分隔），不是行向量（`,` 分隔）
2. 矩形板需要 4 次 `AddPoint`（4 对点）+ 4 次 `AddLine`（4 条边）
3. 孔不能超出外轮廓范围
4. 孔之间不能重叠
5. 变形函数必须避免产生复数值：`f = @(r)(sqrt(max(R^2 - r.^2, 0)) - R)`
