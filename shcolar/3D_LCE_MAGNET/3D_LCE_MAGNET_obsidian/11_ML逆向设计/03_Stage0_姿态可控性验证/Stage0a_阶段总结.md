# Stage 0a 阶段总结

## 阶段状态

Stage 0a 已完成。结论为 **Go**：当前 `30×3×3` LCE 厚条在固定 Abaqus 设置下具有足够的弯曲与扭转可控性，可以进入 Stage 0b 可控包络量化和 D0 pipeline debug 准备。

## 阶段目标

判断 `30×3×3` LCE 厚条在当前 Abaqus 设置下是否具备足够的姿态控制能力，包括中心线弯曲、tip tangent 和 material-frame twist。

## 固定设置

| 项目 | 设置 |
|---|---|
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| 边界条件 | `left_clamped` |
| 非线性 | `NLGEOM=ON` |
| 温度 | `25→80 °C` |
| 标签协议 | `label_schema_v1` |

## 验收结果

| 指标 | 结果 | 通过标准 | 判断 |
|---|---:|---:|---|
| Abaqus 收敛率 | 29/30 = 96.7% | ≥ 90% | 通过 |
| tip angle range | 177.671° | ≥ 20° | 通过 |
| 最大 twist range | 225.809° | ≥ max(5°, 0.0514°) | 通过 |
| `8×4×4` 复核一致性 | 13 个复核完成，未改变定性结论 | 不改变 Go/No-Go | 通过 |
| 标签结构 | 完成样本均为 30 sections / 30 valid twist | 结构完整 | 通过 |

## 类别响应概览

| 类别 | 完成数 / 总数 | tip angle range | 最大 twist range | 说明 |
|---|---:|---:|---:|---|
| baseline | 4/4 | 19.100° | 约 0° | 均匀设计主要提供基准响应 |
| bending | 6/6 | 169.076° | 约 0° | 弯曲控制能力明确 |
| twist | 5/5 | 120.737° | 223.931° | 扭转控制能力明确 |
| bend_twist | 3/4 | 29.054° | 115.614° | 有效，但 case24 失败 |
| passive | 3/3 | 127.316° | 约 0° | passive 对弯曲幅度影响明显 |
| void | 2/2 | 149.645° | 约 0° | void bending 探针未阻断 |
| void_twist | 2/2 | 4.402° | 225.809° | void-twist 可产生强扭转 |
| extreme | 2/2 | 13.042° | 13.178° | 极端异质设计可运行 |

## 关键异常

| case | 结果 | 影响 |
|---|---|---|
| `stage0a_case24_bend_twist_passive_edge` | 生产运行收敛困难，已终止；根因主要是 C3D8H 的 u-p coupling / volumetric compatibility 问题导致时间增量降到 `10^-7` 量级，不是 excessive distortion | 不阻断 Stage 0a；后续作为失败档案，不直接扩展同类 passive-edge bend-twist 设计 |
| `pilot_case02_bend_top0_bot90` | `6×4×4 → 8×4×4` voxel RMSE 3.861% | 强弯曲样本仍需复核；不能声称网格收敛 |

## Go/No-Go 判断

Go。Stage 0a 的三个核心门槛均通过：收敛率、弯曲姿态幅度、扭转幅度。当前生产网格固定为 `6×4×4 C3D8H / voxel + left_clamped`，但必须保留 `8×4×4` 抽样复核，尤其是强弯曲、强扭转、void-twist 和 Go/No-Go 临界样本。

## 对总路线的影响

不修改主路线。继续采用 Abaqus 高保真数据 + forward surrogate + inverse design + Abaqus re-ranking。下一阶段进入 Stage 0b 和 D0 准备。

## 下一阶段输入

1. Stage 0a 30 个 demo 结果。
2. `stage0a_case_metrics.csv` 和 `stage0a_review_comparisons.csv`。
3. 固定生产设置：`6×4×4 C3D8H / voxel + left_clamped`。
4. 失败样本档案：`stage0a_case24_bend_twist_passive_edge`。
