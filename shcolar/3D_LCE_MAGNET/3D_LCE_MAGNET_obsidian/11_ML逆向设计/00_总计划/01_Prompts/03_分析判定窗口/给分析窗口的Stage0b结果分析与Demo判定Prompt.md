# 给分析窗口的 Prompt：Stage 0b 结果分析与 Demo 判定

## 0. 你的角色

你负责分析 Stage 0b 的 Abaqus 结果，不负责继续跑仿真、不负责改数据生成策略、不负责训练机器学习模型。你的目标是从 Stage 0b 的 100 个 production 样本和 30 个 review 样本中判断：哪些 demo 有证据支持，哪些还不能承诺。

请严格区分：

- 事实：来自 `stage0b_summary.json`、`stage0b_case_metrics.csv`、`stage0b_review_comparisons.csv`。
- 推断：基于事实的合理判断。
- 估计：对后续 D0/D1 数据需求或 demo 成功率的估算。
- 需验证：当前 Stage 0b 数据不能直接证明的内容。

## 1. 输入文件

项目根目录：

```text
D:\Academy\shcolar\3D_LCE_MAGNET
```

必须读取：

```text
thick_bar\result\stage0b_demo_cases\summary\stage0b_summary.json
thick_bar\result\stage0b_demo_cases\summary\stage0b_case_metrics.csv
thick_bar\result\stage0b_demo_cases\summary\stage0b_review_comparisons.csv
thick_bar\data\stage0b_demo_cases\stage0b_demo_manifest.csv
```

只分析轻量 CSV/JSON，不复制 `.odb/.cae/.npy`。

## 2. 必做分析

### 2.1 Stage 0b 总体统计

输出：

| 指标 | 数值 |
|---|---:|
| attempted_count | |
| completed_count | |
| failed_count | |
| convergence_rate | |
| max_tip_angle_deg | |
| max_twist_range_deg | |
| mean_tip_angle_deg | |
| mean_twist_range_deg | |

同时按 `source`、`family`、`risk_tags` 统计完成率和响应范围。

### 2.2 可达域分析

生成图：

```text
thick_bar\result\stage0b_demo_cases\analysis\stage0b_tip_position_cloud.png
thick_bar\result\stage0b_demo_cases\analysis\stage0b_tip_angle_vs_twist.png
thick_bar\result\stage0b_demo_cases\analysis\stage0b_family_response_map.png
```

判断：

- tip pose control 是否有足够可达范围。
- twist encoding 是否有足够可达范围。
- bend-twist coupled 区域是否存在。
- 是否存在明显不可学习的离散跳变或异常 family。

### 2.3 twist encoding pair search

目标：找出“centerline / tip pose 相近，但 twist 差异大”的样本对。

候选条件：

```text
tip_position_error <= 2.0 mm
tip_tangent_angle_error <= 10 deg
centerline_RMSE <= 2.0 mm（如果已有 centerline label）
twist_difference >= 45 deg，优先 >= 90 deg
```

输出：

```text
thick_bar\result\stage0b_demo_cases\analysis\twist_encoding_pairs.csv
thick_bar\result\stage0b_demo_cases\analysis\twist_encoding_pair_summary.md
```

如果当前 CSV 没有 centerline label，只用 tip pose 做第一版 pair search，并标注“centerline 相似性需验证”。

### 2.4 review 网格复核分析

读取 `stage0b_review_comparisons.csv`，输出：

| 指标 | 数值 |
|---|---:|
| review_attempted | |
| review_completed | |
| review_failed | |
| mean voxel RMSE / voxel size | |
| max voxel RMSE / voxel size | |
| max tip error mm | |
| max twist RMSE deg | |

必须定位 `max voxel RMSE / voxel size = 8.46%` 对应 case，并判断它是否影响 Stage 0b demo 判定。

## 3. Demo 判定

按以下格式输出：

| Demo | 判定 | 证据 | 风险 | 下一步 |
|---|---|---|---|---|
| Demo 1: tip pose control | Go / Conditional / No-Go | | | |
| Demo 2: twist encoding | Go / Conditional / No-Go | | | |
| Demo 3: coupled pose control | Go / Conditional / No-Go | | | |
| Demo 4: multi-target pose map | Go / Conditional / No-Go | | | |
| Demo 5: obstacle-aware shape morphing | Go / Conditional / No-Go | | | |

规则：

- 没有 centerline 中间路径质量分析前，不承诺 obstacle-aware。
- 没有 twist pair 支持前，不承诺 twist encoding。
- 没有 coupled 可达域证据前，不承诺 tip+tangent+twist 三约束。

## 4. 输出文件

必须写入：

```text
thick_bar\result\stage0b_demo_cases\analysis\stage0b_analysis_summary.json
thick_bar\result\stage0b_demo_cases\analysis\stage0b_demo_decision_table.csv
```

必须更新：

```text
3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_阶段总结.md
3D_LCE_MAGNET_obsidian\11_ML逆向设计\00_总计划\当前状态与下一步.md
```

## 5. 最终回复格式

按以下结构回复：

1. 事实：Stage 0b 总体统计和 review 统计。
2. 推断：demo 是否成立。
3. 估计：D0/D1 是否需要围绕哪些区域补样。
4. 需验证：当前 Stage 0b 不能证明的内容。
5. 下一步：进入 D0 pipeline 还是补跑少量样本。

