# Stage -1b canonical 厚条重跑初步报告

## 1. 结论

当前 Abaqus 环境、`run_thick_bar.py`、C3D8H、3×3×3 elements/voxel 网格和 voxel-center 提取链路可以复现历史厚条结果。最小 6-case canonical 集全部收敛，且最终帧位移与历史结果一致。

这只能证明当前 Abaqus 脚本链路没有退化，不能证明厚条姿态控制方案已经成立。下一步必须固定 twist label 定义，并做 2×2×2 vs 3×3×3 网格收敛。

## 2. 运行配置

| 项目 | 设置 |
|---|---|
| Abaqus | Abaqus 2022 |
| 运行入口 | `D:\program\ABAQUS2022\commands\abaqus.bat` |
| 主脚本 | `thick_bar\scripts\run_thick_bar.py` |
| 后处理 | `FEM\bend_2material\extract_voxel_centers.py` |
| 几何 | 30×3×3 voxel，voxel size = 2 mm |
| 温度 | 25→80°C |
| 单元 | C3D8H |
| 网格 | mesh seed = 2/3 mm，约 3×3×3 elements/voxel |
| 边界 | bottom 3-point BC |
| 输出 | 6 个温度快照的 voxel-center 位移 |

## 3. 重跑结果

| Case | 物理作用 | Abaqus 时间 (s) | 提取时间 (s) | common voxels | 新旧 RMSE (mm) | RMSE/voxel |
|---|---|---:|---:|---:|---:|---:|
| `pilot_case01_uniform_0deg` | 均匀 0° | 83.77 | 40.54 | 270 | 0.000000 | 0.0000% |
| `all_lce_45deg` | 均匀 45°敏感 case | 80.39 | 41.33 | 270 | 0.000192 | 0.0096% |
| `pilot_case02_bend_top0_bot90` | simple bending | 116.35 | 41.46 | 270 | 0.000000 | 0.0000% |
| `pilot_case03_bend_passive_core` | passive-rich bending | 110.39 | 41.80 | 270 | 0.000000 | 0.0000% |
| `pilot_case04_twist_45_135` | twist | 114.40 | 40.97 | 270 | 0.000000 | 0.0000% |
| `pilot_case05_bend_twist_coupled` | bending + twisting | 112.56 | 41.23 | 270 | 0.000000 | 0.0000% |

原始汇总表：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage_minus1_abaqus\stage_minus1b_canonical\stage_minus1b_rerun_comparison.csv
```

## 4. 发现

| 发现 | 判断 |
|---|---|
| 从 `thick_bar\scripts` 直接运行会导致 `ImportError: benchmark_from_original` | 工作目录必须设为 `D:\Academy\shcolar` 或项目根目录；不需要改源码 |
| `run_thick_bar.py` 默认节点 CSV 存在 `CSV_results` | 该 CSV 不是 ML 需要的 voxel-center 标签 |
| `extract_voxel_centers.py` 可从新 `.odb` 生成多帧 voxel-center CSV | 可作为 Stage -1 和 D0 的基础后处理 |
| 旧 pilot 的简化 twist 指标能区分 twist case，但不是最终 label | 必须定义 material frame 相对 Bishop frame 的 twist |

## 5. 当前 Go / No-Go

| 项目 | 状态 |
|---|---|
| 当前 Abaqus 环境 smoke test | 通过 |
| 0° / 45° / bending / passive / twist / coupled canonical 重跑 | 通过 |
| voxel-center 提取 | 通过 |
| twist label 最终定义 | 未完成 |
| 2×2×2 vs 3×3×3 网格收敛 | 未完成 |

## 6. 下一步

1. 写 `centerline_twist_label_spec.md`，冻结 centerline、Bishop frame、material frame、twist unwrap 定义。
2. 写一个独立的 label extraction prototype，对现有 voxel-center CSV 计算 centerline 和简化 material frame。
3. 做 Stage -1c 网格收敛脚本设计：至少比较 case 02、case 04、case 03 的 2×2×2 vs 3×3×3。
4. 确认 `run_thick_bar.py` 是否可以通过 runtime config 改 mesh seed，否则需要写封装脚本，不直接改主脚本。
