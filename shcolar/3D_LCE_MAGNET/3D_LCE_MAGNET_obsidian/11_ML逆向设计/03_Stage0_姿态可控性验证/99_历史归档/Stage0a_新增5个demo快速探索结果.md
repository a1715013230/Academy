# Stage 0a 新增 5 个 demo 快速探索结果

## 结论

事实：新增 5 个 Stage 0a demo 使用 `2×2×2 C3D8H` 网格全部收敛，并成功提取 centerline/twist 标签。

推断：新增 case 进一步支持厚条的 bending 与 twisting 可控性，但不同设计模式的效果差异很大。简单 lengthwise helical director 不一定产生强 twist，void-assisted 45/135 分布更有效。

## 原始数据位置

| 类型 | 路径 |
|---|---|
| Abaqus 结果 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage0a_demo_cases\` |
| 标签结果 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage0a_demo_cases\labels_2x2x2\` |
| 快速运行汇总 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage0a_demo_cases\stage0a_2x2x2_fast_run_summary_rerun.csv` |
| 标签汇总 | `D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage0a_demo_cases\labels_2x2x2\stage0a_fast5_label_summary.csv` |

## 运行结果

| Case | 类型 | 是否收敛 | Abaqus run time |
|---|---|---|---:|
| stage0a_case12_uniform_45deg | baseline | 是 | 47.91 s |
| stage0a_case14_bend_top90_bot0 | bending | 是 | 47.72 s |
| stage0a_case21_helical_director_period4 | twist | 是 | 39.85 s |
| stage0a_case28_alternating_side_notches | void_twist | 是 | 44.75 s |
| stage0a_case29_checkerboard_extreme | extreme | 是 | 39.78 s |

## 80°C 标签结果

| Case | tip displacement | tip tangent angle | twist range | tip twist | 判断 |
|---|---:|---:|---:|---:|---|
| stage0a_case12_uniform_45deg | 2.62 mm | 0.00° | 0.00° | 0.00° | 均匀 45° 主要轴向收缩，姿态变化弱 |
| stage0a_case14_bend_top90_bot0 | 36.79 mm | 110.31° | 0.00° | 0.00° | 强 bending，与历史 bending case 形成反向/补充 |
| stage0a_case21_helical_director_period4 | 4.60 mm | 10.75° | 0.00° | -0.05° | helical director 方案 twist 很弱 |
| stage0a_case28_alternating_side_notches | 11.62 mm | 8.75° | 180.32° | 185.02° | void-assisted twist 很强 |
| stage0a_case29_checkerboard_extreme | 5.09 mm | 7.20° | 13.68° | 4.98° | 极端异质设计可收敛，产生中等 twist |

## 判断

事实：

- 5 个新增 demo 的收敛率为 100%。
- `stage0a_case14` 和历史 case03 一样，说明上下层反向配置可以产生大角度 bending。
- `stage0a_case28` 与历史 case04/case10 一样，说明 45°/135° + 非对称结构容易产生大 twist。
- `stage0a_case21` 作为 helical director 设计，twist 反而几乎为 0，是重要负例。

推断：

- Stage 0a 后续补充设计不应只做“沿长度方向旋转 director”，更应关注截面内 45°/135° 非对称分布、void/passive 偏置和上下层组合。
- 当前 3×3 截面虽然自由度有限，但已有多个 case 产生明显 twist；“twist 物理不可控”风险下降。

需验证：

- 这 5 个 case 目前只跑了 `2×2×2`。用于论文 demo 前，应至少对 `stage0a_case14`、`stage0a_case28` 和 `stage0a_case29` 做 `3×3×3` 复核。
