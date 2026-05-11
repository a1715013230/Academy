# Stage 0a 历史 10 个 pilot 标签初步汇总

## 结论

事实：历史 10 个 pilot case 已经可以用统一的 centerline/twist 原型提取标签。80°C 下，tip tangent angle 覆盖约 0°–110°，twist range 覆盖约 0°–222°。

推断：厚条结构具备明显的 bending 和 twisting 姿态调控潜力，Stage 0a 值得继续推进。需验证：当前 twist label 是 material frame 相对 Bishop frame 的原型结果，仍需单元测试和可视化核查后才能冻结为训练标签。

## 原始数据位置

| 类型 | 路径 |
|---|---|
| 历史 pilot Abaqus 结果 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\pilot_10cases\` |
| 统一 label 输出 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\pilot_10cases_labels\` |
| 汇总 CSV | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\pilot_10cases_labels\pilot_10cases_label_summary.csv` |

## 80°C 标签汇总

| Case | tip displacement (mm) | tip tangent angle | twist range | tip twist | 判断 |
|---|---:|---:|---:|---:|---|
| pilot_case01_uniform_0deg | 12.13 | 0.00° | 0.00° | 0.00° | 轴向收缩基准 |
| pilot_case02_bend_top0_bot90 | 21.54 | 84.87° | 0.00° | 0.00° | 强 bending |
| pilot_case03_bend_passive_core | 31.25 | 109.84° | 0.00° | 0.00° | 强 bending + passive |
| pilot_case04_twist_45_135 | 7.81 | 8.18° | 220.52° | 223.99° | 强 twist |
| pilot_case05_bend_twist_coupled | 29.17 | 102.66° | 29.63° | 16.30° | bending + 中等 twist |
| pilot_case06_s_shape | 8.72 | 51.06° | 0.04° | -1.02° | 中等 bending |
| pilot_case07_void_local_bend | 11.34 | 14.04° | 0.00° | 0.00° | void bending 较弱 |
| pilot_case08_graded_orientation | 8.12 | 34.88° | 50.85° | 41.54° | graded twist |
| pilot_case09_width_antisymmetric | 0.57 | 0.21° | 0.00° | 0.00° | 基本无有效响应 |
| pilot_case10_void_twist | 7.78 | 8.14° | 222.38° | 225.83° | void + 强 twist |

注：表中 0.00° 表示数值量级接近 0，不代表严格数学零。

## 初步判断

事实：

- bending 类 case 的 tip tangent angle 明显超过 20°，满足 Stage 0a 的 bending 可控性最低标准。
- twist 类 case 的 twist range 明显超过 5°，满足 Stage 0a 的 twist 可分辨最低标准。
- 部分设计响应很弱，例如 `pilot_case09_width_antisymmetric`，这类 case 可作为低响应或失败模式样本。

推断：

- 当前 demo 说明“厚条姿态控制”不是空想，至少在 Abaqus 模型中可以产生强 bending 和强 twisting。
- twist 数值非常大，需确认它不是 frame 定义、unwrap 或截面点选取造成的伪 twist。下一步必须做可视化和刚体旋转单元测试。
- Stage 0a 不应只随机生成设计，应保留规则 demo 作为设计空间锚点。

## 下一步

1. 为 `extract_centerline_twist_labels.py` 写单元测试：刚体平移、刚体旋转、纯弯曲、已知扭转。
2. 对 case04/case10 生成截面 frame 可视化或简化图，确认 twist 方向和量级。
3. 冻结 Stage 0a 30 个 demo 清单：保留这 10 个历史 pilot，再补 20 个规则设计。
4. 把 `pilot_case09_width_antisymmetric` 标为低响应反例，不作为主 demo 展示。
