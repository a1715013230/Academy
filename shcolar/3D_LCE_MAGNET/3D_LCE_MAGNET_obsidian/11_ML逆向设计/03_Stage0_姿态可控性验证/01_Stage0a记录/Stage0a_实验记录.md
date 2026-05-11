# Stage 0a 实验记录

## 当前状态

Stage 0a 30 个 demo 已完成。生产设置固定为 `6×4×4 C3D8H / voxel + left_clamped + NLGEOM=ON`。结果判断为 Go。

## 原始结果位置

| 类型 | 路径 |
|---|---|
| Stage 0a 原始 Abaqus 结果 | `D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/result/stage0a_demo_cases/` |
| Stage 0a 汇总 JSON | `D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/result/stage0a_demo_cases/summary/stage0a_summary.json` |
| case 指标 CSV | `D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/result/stage0a_demo_cases/summary/stage0a_case_metrics.csv` |
| 复核对比 CSV | `D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/result/stage0a_demo_cases/summary/stage0a_review_comparisons.csv` |
| 批处理脚本 | `D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/scripts/run_stage0a_batch.py` |

## P0 前置补验证记录

| 日期 | 任务 | 关键结果 | 输出路径 | 判断 |
|---|---|---|---|---|
| 2026-05-09 | P0-1 到 P0-6 | `6×4×4 C3D8H + left_clamped` 固定为 Stage 0a 生产设置；强弯曲未达 <1% anchor；C3D8I 未完成；label schema v1 已冻结 | `Stage0a_P0前置补验证总结.md` | Go |
| 2026-05-09 | coupled twist noise | case05 的 6×4×4/8×4×4 均完成；twist section RMSE 0.0171°，3σ=0.0514°；该值是 twist range 约 30° 的点估计 | `thick_bar/result/stage0a_preflight/comparisons/stage0a_case05_coupled_twist_noise_6x4x4_vs_8x4x4.json` | 通过 |
| 2026-05-09 | void smoke test | case27 的 6×4×4 完成；30 sections、30 valid twist | `thick_bar/result/stage0a_preflight/stage0a_case27_distributed_core_voids_6x4x4/` | 通过 |
| 2026-05-09 | label audit v2 | x 非单调在 bend-like deformation 中不再触发 review；已审计 case 均 pass | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/stage0a_p0_label_audit_v2.json` | 通过 |

## Stage 0a 批量运行记录

| 日期 | 任务 | 网格 | 边界 | 结果 | 判断 |
|---|---|---|---|---|---|
| 2026-05-09 | 30 个 demo 生产运行 | `6×4×4 C3D8H / voxel` | `left_clamped` | 29/30 完成，收敛率 96.7% | 通过 |
| 2026-05-09 | 计划内 `8×4×4` 复核 | `8×4×4 C3D8H / voxel` | `left_clamped` | 13 个完成复核；case24 因生产失败未复核 | 通过，保留复核限制 |

## 关键结果

| 指标 | 数值 | 判断 |
|---|---:|---|
| Abaqus 收敛率 | 96.7% | 通过 |
| tip angle range | 177.671° | 通过 |
| 最大 twist range | 225.809° | 通过 |
| 平均 Abaqus 时间 | 374.6 s/case | 可接受 |
| 最大 Abaqus 时间 | 579.5 s/case | 可接受 |
| 失败样本 | 1 个：`stage0a_case24_bend_twist_passive_edge` | 不阻断 |

## 失败样本记录

| case | 类别 | 现象 | 当前处理 |
|---|---|---|---|
| `stage0a_case24_bend_twist_passive_edge` | bend_twist | `6×4×4` 运行在 step time 约 0.936 后进入大量小增量，表现为非线性收敛困难；`.msg` 中 `DISP. CORRECTION TOO LARGE` 1218 次、`COMPATIBILITY ERRORS` 1677 次、`VOLUMETRIC` 1678 次、`NEGATIVE EIGENVALUE` 4 次、`EXCESSIVE DISTORTION` 0 次 | 作为失败样本保留；根因记录见 `Stage0a_case24失败根因记录.md`；Stage 0b/D0 前不直接扩大同类 passive-edge coupled 设计 |

## 复核结论

`8×4×4` 复核未改变 Stage 0a 的 Go/No-Go 判断。最大网格差异仍来自强弯曲 case02：`6×4×4 → 8×4×4` voxel RMSE 为 3.861%。除 case02 外，已完成复核样本的 voxel RMSE 均低于 0.642% voxel size。
