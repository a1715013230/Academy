# Stage 0a case24 失败根因记录

## 基本信息

| 项目 | 内容 |
|---|---|
| case | `stage0a_case24_bend_twist_passive_edge` |
| 类别 | bend_twist |
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 边界 | `left_clamped` |
| 原始目录 | `thick_bar/result/stage0a_demo_cases/stage0a_case24_bend_twist_passive_edge_6x4x4/` |
| 结论 | 记录为失败样本，不阻断 Stage 0a |

## 事实

| 检查项 | 结果 |
|---|---|
| `.sta` 最后状态 | 停在 step time 约 `0.936`，未完成到 `1.0` |
| 增量状态 | 后期出现大量极小时间增量，尾部增量约 `10^-7` 量级 |
| `DISP. CORRECTION TOO LARGE` | `.msg` 中出现 `1218` 次 |
| `COMPATIBILITY ERRORS` | `.msg` 中出现 `1677` 次 |
| `VOLUMETRIC` | `.msg` 中出现 `1678` 次 |
| `NEGATIVE EIGENVALUE` | `.msg` 中出现 `4` 次 |
| `EXCESSIVE DISTORTION` | `0` 次 |
| `TOO MANY ATTEMPTS` | `0` 次 |

## 根因判断

case24 不是典型单元畸变（element distortion）失败。`.msg` 中没有 excessive distortion，说明不是几何网格直接扭坏。

主要问题是混合单元 C3D8H 的位移-压力耦合（u-p coupling）和体积相容性（volumetric compatibility）在该设计下变得困难。该 case 同时包含 passive edge、强弯曲和扭转耦合，局部应变梯度较高，导致 hybrid solid 的 volumetric compatibility error 反复出现。

该 case 在多数增量中仍能局部收敛，但后期 step time 约 `0.936` 后时间增量被压到 `10^-7` 量级，计算推进速度失去工程意义。因此当前归类为“收敛极慢/数值病态”，不是“设计物理不可行”的直接证据。

## 对 Stage 0b 的影响

| 影响 | 处理 |
|---|---|
| passive-edge + bend-twist coupled 组合可能是高风险设计模式 | Stage 0b 不应大量采样同类设计 |
| 该失败可能在更大数据集中重复出现 | Stage 0b/D0 必须保留失败档案，不把失败样本静默丢弃 |
| 通过调整 solver controls 可能能救回该样本 | 不作为 Stage 0a 阻断项；后续可单独测试 stabilization 或更温和的 load stepping |
| 不能把失败解释为单纯网格不够密 | P0-1 的 `6×5×5 case02` 失败证据表明，更密网格不一定改善该类 u-p 失败 |

## 已知 C3D8H 失败模式清单

| 失败模式 | 典型 signature | 已观察样本 | 当前处理 |
|---|---|---|---|
| Newton 发散 | `TOO MANY ATTEMPTS` + 大量 negative eigenvalue | P0-1 `6×5×5 case02` | 不把高密度网格作为默认修复手段 |
| u-p 慢推进 | `COMPATIBILITY ERRORS` + `DISP. CORRECTION TOO LARGE`，step time 停在 `0.9+` | `stage0a_case24_bend_twist_passive_edge` | Stage 0b 限制同类 passive-edge bend-twist 采样比例 |
| 单元畸变 | `EXCESSIVE DISTORTION` | P0-3 `6×4×4 C3D8I case02` | C3D8I 暂不作为 Stage 0b 生产单元 |

## 当前决策

1. Stage 0a 仍判定为 Go，因为总收敛率为 `29/30 = 96.7%`，超过 90% 标准。
2. case24 作为失败样本保留，不纳入有效姿态包络统计。
3. Stage 0b 中 passive-edge + 强 bend-twist coupled 样本比例控制在 `≤10%`。
4. Stage 0b 中 passive fraction `>0.6` 且预期强扭转样本比例控制在 `≤5%`。
5. 若 Stage 0b 中同一 design family 连续 3 个失败，暂停批量运行并复核 solver controls、材料正则化或设计空间约束。
