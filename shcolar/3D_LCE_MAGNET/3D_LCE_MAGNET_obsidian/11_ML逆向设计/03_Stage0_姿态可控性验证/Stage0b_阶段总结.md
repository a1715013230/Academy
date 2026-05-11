# Stage 0b 阶段总结

> 2026-05-10 更新：Stage 0b production 与 review 已在远端 Abaqus 服务器完成。结论基于 `thick_bar/result/stage0b_demo_cases/summary/remote_20260510/` 中同步的 JSON/CSV。

## 阶段目标

量化 `30×3×3` LCE 厚条在 `6×4×4 C3D8H / voxel + left_clamped` 设置下的可控包络，判断是否可以进入 D0 pipeline debug 和 D1 forward model pilot。

## 固定输入

| 项目 | 内容 |
|---|---|
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| 标签协议 | `label_schema_v1` |
| 原始结果目录 | `thick_bar/result/stage0b_demo_cases/` |
| 执行计划 | `Stage0b_执行计划.md` |

## 关键结果表

| 指标 | 结果 | 标准 | 判断 |
|---|---:|---:|---|
| Abaqus 收敛率 | `99/100 = 99%` | `≥90%` | 通过 |
| 有效标签样本数 | `99` production completed | 足够支撑 D0 | 通过 |
| 最大 tip angle range | `179.523°` | 记录 | 通过 |
| 最大 twist range | `223.931°` | 记录 | 通过 |
| `8×4×4` 复核一致性 | `28/30` comparison 完成；完成项 tip/twist 差异小 | 不改变可控包络定性边界 | 通过，保留限制 |
| 失败样本分类完整性 | production 1 个失败，review 2 个失败，均已归档 | 所有失败样本均归档 | 通过 |

## 可控包络结论

事实：Stage 0b production 最大 tip angle range 为 `179.523°`，最大 twist range 为 `223.931°`，说明当前 100 个设计覆盖了强弯曲、强扭转和 bend-twist coupled 响应。

| 类型 | 结论 |
|---|---|
| bending 主导区域 | 通过；强弯曲样本可产生接近 180° 的 tip tangent 变化 |
| twisting 主导区域 | 通过；最大 twist range 约 224° |
| bend-twist coupled 区域 | 通过；strong twist and bending 样本未出现 production 失败 |
| passive-rich 区域 | 有限制；`S0B-056` production 失败，需作为 solver 风险样本 |
| void 相关区域 | production 总体可用；review 完成项未显示定性反转 |

## Go/No-Go 判断

Go。

事实依据：production 收敛率 `99%` 高于 `90%` 门槛；完成的 `28/30` 个 review comparison 中，tip position error mean `0.039578 mm`、max `0.313234 mm`，tip tangent angle error mean `0.073976°`、max `0.493699°`，twist section RMSE mean `0.032993°`、max `0.249270°`。

限制：`S0B-056` production、`S0B-003 8×4×4 review`、`S0B-061 8×4×4 review` 均为 Abaqus/Standard 收敛失败，signature 为 compatibility errors、negative eigenvalues、`TOO MANY ATTEMPTS MADE FOR THIS INCREMENT`。这些失败不是 license、内存或 timeout 问题。

## 2026-05-11 Demo 判定补充

本节基于本地同步后的轻量 summary 文件重新分析：

```text
thick_bar/result/stage0b_demo_cases/summary/stage0b_summary.json
thick_bar/result/stage0b_demo_cases/summary/stage0b_case_metrics.csv
thick_bar/result/stage0b_demo_cases/summary/stage0b_review_comparisons.csv
```

分析输出：

```text
thick_bar/result/stage0b_demo_cases/analysis/stage0b_analysis_summary.json
thick_bar/result/stage0b_demo_cases/analysis/stage0b_demo_decision_table.csv
thick_bar/result/stage0b_demo_cases/analysis/twist_encoding_pairs.csv
thick_bar/result/stage0b_demo_cases/analysis/stage0b_tip_position_cloud.png
thick_bar/result/stage0b_demo_cases/analysis/stage0b_tip_angle_vs_twist.png
thick_bar/result/stage0b_demo_cases/analysis/stage0b_family_response_map.png
```

### Demo 判定表

| Demo | 判定 | 事实依据 | 限制 |
|---|---|---|---|
| Demo 1: tip pose control | Go | Stage 0b production `99/100` 完成；tip angle range `179.523°` | 只证明 Abaqus 可达域，不证明 ML inverse design 成功率 |
| Demo 2: twist encoding | Conditional Go | max twist range `223.931°`；基于 tip pose 的 twist pair 候选 `20` 对 | 当前 pair search 只用 tip position、tip tangent angle 和 twist range；centerline 相似性需逐截面 label 验证 |
| Demo 3: coupled pose control | Conditional Go | tip angle `>=20°` 且 twist `>=45°` 的 completed 样本 `30` 个 | 三约束可行域可能较窄，需要后续 surrogate + Abaqus re-ranking 验证 |
| Demo 4: multi-target pose map | Conditional Go | Stage 0b 显示 tip/twist 分布较宽 | 需要 forward surrogate 后才能判断多目标搜索可靠性 |
| Demo 5: obstacle-aware shape morphing | No-Go | 当前 summary 缺少 centerline 中间路径 clearance 和 obstacle 指标 | 不能凭 tip pose 证明 obstacle-aware shape control |

### Twist encoding 初步 pair 结果

当前只做 tip-pose-based pair search，尚未验证 centerline 全路径相似性。前 3 个候选：

| Case A | Case B | tip distance mm | tangent diff deg | twist diff deg | 状态 |
|---|---|---:|---:|---:|---|
| `S0B-008` | `S0B-081` | `1.808` | `1.673` | `222.544` | centerline 需验证 |
| `S0B-009` | `S0B-081` | `1.808` | `1.673` | `222.544` | centerline 需验证 |
| `S0B-065` | `S0B-081` | `1.371` | `3.530` | `214.573` | centerline 需验证 |

### Review 复核补充

| 指标 | 数值 |
|---|---:|
| review attempted | `30` |
| review completed | `28` |
| review failed | `2` |
| mean voxel RMSE / voxel size | `1.088%` |
| max voxel RMSE / voxel size | `8.459%` |
| max voxel RMSE case | `S0B-050 lhs_20_void` |
| max tip position error | `0.313 mm` |
| max tip tangent angle error | `0.494°` |
| max twist section RMSE | `0.249°` |

推断：`S0B-050` 的 voxel-level 差异较大，但 tip/twist 指标误差仍小，因此不改变 Stage 0b 的 demo 可达域定性结论。该样本需要在后续数据质量分析中标记为 review 高误差样本。

## 对 D0/D1 的输入

| 输出 | 用途 |
|---|---|
| `99` 个稳定完成 production 样本 | D0 pipeline debug 初始样本池 |
| 高响应样本清单 | 后续 inverse design benchmark 候选 |
| `S0B-056` production 失败样本 | D1 采样 mask 和 solver 风险档案 |
| `S0B-003`、`S0B-061` review 失败样本 | 强弯曲 review 风险档案 |
| 28 个 review comparison 误差统计 | 数据标签可信度说明 |

## 是否修改总路线

事实：Stage 0b 未触发修改总路线条件。当前主路线保持：Abaqus 高保真数据 + forward surrogate + inverse design + Abaqus re-ranking。

推断：下一步可以进入 D0 pipeline debug 和 D1 forward model pilot，但需要把已失败样本纳入 solver risk mask。
