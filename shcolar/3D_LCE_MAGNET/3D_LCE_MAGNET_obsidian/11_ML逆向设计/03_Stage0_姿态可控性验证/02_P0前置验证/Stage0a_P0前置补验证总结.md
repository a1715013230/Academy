# Stage 0a P0 前置补验证总结

## 结论

P0 六项和最小补充验证已完成。当前判断为 Go：可以进入 Stage 0a 的 30 个 demo 执行。Stage 0a 固定生产设置为 `6×4×4 C3D8H + left_clamped`，但不能表述为强弯曲 case 的网格收敛最终解。关键样本必须继续用 `8×4×4` 复核，强弯曲边界样本必要时用 `10×4×4` 做 anchor。

## P0 结果表

| 编号 | 验证项 | 关键结果 | 判断 |
|---|---|---|---|
| P0-1 | `6×5×5` case02 失败归因 | `.sta` 停在 step time 0.845；`.msg` 显示 TOO MANY ATTEMPTS、21 cutbacks、205 negative eigenvalue warnings、volumetric compatibility errors | 非线性收敛失败，不是资源或脚本问题 |
| P0-2 | case02 anchor 网格 | `10×4×4` 成功；`8×4×4 → 10×4×4` voxel RMSE 0.034903 mm / 1.745%；`6×4×4 → 10×4×4` voxel RMSE 0.091495 mm / 4.575% | anchor 跑通，但未达到 <1%；强弯曲下 `6×4×4` 不是收敛解 |
| P0-3 | C3D8H vs C3D8I | `6×4×4 C3D8I` 未完成，step time 0.465，318 个积分点 excessive distortion | C3D8I 不作为当前生产单元 |
| P0-4 | 边界敏感性 | rigid-coupled vs left_clamped voxel RMSE 4.43e-11 mm；center_core vs left_clamped voxel RMSE 4.081 mm / 204% | 全端面固支与刚性端面耦合等价；局部固支是不同物理问题 |
| P0-5 | label schema 冻结 | `label_schema_v1.md` 已冻结，绑定提取脚本和 Abaqus 脚本 SHA256 | 可用于 Stage 0a |
| P0-6 | label extraction 审计 | 已完成 case 均有 30 sections、30 valid twist、tangent norm 约为 1；case04 twist range 在 6×4×4/8×4×4 下为 223.931°/223.916° | 标签结构可用；强弯曲 x 非单调需按 `ix` 序列解释 |
| P0-7 | coupled twist noise 补充 | `stage0a_case05_bend_twist_coupled` 的 6×4×4/8×4×4 均完成；twist section RMSE 0.0171°，3σ=0.0514°，twist range 差 0.0064° | twist range 约 30° 的 coupled-regime 点估计已量化；边缘 twist 样本需现场重估 |
| P0-8 | void smoke test 补充 | `stage0a_case27_distributed_core_voids` 的 6×4×4 完成，30 sections、30 valid twist | void 探针未立即触发收敛或标签失败 |
| P0-9 | label audit v2 | x 非单调在 bend-like deformation 中不再触发 review；已审计 case 全部 pass | 审计规则与强弯曲物理一致 |

## 关键证据路径

| 内容 | 路径 |
|---|---|
| `6×5×5` 失败日志 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/case02_bend_top0_bot90_6x5x5/` |
| anchor 对比 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/case02_left_clamped_6x4x4_8x4x4_10x4x4_anchor.json` |
| C3D8I 日志 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/case02_bend_top0_bot90_6x4x4_C3D8I/` |
| 边界敏感性对比 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/case02_boundary_sensitivity_6x4x4.json` |
| 标签审计 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/stage0a_p0_label_audit.json` |
| 标签审计 v2 | `thick_bar/result/stage_minus1_abaqus/stage_minus1c_left_clamped_mesh/comparisons/stage0a_p0_label_audit_v2.json` |
| coupled twist noise | `thick_bar/result/stage0a_preflight/comparisons/stage0a_case05_coupled_twist_noise_6x4x4_vs_8x4x4.json` |
| void smoke test | `thick_bar/result/stage0a_preflight/stage0a_case27_distributed_core_voids_6x4x4/` |
| 标签协议 | `3D_LCE_MAGNET_obsidian/11_ML逆向设计/01_数据规范/label_schema_v1.md` |

## 当前有效设置

| 项目 | 设置 | 说明 |
|---|---|---|
| 固定生产网格 | `6×4×4 C3D8H / voxel` | 用于 Stage 0a 30 个 demo 主运行 |
| 复核网格 | `8×4×4 C3D8H / voxel` | 每 10 个 demo 至少抽 1 个；强弯曲和 Go/No-Go 临界样本优先复核 |
| anchor 网格 | `10×4×4 C3D8H / voxel` | 只用于少量关键样本，不作为批量生产 |
| 边界条件 | `left_clamped` | 等价于刚性端面耦合；代表全端面夹持问题 |
| 单元类型 | `C3D8H` | C3D8I 在 case02 中未完成 |
| 标签协议 | `label_schema_v1` | centerline、tip tangent、Bishop frame、material frame、pure twist 定义已冻结 |

## 需要保留的限制

事实：case02 强弯曲下 `8×4×4 → 10×4×4` 仍有 1.745% voxel RMSE，未满足 Claude 建议的 <1% anchor 标准。`10×4×4` 是当前 reachable anchor，不是 converged reference。

推断：`6×4×4` 对 Stage 0a 的“是否有可控性”判断足够，但不适合支撑最终论文级精度声明。

事实：bend-twist coupled 补充样本中 `6×4×4 → 8×4×4` voxel RMSE 0.337% voxel size，twist section RMSE 0.0171°。该数值是 twist range 约 30° 的 coupled-regime 点估计，说明该类样本的 Stage 0a 标签噪声远低于 5° 控制阈值；边缘 twist 样本仍需现场重估噪声。

需验证：Stage 0a 中其他 twisting、void/passive case 是否也保持 `6×4×4` 与 `8×4×4` 定性一致。

推断：`6×5×5` 的 negative eigenvalue warnings 和 volumetric compatibility errors 提示，C3D8H 的 u-p coupling 在密网格、大变形、近不可压条件下可能变得更难收敛。后续 D0/D1 阶段不能简单假设“继续加密一定更稳或更准”。

## Stage 0a 放行条件

当前允许进入 Stage 0a，但必须执行以下规则：

1. 30 个 demo 固定按 `6×4×4 C3D8H + left_clamped` 运行。
2. 每 10 个 demo 至少抽 1 个 `8×4×4`，并优先抽强弯曲、强扭转和 Go/No-Go 临界样本。
3. 任一 `8×4×4` 复核改变定性判断时，复核率提高到 1/5。
4. 所有 label 必须绑定 `label_schema_v1`。
5. 结果汇报中不得写“网格已收敛”，只能写“`6×4×4` 生产网格已通过 P0 前置检查”。
6. Stage 0a 的 twist 通过标准可执行为 `twist variation ≥ max(5°, 3×标签噪声)`；当前已知的 0.0514° 是 case05 coupled-regime 点估计，不是全局上界。

## 下一步

冻结 Stage 0a 30 个 demo 清单，先运行 3-5 个 canonical demo 做脚本 smoke test，再进入 30 个 demo 批量执行。
