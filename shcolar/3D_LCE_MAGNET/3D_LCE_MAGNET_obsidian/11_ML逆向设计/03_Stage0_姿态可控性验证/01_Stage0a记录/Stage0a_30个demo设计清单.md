# Stage 0a 30 个 demo 设计清单

## 状态

本清单与实际 manifest 对齐。Stage 0a 已完成，生产网格固定为 `6×4×4 C3D8H / voxel`。原始设计数组位于：

`D:/Academy/shcolar/3D_LCE_MAGNET/thick_bar/data/stage0a_demo_cases/`

实际 manifest：

- `stage0a_demo_manifest.csv`
- `stage0a_demo_manifest.json`

## 固定仿真设置

| 项目 | 设置 |
|---|---|
| 几何 | `30×3×3` voxel thick bar |
| voxel size | 2 mm |
| 求解器 | Abaqus/Standard |
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| anchor 网格 | `10×4×4 C3D8H / voxel`，仅关键样本使用 |
| 边界 | `left_clamped`，左端面完全固支 |
| 非线性 | `NLGEOM=ON` |
| 温度 | `25→80 °C` |
| 标签协议 | `label_schema_v1` |

## 实际 30 个 demo 状态

| 编号 | case_name | 类别 | 生产状态 | 复核状态 | 备注 |
|---:|---|---|---|---|---|
| 1 | pilot_case01_uniform_0deg | baseline | 完成 | 未复核 | 均匀 0° 基准 |
| 2 | pilot_case02_bend_top0_bot90 | bending | 完成 | 完成 | 强弯曲，最大网格差异 |
| 3 | pilot_case03_bend_passive_core | passive | 完成 | 完成 | passive-core 弯曲 |
| 4 | pilot_case04_twist_45_135 | twist | 完成 | 完成 | 强扭转 |
| 5 | pilot_case05_bend_twist_coupled | bend_twist | 完成 | 完成 | coupled noise preflight |
| 6 | pilot_case06_s_shape | bending | 完成 | 未复核 | S-shape bending |
| 7 | pilot_case07_void_local_bend | void | 完成 | 未复核 | 局部 void bending |
| 8 | pilot_case08_graded_orientation | twist | 完成 | 完成 | graded twist |
| 9 | pilot_case09_width_antisymmetric | low_response | 完成 | 未复核 | low-response 对照 |
| 10 | pilot_case10_void_twist | void_twist | 完成 | 完成 | void-assisted twist |
| 11 | stage0a_case11_uniform_90deg | baseline | 完成 | 未复核 | 均匀 90° 基准 |
| 12 | stage0a_case12_uniform_45deg | baseline | 完成 | 完成 | off-axis 基准 |
| 13 | stage0a_case13_uniform_135deg | baseline | 完成 | 未复核 | off-axis 基准 |
| 14 | stage0a_case14_bend_top90_bot0 | bending | 完成 | 完成 | 反向强弯曲 |
| 15 | stage0a_case15_lateral_bend_0_90 | bending | 完成 | 未复核 | 横向弯曲 |
| 16 | stage0a_case16_lateral_bend_90_0 | bending | 完成 | 未复核 | 反向横向弯曲 |
| 17 | stage0a_case17_three_block_s_bend | bending | 完成 | 完成 | 三段 S 弯曲 |
| 18 | stage0a_case18_passive_side_skin | passive | 完成 | 未复核 | passive side skin |
| 19 | stage0a_case19_passive_shell_active_mid | passive | 完成 | 未复核 | passive shell |
| 20 | stage0a_case20_passive_helical_rib | passive_twist | 完成 | 完成 | passive helical rib |
| 21 | stage0a_case21_helical_director_period4 | twist | 完成 | 未复核 | lengthwise periodic director |
| 22 | stage0a_case22_alternating_twist_layers | twist | 完成 | 完成 | alternating 45/135 layers |
| 23 | stage0a_case23_twist_no_passive_core | twist | 完成 | 未复核 | no passive core twist |
| 24 | stage0a_case24_bend_twist_passive_edge | bend_twist | 失败 | 未复核 | 收敛困难，已终止 |
| 25 | stage0a_case25_twist_then_bend | bend_twist | 完成 | 未复核 | 先扭转后弯曲 |
| 26 | stage0a_case26_bend_then_twist | bend_twist | 完成 | 未复核 | 先弯曲后扭转 |
| 27 | stage0a_case27_distributed_core_voids | void | 完成 | 未复核 | void smoke test |
| 28 | stage0a_case28_alternating_side_notches | void_twist | 完成 | 完成 | void-twist |
| 29 | stage0a_case29_checkerboard_extreme | extreme | 完成 | 未复核 | 极端异质 director |
| 30 | stage0a_case30_passive_rich_active_path | extreme | 完成 | 完成 | passive-rich sparse active path |

## 通过标准与结果

| 指标 | 标准 | 结果 |
|---|---:|---:|
| Abaqus 收敛率 | ≥ 90% | 96.7% |
| tip angle range | ≥ 20° | 177.671° |
| twist variation | ≥ max(5°, 0.0514°) | 225.809° |
| 复核一致性 | 不改变 Go/No-Go | 满足 |
