# Stage 0a 执行计划：30 个 demo 姿态可控性验证

## 阶段目标

用 30 个规则 demo 判断 `30×3×3` LCE 厚条是否具备足够的中心线、端部姿态和截面扭转可控性。Stage 0a 是进入数据集生成前的 Go/No-Go 阶段。

## 当前状态

Go。`Stage0a_前置补验证清单.md` 中的 P0 任务和最小补充验证已完成，可以进入 30 个 demo 的执行准备。Stage 0a 固定生产网格为 `6×4×4 C3D8H / voxel`，关键 demo 必须继续做 `8×4×4` 复核。

## 固定仿真设置候选

| 项目 | 设置 | 状态 |
|---|---|---|
| 求解器 | Abaqus/Standard | 固定 |
| 单元 | `C3D8H` | 固定为 Stage 0a 当前单元；C3D8I 在 case02 未完成 |
| 生产网格 | `6×4×4 elements / voxel` | Stage 0a 固定生产网格；不宣称强弯曲网格收敛 |
| 复核网格 | 每 10 个 demo 至少抽 1 个 `8×4×4 elements / voxel` | 固定为 Stage 0a 复核规则 |
| anchor 网格 | `10×4×4 elements / voxel` | 仅用于少量关键样本 |
| 边界条件 | `left_clamped` | 固定为全端面夹持问题 |
| 非线性 | `NLGEOM=ON` | 固定 |
| 温度 | `25→80 °C` | 固定 |
| 输出 | centerline、tip tangent、material frame、Bishop frame、pure twist、收敛状态、运行时间 | 绑定 `label_schema_v1.md` |

## 前置补验证

P0 已完成，结论如下：

1. `6×5×5` case02 失败归因为非线性收敛失败。
2. `10×4×4` anchor 跑通，但 `8×4×4 → 10×4×4` 仍为 1.745% voxel RMSE。
3. C3D8I 在 case02 中未完成，C3D8H 保留。
4. 刚性端面耦合与 direct left_clamped 等价；center-core 固支是不同物理问题。
5. `01_数据规范/label_schema_v1.md` 已冻结。
6. case02/03/04 label extraction 结构审计通过。
7. `stage0a_case05_bend_twist_coupled` 的 coupled twist noise 已估计：twist section RMSE 0.0171°，3σ=0.0514°。这是 twist range 约 30° 的点估计，不是全局上界。
8. `stage0a_case27_distributed_core_voids` 的 void smoke test 已完成，未出现收敛或标签阻断。

详细记录见 `Stage0a_P0前置补验证总结.md`。

## 调整后的 30 个 demo 分布

| 类别 | 数量 | 目的 |
|---|---:|---|
| 纯 bending | 4 | 验证基本弯曲能力 |
| 纯 twisting | 8 | 扭转是主要不确定性，需要更高覆盖 |
| bending + twisting | 8 | 验证耦合姿态控制，是 inverse design 主战场 |
| passive 约束 | 4 | 验证 passive 对姿态调节的作用 |
| void 扰动 | 2 | 只做风险探针，避免 Stage 0a 被收敛问题主导 |
| 极端/高对比设计 | 4 | 检查响应连续性和数值稳定性 |

## 通过标准

| 指标 | 标准 |
|---|---|
| Abaqus 收敛率 | ≥ 90% |
| tip angle range | ≥ 20° |
| twist variation | ≥ 3×标签噪声；目标参考值 ≥ 5° |
| 复核一致性 | 抽样 `8×4×4` 不改变 Go/No-Go 判断 |
| 响应连续性 | 相似材料分布不应产生完全随机的姿态跳变 |
| 标签口径 | 必须绑定 `label_schema_v1.md` |

## 输出文件

| 文件 | 作用 |
|---|---|
| `Stage0a_前置补验证清单.md` | 批量运行前的补验证任务与结论 |
| `Stage0a_实验记录.md` | 每个 demo 的运行记录 |
| `Stage0a_阶段总结.md` | 30 个 demo 完成后的 Go/No-Go 判断 |
| `00_总计划/当前状态与下一步.md` | 同步更新当前阶段状态 |
| `01_数据规范/label_schema_v1.md` | 标签字段、坐标系、frame 和版本冻结 |

## 执行顺序

1. 按实际 manifest 修订并冻结 `Stage0a_30个demo设计清单.md`。
2. 已完成 case05 bend-twist coupled 双网格 preflight 和 case27 void smoke test。
3. 继续补跑剩余 canonical smoke test。
4. 批量运行 30 个 demo。
5. 每 10 个 demo 抽 1 个 `8×4×4` 复核；若任一复核不一致，抽样率提高到 1/5。
6. 提取标签并统计 tip angle、twist、收敛率。
7. 写阶段总结并更新决策门。
