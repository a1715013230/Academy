# 给 Claude 的评审 Prompt：Demo 故事线与数据集生成策略审查

## 你的角色

你是一个严格的计算力学（computational mechanics）、Abaqus 建模、机器学习逆向设计（ML inverse design）和研究方案评审者。请不要迎合我的设想。你的任务是基于当前已有数据，审查后续 demo 应该怎么设置、数据集应该怎么生成、需要多少样本、用什么规则采样。

请严格区分：

- 事实：已有数据、脚本或文件明确支持。
- 推断：基于已有数据的合理判断。
- 估计：对样本量、计算成本、模型难度的经验估计。
- 需验证：目前证据不足，需要进一步实验确认。

不能凭空设定一个看起来很好的 demo。所有 demo 目标都必须能追溯到 Stage 0a 或 Stage 0b 的可达包络（reachable envelope）证据。

## 项目背景

项目目标是做 `30×3×3` voxel LCE 厚条的机器学习逆向设计。最终希望给定目标中心线、端部姿态或截面扭转，自动设计 voxel 材料分布，并用 Abaqus 复核候选设计。

当前主线已经固定为：

```text
Abaqus 高保真数据
→ forward surrogate
→ inverse design
→ Abaqus re-ranking
```

Voxelyze 和自研 voxel-FEM 暂时只作为历史对照、低保真预筛选或诊断工具，不作为主训练标签来源。

## 当前有效工程设置

| 项目 | 当前设置 |
|---|---|
| 几何 | `30×3×3` voxel thick bar |
| voxel size | `2 mm` |
| 总尺寸 | `60×6×6 mm` |
| 求解器 | Abaqus/Standard |
| 单元 | `C3D8H` |
| 生产网格 | `6×4×4 elements / voxel` |
| 复核网格 | `8×4×4 elements / voxel` |
| 边界条件 | `left_clamped`，左端 `x=0` 面完全固支 |
| 非线性 | `NLGEOM=ON` |
| 温度路径 | `25→80 °C` |
| 当前阶段 | Stage 0b 已启动，已完成 5 个 smoke test |

注意：当前结论不是“网格已完全收敛”，而是“`6×4×4 C3D8H` 通过 Stage 0a/Stage 0b 工程筛选，适合作为当前生产设置”。`10×4×4` 是 reachable anchor，不是 converged reference。

## 已有关键证据

### Stage 0a 总体结果

| 指标 | 结果 |
|---|---:|
| case 数 | 30 |
| 完成数 | 29 |
| 收敛率 | `96.67%` |
| 最大 tip angle | `177.67°` |
| 最大 twist range | `225.81°` |
| coupled-regime twist label noise | `3σ = 0.0514°`，来自一个 twist range 约 `30°` 的 bend-twist case |
| Stage 0a 结论 | Go Stage 0b |

### Stage 0a 中支持姿态与扭转的样本

| Case | 类型 | tip angle | twist range | 说明 |
|---|---|---:|---:|---|
| case02 bend_top0_bot90 | bending | `177.04°` | `~0°` | 强弯曲 |
| case04 twist_45_135 | twist | `0°` | `223.93°` | 强扭转，中心线基本直 |
| case05 bend_twist_coupled | bend_twist | `141.05°` | `30.36°` | 弯扭耦合 |
| case08 graded_orientation | twist / bend | `120.74°` | `51.10°` | 弯曲 + 扭转 |
| case10 void_twist | void_twist | `0°` | `225.81°` | void-assisted twist |
| case23 twist_no_passive_core | twist | `0°` | `180.37°` | 无 passive 也能强扭转 |
| case25 twist_then_bend | bend_twist | `112.00°` | `115.61°` | 串联弯扭 |
| case26 bend_then_twist | bend_twist | `119.40°` | `112.06°` | 串联弯扭 |
| case28 alternating_side_notches | void_twist | `4.40°` | `191.16°` | void + twist |
| case30 passive_rich_active_path | extreme | `1.67°` | `12.54°` | passive-rich 小响应 |

### Stage 0b smoke test 当前结果

| Case | source | family | tip angle | twist range | 说明 |
|---|---|---|---:|---:|---|
| S0B-002 | rule_scan | bending | `177.04°` | `~0°` | 强弯曲 |
| S0B-031 | LHS | bend_twist | `33.96°` | `24.69°` | 随机分层弯扭 |
| S0B-061 | local perturbation | bending | `158.80°` | `24.81°` | 局部扰动后仍强响应 |
| S0B-078 | boundary extreme | twist | `0°` | `68.46°` | 无 passive 强扭转 |
| S0B-091 | risk probe | bend_twist | `77.34°` | `106.55°` | passive-edge coupled 风险探针已跑通 |

## 当前已提出但尚未冻结的 demo 思路

我希望最终 demo 有一定故事性，不只是简单 U-shape / S-shape 拟合。当前候选 demo 包括：

1. **定向对准 / tip pose control**  
   加热后端部到达某个目标点附近，并且 tip tangent 指向指定方向。

2. **同端点不同截面朝向 / twist encoding**  
   两个设计具有相近 centerline、相近 tip position、相近 tip tangent，但截面 twist 明显不同，用来证明不是只控制形状，还能控制末端截面姿态。

3. **绕障碍物 / obstacle-aware shape morphing**  
   centerline 避开一个虚拟 obstacle zone，同时末端到达目标区域。

4. **弯扭耦合姿态控制 / coupled pose control**  
   同时控制 centerline、tip position、tip tangent 和 twist，是最强但风险最高的 demo。

请注意：其中 `obstacle-aware` 目前证据最弱，因为已有 summary 主要支持 tip 和 twist，可完整验证 obstacle clearance 的 centerline 分析尚未完成。

## 当前 Stage 0b 数据集计划

Stage 0b 已生成 100 个 demo 设计，用于量化可控包络，不直接作为最终训练集。

| 来源 | 数量 | 目的 |
|---|---:|---|
| 规则扫描 rule_scan | 30 | 可解释物理模式 |
| LHS / 分层随机 | 30 | 覆盖设计空间 |
| 局部扰动 local_perturbation | 15 | 检查局部连续性 |
| 边界极端 boundary_extreme | 15 | 找可达边界 |
| 风险探针 risk_probe | 10 | 检查 passive / void / high contrast 风险 |

Stage 0b 当前 smoke test 已通过，后续计划全量运行 100 个样本，再做可控包络分析。

## 后续数据集阶段初步设想

| 阶段 | 初步规模 | 当前理解 |
|---|---:|---|
| Stage 0b | 100 | 可控包络，不作为最终训练集主数据 |
| D0 | 100 | pipeline debug，验证 ODB → label → dataset → train |
| D1 | 500 | forward surrogate pilot |
| D2 | 1500 | active learning 后的扩展集 |
| D3 | 3000+ | 视 learning curve 决定是否继续 |

当前担忧：

- 纯随机样本可能浪费，因为设计空间极大。
- 只靠规则样本可能导致 surrogate 泛化弱。
- demo 目标附近需要局部扰动样本，否则 inverse design 找不到可行邻域。
- passive-edge + strong bend-twist 可能触发 C3D8H u-p 失败模式，需要控制比例。
- void 样本可增强故事性，但也会带来收敛风险。

## 希望你重点评审的问题

### 1. Demo 是否真的可达

请基于已有 Stage 0a / Stage 0b smoke 结果判断：

- `tip pose control` 是否已经有足够证据支持。
- `twist encoding` 是否可以作为主创新 demo。
- `obstacle-aware demo` 是否目前证据不足。
- `coupled pose control` 是否适合作为最终强 demo，还是应该作为扩展结果。

请明确哪些 demo 是：

- 已被现有数据支持。
- Stage 0b 全量后可判断。
- 目前证据不足，不应承诺。

### 2. Demo 应该如何设置才有故事性

请不要泛泛说“做 U shape / S shape”。请从任务出发设计 demo，例如：

- 对准目标。
- 绕开障碍。
- 同一路径但末端截面朝向不同。
- 多目标 pose map。
- 功能性 soft pointer / thermal actuator。

请给出 3-5 个具体 demo proposal，每个包含：

| 字段 | 要求 |
|---|---|
| demo 名称 | 简洁明确 |
| 任务故事 | 它模拟什么功能 |
| 输入目标 | centerline / tip position / tip tangent / twist / obstacle |
| 评价指标 | 用哪些误差或成功率评价 |
| 所需数据支持 | Stage 0b 后需要验证什么 |
| 风险 | 哪些物理或 ML 风险 |
| 是否推荐作为主 demo | 是 / 否 / 条件推荐 |

### 3. 最终训练集应该如何生成

请给出 D1 / D2 / D3 的数据生成规则，不要只给总数。

请评审以下采样类型的比例是否合理：

- 规则参数扫描。
- LHS / 分层随机。
- demo 目标附近局部扰动。
- active learning query。
- 边界极端样本。
- 失败/风险探针。

请回答：

- D1 500 是否够判断 forward surrogate 是否可行。
- D2 1500 是否够进入 inverse design 初版。
- D3 3000 是否偏少。
- 是否应该先做 `low-dimensional parametrized design family`，而不是直接全 voxel 随机。
- Stage 0b 的 100 个样本应该如何复用进 D0 / D1。

### 4. 数据集需要覆盖哪些输出任务

当前 label 包括：

- centerline
- tip position
- tip tangent
- material-frame twist
- pure twist = material frame 相对 Bishop frame 的 twist

请判断 forward surrogate 的主输出应该是什么：

- 只预测 centerline + twist。
- 同时预测 tip position / tip tangent。
- 把 tip 量作为派生指标，不作为主输出。
- 是否需要预测全 voxel displacement。

请明确推荐的模型输出和 loss 设计。

### 5. 数据集样本数量与批次

请给出一个可执行的样本量路线：

| 阶段 | 样本数 | 生成规则 | 通过标准 | 失败后怎么调整 |
|---|---:|---|---|---|
| D0 | ? | ? | ? | ? |
| D1 | ? | ? | ? | ? |
| D2 | ? | ? | ? | ? |
| D3 | ? | ? | ? | ? |

需要考虑：

- Abaqus 单样本约数分钟级，500 样本可承受，3000 样本需要并行或 active learning。
- 训练目标不是单纯拟合 Stage 0b，而是支持 inverse design。
- 最终候选要用 Abaqus re-ranking。

### 6. inverse design 路线

请基于 demo 设计反推 inverse design 方法：

- 第一版应该用 GA、MAP-Elites、Bayesian Optimization 还是组合？
- 是否需要 direct inverse neural network 作为 baseline 或 seed generator？
- Abaqus re-ranking 应该复核 top 5、top 10 还是 top 20？
- 如何避免 surrogate 排序错误？
- 是否需要报告 Kendall-τ / Spearman rank correlation，而不只是 RMSE？

### 7. 当前 Stage 0b 后应该做什么分析

Stage 0b 全量完成后，请给出必须生成的分析图和表：

- tip position 可达云图。
- tip angle vs twist range。
- centerline family 聚类。
- twist encoding pair search。
- obstacle clearance feasibility scan。
- failure family analysis。
- 8×4×4 review RMSE 分布。

请明确哪些图可以直接成为论文 figure，哪些只是内部决策图。

## 输出要求

请按以下结构输出：

1. 总体判断：哪些 demo 可以承诺，哪些不能承诺。
2. 推荐的 3-5 个最终 demo，按优先级排序。
3. 每个 demo 的任务定义、评价指标和数据支持要求。
4. D0/D1/D2/D3 数据集生成策略和样本量建议。
5. 数据分布比例建议。
6. forward surrogate 输出和 loss 设计建议。
7. inverse design 方法建议。
8. Stage 0b 全量后必须做的分析。
9. 当前方案最大风险。
10. 最终建议：下一步应该先跑什么、分析什么、冻结什么。

请明确区分事实、推断、估计、需验证。不能确定的内容请直接写“无确切信息”或“需验证”。

