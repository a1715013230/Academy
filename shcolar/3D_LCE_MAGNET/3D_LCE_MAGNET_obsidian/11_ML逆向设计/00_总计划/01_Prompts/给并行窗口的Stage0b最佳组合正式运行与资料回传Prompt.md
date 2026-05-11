# 给并行窗口的 Prompt：Stage 0b 最佳并行组合正式运行与资料回传

## 0. 你的角色

你已经完成 `workers × job_cpus` 并行压测。现在你的任务不是继续讨论方案，而是用实测最佳组合正式跑完 Stage 0b，并把所有可核查资料完整回传。

请严格区分：

- 事实：来自命令输出、JSON、CSV、Abaqus 日志、进程观察。
- 推断：基于事实的判断。
- 估计：对剩余时间、吞吐量、资源占用的估算。
- 需验证：没有日志或结果文件支撑的内容。

禁止事项：

- 不重新设计 Stage 0b demo。
- 不改 ML 路线。
- 不改材料参数、网格、边界条件。
- 不删除历史结果。
- 不把 `.odb/.cae/.npy` 等大型文件复制到 Obsidian。
- 不只口头说“跑完了”，必须给出文件路径和关键数字。

## 1. 固定项目设置

| 项目 | 固定值 |
|---|---|
| 项目根目录 | `D:\Academy\shcolar\3D_LCE_MAGNET` |
| production 网格 | `6×4×4 C3D8H / voxel` |
| review 网格 | `8×4×4 C3D8H / voxel` |
| 边界条件 | `left_clamped` |
| 温度路径 | `25→80 °C` |
| manifest | `thick_bar\data\stage0b_demo_cases\stage0b_demo_manifest.csv` |
| 正式结果目录 | `thick_bar\result\stage0b_demo_cases\` |
| 压测结果目录 | `thick_bar\result\parallel_capacity_test\` |

## 2. 先填写压测最佳组合

在正式运行前，先把压测结果写成下面这张表。没有实测结果的格子写“无确切信息”，不能脑补。

| 场景 | workers | job_cpus | total_requested_cpus | success_rate | throughput cases/hour | 依据文件 |
|---|---:|---:|---:|---:|---:|---|
| production `6×4×4` | `<production_workers>` | `<production_job_cpus>` | ? | ? | ? | `parallel_capacity_summary.csv/json` |
| review `8×4×4` | `<review_workers>` | `<review_job_cpus>` | ? | ? | ? | `parallel_capacity_summary.csv/json` |
| D1 500 样本预估 | `<d1_workers>` | `<d1_job_cpus>` | ? | ? | ? | 压测外推，标注为估计 |

必须同时记录真实进程观察：

```text
workers=<production_workers>, job_cpus=<production_job_cpus> 时：
实际同时存在的 Abaqus/CAE 或 solver 相关进程数 = ?
是否确认多个独立 Abaqus job 并发 = 是 / 否
```

观察命令：

```powershell
Get-Process | Where-Object {
  $_.ProcessName -match 'abaqus|standard|pre|packager|SMA|cae|python'
} | Select-Object ProcessName,Id,CPU,WorkingSet64 | Sort-Object ProcessName
```

判据：

| 现象 | 处理 |
|---|---|
| 同时存在多个 Abaqus/CAE 或 solver 相关进程 | 正式运行可以继续 |
| 只有 1 个 Abaqus/CAE 进程 | 停止正式运行，先排查并行未生效 |
| 多个 Python 但只有 1 个 Abaqus | 读 `_parallel_logs`，检查 license、路径、工作目录 |
| 多个 Abaqus 但 CPU 总占用很低 | 降低 workers 或检查是否 I/O / license 等待 |

## 3. 正式运行 production

把 `<production_workers>` 和 `<production_job_cpus>` 替换成压测得到的最佳值。

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET

python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only production `
  --workers <production_workers> `
  --job-cpus <production_job_cpus> `
  --resume `
  --timeout 14400

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

运行中必须记录：

| 项目 | 记录 |
|---|---|
| start_time | ? |
| end_time | ? |
| wall_time | ? |
| workers | ? |
| job_cpus | ? |
| 实际并发 Abaqus 进程数 | ? |
| 最高内存占用估计 | ? |
| 是否出现 license error | 是 / 否 |
| 是否出现大量 abnormal termination | 是 / 否 |

production 完成后读取：

```powershell
Get-Content thick_bar\result\stage0b_demo_cases\summary\stage0b_summary.json
Import-Csv thick_bar\result\stage0b_demo_cases\summary\stage0b_case_metrics.csv | Group-Object run_status
```

必须回传 production 关键数字：

| 指标 | 数值 |
|---|---:|
| attempted_count | ? |
| completed_count | ? |
| failed_count | ? |
| convergence_rate_attempted | ? |
| mean_abaqus_elapsed_seconds | ? |
| max_tip_angle_deg | ? |
| max_twist_range_deg | ? |

## 4. production 失败样本处理

production 失败后不要直接全量重跑。先列出失败样本：

```powershell
Import-Csv thick_bar\result\stage0b_demo_cases\summary\stage0b_case_metrics.csv |
  Where-Object { $_.completed -ne 'True' -and $_.run_status -ne 'not_run' } |
  Select-Object case_id,case_name,source,family,run_status,summary_path
```

对失败样本逐个读：

```text
thick_bar\result\stage0b_demo_cases\<case_folder>\abaqus_console.log
thick_bar\result\stage0b_demo_cases\<case_folder>\*.msg
thick_bar\result\stage0b_demo_cases\<case_folder>\*.sta
thick_bar\result\stage0b_demo_cases\<case_folder>\anisotropic_mesh_run_summary.json
```

失败分类表：

| 类型 | 判据 |
|---|---|
| license 失败 | log 中出现 checkout / license error |
| timeout | 超过 timeout |
| Abaqus 未完成 | `.sta` 未出现 `THE ANALYSIS HAS COMPLETED SUCCESSFULLY` |
| extraction failed | ODB 有但 voxel center 或 label 提取失败 |
| C3D8H u-p 失败 | `.msg` 中 compatibility / volumetric / correction too large 反复出现 |
| excessive distortion | `.msg` 中出现 excessive distortion |

保守重跑命令模板：

```powershell
python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only production `
  --workers 2 `
  --job-cpus <production_job_cpus> `
  --indices <failed_case_ids_comma_separated> `
  --resume `
  --timeout 21600

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

重跑后仍失败的样本保留失败状态，不继续无限重跑。必须记录失败原因。

## 5. 正式运行 review

review 是 `8×4×4`，比 production 更重。默认用比 production 保守一档的 `workers`。把 `<review_workers>` 和 `<review_job_cpus>` 替换成压测建议值。

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET

python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only review `
  --workers <review_workers> `
  --job-cpus <review_job_cpus> `
  --resume `
  --timeout 14400

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

review 完成后读取：

```powershell
Import-Csv thick_bar\result\stage0b_demo_cases\summary\stage0b_review_comparisons.csv | Group-Object status
```

必须回传 review 关键数字：

| 指标 | 数值 |
|---|---:|
| review_attempted_count | ? |
| review_completed_count | ? |
| review_failed_count | ? |
| max_voxel_rmse_over_voxel_percent | ? |
| mean_voxel_rmse_over_voxel_percent | ? |
| max_tip_position_error_mm | ? |
| max_tip_tangent_angle_error_deg | ? |
| max_twist_section_rmse_deg | ? |

## 6. 最终必须回传的文件清单

不要打包大型 `.odb/.cae/.npy`。只回传轻量级证据文件和路径清单。

### 6.1 压测证据

必须回传或明确列出路径：

```text
thick_bar\result\parallel_capacity_test\parallel_capacity_summary.json
thick_bar\result\parallel_capacity_test\parallel_capacity_summary.csv
```

同时回传：

```text
workers × job_cpus 压测表
真实进程观察结果
最佳 production/review 组合
```

### 6.2 production 证据

必须回传或明确列出路径：

```text
thick_bar\result\stage0b_demo_cases\summary\stage0b_summary.json
thick_bar\result\stage0b_demo_cases\summary\stage0b_case_metrics.csv
thick_bar\result\stage0b_demo_cases\summary\stage0b_parallel_queue_*.json
thick_bar\result\stage0b_demo_cases\summary\stage0b_parallel_queue_summary_*.json
```

失败样本必须附：

```text
失败 case_id
失败 case_name
失败 folder
失败类型
.sta/.msg/abaqus_console.log 中的关键行摘要
```

### 6.3 review 证据

必须回传或明确列出路径：

```text
thick_bar\result\stage0b_demo_cases\summary\stage0b_review_comparisons.csv
```

### 6.4 Obsidian 更新

必须更新并回传路径：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_实验记录.md
```

Stage 0b 全部完成后，还必须更新：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_阶段总结.md
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\00_总计划\当前状态与下一步.md
```

## 7. Stage0b_实验记录.md 必须写入的内容

用下面结构写入：

```markdown
## Stage 0b 并行正式运行记录

### 环境

| 项 | 值 |
|---|---|
| 日期 | |
| 机器 | |
| CPU | |
| 物理核心 / 逻辑线程 | |
| 内存 | |
| Abaqus 版本 / 路径 | |
| license 状态 | |

### 压测结论

| workers | job_cpus | success_rate | throughput cases/hour | mean_case_time | 判断 |
|---:|---:|---:|---:|---:|---|

production 推荐：workers=?, job_cpus=?  
review 推荐：workers=?, job_cpus=?  
进程级并发确认：是 / 否  

### Production 运行结果

| 指标 | 数值 |
|---|---:|
| attempted_count | |
| completed_count | |
| failed_count | |
| convergence_rate_attempted | |
| wall_time | |

失败样本：

| case_id | case_name | family | 失败类型 | 证据 |
|---|---|---|---|---|

### Review 运行结果

| 指标 | 数值 |
|---|---:|
| review_completed_count | |
| max voxel RMSE / voxel size | |
| mean voxel RMSE / voxel size | |
| max tip error | |
| max twist section RMSE | |

### 对下一步影响

- 是否允许进入 Stage 0b 分析：
- 是否需要补跑：
- 是否影响 D0 pipeline：
```

## 8. 最终回复格式

请严格按以下结构回复：

### 1. 事实

- 环境检查结果。
- 压测表。
- production 运行结果。
- review 运行结果。
- 已更新文件。

### 2. 推断

- 当前最佳并行组合为什么成立。
- 失败样本是否集中在某类设计。
- 6×4×4 生产网格在 Stage 0b 中是否继续可用。

### 3. 估计

- 用该组合跑 D1 500 样本的预计 wall time。
- 用该组合跑 review 的预计 wall time。

### 4. 需验证

- 尚未完成的 case。
- 尚未定位的失败原因。
- 尚未完成的 review。

### 5. 下一步

只写具体下一步命令或分析任务，不扩展新研究方案。

