---
name: baffalo-fem
description: "基于 Baffalo 工具箱的参数化 FEM 零件生成器。通过自然语言描述生成轴、板、壳体、齿轮、螺栓、轴承等有限元模型，支持多零件装配、强度校核、转子动力学分析。This skill should be used when the user wants to create FEM parts, generate mechanical component models, mesh generation, STL/ANSYS export, assembly analysis, rotordynamics, bolt/bearing/gear design, or any engineering calculation using the Baffalo toolbox."
---

# Baffalo FEM 参数化建模平台

通过自然语言描述，生成参数化的有限元零件与系统级分析 MATLAB 代码。
基于开源工具箱 [Baffalo](https://github.com/FE-Berserker/Baffalo)。

---

## §1 Hard Rules

R1: **代码规范**
- 注释只用 `%`，不用 `#`
- 索引从 1 开始
- 字符串用双引号 `"`，字符数组用单引号 `'`
- 中文注释，UTF-8 编码
- 使用 `%%` 分段

R2: **单位统一**
- 所有长度单位：mm
- 所有力单位：N
- 所有角度单位：度 (°)
- 所有转速单位：rpm
- 不做单位转换，用户说"50厘米"要转成 500mm

R3: **工作流不可跳步**
- 必须按顺序：定义参数 → 创建对象 → solve → 绘图/导出
- solve() 之前不能调用 Plot/Output 方法
- 装配体必须先 AddPart 再 AddBoundary/AddLoad

R4: **参数验证**
- E_Revolve 必须是 8 的倍数（不是则自动修正提醒用户）
- ID 不能大于 OD
- Length 必须递增（累积端点位置）
- Thickness 必须 > 0
- 齿轮齿数 Z 必须为正整数

R5: **不编造 API**
- 只使用本文档和 references/ 中记录的 API
- 不确定的方法标注 `% [TODO: 确认此方法是否存在]`

R6: **复杂模型分步构建**
- 多零件装配：先逐个创建零件 → 再组装到 Assembly
- 转子动力学：先建轴+壳体 → 再加轴承/盘/质量 → 最后求解
- 螺栓校核：先定义 Bolt → 再定义 BoltJoint/FlangeBolt → 最后 solve 出安全系数

---

## §2 When to Use This Skill

用户说了以下任何一种：

**Level 1 — 单零件**：
- "生成轴/板/壳体/齿轮/穹顶/支座/梁/塔筒"
- "shaft/plate/housing/gear/dome/bracket/tower"

**Level 2 — 多零件装配**：
- "装配体"、"assembly"、"多零件组装"
- "螺栓连接"、"过盈配合"、"弹簧"、"销连接"
- "bolt"、"interference fit"、"spring"、"pin"

**Level 3 — FEA 分析**：
- "边界条件"、"载荷"、"静力分析"、"模态分析"
- "导出 ANSYS"、"求解"、"应力"、"位移"

**Level 4 — 专项分析**：
- "转子动力学"、"Campbell 图"、"临界转速"、"rotordynamics"
- "螺栓校核"、"安全系数"、"疲劳"
- "过盈配合校核"、"接触压力"
- "弹簧设计"、"弹簧校核"

**通用触发**：
- "Baffalo"、"baffalo"、"FEM"、"有限元"、"网格"
- "导出 STL"、"导出 CDB"、"导出 VTK"
- 或者用户描述了零件的几何参数

---

## §3 复杂度分级路由

```
用户输入
  │
  ├─ Level 1: 单零件生成
  │   ├── 轴类
  │   │   ├── 普通轴/阶梯轴/空心轴 → shaft.Commonshaft    → references/shaft-api.md
  │   │   ├── 齿形轴/花键轴         → shaft.ToothShaft     → references/advanced-parts-api.md
  │   │   └── 轴支座                → shaft.ShaftSupport   → references/advanced-parts-api.md
  │   ├── 板类
  │   │   ├── 圆板/矩形板/带孔板   → plate.Commonplate    → references/plate-api.md
  │   │   └── 层合板/复合材料板     → plate.LaminatePlate  → references/advanced-parts-api.md
  │   ├── 壳体/旋转体
  │   │   ├── 通用旋转体           → housing.Housing       → references/housing-api.md
  │   │   ├── 开槽壳体/定子        → housing.SlotHousing   → references/advanced-parts-api.md
  │   │   ├── 多边形壳体           → housing.PolygonHousing→ references/advanced-parts-api.md
  │   │   ├── 复合材料环           → housing.CompositeRing → references/advanced-parts-api.md
  │   │   └── 风机塔筒             → housing.WindTurbineTower → references/advanced-parts-api.md
  │   ├── 齿轮
  │   │   ├── 单齿轮               → gear.SingleGear      → references/gear-api.md
  │   │   └── 蜗杆蜗轮副           → gear.WormGear        → references/gear-api.md
  │   ├── 其他
  │   │   ├── 穹顶壳               → dome.Dome            → references/advanced-parts-api.md
  │   │   ├── 通用实体             → body.CommonBody       → references/advanced-parts-api.md
  │   │   ├── STL 导入体           → body.STLBody          → references/advanced-parts-api.md
  │   │   ├── 梁结构(I/C/L)       → beam.IBeam/CBeam/LBeam→ references/advanced-parts-api.md
  │   │   └── 支架/网格结构        → structure.Bracket/Grid→ references/advanced-parts-api.md
  │   └── 工程计算件（无网格）
  │       └── 油封摩擦             → shaft.OilSeal         → references/advanced-parts-api.md
  │
  ├─ Level 2: 多零件装配 + 连接
  │   ├── 基础装配                 → Assembly              → references/assembly-api.md
  │   ├── 螺栓连接                 → bolt.Bolt + BoltJoint → references/bolt-connection-api.md
  │   ├── 法兰螺栓组               → bolt.FlangeBolt       → references/bolt-connection-api.md
  │   ├── 过盈配合                 → connection.InterferenceFit → references/bolt-connection-api.md
  │   ├── 弹簧                     → connection.HelicalCompressionSpring → references/bolt-connection-api.md
  │   └── 销/连杆                  → connection.Pin/Rod     → references/bolt-connection-api.md
  │
  ├─ Level 3: 完整 FEA 工作流
  │   ├── 静力分析                 → Assembly + ANSYS_Output → references/assembly-api.md
  │   ├── 模态分析                 → Assembly + AddSolu(ANTYPE=2) → references/assembly-api.md
  │   └── 子结构/子模型            → solve.SubStr/SubModel  → references/rotdyn-workflow.md
  │
  └─ Level 4: 专项分析
      ├── 转子动力学               → solve.RotDyn           → references/rotdyn-workflow.md
      ├── 螺栓强度校核             → bolt.BoltJoint         → references/bolt-connection-api.md
      ├── 过盈配合校核             → connection.InterferenceFit → references/bolt-connection-api.md
      └── 弹簧设计校核             → connection.HelicalCompressionSpring → references/bolt-connection-api.md
```

---

## §4 Core Workflow（通用）

### Step 0: 识别复杂度级别

根据 §3 路由表判断用户需求属于 Level 1~4 中的哪一级。

### Step 1: 提取参数

从自然语言中提取几何/工况参数。常见映射：

| 用户说 | 提取为 |
|--------|--------|
| "长 500mm" | `input.Length = 500` |
| "直径 50mm" | `input.OD = [50, 50]` |
| "空心，内径 20mm" | `input.ID = [20, 20]` |
| "实心" | `input.ID = [0, 0]` |
| "模数 3，齿数 20" | `input.mn = 3; input.Z = 20` |
| "M12 螺栓" | `input.d = 12` |
| "转速 3000rpm" | `input.Speed = 3000` |
| "二阶网格" | `params.Order = 2` |
| "厚 10mm" | `input.Thickness = 10` |
| "圆板，半径 100mm" | `outline = AddCircle(...)` |
| "矩形板 500×300" | `outline = AddLine(...)` 四条边 |

### Step 2: 补全缺失参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| Material | 钢材（自动） | Baffalo 默认加载钢材 |
| Order | 1 | 一阶单元 |
| E_Revolve | 40 | 轴的圆周分段 |
| N_Slice | 100（轴）/ 3（板）/ 36（壳体） | 各类零件默认值 |
| Echo | 1 | 打印信息 |
| Name | 从描述中生成 | 如 `'Shaft_500mm_D50mm'` |

**缺失关键参数时必须问用户**：
- 轴：没给长度或直径
- 板：没给厚度或轮廓形状
- 齿轮：没给模数或齿数
- 螺栓：没给公称直径
- 转子动力学：没给转速范围

### Step 3: 生成 MATLAB 代码

代码结构模板：

```matlab
clc
clear
close all

%% 参数定义
fprintf('========================================\n');
fprintf('[零件类型] 参数定义\n');
fprintf('========================================\n');

%% 输入参数
input.[...] = [...];

%% 可选参数
params = struct();
params.Name = '[名称]';

%% 创建对象
obj = [class](params, input);

%% 求解
obj = obj.solve();

%% 绘图
Plot2D(obj);
Plot3D(obj);

%% 网格信息（如有）
fprintf('节点数: %d\n', size(obj.output.SolidMesh.Vert, 1));
fprintf('面数: %d\n', size(obj.output.SolidMesh.Face, 1));

%% 导出（可选）
OutputSTL(obj);
% ANSYS_Output(obj.output.Assembly);
```

### Step 4: 执行与验证

1. 如果有 Matlab MCP → 直接执行代码
2. 如果没有 → 输出代码让用户手动运行
3. 执行后检查 solve() 是否成功、网格是否合理

---

## §5 单零件速查（Level 1）

### A. 轴类 — `shaft.Commonshaft`
详见 `references/shaft-api.md`
```matlab
input.Length = 500; input.ID = [0, 0]; input.OD = [50, 50];
obj = shaft.Commonshaft(struct(), input); obj = obj.solve();
```

### B. 板类 — `plate.Commonplate`
详见 `references/plate-api.md`
```matlab
center = Point2D('C'); center = AddPoint(center, 0, 0);
outline = Line2D('P'); outline = AddCircle(outline, 100, center, 1);
input.Outline = outline; input.Thickness = 10;
obj = plate.Commonplate(struct(), input); obj = obj.solve();
```

### C. 壳体 — `housing.Housing`
详见 `references/housing-api.md`
```matlab
center = Point2D('C'); center = AddPoint(center, 50, 0);
outline = Line2D('H'); outline = AddCircle(outline, 10, center, 1);
input.Outline = outline; params.Axis = 'x'; params.Degree = 360;
obj = housing.Housing(params, input); obj = obj.solve();
```

### D. 齿轮 — `gear.SingleGear`
详见 `references/gear-api.md`
```matlab
input.mn = 3; input.alphan = 20; input.beta = 0;
input.Z = 25; input.b = 30; input.x = 0; input.ID = 20;
obj = gear.SingleGear(struct(), input); obj = obj.solve();
```

### E. 更多零件
详见 `references/advanced-parts-api.md`：
- `shaft.ToothShaft` — 齿形轴/花键轴
- `shaft.ShaftSupport` — 轴支座（4 种拓扑）
- `housing.SlotHousing` — 开槽壳体/定子
- `housing.PolygonHousing` — 多边形壳体
- `housing.CompositeRing` — 复合材料层合环
- `housing.WindTurbineTower` — 风机塔筒
- `dome.Dome` — 穹顶壳
- `body.CommonBody` — 通用实体（长方体/圆柱/球）
- `body.STLBody` — STL 导入体
- `beam.IBeam/CBeam/LBeam` — 型钢梁
- `structure.Bracket` — 支架梁系
- `structure.Grid` — 网格结构

---

## §6 连接与校核速查（Level 2）

详见 `references/bolt-connection-api.md`

### 螺栓连接
```matlab
% 1. 定义螺栓
boltInput.d = 12; boltInput.l = 60; boltInput.lk = 40;
bolt = bolt.Bolt(struct(), boltInput); bolt = bolt.solve();

% 2. 螺栓连接校核
jointInput.Bolt = bolt; jointInput.FAmax = 5000; jointInput.FQ = 2000;
joint = bolt.BoltJoint(struct(), jointInput, baseline);
joint = joint.solve();
% → joint.capacity 包含安全系数 SF/SD/SG/SA
```

### 过盈配合校核
```matlab
input.Hub_Mat = hubMat; input.Shaft_Mat = shaftMat;
input.DF = 50; input.DaA = 100; input.Dil = 0; input.LF = 30;
input.Umin = 0.02; input.Umax = 0.05;
obj = connection.InterferenceFit(params, input, baseline);
obj = obj.solve();
% → obj.capacity 包含接触压力、拔出力、防滑扭矩
```

### 弹簧设计
```matlab
input.WireDiameter = 5; input.MeanDiameter = 40;
input.FreeLength = 100; input.WorkingForce = 500;
obj = connection.HelicalCompressionSpring(params, input);
obj = obj.solve();
% → 几何、强度、疲劳、屈曲、共振全套校核
```

---

## §7 转子动力学速查（Level 4）

详见 `references/rotdyn-workflow.md`

```matlab
%% 1. 建轴
shaftObj = shaft.Commonshaft(shaftParams, shaftInput);
shaftObj = shaftObj.solve();

%% 2. 建壳体（可选）
housingObj = housing.Housing(housingParams, housingInput);
housingObj = housingObj.solve();

%% 3. 创建 RotDyn
rdInput.Shaft = shaftObj;
rdInput.Housing = housingObj;        % 可选
rdInput.Speed = 3000;                % 或 SpeedRange = [0, 6000]
rdInput.Bearing = bearingDef;        % 轴承定义
rdInput.Discs = discDef;             % 盘定义
rdParams.Type = 1;                   % 1=FRF, 2=Modal, 3=Harmonic, 4=Stationary, 5=Speedup
rd = solve.RotDyn(rdParams, rdInput);
rd = rd.solve();

%% 4. 后处理
PlotCampbell(rd);                    % Campbell 图
CalculateCriticalSpeed(rd);          % 临界转速
PlotMode(rd);                        % 模态振型
PlotBode(rd);                        % Bode 图
```

---

## §8 导出选项

| 导出格式 | 方法 | 说明 |
|---------|------|------|
| STL | `OutputSTL(obj)` | 3D 打印、可视化 |
| ANSYS CDB | `ANSYS_Output(obj.output.Assembly)` | ANSYS 有限元分析 |
| VTK | `asm.VTKWriteParts()` | ParaView 可视化 |
| Markdown 报告 | `MarkdownReport` 类 | 自动生成技术报告 |

---

## §9 Demo 映射表

| 能力 | Demo 编号 | 路径 |
|------|----------|------|
| 阶梯轴 | 001 | Testing/001_Demo/001_Commonshaft/ |
| 平板 | 004 | Testing/001_Demo/004_Commonplate/ |
| 壳体 | 005 | Testing/001_Demo/005_Housing/ |
| 转子动力学 | 006 | Testing/001_Demo/006_RotDyn/ |
| 轴支座 | 013 | Testing/001_Demo/013_ShaftSupport/ |
| 通用实体 | 014 | Testing/001_Demo/014_Body/ |
| 穹顶 | 015 | Testing/001_Demo/015_Dome/ |
| 风机塔筒 | 016 | Testing/001_Demo/016_WindturbineTower/ |
| 复合材料环 | 022 | Testing/001_Demo/022_CompositeRing/ |
| 层合板 | 025 | Testing/001_Demo/025_Laminate/ |
| 过盈配合 | 026 | Testing/001_Demo/026_InterferenceFit/ |
| 螺栓 | 028 | Testing/001_Demo/028_Bolt/ |
| 螺栓连接 | 029 | Testing/001_Demo/029_BoltJoint/ |
| 法兰螺栓 | 031 | Testing/001_Demo/031_FlangeBolt/ |
| 径向磁轴承 | 032 | Testing/001_Demo/032_RadialPMB/ |
| 油封 | 036 | Testing/001_Demo/036_OilSeal/ |
| 单齿轮 | 046 | Testing/001_Demo/046_SingleGear/ |
| 支架 | 047 | Testing/001_Demo/047_Bracket/ |
| 网格结构 | 048 | Testing/001_Demo/048_Grid/ |
| 齿形轴 | 055 | Testing/001_Demo/055_ToothShaft/ |
| 开槽壳体 | 056 | Testing/001_Demo/056_SlotHousing/ |
| 多边形壳体 | 057 | Testing/001_Demo/057_PolygonHousing/ |
| 锥形磁轴承 | 060 | Testing/001_Demo/060_TaperPMB/ |
| 蜗杆蜗轮 | 062 | Testing/001_Demo/062_WormGear/ |
| STL 导入 | 063 | Testing/001_Demo/063_STLBody/ |
| 压缩弹簧 | 071 | Testing/001_Demo/071_HelicalCompressionSpring/ |

---

## §10 Cross-Skill Calls

### $academic-paper-analyzer
- 调用时机：用户提供工程图纸 PDF
- 用途：提取图纸中的尺寸标注

### $notebooklm
- 调用时机：用户想从 Baffalo 文档生成学习材料
- 用途：生成 Baffalo API 闪卡

### $code-analyzer
- 调用时机：需要分析 Baffalo 源码中未记录的 API
- 用途：提取函数签名、参数、调用关系

---

## §11 Quick Reference

| 用户说 | 做什么 |
|--------|--------|
| "生成一根长 500mm 直径 50mm 的轴" | Commonshaft，单段实心 |
| "做个 3 段阶梯轴" | Commonshaft，问各段尺寸 |
| "空心轴，外径 60 内径 25" | Commonshaft，ID=[25,25] |
| "圆板，半径 100，厚 10" | Commonplate，圆形轮廓 |
| "矩形板 500×300 厚 15，中心开孔 20" | Commonplate，矩形+孔 |
| "做个旋转体壳" | Housing，问截面形状 |
| "模数 3 齿数 25 的齿轮" | SingleGear |
| "蜗杆蜗轮副" | WormGear，问传动参数 |
| "M12 螺栓校核" | Bolt + BoltJoint |
| "法兰上 8 个 M16 螺栓" | FlangeBolt |
| "过盈配合，轴径 50，孔径 100" | InterferenceFit |
| "压缩弹簧，线径 5，中径 40" | HelicalCompressionSpring |
| "转子动力学分析" | RotDyn，问轴/轴承/转速 |
| "Campbell 图" | RotDyn + PlotCampbell |
| "风机塔筒" | WindTurbineTower |
| "导入 STL 文件" | STLBody |
| "导出 STL" | OutputSTL(obj) |
| "导出 ANSYS" | ANSYS_Output(obj.output.Assembly) |
| "二阶网格" | params.Order = 2 |
