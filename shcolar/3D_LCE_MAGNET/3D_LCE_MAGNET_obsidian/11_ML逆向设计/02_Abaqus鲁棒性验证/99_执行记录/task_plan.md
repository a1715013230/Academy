# Stage -1 Abaqus 鲁棒性验证任务计划

## 目标

验证厚条 Abaqus 模型是否具备进入 Stage 0a 和后续 ML 数据生成的基本可信度。重点不是训练模型，而是确认 Abaqus 环境、板模型 smoke test、厚条 canonical demo、网格/单元收敛和标签提取定义。

## 约束

| 项目 | 约束 |
|---|---|
| 文件管理 | 人工可读记录写入 Obsidian；原始 Abaqus 结果写入 `thick_bar/result/stage_minus1_abaqus/` |
| 代码修改 | 先复用现有脚本；必要修改必须记录原因 |
| 运行策略 | 每个 case 独立记录，失败不影响后续诊断 |
| 高风险点 | 本构模型、全 LCE 45°、C3D8H 支持、twist frame 定义、Abaqus 收敛 |

## 阶段

| 阶段 | 状态 | 验证命令/动作 | 输出 |
|---|---|---|---|
| P0 建立记录与目录 | complete | 创建记录目录与结果目录 | README、task_plan、findings、progress |
| P1 扫描现有 Abaqus 入口 | complete | 读取 `FEM/bend_2material` 与 `thick_bar/scripts` | 可复用脚本清单 |
| P2 Stage -1a 板 smoke test 选择 | pending | 选 1-2 个已验证板 case | smoke test 方案 |
| P3 Stage -1b canonical 厚条 demo 选择 | complete | 从 pilot_10cases 和 benchmark 中选 5-10 个 | 6-case canonical 重跑完成 |
| P4 尝试最小 Abaqus 运行 | complete | 调用 `abaqus` 跑最小 case | case 01 与 all_lce_45deg 当前环境重跑通过 |
| P5 标签提取入口检查 | complete | 检查 centerline/twist 可提取性 | 已有初版 centerline/material-frame/Bishop-frame/twist 原型 |
| P6 Stage -1c 网格收敛初查 | complete | case02/03/04 跑 2×2×2 并对比 3×3×3 | voxel 位移均未通过 5%；标签级误差另行记录 |
| P7 当日反馈整理 | complete | 汇总事实、阻塞、下一步 | 已生成 Stage -1b、Stage -1c 和明日反馈报告 |

## 错误记录

| 时间 | 错误 | 处理 |
|---|---|---|
| 2026-05-07 | 误读 pilot CSV 文件名为 `case_name.csv` | 已确认实际格式为 `case_name_voxel_centers.csv`，后续使用正确路径 |
| 2026-05-07 | 从 `thick_bar/scripts` 直接调用 `run_thick_bar.py` 时，`PROJECT_ROOT` 被解析为 `...\3D_LCE_MAGNET\thick_bar`，导致 `ImportError: No module named benchmark_from_original` | 不改源码，改为从 `D:\Academy\shcolar` 或项目根目录调用，触发脚本内 fallback root |
| 2026-05-08 | 网格比较脚本第一次使用了错误的 case02 CSV 文件名 | 读取实际目录后修正为 `stage_m1c_2x_case02_bend_voxel_centers.csv` |
| 2026-05-08 | 标签比较脚本第一次假设 centerline CSV 列名为 `cx/cy/cz` | 读取表头后修正为 `x/y/z` |
