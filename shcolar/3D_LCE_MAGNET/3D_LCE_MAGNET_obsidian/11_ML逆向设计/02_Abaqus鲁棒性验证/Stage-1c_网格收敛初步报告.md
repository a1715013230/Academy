# Stage -1c 网格收敛初步报告

## 结论

事实：在 3 个代表性厚条 case 上，`2×2×2` 子单元网格相对当前 `3×3×3` C3D8H 基准的 voxel-center 位移误差均超过 5% voxel size。当前不能直接把 `2×2×2` 定为最终生产网格。

推断：`2×2×2` 可能仍可用于早期 demo 或低成本筛选，但用于最终 Abaqus 训练标签前，需要按目标标签重新定义误差标准。若论文主要输出 centerline/twist，而不是全 voxel 位移场，必须以 centerline/twist 的收敛为主判据。

## 原始数据位置

| 类型 | 路径 |
|---|---|
| 2×2×2 Abaqus 原始结果 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1c_mesh_convergence\` |
| 3×3×3 canonical 基准 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1b_canonical\` |
| voxel 位移比较汇总 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1c_mesh_convergence\stage_minus1c_2x_vs_3x_voxel_comparison.csv` |
| label 比较汇总 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1c_mesh_convergence\stage_minus1c_2x_vs_3x_label_comparison.csv` |
| 逐 voxel 误差地图 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1c_mesh_convergence\error_maps_2x_vs_3x\` |

## 运行配置

| 项目 | 2×2×2 设置 | 3×3×3 基准设置 |
|---|---:|---:|
| 几何 | 30×3×3 voxel | 30×3×3 voxel |
| voxel size | 2.0 mm | 2.0 mm |
| 单元类型 | C3D8H | C3D8H |
| 每 voxel 子单元 | 2×2×2 | 3×3×3 |
| 温度 | 25→80°C | 25→80°C |
| NLGEOM | ON | ON |
| 输出 | 6 个温度帧 voxel center | 6 个温度帧 voxel center |

## voxel-center 位移收敛

| Case | 物理类型 | common voxels | RMSE (mm) | RMSE/voxel | 主要误差分量 | 是否通过 5% |
|---|---|---:|---:|---:|---|---|
| case02_bend_top0_bot90 | bending | 270 | 0.3010 | 15.05% | x=0.2353 mm, z=0.1868 mm | 否 |
| case03_bend_passive_core | passive core bending | 270 | 0.1248 | 6.24% | x=0.1172 mm | 否 |
| case04_twist_45_135 | 45/135 twist | 270 | 0.1903 | 9.52% | y=0.1694 mm | 否 |

事实：三个 case 都没有达到 `2×2×2` 与 `3×3×3` 差异小于 3–5% 的原始判据。

## centerline/twist 标签级比较

| Case | centerline RMSE (mm) | tip error (mm) | twist RMSE (deg) | 3× final twist range | 2× final twist range |
|---|---:|---:|---:|---:|---:|
| case02_bend_top0_bot90 | 0.3004 | 0.3938 | 2.41e-7 | 8.47e-7° | 4.94e-8° |
| case03_bend_passive_core | 0.1246 | 0.1976 | 7.16e-8 | 1.91e-7° | 1.10e-7° |
| case04_twist_45_135 | 0.1669 | 0.2742 | 2.2069 | 220.52° | 224.40° |

事实：对 twist 主导 case，`2×2×2` 的 twist range 与 `3×3×3` 接近，最终 twist RMSE 约 2.21°。对 bending case，twist 近似为 0，符合物理预期。

推断：若最终 ML 标签只包含 centerline 和 twist，`2×2×2` 是否可接受不能只看 voxel 位移 RMSE，需要定义 centerline/tip/twist 的任务级阈值。例如 tip error < 0.5 mm、twist error < 3° 可能对早期 Stage 0a 足够，但是否足够支撑最终论文需验证。

## 当前判断

事实：

- Abaqus 当前环境可稳定跑通 `2×2×2` 和 `3×3×3` C3D8H 厚条模型。
- `2×2×2` 每个 case Abaqus 求解约 48–50 s，voxel-center 提取约 15 s。
- 当前 `3×3×3` canonical case Abaqus 求解约 80–116 s，voxel-center 提取约 40–42 s。

推断：

- 之前对 `3×3×3` 需要 15–30 min/case 的估计偏保守；在当前脚本和当前机器上，单 case 实测约 2–3 min 含提取。
- 以当前规模看，使用 `3×3×3` 作为高保真训练数据生产网格在算力上可能可行，但需要统计更多随机 case 的平均耗时和失败率。
- `2×2×2` 适合做 Stage 0a 快速探索；最终 D1/D2 训练数据应优先考虑 `3×3×3`，除非后续任务级标签收敛标准正式接受 `2×2×2`。

## 下一步

1. 把 Stage 0a 的 30 个 demo 分成两类：`2×2×2` 快速探索版和 `3×3×3` 确认版。
2. 先用 `3×3×3` 补全现有 10 个 pilot 的标准 label，并计算 tip angle、tip displacement、twist range。
3. 对 Stage 0a 新增 20 个 demo，优先用 `2×2×2` 跑通趋势，再挑高价值 case 用 `3×3×3` 复核。
4. 暂不把 `2×2×2` 写入最终数据生成默认设置。
