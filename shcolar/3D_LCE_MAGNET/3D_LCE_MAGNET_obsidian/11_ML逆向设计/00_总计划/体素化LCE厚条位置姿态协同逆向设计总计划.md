> [!warning] 当前文件状态：历史记录，存在编码损坏或已被新版计划取代
> 
> 本文件不作为当前执行依据。当前清晰版计划见 项目总路线图.md、当前状态与下一步.md 和 阶段决策门与验收标准.md。
# 体素化 LCE 厚条位置-姿态协同逆向设计总计划

## 1. 总结论

当前项目主线应从“自研 solver 高精度替代 Abaqus”调整为：

```text
Abaqus 高保真数据生成
+ physics-aware cross-section sequence forward model
+ pose-aware sequential inverse design
+ low-fidelity voxel-FEM/Voxelyze 预筛选或特征
+ Abaqus 验证 top candidates
```

核心论文方向：

```text
Pose-aware inverse design of voxelized LCE thick bars for programmable 3D shape morphing
```

中文表述：

```text
面向可编程三维形变的体素化液晶弹性体厚条位置-姿态协同逆向设计
```

该路线与 Xu 2025 的主要差异是：Xu 主要控制 LCE strip 的三维中线形状，本项目进一步控制厚条的中线形状、末端方向和截面姿态/扭转。

当前执行顺序调整为：

```text
Stage -1 Abaqus 模型鲁棒性验证
→ Stage 0a 姿态/转角可控性验证
→ D0 pipeline debug
→ D1/D2/D3 数据集与 forward model
→ inverse design + Abaqus re-ranking
```

Stage -1 详细规格见：[[Stage-1_Abaqus模型鲁棒性验证Spec]]

---

## 2. 当前事实与判断

### 2.1 已知事实

| 路线 | 当前结果 | 判断 |
|------|----------|------|
| Voxelyze beam-lattice | 0°/90° 可接受，45° director 约 12% 误差 | 不适合作为 high-fidelity label |
| 线性 voxel-FEM | ΔT=25°C 小 benchmark 约 1.3-4.0% | 可作为 baseline 或低保真特征 |
| 非线性 voxel-FEM | 均匀 case 准，bend/twist/passive-rich 仍不稳定 | 不应继续作为主线替代 Abaqus |
| Abaqus | 精度可靠，速度慢 | 当前应作为 ground truth |
| Xu/Sun 类文献 | 多使用 Abaqus/FE 数据 + LSTM/RNN + sequential optimization | 支持本项目采用 Abaqus 数据驱动路线 |

### 2.2 当前判断

自研 solver 仍可保留，但定位应降级为：

| 定位 | 是否推荐 |
|------|----------|
| high-fidelity Abaqus replacement | 暂不推荐 |
| low-fidelity physics feature | 推荐验证 |
| pre-screening tool | 推荐验证 |
| residual correction input | 推荐验证 |
| sanity check | 推荐 |

进入 ML 系统前，低保真模型必须通过 ablation 证明有帮助，否则应移出主路线。

---

## 3. 研究目标

### 3.1 几何与材料

| 项目 | 设置 |
|------|------|
| 几何 | 30×3×3 voxel thick bar |
| voxel size | 2 mm |
| 总尺寸 | 60×6×6 mm |
| 温度 | 25°C → 80°C |
| 温度快照 | 30, 40, 50, 60, 70, 80°C |
| 材料 | void / passive / LCE 0° / LCE 45° / LCE 90° / LCE 135° |

### 3.2 控制目标

本项目不只控制中线形状，还控制姿态。

| 控制等级 | 控制内容 | 阶段 |
|----------|----------|------|
| Level 1 | tip position + tip tangent | 第一阶段 |
| Level 2 | centerline + tip tangent | 第二阶段 |
| Level 3 | centerline + cross-section twist / frame | 第三阶段 |

第一版最小目标：

```text
centerline shape + tip orientation
```

强目标：

```text
centerline shape + tangent field + cross-section twist
```

---

## 4. Stage -1：Abaqus 模型鲁棒性验证

Stage -1 是进入姿态可控性验证和大规模数据生成之前的建模门槛。材料参数可以继承板模型，但本构模型、单元类型、网格密度、边界条件、收敛设置和标签提取必须重新验证。

核心判断：

| 项目 | 决策 |
|------|------|
| Stage -1a | 重跑 1-2 个已验证板 case，作为 Abaqus 环境与参数 smoke test |
| Stage -1b | 跑 5-10 个 canonical 厚条 demo，包含全 LCE 0°、90°、45° 和极端 case |
| Stage -1c | 对 3-5 个代表 case 做 1×1×1、2×2×2、3×3×3 网格/单元收敛 |
| 生产网格 | 目标使用 2×2×2 sub-elements per voxel；3×3×3 只作为收敛参考 |
| twist 标签 | 在 Stage -1 固定 Bishop frame、material frame 和 twist 定义 |

通过标准：

| 指标 | 标准 |
|------|------|
| 板 smoke test | 与历史结果一致，确认环境和参数未退化 |
| 厚条 canonical demo | 收敛率 ≥90%，全 LCE 45° 必须稳定收敛 |
| 网格收敛 | 2×2×2 与 3×3×3 的 centerline、tip pose、twist 差异 <3-5% |
| 单元选择 | C3D8H 稳定且结果合理时作为默认；C3D8I/R 只做抽样对比 |
| 标签提取 | centerline、material frame、Bishop frame、twist 可重复提取 |

Stage -1b 和 Stage 0a 不作为两批独立 demo。Stage -1b 的前 5-10 个 canonical demo 通过后，再补 20-25 个 demo，合计形成约 30 个 Stage 0a 姿态可控性样本。

详细执行文件：[[Stage-1_Abaqus模型鲁棒性验证Spec]]

---

## 5. Stage 0：姿态与转角可控性验证

### 5.1 为什么必须先做 Stage 0

姿态控制和转角控制不能直接作为主目标进入大规模数据集生成。当前还没有证据证明 30×3×3 厚条的材料分布可以稳定、可重复、可学习地产生目标 tip orientation 或 cross-section twist。

因此，在生成 500-7000 个 Abaqus 样本之前，必须先完成：

```text
pose controllability feasibility study
```

中文：

```text
位置-姿态可控性预验证
```

该阶段的目标不是训练 ML，而是判断设计空间本身是否支持姿态/转角控制。

### 5.2 Stage 0 的核心问题

| 问题 | 判断目的 |
|------|----------|
| 厚条是否能产生稳定可调的末端方向？ | 决定是否把 tip tangent 作为主目标 |
| 3×3 截面是否能产生明显扭转？ | 决定是否把 twist 作为主目标 |
| bending 和 twisting 是否严重耦合？ | 决定目标函数是否需要分阶段 |
| 手工规则设计是否有单调响应？ | 决定是否适合 sequential optimization |
| void/passive 是否会导致不可制造或不稳定响应？ | 决定材料约束 |

### 5.3 手工 demo 设计

先设计约 30 个规则 Abaqus case，不做随机大数据集。其中前 5-10 个与 Stage -1b canonical demo 合并，用于先验证建模设置。

| Demo | 设计思路 | 目的 |
|------|----------|------|
| Demo 1：纯 bending | 上下层 LCE 0°/90° 或 0°/45° 分层 | 验证 tip angle 可控 |
| Demo 2：纯 twisting | 左右侧 45°/135° 或对角象限 director 反向 | 验证 twist 可控 |
| Demo 3：bending + twisting | 上下分层 + 左右不对称 director | 验证形状和姿态是否可同时调 |
| Demo 4：passive constraint | 局部 passive 约束中性层或侧边 | 验证 passive 对角度放大/抑制作用 |
| Demo 5：void weakening | 局部 void 削弱刚度 | 验证 void 是否有效但不破坏连通性 |

### 5.4 需要记录的指标

每个 demo case 至少记录：

| 指标 | 说明 |
|------|------|
| tip position | 末端位置 |
| tip tangent | 末端方向 |
| tip angle | 与初始 x 方向夹角 |
| centerline curvature | 弯曲程度 |
| twist angle | 截面绕中线旋转角 |
| max displacement | 最大位移 |
| connectivity status | 是否断裂或无效 |
| qualitative shape class | bending / twisting / coupled / unstable |

### 5.5 通过标准

Stage 0 通过标准：

| 项目 | 最低标准 |
|------|----------|
| tip angle range | 至少覆盖 20-30° 以上可控范围 |
| twist angle variation | ≥5° 且明显大于数值噪声 |
| response continuity | 相近设计产生相近响应 |
| controllability | 不同材料分布能产生可区分姿态 |
| stability | 无大比例失稳、断裂、异常穿透 |

如果 twist 控制不通过，则将 Level 3 降级为后续探索，不进入第一版主线。第一版只做：

```text
centerline + tip orientation
```

如果 tip orientation 也不通过，则主线降级为：

```text
centerline shape control
```

### 5.6 Stage 0 输出文件

建议输出到：

```text
11_ML逆向设计/
  01_数据集设计/
    Stage0_姿态转角可控性验证.md
  05_结果汇总/
    stage0_demo_summary.csv
```

Stage 0 完成后再决定是否进入大规模 Abaqus 数据集生成。

---

## 6. 数据集设计

### 6.1 文件结构

建议数据集保存为：

```text
thick_bar_ml/
  data/
    dataset_500/
      designs.npy
      temperatures.npy
      centerlines.npy
      tangents.npy
      tip_positions.npy
      tip_tangents.npy
      twist.npy
      voxel_displacements.npy
      metadata.json
```

### 6.2 核心数组

| 文件 | shape | 说明 |
|------|-------|------|
| `designs.npy` | `(N, 30, 3, 3)` | 材料编码 |
| `temperatures.npy` | `(6,)` | 温度快照 |
| `centerlines.npy` | `(N, 6, 30, 3)` | 每个截面中线位置 |
| `tangents.npy` | `(N, 6, 30, 3)` | 每个截面切向量 |
| `tip_positions.npy` | `(N, 6, 3)` | 自由端位置 |
| `tip_tangents.npy` | `(N, 6, 3)` | 自由端方向 |
| `twist.npy` | `(N, 6, 30, 2)` | `sin(theta), cos(theta)` |
| `voxel_displacements.npy` | `(N, 6, 270, 3)` | 可选全场位移 |

### 6.3 材料编码

| 编码 | 含义 |
|------|------|
| 0 | void |
| 1 | passive |
| 2 | LCE 0° |
| 3 | LCE 45° |
| 4 | LCE 90° |
| 5 | LCE 135° |

### 6.4 标签提取

中线：

```text
r_i = mean(position of cross-section i)
```

切向量：

```text
t_i = normalize(r_{i+1} - r_{i-1})
```

截面姿态：

```text
R_i = Kabsch(initial cross-section points, deformed cross-section points)
```

扭转角：

```text
theta_twist_i = rotation of cross-section frame around tangent direction
```

训练中不直接使用角度 `theta`，而使用：

```text
[sin(theta), cos(theta)]
```

---

## 7. 样本量规划

不要预设 500 个样本足够。参考 Sun 2022、Sun 2024、Xu 2025，FE 样本量通常在数千到一万量级。

建议采用 learning curve 分阶段推进：

| 阶段 | Abaqus design 数 | 目的 |
|------|------------------|------|
| D0 | 100 | pipeline、标签提取、训练代码验证 |
| D1 | 500 | baseline forward model |
| D2 | 1000 | learning curve 初判 |
| D3 | 3000 | 第一版论文级模型 |
| D4 | 5000-7000 | 对标 Xu 2025 级别 |

每个设计包含 6 个温度快照：

```text
N designs × 6 temperatures
```

数据划分必须按 design split，而不是按 temperature sample split，避免同一设计泄漏到训练和测试。

---

## 8. Forward Model 设计

### 8.1 推荐基础模型

第一版基础模型采用：

```text
physics-aware cross-section BiLSTM
```

结构：

```text
30×3×3 voxel design
        ↓
physics-aware voxel encoding
        ↓
cross-section encoder
        ↓
2-layer BiLSTM
        ↓
multi-task decoder
        ↓
centerline + tangent + tip pose
```

### 8.2 输入编码

每个 voxel 的输入通道：

| 通道 | 说明 |
|------|------|
| material one-hot | 6 通道 |
| director_x | LCE director x 分量 |
| director_y | LCE director y 分量 |
| alpha_xx | 热应变先验 |
| alpha_yy | 热应变先验 |
| alpha_xy | off-axis 热剪切先验 |
| void mask | 空洞 |
| passive mask | passive |
| normalized x | 长度方向位置 |
| normalized temperature | 温度条件 |

输入形状：

```text
X: 30×3×3×C
```

### 8.3 截面编码器

每个 x 截面：

```text
3×3×C → token_i
```

建议：

```text
Flatten
Linear(3×3×C, 128)
GELU
LayerNorm
Linear(128, 128)
GELU
```

输出：

```text
tokens: 30×128
```

### 8.4 序列模型

第一版：

```text
2-layer BiLSTM
hidden size = 128
dropout = 0.1
```

第二版可比较：

```text
Transformer-lite
```

但在数据量较小时，BiLSTM 更稳，也更容易与 Sun/Xu 对比。

### 8.5 输出头

第一版输出：

| 输出 | shape |
|------|-------|
| centerline | `30×3` |
| tangent | `30×3` |
| tip_position | `3` |
| tip_tangent | `3` |

第二版增加：

| 输出 | shape |
|------|-------|
| twist | `30×2` |
| voxel displacement | `270×3` |

---

## 9. Loss 设计

总 loss：

```text
L = w_pos L_centerline
  + w_tan L_tangent
  + w_tip_pos L_tip_position
  + w_tip_tan L_tip_tangent
  + w_curv L_curvature
  + w_twist L_twist
```

第一版权重：

| loss | 权重 |
|------|------|
| `L_centerline` | 1.0 |
| `L_tangent` | 0.5 |
| `L_tip_position` | 2.0 |
| `L_tip_tangent` | 1.0 |
| `L_curvature` | 0.1 |
| `L_twist` | 第二版再加入 |

切向量和末端方向使用 cosine loss：

```text
L_tangent = mean(1 - dot(t_pred, t_true))
```

曲率辅助：

```text
curvature_i = r_{i+1} - 2r_i + r_{i-1}
```

---

## 10. 数据归一化

| 数据 | 归一化 |
|------|--------|
| 位移 | 除以 voxel size = 2 mm |
| 坐标 | 可转换为相对初始位置 |
| 温度 | `(T - 25) / 55` |
| tangent | 单位向量 |
| twist | `sin(theta), cos(theta)` |

评价时恢复物理单位，报告：

```text
RMSE/voxel_size
tip position error (mm)
tip angle error (degree)
```

---

## 11. 评价指标

Forward model：

| 指标 | 含义 |
|------|------|
| centerline RMSE/voxel_size | 主形状误差 |
| tip position error | 末端位置误差 |
| tip angle error | 末端方向误差 |
| tangent cosine error | 中线方向误差 |
| curvature RMSE | 曲率误差 |
| R² | 与 Xu/Sun 对齐 |
| inference time | 推理速度 |

强目标：

| 指标 | 强目标 |
|------|--------|
| centerline RMSE/voxel_size | < 3% |
| tip position error | < 0.5 mm |
| tip angle error | < 5° |
| inference time | < 10 ms/sample |

---

## 12. Baseline 与 Ablation

### 12.1 Forward model ablation

| 模型 | 目的 |
|------|------|
| MLP flatten | 最弱基线 |
| 3D CNN | 对比板类方法 |
| BiLSTM | 序列基线 |
| physics-aware BiLSTM | 主模型 |
| Transformer-lite | 数据量增加后的增强模型 |
| BiLSTM + low-fidelity features | 验证 voxel-FEM/Voxelyze 是否有帮助 |
| residual correction model | multi-fidelity 版本 |

### 12.2 低保真模型验证

低保真模型进入 ML 系统前必须验证：

| 实验 | 判断 |
|------|------|
| pure NN vs physics-feature NN | 物理编码是否有帮助 |
| pure NN vs low-fidelity feature NN | 低保真预测是否有帮助 |
| pure NN vs residual correction NN | residual 是否可学 |
| inverse search with/without pre-screening | 预筛选是否提高 top-K 成功率 |

没有提升的低保真特征应移出主路线。

---

## 13. 逆向设计方案

### 13.1 不采用直接 inverse NN

直接 inverse NN 面临 one-to-many 问题，不作为第一版主路线。

推荐：

```text
trained forward model + sequential genetic algorithm
```

### 13.2 Sequential Genetic Algorithm

沿长度方向滑动窗口优化：

```text
window size k = 2 或 3
每次优化 k×3×3 voxel
从固定端到自由端顺序推进
```

### 13.3 Fitness function

```text
Fitness = - [
  w_shape shape_error
  + w_tip_pos tip_position_error
  + w_tip_tan tip_orientation_error
  + w_twist twist_error
  + w_smooth material_smoothness_penalty
  + w_conn connectivity_penalty
]
```

### 13.4 Abaqus re-ranking

为了避免 surrogate 假解：

1. forward model 搜索 top 50；
2. low-fidelity 或规则筛选 top 10；
3. Abaqus 验证 top 5；
4. 选最终设计。

---

## 14. 与 Xu/Sun 的差异

| Xu/Sun 类工作 | 本项目 |
|---------------|--------|
| LCE strip / active composite beam | voxelized LCE thick bar |
| 主要中线形状匹配 | 中线 + 末端方向 + 截面姿态 |
| segment profile | 30×3×3 多材料 voxel field |
| LSTM/RNN | physics-aware cross-section BiLSTM |
| FE label | Abaqus label + optional low-fidelity features |
| sequential GA / SSO | pose-aware sequential GA |

核心创新句：

```text
This work extends ML-assisted LCE inverse design from centerline shape matching to pose-aware control, enabling simultaneous programming of 3D shape, tip orientation, and cross-sectional twist in voxelized LCE thick bars.
```

中文：

```text
本研究将 LCE 机器学习逆向设计从中线形状匹配扩展到位置-姿态协同控制，实现体素化 LCE 厚条的三维形状、末端方向和截面扭转协同编程。
```

---

## 15. 执行阶段

| 阶段 | 时间 | 任务 | 输出 |
|------|------|------|------|
| Stage -1a | 0.5-1 天 | 板模型 smoke test | 环境与参数未退化证明 |
| Stage -1b | 1-2 周 | 5-10 个 canonical 厚条 demo | 厚条建模、边界、输出提取验证 |
| Stage -1c | 3-7 天 | 网格/单元收敛 | 2×2×2 是否可作为生产网格 |
| Stage 0a | 1-2 周 | 补 20-25 个姿态/转角 demo | tip angle / twist range / controllability report |
| Stage 1 | 1-2 周 | D0 100-case pipeline debug | centerline/twist 数据与 baseline 可跑通 |
| Stage 2 | 2-3 周 | D1 500-case pilot + learning curve 起点 | baseline LSTM/BiLSTM |
| Stage 3 | 1-2 月 | D2/D3 scale up + active learning | 1000-3000 case 数据集与模型 |
| Stage 4 | 2-4 周 | sequential GA / MAP-Elites inverse design | 目标形状逆向设计结果 |
| Stage 5 | 2-3 周 | Abaqus 验证 top candidates | Abaqus validation report |
| Stage 6 | 后续 | 实验验证和论文图表 | final figures |

---

## 16. Obsidian 记录规则

后续默认记录到：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\
```

记录分类：

| 内容 | 目录 |
|------|------|
| 总计划、路线决策 | `00_总计划` |
| 数据集、标签、Abaqus pipeline | `01_数据集设计` |
| 模型结构、loss、训练设置 | `02_模型设计` |
| inverse design、GA、fitness | `03_逆向设计` |
| 每次训练和 ablation | `04_实验记录` |
| 汇总图表和最终结果 | `05_结果汇总` |
| 论文创新点和方法草稿 | `06_论文叙事` |

---

## 17. 下一步

下一步不是继续修 solver，也不是直接生成大规模 ML 数据集，而是先执行 Stage -1，确认 Abaqus 厚条模型本身可靠：

1. 重跑 1-2 个已验证板 case，确认 Abaqus 环境、参数文件和脚本未退化。
2. 跑 5-10 个 canonical 厚条 demo，必须包含全 LCE 45° 和 1-2 个极端设计。
3. 固定 centerline、Bishop frame、material frame、twist 的标签提取定义。
4. 用 3-5 个代表 case 做 1×1×1、2×2×2、3×3×3 网格/单元收敛。
5. Stage -1 通过后，再补 20-25 个 demo 形成 Stage 0a 姿态/转角可控性验证集。
6. Stage 0a 通过后，再进入 D0 100-case pipeline debug。

