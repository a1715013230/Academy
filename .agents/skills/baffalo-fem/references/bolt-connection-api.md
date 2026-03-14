# 螺栓连接 / 过盈配合 / 弹簧 API 详细参考

## 1. Bolt — 单螺栓几何与预紧

**类路径**: `+bolt/@Bolt/Bolt.m`
**Demo**: `Testing/001_Demo/028_Bolt/`

### 构造函数
```matlab
obj = bolt.Bolt(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `d` | 数值 | 公称直径 [mm]，如 12 表示 M12 |
| `l` | 数值 | 螺栓总长 [mm] |
| `lk` | 数值 | 夹紧长度 [mm]（被连接件总厚度） |
| `dh` | 数值 | 通孔直径 [mm] |
| `dha` | 数值 | 沉头孔直径 [mm]（无沉头则等于 dh） |
| `d0` | 数值 | 螺纹底径 [mm]（可查标准） |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `BoltType` | int | 1 | 螺栓类型：1=六角头，2=内六角 |
| `ThreadType` | int | 1 | 螺纹类型：1=粗牙，2=细牙 |
| `Washer` | int | 0 | 是否有垫圈：0=无，1=有 |
| `Nut` | int | 0 | 是否有螺母：0=无，1=有 |
| `MuG` | 数值 | 0.12 | 螺纹摩擦系数 |
| `MuK` | 数值 | 0.12 | 支承面摩擦系数 |
| `Strength` | string | `'8.8'` | 强度等级：`'8.8'`/`'10.9'`/`'12.9'` |
| `alphaA` | 数值 | 0.9 | 拧紧系数（扭矩控制时） |
| `Material` | struct | 钢材 | 材料属性 |
| `Echo` | int | 1 | 打印信息 |

### 输出（obj.output）

| 字段 | 说明 |
|------|------|
| `FM` | 预紧力 [N] |
| `MA` | 拧紧扭矩 [N·mm] |
| `d2` | 螺纹中径 [mm] |
| `d3` | 螺纹小径 [mm] |
| `Assembly` | 螺栓装配对象 |

### 示例

```matlab
clc; clear; close all;

%% M12 螺栓
input.d = 12;
input.l = 60;
input.lk = 40;
input.dh = 13;
input.dha = 13;
input.d0 = 9.85;   % M12 螺纹底径

params = struct();
params.Strength = '10.9';
params.MuG = 0.12;
params.MuK = 0.12;

boltObj = bolt.Bolt(params, input);
boltObj = boltObj.solve();

fprintf('预紧力: %.1f N\n', boltObj.output.FM);
fprintf('拧紧扭矩: %.1f N·mm\n', boltObj.output.MA);
```

---

## 2. BoltJoint — 螺栓连接系统校核

**类路径**: `+bolt/@BoltJoint/BoltJoint.m`
**Demo**: `Testing/001_Demo/029_BoltJoint/`

### 构造函数
```matlab
obj = bolt.BoltJoint(paramsStruct, inputStruct, baselineStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Bolt` | Bolt 对象 | 已 solve 的螺栓对象 |
| `Clamping` | struct 数组 | 被连接件参数（每件一个 struct） |
| `DA` | 数值 | 接触面外径 [mm] |
| `DA1` | 数值 | 接触面内径 [mm] |
| `lA` | 数值 | 夹紧长度 [mm] |
| `ak` | 数值 | 偏心距 [mm]（载荷作用点到螺栓轴线距离） |
| `FAmax` | 数值 | 最大轴向工作载荷 [N] |
| `FAmin` | 数值 | 最小轴向工作载荷 [N] |
| `FQ` | 数值 | 横向剪切力 [N] |
| `MT` | 数值 | 扭矩 [N·mm] |
| `ra` | 数值 | 载荷作用半径 [mm] |
| `Nz` | 整数 | 螺栓数量 |
| `n` | 数值 | 摩擦面数量 |

### baselineStruct（安全系数要求）

```matlab
baseline.SF = 1.2;   % 防滑安全系数最低要求
baseline.SD = 1.2;   % 疲劳安全系数最低要求
baseline.SG = 1.0;   % 防松安全系数最低要求
baseline.SA = 1.0;   % 防分离安全系数最低要求
```

### 输出（obj.capacity）

| 字段 | 说明 |
|------|------|
| `SF` | 防滑安全系数（实际值） |
| `SD` | 疲劳安全系数（实际值） |
| `SG` | 防松安全系数（实际值） |
| `SA` | 防分离安全系数（实际值） |

### 完整示例

```matlab
clc; clear; close all;

%% Step 1: 定义螺栓
bInput.d = 12; bInput.l = 60; bInput.lk = 40;
bInput.dh = 13; bInput.dha = 13; bInput.d0 = 9.85;
bParams.Strength = '10.9';
boltObj = bolt.Bolt(bParams, bInput);
boltObj = boltObj.solve();

%% Step 2: 定义被连接件
clamp1.E = 210000; clamp1.l = 20; clamp1.dh = 13; clamp1.dha = 13;
clamp2.E = 210000; clamp2.l = 20; clamp2.dh = 13; clamp2.dha = 13;

%% Step 3: 定义连接参数
jInput.Bolt = boltObj;
jInput.Clamping = [clamp1, clamp2];
jInput.DA = 30; jInput.DA1 = 13; jInput.lA = 40;
jInput.ak = 0;
jInput.FAmax = 5000; jInput.FAmin = 0;
jInput.FQ = 2000; jInput.MT = 0;
jInput.ra = 0; jInput.Nz = 4; jInput.n = 1;

%% Step 4: 定义安全系数要求
baseline.SF = 1.2; baseline.SD = 1.2;
baseline.SG = 1.0; baseline.SA = 1.0;

%% Step 5: 校核
jObj = bolt.BoltJoint(struct(), jInput, baseline);
jObj = jObj.solve();

fprintf('防滑安全系数 SF = %.2f (要求 >= %.2f)\n', jObj.capacity.SF, baseline.SF);
fprintf('疲劳安全系数 SD = %.2f (要求 >= %.2f)\n', jObj.capacity.SD, baseline.SD);
```

---

## 3. FlangeBolt — 法兰螺栓组

**类路径**: `+bolt/@FlangeBolt/FlangeBolt.m`
**Demo**: `Testing/001_Demo/031_FlangeBolt/`

### 构造函数
```matlab
obj = bolt.FlangeBolt(paramsStruct, inputStruct, baselineStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Bolt` | Bolt 对象 | 已 solve 的螺栓对象 |
| `Clamping` | struct 数组 | 被连接件参数 |
| `FQ` | 数值 | 横向力 [N] |
| `Nz` | 整数 | 螺栓数量 |
| `FAmax` | 数值 | 最大轴向力 [N] |
| `FAmin` | 数值 | 最小轴向力 [N] |
| `MT` | 数值 | 扭矩 [N·mm] |
| `nB` | 数值 | 螺栓分布圆半径 [mm] |
| `Geom` | struct | 法兰几何参数 |

### 示例

```matlab
%% 法兰上 8 个 M16 螺栓
bInput.d = 16; bInput.l = 80; bInput.lk = 50;
bInput.dh = 17; bInput.dha = 17; bInput.d0 = 13.55;
bParams.Strength = '10.9';
boltObj = bolt.Bolt(bParams, bInput);
boltObj = boltObj.solve();

clamp1.E = 210000; clamp1.l = 25; clamp1.dh = 17; clamp1.dha = 17;
clamp2.E = 210000; clamp2.l = 25; clamp2.dh = 17; clamp2.dha = 17;

geom.DA = 40; geom.DA1 = 17; geom.lA = 50;

fInput.Bolt = boltObj;
fInput.Clamping = [clamp1, clamp2];
fInput.FQ = 0; fInput.Nz = 8;
fInput.FAmax = 50000; fInput.FAmin = 0;
fInput.MT = 1e6;       % 1kN·m 扭矩
fInput.nB = 80;        % 螺栓分布圆半径 80mm
fInput.Geom = geom;

baseline.SF = 1.2; baseline.SD = 1.2;
baseline.SG = 1.0; baseline.SA = 1.0;

fObj = bolt.FlangeBolt(struct(), fInput, baseline);
fObj = fObj.solve();
```

---

## 4. InterferenceFit — 过盈配合校核

**类路径**: `+connection/@InterferenceFit/InterferenceFit.m`
**Demo**: `Testing/001_Demo/026_InterferenceFit/`

### 构造函数
```matlab
obj = connection.InterferenceFit(paramsStruct, inputStruct, baselineStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `Hub_Mat` | struct | 轮毂材料属性（E, v, Rp0.2, Rm） |
| `Shaft_Mat` | struct | 轴材料属性 |
| `DaA` | 数值 | 轮毂外径 [mm] |
| `DF` | 数值 | 配合直径 [mm] |
| `Dil` | 数值 | 轴内径 [mm]，实心轴为 0 |
| `LF` | 数值 | 配合长度 [mm] |
| `Umin` | 数值 | 最小过盈量 [mm] |
| `Umax` | 数值 | 最大过盈量 [mm] |
| `Tn` | 数值 | 传递扭矩 [N·mm] |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `RzA` | 数值 | 6.3 | 轮毂表面粗糙度 Rz [μm] |
| `Rzl` | 数值 | 6.3 | 轴表面粗糙度 Rz [μm] |
| `uf` | 数值 | 0.12 | 摩擦系数 |
| `Temperature` | 数值 | 20 | 工作温度 [℃] |
| `KA` | 数值 | 1.0 | 工况系数 |
| `StressType` | int | 1 | 应力类型：1=静载，2=动载 |

### 输出（obj.capacity）

| 字段 | 说明 |
|------|------|
| `pmin` | 最小接触压力 [MPa] |
| `pmax` | 最大接触压力 [MPa] |
| `FLmin` | 最小拔出力 [N] |
| `MTmin` | 最小传递扭矩 [N·mm] |
| `SF_slip` | 防滑安全系数 |
| `SF_hub` | 轮毂强度安全系数 |
| `SF_shaft` | 轴强度安全系数 |

### 完整示例

```matlab
clc; clear; close all;

%% 材料定义
hubMat.E = 210000; hubMat.v = 0.3;
hubMat.Rp02 = 355; hubMat.Rm = 500;  % S355 钢

shaftMat.E = 210000; shaftMat.v = 0.3;
shaftMat.Rp02 = 355; shaftMat.Rm = 500;

%% 配合参数
input.Hub_Mat = hubMat;
input.Shaft_Mat = shaftMat;
input.DaA = 100;    % 轮毂外径 100mm
input.DF = 50;      % 配合直径 50mm
input.Dil = 0;      % 实心轴
input.LF = 60;      % 配合长度 60mm
input.Umin = 0.025; % 最小过盈 0.025mm
input.Umax = 0.075; % 最大过盈 0.075mm
input.Tn = 500000;  % 传递扭矩 500N·m = 500000N·mm

params.uf = 0.12;
params.KA = 1.25;

baseline.SF_slip = 1.3;
baseline.SF_hub = 1.2;
baseline.SF_shaft = 1.2;

obj = connection.InterferenceFit(params, input, baseline);
obj = obj.solve();

fprintf('最小接触压力: %.1f MPa\n', obj.capacity.pmin);
fprintf('防滑安全系数: %.2f\n', obj.capacity.SF_slip);
fprintf('轮毂强度安全系数: %.2f\n', obj.capacity.SF_hub);
```

---

## 5. HelicalCompressionSpring — 圆柱螺旋压缩弹簧

**类路径**: `+connection/@HelicalCompressionSpring/HelicalCompressionSpring.m`
**Demo**: `Testing/001_Demo/071_HelicalCompressionSpring/`

### 构造函数
```matlab
obj = connection.HelicalCompressionSpring(paramsStruct, inputStruct);
```

### inputStruct（必需参数）

| 参数 | 类型 | 说明 |
|------|------|------|
| `WireDiameter` | 数值 | 线径 d [mm] |
| `MeanDiameter` | 数值 | 中径 D [mm] |
| `FreeLength` | 数值 | 自由长度 L0 [mm] |
| `WorkingForce` | 数值 | 工作载荷 F [N] |
| `WorkingDeflection` | 数值 | 工作变形量 s [mm] |
| `LoadType` | int | 载荷类型：1=静载，2=动载 |
| `EndType` | int | 端部类型：1=并紧磨平，2=并紧不磨，3=不并紧 |
| `EndCondition` | int | 端部约束：1=两端固定，2=一端固定一端自由 |
| `LoadingFreq` | 数值 | 激励频率 [Hz]（动载时用） |

### paramsStruct（可选参数）

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `IsSet` | int | 0 | 是否预压缩定形：0=否，1=是 |
| `IsShotPeened` | int | 0 | 是否喷丸：0=否，1=是 |
| `Cycles` | 数值 | 1e6 | 疲劳寿命目标循环次数 |
| `Material` | struct | 弹簧钢 | 材料属性 |
| `R` | 数值 | 自动 | 弹簧刚度（不设则由几何计算） |
| `Echo` | int | 1 | 打印信息 |

### 输出（obj.output / obj.capacity）

| 字段 | 说明 |
|------|------|
| `output.n` | 有效圈数 |
| `output.nt` | 总圈数 |
| `output.Lc` | 并紧长度 [mm] |
| `output.R` | 弹簧刚度 [N/mm] |
| `output.tau_max` | 最大切应力 [MPa] |
| `capacity.SF_static` | 静强度安全系数 |
| `capacity.SF_fatigue` | 疲劳安全系数 |
| `capacity.SF_buckling` | 屈曲安全系数 |
| `capacity.SF_resonance` | 防共振裕量 |

### 完整示例

```matlab
clc; clear; close all;

%% 动载弹簧设计
input.WireDiameter = 5;        % 线径 5mm
input.MeanDiameter = 40;       % 中径 40mm
input.FreeLength = 100;        % 自由长度 100mm
input.WorkingForce = 500;      % 工作载荷 500N
input.WorkingDeflection = 20;  % 工作变形 20mm
input.LoadType = 2;            % 动载
input.EndType = 1;             % 并紧磨平
input.EndCondition = 1;        % 两端固定
input.LoadingFreq = 10;        % 激励频率 10Hz

params.IsSet = 1;              % 预压缩定形
params.IsShotPeened = 1;       % 喷丸处理
params.Cycles = 1e7;           % 1000万次寿命

obj = connection.HelicalCompressionSpring(params, input);
obj = obj.solve();

fprintf('有效圈数: %.1f\n', obj.output.n);
fprintf('弹簧刚度: %.1f N/mm\n', obj.output.R);
fprintf('静强度安全系数: %.2f\n', obj.capacity.SF_static);
fprintf('疲劳安全系数: %.2f\n', obj.capacity.SF_fatigue);
fprintf('屈曲安全系数: %.2f\n', obj.capacity.SF_buckling);
```

---

## 6. Pin / Rod — 销与连杆

### Pin（销连接）
```matlab
input.R = 5;           % 销半径 [mm]
input.Length = 30;     % 销长度 [mm]
input.Meshsize = 1;
input.Marker = [101, 201];  % 边界标记

params.ConnectionType = 1;  % 连接类型
params.Material = struct(); % 默认钢材

obj = connection.Pin(params, input);
obj = obj.solve();
```

### Rod（连杆）
```matlab
input.GeometryData = rodGeom;  % 连杆几何数据
input.Meshsize = 2;
input.Hole = holeGeom;         % 孔几何

params.Type = 1;
params.N_Slice = 3;

obj = connection.Rod(params, input);
obj = obj.solve();
```
