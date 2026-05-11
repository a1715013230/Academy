# 给 Claude 的评审 Prompt：Stage 0a 前置方案与项目推进设计审查

## 你的角色

你是一个严格的计算力学（computational mechanics）、Abaqus 建模、机器学习逆向设计（ML inverse design）和研究项目管理评审者。请不要迎合我的设想。你的任务是审查当前 3D_LCE_MAGNET 厚条 ML 逆向设计项目的下一步是否合理，指出技术漏洞、逻辑漏洞、缺失验证和可能导致返工的风险。

请严格区分：

- 事实：已有数据或文件明确支持。
- 推断：基于现有结果的合理判断。
- 估计：时间、算力、样本量等经验估计。
- 需验证：目前没有充分证据，必须通过实验或代码检查确认。

## 项目背景

项目目标是做 `30×3×3` voxel LCE 厚条的机器学习逆向设计。最终希望给定目标中心线、端部姿态或截面扭转，自动设计 voxel 材料分布，并用 Abaqus 复核候选设计。

当前主线已经从“自研 solver 或 Voxelyze 替代 Abaqus”调整为：

Abaqus 高保真数据 + 前向代理模型（forward surrogate）+ 逆向设计（inverse design）+ Abaqus 复核排序（re-ranking）。

Voxelyze 和自研 voxel-FEM 暂时只作为历史对照、低保真预筛选或诊断工具，不作为主训练标签来源。

## 当前有效工程设置

| 项目 | 当前设置 |
|---|---|
| 几何 | `30×3×3` voxel thick bar |
| voxel size | `2 mm` |
| 总尺寸 | `60×6×6 mm` |
| 求解器 | Abaqus/Standard |
| 单元 | `C3D8H` |
| 当前生产网格 | `6×4×4 elements / voxel` |
| 当前复核网格 | `8×4×4 elements / voxel` |
| 边界条件 | `left_clamped`，左端 `x=0` 面完全固支 |
| 非线性 | `NLGEOM=ON` |
| 温度路径 | `25→80 °C` |
| 当前阶段 | Stage 0a 前置，准备跑 30 个 demo 姿态可控性验证 |

## Stage -1 当前结论

Stage -1 的目标是验证 Abaqus 模型、边界和网格设置。当前判断是 Stage -1 基本完成，可以进入 Stage 0a。

已有网格复核结果：

| Case | `6×4×4` vs `8×4×4` voxel RMSE | voxel RMSE / voxel size | 结论 |
|---|---:|---:|---|
| case02 bend_top0_bot90 | 0.077224 mm | 3.861% | 强弯曲 case 有可见差异，Stage 0a 继续抽样复核 |
| case03 bend_passive_core | 0.002836 mm | 0.142% | 差异很小 |
| case04 twist_45_135 | 0.001593 mm | 0.080% | 差异很小 |

`6×5×5` 在 case02 中未完成，因此不推荐作为当前生产网格。

当前推断：`6×4×4 C3D8H + left_clamped` 是精度、稳定性和计算成本之间最合理的生产设置；`8×4×4` 用于抽样复核。

## 已废弃或降级路线

| 路线 | 当前状态 | 原因 |
|---|---|---|
| Voxelyze 主数据生成 | 废弃 | 45° director 和复杂形变误差不可接受 |
| 自研 voxel-FEM 主替代 Abaqus | 暂停 | off-axis 热膨胀、C3D8H 行为、大变形本构难以稳定对齐 |
| `bottom_3point` 边界结论 | 废弃 | 当前目标是悬臂厚条，必须使用左端固支 |
| `6×5×5` 网格 | 不推荐 | case02 未完成，成本高且稳定性不足 |

## 计划中的 Stage 0a

Stage 0a 目标：用 30 个规则 demo 判断厚条是否具备足够的中心线、端部姿态和截面扭转可控性。未通过 Stage 0a 时，不进入 D0/D1/D3 数据集生成。

固定设置：

| 项目 | 设置 |
|---|---|
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | 每 10 个 demo 抽 1 个 `8×4×4 C3D8H / voxel` |
| 边界 | `left_clamped` |
| 温度 | `25→80 °C` |
| 输出 | centerline、tip tangent、material frame twist、收敛状态、运行时间 |

30 个 demo 初步分布：

| 类别 | 数量 | 目的 |
|---|---:|---|
| 纯 bending | 6 | 验证基本弯曲能力 |
| 纯 twisting | 6 | 验证扭转是否物理可控 |
| bending + twisting | 6 | 验证耦合姿态控制 |
| passive 约束 | 6 | 验证 passive 对姿态调节的作用 |
| void 扰动 | 6 | 验证 void 对响应和收敛的影响 |

通过标准：

| 指标 | 标准 |
|---|---|
| Abaqus 收敛率 | ≥ 90% |
| tip angle range | ≥ 20° |
| twist variation | ≥ 5° 且高于标签噪声 |
| 复核一致性 | 抽样 `8×4×4` 不改变定性结论 |
| 响应可解释性 | 相似设计不应产生完全随机的姿态跳变 |

## 后续分阶段计划

| 阶段 | 目标 |
|---|---|
| Stage 0a | 30 个 demo，Go/No-Go |
| Stage 0b | 70-100 个 demo，量化可控包络 |
| D0 | 100 样本 pipeline debug |
| D1 | 500 样本 forward model pilot |
| D2/D3 | 1500-3000+ 样本扩展与 learning curve |
| Inverse Design | surrogate + GA/MAP-Elites/BO + Abaqus re-ranking |

每次实验后必须更新 Obsidian 中的实验记录、当前状态页和阶段总结，不把大型 `.odb/.cae/.npy` 放入 Obsidian。

## 请你重点评审的问题

### 1. 当前下一步是否合理

请判断：从 Stage -1 进入 Stage 0a 是否合理？是否还缺少必须补做的 Abaqus 鲁棒性验证？

重点检查：

- `6×4×4 C3D8H + left_clamped` 是否可以作为 Stage 0a 生产设置。
- 每 10 个 demo 抽 1 个 `8×4×4` 复核是否足够。
- `6×4×4` 在强弯曲 case 中 3.861% voxel RMSE 是否会影响 Stage 0a 结论。
- 是否必须继续测试 `8×5×5`、`10×4×4` 或更高网格。

### 2. Stage 0a 的 demo 设计是否足够

请审查 30 个 demo 的类别和数量分配是否能判断：

- tip angle 是否可控。
- twist 是否可控。
- passive/void 是否会造成不可控失稳。
- 材料分布响应是否连续、可学习。

请指出是否需要增加、删除或重排 demo 类别。

### 3. 通过标准是否合理

请审查以下标准是否过松或过严：

- Abaqus 收敛率 ≥ 90%。
- tip angle range ≥ 20°。
- twist variation ≥ 5° 且高于标签噪声。
- 抽样 `8×4×4` 不改变定性结论。

请给出建议的标准和理由。

### 4. 标签定义是否有隐藏风险

计划输出 centerline、tip tangent、material frame twist。请审查：

- centerline 提取是否足以表征厚条形状。
- twist 应该用 material frame、Bishop frame 还是两者差值。
- 是否需要在 Stage 0a 前先冻结标签提取协议。
- 是否应该先写专门的 label extraction test。

### 5. 数据集与 ML 路线是否有问题

请审查后续 D0/D1/D3 的顺序：

- D0 100 样本 pipeline debug 是否必要。
- D1 500 样本是否足以判断 forward surrogate 是否可行。
- D2/D3 1500-3000+ 是否偏少。
- 是否必须加入 active learning。
- 数据分布应该如何生成：规则样本、分层随机、局部扰动、极端设计各占多少。

### 6. inverse design 路线是否合理

当前设想为 forward surrogate + GA/MAP-Elites/BO + Abaqus re-ranking。请审查：

- 是否不应训练直接 inverse neural network。
- GA、MAP-Elites、Bayesian optimization 哪个更适合作为第一版。
- Abaqus re-ranking 应该复核 top 5、top 10 还是更多。
- 如何避免 surrogate 排序错误导致错误结论。

### 7. 项目管理体系是否足够

当前已经建立：

- `项目总路线图.md`
- `当前状态与下一步.md`
- `阶段决策门与验收标准.md`
- 阶段计划、实验记录模板、阶段总结模板

请审查这种 SOP 是否足以避免后续记录混乱。请指出还缺什么文件或规则。

## 输出要求

请按以下结构输出，不要泛泛而谈：

1. 总体判断：当前方案是否可以进入 Stage 0a。
2. 必须立即修正的问题。
3. 可以边做边验证的问题。
4. Stage 0a demo 设计修改建议。
5. 网格与边界设置判断。
6. 标签提取与数据结构风险。
7. 数据集生成策略建议。
8. inverse design 路线建议。
9. 项目管理 SOP 评价。
10. 最终 Go/No-Go 结论。

请明确区分事实、推断、估计、需验证。不能确定的内容请直接写“无确切信息”或“需验证”。
