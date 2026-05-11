# Stage -1 阶段总结：Abaqus 鲁棒性、边界与网格验证

## 阶段目标

验证厚条 Abaqus 模型的边界条件、单元类型和网格密度，冻结进入 Stage 0a 的生产设置。

## 当前结论

Stage -1 基本完成。当前推荐进入 Stage 0a 的生产设置为：`6×4×4 C3D8H / voxel + left_clamped + NLGEOM=ON`。每 10 个 Stage 0a demo 抽 1 个用 `8×4×4 C3D8H` 复核。

## 已完成内容

| 内容 | 结果 |
|---|---|
| 边界条件切换 | 从旧 `bottom_3point` 切换为 `left_clamped` |
| 生产脚本默认边界 | 已更新为 `left_clamped` |
| `6×4×4` vs `8×4×4` | 已完成三个代表 case 对比 |
| `6×5×5` 检查 | case02 未完成，不推荐 |
| 旧网格结论处理 | 旧 `bottom_3point` 相关结论标记为历史/已取代 |

## 关键结果表

| Case | `6×4×4` vs `8×4×4` voxel RMSE | voxel RMSE / voxel size | 结论 |
|---|---:|---:|---|
| case02 bend_top0_bot90 | 0.077224 mm | 3.861% | 强弯曲 case 有可见差异，Stage 0a 继续抽样复核 |
| case03 bend_passive_core | 0.002836 mm | 0.142% | 差异很小 |
| case04 twist_45_135 | 0.001593 mm | 0.080% | 差异很小 |

## Go/No-Go 判断

Go。进入 Stage 0a，但保留网格复核机制。

## 当前风险

| 风险 | 状态 |
|---|---|
| 强弯曲 case 对网格更敏感 | 需在 Stage 0a 继续抽样复核 |
| twist 标签定义需冻结 | Stage 0a 前必须使用统一 centerline/twist 提取规范 |
| 大批量 Abaqus 收敛率未知 | Stage 0a 记录所有失败原因 |

## 下一阶段输入

| 输入 | 内容 |
|---|---|
| Abaqus 设置 | `6×4×4 C3D8H + left_clamped + NLGEOM=ON` |
| 复核设置 | 每 10 个 demo 抽 1 个 `8×4×4 C3D8H` |
| 验证目标 | tip angle range、twist variation、收敛率、标签稳定性 |

## 是否修改总路线

是。总路线明确废弃 Voxelyze 主数据生成和自研 voxel-FEM 主替代 Abaqus，改为 Abaqus 高保真数据主线。
