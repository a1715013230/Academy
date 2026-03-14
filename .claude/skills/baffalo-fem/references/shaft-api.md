# Commonshaft API 详细参考

## 类信息

- **类名**: `shaft.Commonshaft`
- **继承**: `Component`
- **路径**: `+shaft/@Commonshaft/Commonshaft.m`

## 构造函数

```matlab
obj = shaft.Commonshaft(paramsStruct, inputStruct);
```

## inputStruct（必需参数）

| 参数 | 类型 | 说明 | 示例 |
|------|------|------|------|
| `Length` | Nx1 向量 | 各段累积端点位置 [mm]。不是各段长度！ | `[29; 53; 77; 115]` 表示 4 段，分别在 29/53/77/115mm 处结束 |
| `ID` | Nx2 矩阵 | 各段内径 [起始, 结束] [mm]。`[0, 0]` = 实心 | `[[0,0]; [6,6]]` |
| `OD` | Nx2 矩阵 | 各段外径 [起始, 结束] [mm] | `[[22.5,22.5]; [36,36]]` |
| `Meshsize` | 标量（可选） | 网格尺寸 [mm]。不设则自动取最小 OD 的 1/10 | `0.5`, `15` |

**重要**：
- `Length` 是累积位置，必须递增
- `ID`/`OD` 每行两个值，支持锥形段（起始≠结束）
- `ID` 和 `OD` 的行数必须与 `Length` 一致

## paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `Material` | struct | `[]`（钢材） | 材料属性，空则自动加载钢材 |
| `N_Slice` | int | 100 | 轴向切片数 |
| `Name` | string | `'Commonshaft1'` | 轴名称（用于文件导出） |
| `E_Revolve` | int | 40 | 圆周分段数（必须是 8 的倍数，否则自动修正） |
| `Beam_N` | int | 16 | 梁截面圆周分段数 |
| `Order` | int | 1 | 单元阶次：1=一阶(SOLID185)，2=二阶(SOLID186) |
| `Echo` | int | 1 | 打印信息：0=静默，1=详细 |

## 输出（obj.output）

| 字段 | 类型 | 说明 |
|------|------|------|
| `Node` | 向量 | 轴向节点位置 (N_Slice+1 x 1) |
| `ID` | 向量 | 各节点处内径 |
| `OD` | 向量 | 各节点处外径 |
| `Surface` | Surface2D | 2D 截面 |
| `SolidMesh` | Mesh | 3D 实体网格（.Vert, .Face, .Meshoutput） |
| `BeamMesh` | Mesh | 梁网格（.Meshoutput, .Section） |
| `Assembly` | Assembly | 实体模型装配 |
| `Assembly1` | Assembly | 梁模型装配 |

## 方法

| 方法 | 签名 | 说明 |
|------|------|------|
| `solve` | `obj = obj.solve()` | 主求解器：验证输入 → 插值 ID/OD → 创建截面 → 生成网格 → 创建装配 |
| `Plot2D` | `Plot2D(obj)` | 绘制 2D 截面 |
| `Plot3D` | `Plot3D(obj)` | 绘制 3D 模型 |
| `Plot3D` | `Plot3D(obj, 'faceno', N)` | 高亮显示第 N 个面 |
| `DeformFace` | `obj = DeformFace(obj, faceNo, f)` | 面变形，f 为函数句柄 |
| `OutputSTL` | `OutputSTL(obj)` | 导出 STL 文件 |
| `SelectFaceNode` | `[VV, pos] = SelectFaceNode(obj, faceNo)` | 选择指定面的节点 |

## 边界标记

| 标记范围 | 说明 |
|---------|------|
| 101, 102, ... | 第 1/2/... 段外表面 |
| 201, 202, ... | 第 1/2/... 段内表面 |
| 301 | 左端面 (x=0) |
| 302+ | 右端面及阶梯面 |

## 完整示例

### 1. 单段实心轴

```matlab
clc; clear; close all;

input.Length = 500;
input.ID = [0, 0];
input.OD = [50, 50];

params = struct();
params.Name = 'Shaft_500mm_D50mm';

obj = shaft.Commonshaft(params, input);
obj = obj.solve();

Plot2D(obj);
Plot3D(obj);
OutputSTL(obj);
```

### 2. 单段空心轴

```matlab
input.Length = 120;
input.ID = [6, 6];
input.OD = [36, 36];

params = struct();
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

### 3. 多段阶梯轴（实心）

```matlab
% 4 段，外径递增
input.Length = [29; 53; 77; 115];
input.ID = [[0,0]; [0,0]; [0,0]; [0,0]];
input.OD = [[22.5,22.5]; [26.5,26.5]; [29.5,29.5]; [36,36]];

params = struct();
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

### 4. 空心到实心过渡轴

```matlab
% 前 3 段空心，后 2 段实心
input.Length = [29; 53; 71; 77; 115];
input.ID = [[6.6,6.6]; [6.6,6.6]; [6.6,6.6]; [0,0]; [0,0]];
input.OD = [[22.5,22.5]; [26.5,26.5]; [29.5,29.5]; [29.5,29.5]; [36,36]];

params = struct();
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

### 5. 复杂轴（含锥形过渡）

```matlab
input.Length = [7; 8; 29; 53; 71; 77; 107; 108; 115];
input.ID = [[6.6,6.6]; [6.6,0]; [0,0]; [0,0]; [0,0]; [0,0]; [0,0]; [0,6.6]; [6.6,6.6]];
input.OD = [[22.5,22.5]; [22.5,22.5]; [22.5,22.5]; [26.5,26.5]; [26.5,29.5]; [29.5,29.5]; [36,36]; [36,36]; [36,36]];
input.Meshsize = 0.5;

params = struct();
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

### 6. 二阶网格

```matlab
input.Length = [100; 200; 300];
input.ID = [[0,0]; [0,0]; [0,0]];
input.OD = [[30,30]; [40,40]; [50,50]];

params.Order = 2;
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

### 7. 自定义圆周分段

```matlab
input.Length = [40; 117.7; 201.7; 223.7; 243.7];
input.OD = [[35,35]; [42,42]; [65,65]; [90,90]; [54,54]];
input.ID = [[10,10]; [10,10]; [10,10]; [10,10]; [10,10]];
input.Meshsize = 15;

params.E_Revolve = 60;
params.Name = 'CustomShaft';
obj = shaft.Commonshaft(params, input);
obj = obj.solve();
```

## 故障排除

| 问题 | 解决方法 |
|------|---------|
| 网格生成失败 | 减小 Meshsize |
| 网格太粗糙 | 减小 Meshsize 或增加 E_Revolve |
| 内存不足 | 增大 Meshsize 或用 Order=1 |
| 边界标记错误 | 检查 ID/OD 是否正确 |
| E_Revolve 被修正 | 必须是 8 的倍数 |
