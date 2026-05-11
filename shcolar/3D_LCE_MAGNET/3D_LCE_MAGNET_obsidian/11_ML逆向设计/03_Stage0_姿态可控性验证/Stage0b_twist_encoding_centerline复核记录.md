# Stage 0b twist encoding centerline 复核记录

## 结论

Demo 2 `twist encoding` 从 `Conditional Go` 更新为 `Go`。

事实：远端已回传 top twist pair 的轻量标签包 `stage0b_twist_pair_labels.zip`，不含 `.odb/.cae/.inp/.sim` heavy files。

事实：本地已完成逐截面 centerline 复核。20 个候选 pair 中，17 个 pair 有完整标签并完成验证，17 个全部通过 centerline 相似性阈值；3 个 pair 仍缺标签。

## 本次新增脚本

| 脚本 | 位置 | 用途 |
|---|---|---|
| `package_stage0b_pair_labels.py` | `thick_bar/scripts/` | 在远端 Abaqus 机器上只打包 top pair 的轻量标签文件，不打包 `.odb/.cae/.inp` |
| `verify_stage0b_twist_pairs_centerline.py` | `thick_bar/scripts/` | 在本地读取逐截面 centerline 标签，计算 pair 之间的 centerline RMSE、最大截面差异和是否通过阈值 |

## 本地已生成结果

| 文件 | 结论 |
|---|---|
| `thick_bar/result/stage0b_demo_cases/analysis/twist_pair_centerline_verification.csv` | 20 个 candidate pair 中 17 个完成验证并通过 |
| `thick_bar/result/stage0b_demo_cases/analysis/twist_pair_centerline_verification_summary.md` | `verified_pairs = 17`，`centerline_similarity_passed = 17`，`missing_label_pairs = 3` |

## 最优验证 pair

优先复核以下 pair：

| 优先级 | Case A | Case B | centerline RMSE | max section diff | twist diff | tip distance | tangent diff |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | `S0B-009` | `S0B-081` | `1.103 mm` | `1.808 mm` | `222.544 deg` | `1.808 mm` | `1.673 deg` |
| 2 | `S0B-008` | `S0B-081` | `1.103 mm` | `1.808 mm` | `222.544 deg` | `1.808 mm` | `1.673 deg` |
| 3 | `S0B-065` | `S0B-081` | `0.852 mm` | `1.371 mm` | `214.573 deg` | `1.371 mm` | `3.530 deg` |

推断：这些 pair 支持“相近 centerline / tip pose 下实现大幅不同末端截面 twist”的 demo 叙事。最终论文图仍需补 Abaqus 形变图、截面 material frame 可视化和材料分布图。

## 通过标准

当前脚本采用以下默认阈值：

| 指标 | 阈值 |
|---|---:|
| centerline RMSE | `<= 2.0 mm` |
| centerline max section distance | `<= 5.0 mm` |
| twist range difference | `>= 45 deg` |

推断：通过这些阈值的 pair 才能作为 Demo 2 `twist encoding` 的候选证据。最终论文级证据仍需 Abaqus 图形和截面 frame 可视化。

## 下一步

1. 将 `S0B-009/S0B-081` 和 `S0B-065/S0B-081` 作为 Demo 2 优先候选。
2. 后续生成论文图时同时展示：材料分布、中心线叠加、tip tangent、末端截面 material frame 和 twist 曲线。
3. 当前不需要补跑 Abaqus；已有 production 标签足够支撑 Stage 0b demo 可行性判定。
