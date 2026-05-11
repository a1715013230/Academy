# Stage-1c 左端固支边界条件与网格验证记录

更新时间：2026-05-08

## 结论

生产厚条 Abaqus 模型的边界条件已经切换为左端完全固支（left-end fully clamped boundary condition）：固定 `x=0` 端面所有实体单元节点的 `U1/U2/U3`。实体单元没有转动自由度，因此这就是 Abaqus solid model 中的“完全固支”。

本轮在左端固支下补做了三类代表工况：bending、passive-core bending、twist。有效参考网格采用 `8×4×4`，候选生产网格采用 `6×4×4`。

最终判断：`6×4×4 C3D8H` 可以作为 Stage 0 / D0 / D1 的默认生产网格；`8×4×4 C3D8H` 作为抽样复核网格。依据是三类工况中 `6×4×4` 相对 `8×4×4` 的 voxel-center RMSE 最大为 `3.861% voxel size`，姿态级误差很小：最大 centerline tip error 为 `0.0690 mm`，最大 tangent tip angle error 为 `0.1347°`，最大 twist RMSE 为 `0.0275°`。

`6×5×5` 在左端固支下没有完成 Abaqus 分析，`.sta` 明确显示 `THE ANALYSIS HAS NOT BEEN COMPLETED`，因此它不是有效参考，不能用于误差判断。

## 已修改的边界条件入口

| 文件 | 修改内容 | 目的 |
|---|---|---|
| `FEM/bend_2material/benchmark_from_original.py` | 默认 `boundary_condition.type` 从 `bottom_3point` 改为 `left_clamped`，并已包含 `_set_left_clamped_BC()` | Abaqus 厚条 runner 默认使用悬臂梁式左端固支 |
| `thick_bar/scripts/run_thick_bar.py` | 默认边界条件为 `left_clamped` | 新的厚条生产运行入口使用左端固支 |
| `thick_bar/config/pilot_base.yml` | `boundary_condition.type = left_clamped` | YAML 驱动的 pilot / Stage 0 新任务默认使用左端固支 |
| `thick_bar/scripts/run_anisotropic_mesh_convergence.py` | 写入 runtime config 时使用 `left_clamped`；新增 `.sta` 完成状态检查 | Stage-1c 网格验证统一到目标边界条件，并防止不完整 ODB 被误判为有效 |

## 未修改的内容

历史 benchmark 脚本和历史 result JSON 中仍保留 `bottom_3point`。原因：这些文件定义了 Voxelyze/早期 Abaqus 对照的旧协议，直接改写会破坏历史结果可追溯性。后续 ML 厚条数据生成不应复用这些旧 runtime JSON。

## 网格运行状态

| Case | 工况 | Mesh per voxel | 节点数 | 单元数 | Abaqus 状态 | 耗时 |
|---|---|---:|---:|---:|---|---:|
| case02 | bend_top0_bot90 | `6×4×4` | 30,589 | 25,920 | 完成 | 650.793 s |
| case02 | bend_top0_bot90 | `6×5×5` | 46,336 | 40,500 | 未完成 | 1805.536 s |
| case02 | bend_top0_bot90 | `8×4×4` | 40,729 | 34,560 | 完成 | 1463.155 s |
| case03 | bend_passive_core | `6×4×4` | 30,589 | 25,920 | 完成 | 433.300 s |
| case03 | bend_passive_core | `8×4×4` | 40,729 | 34,560 | 完成 | 600.159 s |
| case04 | twist_45_135 | `6×4×4` | 30,589 | 25,920 | 完成 | 401.879 s |
| case04 | twist_45_135 | `8×4×4` | 40,729 | 34,560 | 完成 | 528.004 s |

说明：case02 的 `6×4×4` 摘要文件被后续 `--skip-abaqus` 重写过，表中保留原始运行耗时 `650.793 s`；原始 `.sta` 显示完成。

## 有效误差比较：`6×4×4` vs `8×4×4`

参考网格：`8×4×4`。voxel size = `2.0 mm`。

| Case | 工况 | Voxel RMSE (mm) | RMSE/voxel size | Centerline RMSE (mm) | Centerline tip error (mm) | Tip tangent error (deg) | Twist RMSE (deg) |
|---|---|---:|---:|---:|---:|---:|---:|
| case02 | bend_top0_bot90 | 0.077224 | 3.861% | 0.076944 | 0.069019 | 0.134704 | 0.000002 |
| case03 | bend_passive_core | 0.002836 | 0.142% | 0.002784 | 0.006323 | 0.024294 | 0.000000 |
| case04 | twist_45_135 | 0.001593 | 0.080% | 0.001074 | 0.001120 | 0.000000 | 0.027535 |

## 有效性判断

事实：三类代表工况中，`6×4×4` 和 `8×4×4` 都完成；`6×5×5` 在 case02 左端固支下未完成。

事实：`6×4×4` 的最大 voxel-center RMSE 出现在 case02 bending，为 `3.861% voxel size`。case03 和 case04 的 voxel-center RMSE 均低于 `0.15% voxel size`。

推断：左端固支比 `bottom_3point` 约束更强，会显著放大 bending 工况对网格的敏感性。case02 是当前网格收敛的控制工况；passive-core 和 twist 工况不是控制工况。

估计：对 ML 训练标签而言，最终使用的主要标签是 centerline、tip tangent、twist，而不是逐 voxel 位移场。按这些姿态级指标看，`6×4×4` 相对 `8×4×4` 的误差足够小，适合作为 Stage 0 / D0 / D1 默认生产网格。

## 网格参数冻结建议

| 用途 | 推荐网格 | 理由 |
|---|---|---|
| Stage 0 姿态可控性 demo | `6×4×4 C3D8H` | 速度与姿态误差平衡；三类工况均完成 |
| D0 pipeline debug | `6×4×4 C3D8H` | 需要稳定和可批量运行 |
| D1 pilot dataset | `6×4×4 C3D8H` | 当前证据足以支持 pilot 级数据生成 |
| 抽样复核 / 网格敏感性检查 | `8×4×4 C3D8H` | 作为更细参考，不建议全量生产 |
| 暂不推荐 | `6×5×5` | case02 左端固支未完成，收敛风险高 |

## 脚本修正

`run_anisotropic_mesh_convergence.py` 新增 `.sta` 完成状态检查：只有 `.sta` 包含 `THE ANALYSIS HAS COMPLETED SUCCESSFULLY` 时才提取 ODB 和计算标签。这样可以防止 Abaqus 留下不完整 ODB 时被误判为有效结果。

同时移除默认旧参考比较：现在只有显式传入 `--reference-csv` 时才计算 comparison。边界条件不同、求解设置不同的结果不能自动比较。

## 原始数据位置

| 内容 | 路径 |
|---|---|
| 左端固支原始结果 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/` |
| 汇总比较 JSON | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/left_clamped_6x4x4_vs_8x4x4_all_cases_with_labels.json` |
| 汇总比较 CSV | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/left_clamped_6x4x4_vs_8x4x4_all_cases_with_labels.csv` |
| 代码备份 | `thick_bar/result/stage_minus1_abaqus/code_backups/` |

## 下一步

1. Stage 0a 的 30 个 demo 使用 `6×4×4 C3D8H + left_clamped`。
2. 每 10 个 demo 抽 1 个用 `8×4×4` 复核姿态标签，监控 `6×4×4` 是否在极端设计上失效。
3. `6×5×5` 不进入生产路线，除非后续专门调整 Abaqus 增量控制或稳定化后重新验证。
