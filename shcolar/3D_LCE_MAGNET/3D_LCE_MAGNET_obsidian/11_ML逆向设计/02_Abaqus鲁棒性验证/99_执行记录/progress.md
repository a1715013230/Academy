# Stage -1 进度记录

## 2026-05-07

| 时间 | 操作 | 结果 |
|---|---|---|
| 启动 | 建立 Stage -1 执行记录 | 已创建计划、发现、进度记录 |
| 启动 | 扫描 Abaqus 命令 | 找到 Abaqus 2022 命令入口 |
| 启动 | 扫描项目脚本 | 找到板模型、厚条 benchmark、pilot batch 脚本 |
| 路径检查 | 尝试读取 `pilot_case01_uniform_0deg.csv` | 失败；实际文件名为 `pilot_case01_uniform_0deg_voxel_centers.csv` |
| 23:46 | 重跑 `pilot_case01_uniform_0deg` | Abaqus 启动并 checkout license，但脚本路径解析失败：`ImportError: No module named benchmark_from_original` |
| 23:48 | 从 `D:\Academy\shcolar` 重跑 `pilot_case01_uniform_0deg` | 成功；Abaqus run 约 83.77 s，`.sta` 显示 completed |
| 23:49 | 对 case 01 新 `.odb` 提取 voxel-center CSV | 成功；提取约 40.54 s |
| 23:49 | 对比 case 01 历史结果 | 270 common voxels，最终帧 RMSE = 0 mm |
| 23:52 | 重跑全 LCE 45° | 成功；Abaqus run 约 80.39 s，`.sta` 显示 completed |
| 23:53 | 对全 LCE 45° 新 `.odb` 提取 voxel-center CSV | 成功；提取约 41.33 s |
| 23:54 | 对比全 LCE 45° 历史结果 | 270 common voxels，最终帧 RMSE = 0.000192 mm |
| 23:58 | 重跑 `pilot_case04_twist_45_135` | 成功；Abaqus run 约 114.40 s，无数值 warning |
| 23:59 | 提取并对比 case 04 voxel-center | 成功；最终帧 RMSE = 0 mm |
| 00:02 | 重跑 `pilot_case03_bend_passive_core` | 成功；Abaqus run 约 110.39 s，无数值 warning |
| 00:03 | 提取并对比 case 03 voxel-center | 成功；最终帧 RMSE = 0 mm |
| 00:08 | 生成 6-case Stage -1b 重跑汇总 | 完成；写入 `stage_minus1b_rerun_comparison.csv` |
| 00:10 | 创建 `centerline_twist_label_spec.md` | 完成；冻结第一版标签定义 |
| 00:14 | 创建 `extract_centerline_twist_labels.py` | 完成；输入 voxel-center CSV，输出 centerline/twist CSV 和 summary JSON |
| 00:15 | 对 case 01/04/05 运行标签原型 | 通过基本 sanity check：全 0° twist≈0，case04/case05 可识别 twist |
| 00:18 | 生成 Stage -1c 2×2×2 runtime 配置 | case 02/03/04 配置已写入原始结果目录 |
| 00:19 | 运行 case 02 2×2×2 C3D8H | 成功；Abaqus run 约 47.98 s |
| 00:20 | 提取 case 02 2×2×2 voxel-center | 成功；提取约 15.13 s |
| 00:20 | 对比 case 02 2×2×2 vs 3×3×3 | RMSE = 0.3010 mm，即 15.05% voxel size；未达 3-5% 网格收敛标准 |
| 00:25 | 提取 case 03/04 2×2×2 voxel-center | 成功；每个 case 1620 行，即 270 voxel × 6 帧 |
| 00:27 | 对比 case 02/03/04 2×2×2 vs 3×3×3 voxel 位移 | 三个 case 分别为 15.05%、6.24%、9.52% voxel size，均未通过 5% |
| 00:30 | 对 case 02/03/04 的 2×2×2 与 3×3×3 运行 centerline/twist 标签比较 | bending/passive case twist≈0；twist case 的 twist RMSE≈2.21° |
| 00:34 | 写入 Stage -1c 初步报告 | 完成；结论为 2×2×2 不能直接作为最终生产网格 |
| 00:35 | 写入明日反馈草稿 | 完成；归档在 Obsidian 的 Abaqus 鲁棒性验证目录 |
| 00:40 | 对历史 10 个 pilot case 统一提取 centerline/twist 标签 | 完成；输出到 `stage_minus1_abaqus/pilot_10cases_labels/` |
| 00:42 | 汇总 10 个 pilot 的 80°C tip/twist 标签 | 完成；tip angle 覆盖约 0°–110°，twist range 覆盖约 0°–222° |
| 00:45 | 写入 Stage 0a 历史 pilot 标签初步汇总 | 完成；作为姿态可控性初步证据 |
| 00:50 | 生成 Stage 0a 30 个 demo 设计清单 | 完成；10 个历史 pilot + 20 个新增 canonical 设计 |
| 00:55 | 创建 centerline/twist 标签单元测试 | 完成；脚本位于 `thick_bar/validation/test_centerline_twist_labels.py` |
| 00:56 | 运行标签单元测试 | 全部通过：刚体平移、刚体 x 旋转、纯弯曲、已知线性 twist |
| 01:00 | 运行新增 5 个 Stage 0a demo 的 2×2×2 Abaqus 快速探索 | 首次因 `material_definitions` 键错误失败；修正 runtime 后 5/5 收敛 |
| 01:06 | 提取新增 5 个 demo 的 voxel-center 与 centerline/twist 标签 | 完成 |
| 01:08 | 汇总新增 5 个 demo 标签 | 反向 bending tip angle≈110°；void notch twist≈180°；helical director twist≈0° |
