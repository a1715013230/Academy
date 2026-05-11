# Stage -1 发现记录

## 已知事实

| 时间 | 发现 |
|---|---|
| 2026-05-07 | 本机存在 Abaqus 2022 命令入口：`D:\program\ABAQUS2022\commands\abaqus.bat` |
| 2026-05-07 | 项目已有板模型脚本目录：`FEM\bend_2material` |
| 2026-05-07 | 项目已有厚条 pilot 结果目录：`thick_bar\result\pilot_10cases` |
| 2026-05-07 | 项目已有厚条 benchmark 脚本：`thick_bar\scripts\run_benchmark_a_45deg.py`、`run_benchmark_b_c.py`、`run_pilot_batch.py` |
| 2026-05-07 | `run_thick_bar.py` 默认设置为 25→80°C、NLGEOM=ON、C3D8H、mesh seed = 2/3 mm，即每 voxel 约 3×3×3 单元 |
| 2026-05-07 | 历史 `pilot_10cases` 中 10 个 case 均已有 `.odb/.inp/.sta/.csv`，说明此前 3×3×3 C3D8H 厚条 pilot 全部跑通过 |
| 2026-05-07 | 当前环境重跑全 LCE 0° 成功，最终帧 voxel-center 与历史结果 RMSE = 0 mm |
| 2026-05-07 | 当前环境重跑全 LCE 45° 成功，最终帧 voxel-center 与历史结果 RMSE = 0.000192 mm |
| 2026-05-07 | 当前环境重跑 twist case 04 成功，最终帧 voxel-center 与历史结果 RMSE = 0 mm |
| 2026-05-07 | 当前环境重跑 passive core case 03 成功，最终帧 voxel-center 与历史结果 RMSE = 0 mm |

## 需验证

| 问题 | 状态 |
|---|---|
| 板模型是否已由当前环境重跑通过 | 未验证 |
| 厚条 Abaqus 脚本是否支持 25→80°C 与 2×2×2 / 3×3×3 网格 | 未验证 |
| 当前厚条 pilot 的单元类型、网格密度、本构模型 | 未验证 |
| centerline、Bishop frame、material frame、twist 是否已有稳定提取脚本 | 部分验证；已有简化 centerline/twist 分析脚本，但 twist 定义不是最终 material-frame vs Bishop-frame 定义 |
| 2×2×2 vs 3×3×3 网格收敛 | 未验证；下一步必须完成，不能直接用当前 3×3×3 作为大规模生产默认 |
| centerline/twist label prototype | 已实现初版脚本；全 0° twist 约 0，case 04 在 80°C 下累计 twist range 约 220.5°，case 05 约 29.6° |
| Stage -1c case 02 网格收敛 | 2×2×2 C3D8H vs 3×3×3 C3D8H 的 voxel-center RMSE = 0.3010 mm，约 15.05% voxel size，高于 3-5% 标准 |

## Stage -1c 新发现

| 时间 | 类型 | 内容 |
|---|---|---|
| 2026-05-08 | 事实 | 三个代表 case 的 `2×2×2` vs `3×3×3` voxel 位移 RMSE/voxel 分别为 case02=15.05%、case03=6.24%、case04=9.52%，均未通过 5% 标准。 |
| 2026-05-08 | 事实 | case04 twist 主导设计的标签级差异为 centerline RMSE=0.1669 mm、tip error=0.2742 mm、twist RMSE=2.21°。 |
| 2026-05-08 | 推断 | `2×2×2` 不适合作为最终高保真 voxel 位移训练网格，但可作为 Stage 0a 快速探索网格。 |
| 2026-05-08 | 推断 | 若最终 ML 标签只包含 centerline/twist，生产网格选择应基于 centerline/twist 任务级误差，而不是只基于逐 voxel 位移 RMSE。 |
| 2026-05-08 | 估计 | 当前脚本下 `3×3×3` Abaqus run 实测约 80–116 s，voxel-center 提取约 40–42 s；此前 15–30 min/case 的估计对当前模型偏保守。 |

## Stage 0a 姿态可控性初步发现

| 时间 | 类型 | 内容 |
|---|---|---|
| 2026-05-08 | 事实 | 历史 10 个 pilot case 已用统一标签原型提取 centerline/twist，并写入 `thick_bar\result\stage_minus1_abaqus\pilot_10cases_labels\`。 |
| 2026-05-08 | 事实 | 10 个 pilot 在 80°C 下 tip tangent angle 覆盖约 0°–110°，其中 case02/case03/case05 超过 80°。 |
| 2026-05-08 | 事实 | twist 主导 case04/case10 的 twist range 超过 220°，case08 约 50.85°，case05 约 29.63°。 |
| 2026-05-08 | 推断 | 厚条结构具备 bending 和 twisting 姿态控制潜力，Stage 0a 继续推进有依据。 |
| 2026-05-08 | 需验证 | twist 数值必须通过刚体旋转单元测试和可视化确认，避免 frame/unwrap 定义导致伪 twist。 |

## 标签提取验证

| 时间 | 类型 | 内容 |
|---|---|---|
| 2026-05-08 | 事实 | 已新增 `thick_bar\validation\test_centerline_twist_labels.py`，测试 rigid translation、rigid x-rotation、pure bending、known linear twist。 |
| 2026-05-08 | 事实 | 标签单元测试全部通过，最大误差量级为 1e-14 到 1e-15。 |
| 2026-05-08 | 推断 | 当前 centerline/twist 的 frame 和 unwrap 逻辑在基础几何场景下可信，可继续用于 Stage 0a；复杂 Abaqus case 仍需要可视化抽查。 |

## Stage 0a 新增 demo 快速探索发现

| 时间 | 类型 | 内容 |
|---|---|---|
| 2026-05-08 | 事实 | 已冻结 30 个 Stage 0a demo 设计：10 个历史 pilot + 20 个新增 canonical 设计。 |
| 2026-05-08 | 事实 | 新增 5 个代表 case 的 `2×2×2 C3D8H` 快速探索全部收敛，单 case run time 约 40–48 s。 |
| 2026-05-08 | 事实 | `stage0a_case14_bend_top90_bot0` 在 80°C 下 tip tangent angle≈110.31°，说明反向 bending 设计有效。 |
| 2026-05-08 | 事实 | `stage0a_case28_alternating_side_notches` 在 80°C 下 twist range≈180.32°，说明 void-assisted twist 有效。 |
| 2026-05-08 | 事实 | `stage0a_case21_helical_director_period4` 的 twist range≈0.0001°，说明简单 lengthwise helical director 不是有效 twist 方案。 |
| 2026-05-08 | 需验证 | 新增代表 case 目前只跑了 `2×2×2`，论文展示前需要用 `3×3×3` 复核关键 case。 |
