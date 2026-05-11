# Stage 0b 执行计划

## 结论

Stage 0b 可以启动。生产设置固定为 `6×4×4 C3D8H / voxel + left_clamped + NLGEOM=ON`，复核设置为 `8×4×4 C3D8H / voxel`。`6×4×4` 只能写作“通过 Stage 0a 工程筛选”，不能写作“网格已收敛”。

## 阶段目标

Stage 0b 的目标是量化 `30×3×3` LCE 厚条的可控包络，输出 `(tip angle, twist range)` 的可达区域，并为 D0 pipeline debug 提供结构完整、标签有效、类别覆盖合理的候选样本。

## 固定设置

| 项目 | 设置 |
|---|---|
| 几何 | `30×3×3` voxel thick bar |
| voxel size | `2 mm` |
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| 少量 anchor | `10×4×4 C3D8H / voxel`，只用于 reachable anchor，不作真值 |
| 边界条件 | `left_clamped`，左端面完全固支 |
| 非线性 | `NLGEOM=ON` |
| 标签协议 | `label_schema_v1` |
| 原始结果目录 | `thick_bar/result/stage0b_demo_cases/` |

## 输入依据

| 输入 | 当前结论 |
|---|---|
| Stage 0a | 29/30 收敛，tip angle range `177.671°`，最大 twist range `225.809°`，Go |
| case05 coupled noise | coupled-regime 3σ twist noise 为 `0.0514°`，仅作为 twist range 约 `30°` 时的点估计 |
| case24 失败档案 | passive-edge + 强 bend-twist coupled 是高风险 design family |
| `8×4×4` 复核 | 未改变 Stage 0a Go/No-Go，但 case02 强弯曲仍有 `3.861%` voxel RMSE |

## 采样规模与分布

目标样本数：`100` 个 demo。最小可接受样本数：`70` 个 demo。

| 来源 | 数量 | 目的 |
|---|---:|---|
| 规则参数扫描 | 30 | 覆盖 bending、twisting、bend-twist 的可解释主族 |
| 分层随机 / Latin Hypercube | 30 | 扩展低维参数空间，避免只学规则样本 |
| Stage 0a 高响应样本局部扰动 | 15 | 估计局部平滑性和标签噪声 |
| 边界/极端设计 | 15 | 探索最大 tip angle、最大 twist、passive-rich、void-twist 边界 |
| 失败/风险探针 | 10 | 控制性测试 passive-edge、void、high contrast director 等高风险区域 |

## 高风险采样约束

| 约束 | 阈值 | 原因 |
|---|---:|---|
| passive-edge + 强 bend-twist coupled | `≤10%`，即 100 样本中最多 10 个 | case24 已显示该 design family 有 u-p 慢推进风险 |
| passive fraction `>0.6` 且预期 twist range `>50°` | `≤5%` | passive-rich 样本在复核中误差偏高，且可能加重 hybrid solid 条件数问题 |
| void fraction | 常规样本 `≤15%`，风险探针可单独放宽 | void 可能引入局部应变集中和不连续结构 |
| 同一 design family 连续失败 | 连续 3 个失败即暂停 | 防止 Stage 0b 在系统性失败区域继续消耗算力 |
| 累计失败率 | 超过 `10%` 即暂停 Stage 0b 后续采样，先复盘失败样本分布 | 与 Stage 0a 收敛率标准保持一致 |

## 复核策略

| 样本类型 | 复核要求 |
|---|---|
| 常规样本 | 至少每 10 个抽 1 个 `8×4×4` |
| 强弯曲、强扭转、void-twist、Go/No-Go 临界样本 | 优先 `8×4×4` 复核 |
| 出现新最大 tip angle 或新最大 twist 的样本 | 必须 `8×4×4` 复核 |
| case24 同族样本 | 至少 1 个完成 `8×4×4` 或记录失败原因 |
| `10×4×4` | 仅用于 1-2 个关键 anchor，不进入常规复核 |

## 失败分类规则

| 失败模式 | `.msg/.sta` signature | 处理 |
|---|---|---|
| Newton 发散 | `TOO MANY ATTEMPTS` + 大量 negative eigenvalue | 记录为 Newton 发散，优先检查 load stepping |
| u-p 慢推进 | `COMPATIBILITY ERRORS` + `DISP. CORRECTION TOO LARGE`，step time 停在 `0.9+` | 记录为 C3D8H u-p coupling / volumetric compatibility 风险 |
| 单元畸变 | `EXCESSIVE DISTORTION` | 记录为几何/单元畸变，检查设计局部连续性 |
| 资源中断 | wall time、内存或手动终止 | 单独标记，不和物理/数值失败混合统计 |

## 输出文件

| 输出 | 位置 |
|---|---|
| 原始 Abaqus 结果 | `thick_bar/result/stage0b_demo_cases/` |
| 机器可读汇总 | `thick_bar/result/stage0b_demo_cases/summary/stage0b_summary.json` |
| case 指标表 | `thick_bar/result/stage0b_demo_cases/summary/stage0b_case_metrics.csv` |
| 复核对比表 | `thick_bar/result/stage0b_demo_cases/summary/stage0b_review_comparisons.csv` |
| 人类可读实验记录 | `Stage0b_实验记录.md` |
| 阶段总结 | `Stage0b_阶段总结.md` |

## 通过标准

| 指标 | 标准 |
|---|---|
| Abaqus 收敛率 | `≥90%` |
| 标签有效性 | 完成样本均满足 `30 sections / 30 valid twist`，异常样本单独归档 |
| 可控包络 | 覆盖 bending、twisting、bend-twist 三类有效区域 |
| 复核一致性 | `8×4×4` 不改变可控包络定性边界 |
| 失败档案 | 所有失败样本记录 `.sta/.msg` 关键原因 |
| D0 可用性 | 能筛出 100 个结构完整、标签有效、类别覆盖合理的样本或明确缺口 |

## 下一阶段接口

Stage 0b 完成后，进入 D0 pipeline debug。D0 优先复用 Stage 0a 的 30 个完成样本和 Stage 0b 中稳定完成的样本，先跑通 Abaqus ODB 到 label、dataset、forward model 训练、验证指标的完整链路。
