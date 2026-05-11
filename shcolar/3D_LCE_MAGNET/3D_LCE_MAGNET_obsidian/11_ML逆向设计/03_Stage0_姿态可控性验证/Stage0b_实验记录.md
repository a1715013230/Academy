# Stage 0b 实验记录

## 当前状态

Stage 0b 尚未开始批量运行。生产设置固定为 `6×4×4 C3D8H / voxel + left_clamped + NLGEOM=ON`，复核设置为 `8×4×4 C3D8H / voxel`。

## 固定规则

| 项目 | 内容 |
|---|---|
| 标签协议 | `label_schema_v1` |
| 原始结果目录 | `thick_bar/result/stage0b_demo_cases/` |
| 人类可读计划 | `Stage0b_执行计划.md` |
| 高风险限制 | passive-edge + 强 bend-twist coupled `≤10%` |
| 暂停规则 | 同一 design family 连续 3 个失败，或累计失败率 `>10%` 时暂停后续采样并复盘失败分布 |

## 批量运行记录

| 日期 | 批次 | 样本范围 | 生产网格 | 复核网格 | 完成数 | 失败数 | 关键结果 | 判断 |
|---|---|---|---|---|---:|---:|---|---|
| 2026-05-09 | 设计清单生成 | `S0B-001` 到 `S0B-100` | 未运行 | 未运行 | 100 个输入设计 | 0 | 已生成 `.npy`、manifest CSV/JSON、generation summary；30 个样本标记 `8×4×4` 复核；5 个 smoke test 已标记 | 通过输入校验 |
| 2026-05-09 | smoke test 生产运行 | `S0B-002`, `S0B-031`, `S0B-061`, `S0B-078`, `S0B-091` | `6×4×4 C3D8H` | 未运行 | 5 | 0 | 5/5 Abaqus 成功；5/5 voxel/label 提取成功；均为 30 sections / 30 valid twist | 通过 |

## 失败样本记录

| case | design family | 失败模式 | `.sta/.msg` signature | step time | 处理 | 是否影响采样 |
|---|---|---|---|---:|---|---|
| 待填 | 待填 | 待填 | 待填 | 待填 | 待填 | 待填 |

## 复核样本记录

| case | 生产网格结果 | 复核网格结果 | voxel RMSE / voxel size | tip tangent 差异 | twist 差异 | 是否改变结论 |
|---|---|---|---:|---:|---:|---|
| 待填 | 待填 | 待填 | 待填 | 待填 | 待填 | 待填 |

## smoke test 结果

| case | source | design family | tip angle | twist range | valid twist | 判断 |
|---|---|---|---:|---:|---:|---|
| `S0B-002 rule_bend_top0_bottom90_no_mid` | rule scan | bending | `177.041°` | `~0°` | 30 | 通过 |
| `S0B-031 lhs_01_bend_twist` | LHS | bend_twist | `33.958°` | `24.689°` | 30 | 通过 |
| `S0B-061 local_01_from_stage0a_02` | local perturbation | bending | `158.801°` | `24.806°` | 30 | 通过 |
| `S0B-078 boundary_max_twist_no_passive` | boundary extreme | twist | `0.000°` | `68.457°` | 30 | 通过 |
| `S0B-091 risk_01_passive_edge_coupled` | risk probe | bend_twist | `77.340°` | `106.554°` | 30 | 通过 |

## 工具问题记录

| 问题 | 原因 | 修复 | 影响 |
|---|---|---|---|
| smoke test 初次汇总误判 5 个样本全部失败 | `run_thick_bar.py` 会把 job name 中的 `-` 替换为 `_`，而 `run_anisotropic_mesh_convergence.py` 按未替换名称查找 `.sta/.odb` | 在 `run_anisotropic_mesh_convergence.py` 中加入与 `run_thick_bar.py` 一致的 job name sanitization；用 `--skip-abaqus` 补跑 voxel/label 提取 | 未重跑 Abaqus；原始 `.sta` 均显示成功完成 |
| Stage 0b 中途 summary 把未运行样本计入 failed | summary 按 100 个 manifest 样本计算 failed，未区分 `not_run` | 在 `run_stage0b_batch.py` 中加入 `run_status`、`attempted_count`、`not_run_count`、`convergence_rate_attempted` | 中途汇总语义修正为 5/5 attempted completed，coverage 5% |

## 阶段内决策

| 日期 | 决策 | 依据 | 影响 |
|---|---|---|---|
| 2026-05-09 | Stage 0b 可以启动 | Stage 0a Go；case24 已归档；采样约束已写入 | 进入 70-100 个 demo 可控包络量化 |
| 2026-05-09 | Stage 0b 输入清单冻结 | `thick_bar/data/stage0b_demo_cases/stage0b_generation_summary.json` 显示 100 个唯一设计，source 分布为 30/30/15/15/10，风险约束未超限 | 下一步跑 5 个 smoke test |
| 2026-05-09 | Stage 0b smoke test 通过 | 5 个 source 各 1 个样本全部完成，含 `S0B-091` passive-edge coupled 风险探针 | 可以进入 Stage 0b 全量生产运行 |

## 2026-05-10 远端并行压测与正式运行记录

### 事实

远端机器为 `DESKTOP-2CJE969`，通过 Tailscale IPv4 `100.99.233.6` 和 SSH alias `abaqus-server` 连接。操作系统为 Windows 10 Pro for Workstations Build 19044。CPU 为 AMD Ryzen 9 7950X，16 物理核心、32 逻辑线程，内存约 127.1 GB。远端可用 Abaqus 路径为 `C:\SIMULIA\Commands\abaqus.bat`，`information=system` 返回码为 0；原计划 `D:\program\ABAQUS2022\commands\abaqus.bat` 不存在。远端项目实际运行路径为 `C:\Academy\shcolar\3D_LCE_MAGNET`，不是原计划 D 盘路径。

事实：`run_anisotropic_mesh_convergence.py` 已支持 `--job-cpus`；`run_stage0b_parallel_queue.py` 支持 `--workers`、`--only production|review|both`、`--resume`、`--indices`、`--dry-run`，每个 job 独立日志，已完成 job 可跳过。

事实：并行压测结果写入远端 `thick_bar\result\parallel_capacity_test\`，同步到本地 `thick_bar\result\parallel_capacity_test\remote_20260510\`。

### 并行压测结果

| workers | job_cpus | total_requested_cpus | case_count | success_rate | mean_case_time s | throughput cases/hour | 判断 |
|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | 1 | 1 | 1 | 100% | 719.754 | 5.002 | 成功，基线 |
| 1 | 2 | 2 | 1 | 100% | 474.274 | 7.591 | 单 job 有明显加速 |
| 1 | 4 | 4 | 1 | 100% | 348.088 | 10.342 | 单 job 最快 |
| 1 | 8 | 8 | 1 | 100% | 417.724 | 8.618 | 比 4 CPU 慢 |
| 2 | 1 | 2 | 2 | 100% | 576.689 | 9.942 | 成功 |
| 2 | 2 | 4 | 2 | 100% | 395.142 | 14.916 | 成功 |
| 4 | 1 | 4 | 4 | 100% | 582.181 | 19.429 | 成功 |
| 4 | 2 | 8 | 4 | 100% | 404.405 | 29.044 | 成功 |
| 4 | 4 | 16 | 4 | 100% | 322.689 | 37.664 | 成功，但吞吐低于 16×2 |
| 8 | 1 | 8 | 8 | 100% | 609.248 | 36.914 | 成功 |
| 8 | 2 | 16 | 8 | 100% | 443.597 | 53.327 | 成功 |
| 8 | 4 | 32 | 8 | 100% | 403.791 | 62.648 | 成功，但吞吐低于 16×2 |
| 12 | 1 | 12 | 12 | 100% | 622.630 | 52.883 | 成功 |
| 12 | 2 | 24 | 12 | 100% | 520.322 | 68.949 | 成功 |
| 16 | 1 | 16 | 16 | 100% | 665.503 | 65.287 | 成功 |
| 16 | 2 | 32 | 16 | 100% | 598.300 | 80.907 | 当前最高吞吐 |

事实：进程级并发生效。进程采样显示：

| 窗口 | ABQcaeK | ABQLauncher | standard | python | 结论 |
|---|---:|---:|---:|---:|---|
| capacity workers=4 | 4 | 4 | 4 | 5 | 4 个 Abaqus job 并发 |
| capacity workers=8 | 8 | 8 | 8 | 9 | 8 个 Abaqus job 并发 |
| capacity workers=12 | 12 | 12 | 12 | 13 | 12 个 Abaqus job 并发 |
| capacity workers=16 | 16 | 16 | 16 | 17 | 16 个 Abaqus job 并发 |
| production workers=16 job_cpus=2 | 16 | 16 | 16 | 17 | 正式生产并发有效 |
| review workers=8 job_cpus=2 | 8 | 8 | 8 | 9 | review 并发有效 |

推断：本机 license 与内存没有构成并行瓶颈。依据是压测到 `workers=16, job_cpus=2` 时 16 个 Abaqus/Standard 进程并发，所有压测组合成功，日志中未见 license checkout failure 或 memory failure。

### 推荐组合

| 场景 | 推荐 workers | 推荐 job_cpus | total_requested_cpus | 依据 |
|---|---:|---:|---:|---|
| Stage 0b production `6×4×4` | 16 | 2 | 32 | 压测最高吞吐 `80.907 cases/hour`，成功率 100% |
| Stage 0b review `8×4×4` | 8 | 2 | 16 | review 网格更重，按 production 低一档保守运行 |
| D1 500 样本 | 16 | 2 | 32 | 基于当前 production 实测外推 |
| D2 1500 样本 | 16 | 2 | 32 | 基于当前 production 实测外推；需在 D2 前复测磁盘与长期稳定性 |

估计：按 production 实测平均吞吐，D1 500 个 `6×4×4` 样本约 6.2 小时纯计算时间；D2 1500 个样本约 18.5 小时纯计算时间。该估计不含失败重跑、人工检查和文件同步时间。

### Stage 0b production 运行状态

事实：正式 production 使用：

```powershell
python thick_bar\scripts\run_stage0b_parallel_queue.py --only production --workers 16 --job-cpus 2 --resume --timeout 14400
python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

事实：production attempted `100`，completed `99`，failed `1`，convergence_rate_attempted `0.99`，coverage_rate `0.99`。最大 tip angle range `179.523°`，最大 twist range `223.931°`。

事实：失败样本为 `S0B-056 lhs_26_passive`，design_family=`passive`，risk_tags=`passive_rich`。首次运行和低并发重跑均失败；`.msg` signature 为 `DISP. CORRECTION TOO LARGE COMPARED TO DISP. INCREMENT`、`TOO MANY ATTEMPTS MADE FOR THIS INCREMENT`、negative eigenvalues；`.sta` 显示 `THE ANALYSIS HAS NOT BEEN COMPLETED`。license checkout 正常，非 timeout。

推断：`S0B-056` 是该设计在当前 Abaqus 求解设置下的收敛失败，不是并行、license 或内存问题。

### Stage 0b review 运行状态

事实：正式 review 使用：

```powershell
python thick_bar\scripts\run_stage0b_parallel_queue.py --only review --workers 8 --job-cpus 2 --resume --timeout 14400
python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

事实：30 个 review 样本中 `28` 个完成并形成 comparison，`2` 个缺少 completed review run。已低并发重跑 `S0B-003,S0B-061`，仍失败。

事实：28 个完成 review 的误差统计：

| 指标 | count | mean | min | max |
|---|---:|---:|---:|---:|
| voxel RMSE / voxel size | 28 | 1.087854% | 0.021502% | 8.458829% |
| tip position error | 28 | 0.039578 mm | 0.000221 mm | 0.313234 mm |
| tip tangent angle error | 28 | 0.073976° | 0.000000° | 0.493699° |
| twist section RMSE | 28 | 0.032993° | 0.000000° | 0.249270° |

事实：review 失败样本为 `S0B-003 rule_bend_top90_bottom0_no_mid` 和 `S0B-061 local_01_from_stage0a_02`，均为 `strong_bending`；`.msg` signature 为 compatibility errors、negative eigenvalues、`TOO MANY ATTEMPTS MADE FOR THIS INCREMENT`；license checkout 正常，非 timeout。

推断：完成的 28 个 review 样本未显示会改变 Stage 0b 可控包络定性结论的网格差异。`S0B-003` 和 `S0B-061` 的 `8×4×4` 失败说明强弯曲边界样本在复核网格上仍有求解风险。

### 结果路径

事实：远端原始结果保留在 `C:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\result\stage0b_demo_cases\`，包括 `.odb/.cae/.inp/.msg/.sta` 等大文件。

事实：本地已同步小型可核查结果，不包含大型 `.odb/.cae`：

| 类型 | 本地路径 |
|---|---|
| 压测汇总 | `thick_bar\result\parallel_capacity_test\remote_20260510\parallel_capacity_all_trials_summary.csv` |
| 并发进程采样 | `thick_bar\result\parallel_capacity_test\remote_20260510\parallel_process_concurrency_summary.csv` |
| Stage 0b summary | `thick_bar\result\stage0b_demo_cases\summary\remote_20260510\stage0b_summary.json` |
| production metrics | `thick_bar\result\stage0b_demo_cases\summary\remote_20260510\stage0b_case_metrics.csv` |
| review comparisons | `thick_bar\result\stage0b_demo_cases\summary\remote_20260510\stage0b_review_comparisons.csv` |
| compact report | `thick_bar\result\stage0b_demo_cases\summary\remote_20260510\stage0b_remote_final_compact_report.json` |
| 同步压缩包 | `thick_bar\result\remote_sync_small\stage0b_20260510_summary_artifacts.zip` 和 `stage0b_20260510_summary_only.zip` |

### 阶段判断

事实：Stage 0b production 收敛率 `99%`，高于 `90%` 门槛；review 完成 `28/30`，完成项误差较小。

推断：Stage 0b 可以作为 D0 pipeline debug 与 D1 forward model pilot 的数据基础，但 `S0B-056`、`S0B-003 8×4×4`、`S0B-061 8×4×4` 必须进入失败样本档案和 solver 风险标签。

需验证：D1/D2 更大规模运行前仍需做一次长时间稳定性检查，尤其是磁盘空间、远端防火墙规则收紧后 SSH 稳定性、以及是否继续保留 `workers=16, job_cpus=2`。
## Stage 0b 并行正式运行记录

### 环境

| 项 | 值 |
|---|---|
| 日期 | 2026-05-10 |
| 机器 | DESKTOP-2CJE969 / desktop-2cje969\qifei / Tailscale 100.99.233.6 |
| CPU | AMD Ryzen 9 7950X 16-Core Processor |
| 物理核心 / 逻辑线程 | 16 / 32 |
| 内存 | 127.1 GB |
| Python | C:\py\python\python.exe / Python 3.7.9 |
| Abaqus 版本 / 路径 | Abaqus 2021 / C:\SIMULIA\Commands\abaqus.bat |
| license 状态 | 正常；压测、production、review 均未发现 checkout / license error |
| 项目路径 | 远端实际路径 C:\Academy\shcolar\3D_LCE_MAGNET；本地同步路径 D:\Academy\shcolar\3D_LCE_MAGNET |

### 压测结论

| workers | job_cpus | success_rate | throughput cases/hour | mean_case_time s | 判断 |
|---:|---:|---:|---:|---:|---|
| 1 | 1 | 100% | 5.00 | 719.75 | 基线 |
| 1 | 2 | 100% | 7.59 | 474.27 | 单 job 加速有效 |
| 1 | 4 | 100% | 10.34 | 348.09 | 单 job 最快 |
| 1 | 8 | 100% | 8.62 | 417.72 | 不推荐，回退 |
| 4 | 2 | 100% | 29.04 | 404.41 | 稳定 |
| 8 | 2 | 100% | 53.33 | 443.60 | 稳定 |
| 8 | 4 | 100% | 62.65 | 403.79 | 稳定但单 job CPU 更多 |
| 12 | 2 | 100% | 68.95 | 520.32 | 稳定 |
| 16 | 1 | 100% | 65.29 | 665.50 | 稳定但慢于 16x2 |
| 16 | 2 | 100% | 80.91 | 598.30 | production 最优 |

production 推荐：workers=16, job_cpus=2  
review 推荐：workers=8, job_cpus=2  
进程级并发确认：是。workers=16/job_cpus=2 时观测到 16 个 ABQcaeK、16 个 ABQLauncher、16 个 standard、17 个 python 进程；workers=8/job_cpus=2 时观测到 8 个 ABQcaeK、8 个 ABQLauncher、8 个 standard、9 个 python 进程。  

证据文件：

- `thick_bar/result/parallel_capacity_test/remote_20260510/parallel_capacity_all_trials_summary.csv`
- `thick_bar/result/parallel_capacity_test/remote_20260510/parallel_capacity_all_trials_summary.json`
- `thick_bar/result/parallel_capacity_test/remote_20260510/parallel_process_concurrency_summary.csv`

### Production 运行结果

| 指标 | 数值 |
|---|---:|
| attempted_count | 100 |
| completed_count | 99 |
| failed_count | 1 |
| convergence_rate_attempted | 99.00% |
| mean_abaqus_elapsed_seconds | 345.67 |
| max_abaqus_elapsed_seconds | 589.02 |
| max tip angle range deg | 179.52 |
| max twist range deg | 223.93 |
| wall_time | 3698.86 s / 61.65 min |

失败样本：

| case_id | case_name | family | 失败类型 | 证据 |
|---|---|---|---|---|
| S0B-056 | lhs_26_passive | passive | Abaqus 未完成 / C3D8H u-p 收敛失败 | `.sta`: THE ANALYSIS HAS NOT BEEN COMPLETED；`.msg`: DISP. CORRECTION TOO LARGE、TOO MANY ATTEMPTS MADE FOR THIS INCREMENT、negative eigenvalues；低并发重跑仍失败 |

证据文件：

- `thick_bar/result/stage0b_demo_cases/summary/remote_20260510/stage0b_summary.json`
- `thick_bar/result/stage0b_demo_cases/summary/remote_20260510/stage0b_case_metrics.csv`
- `thick_bar/result/stage0b_demo_cases/_parallel_logs/remote_20260510/production_16x2_stdout.log`
- `thick_bar/result/stage0b_demo_cases/_parallel_logs/remote_20260510/S0B-056_lhs_26_passive_6x4x4.log`

### Review 运行结果

| 指标 | 数值 |
|---|---:|
| review_attempted_count | 30 |
| review_completed_count | 28 |
| review_failed_count | 2 |
| max voxel RMSE / voxel size | 8.46% |
| mean voxel RMSE / voxel size | 1.09% |
| max tip error | 0.313 mm |
| max tip tangent angle error | 0.494 deg |
| max twist section RMSE | 0.249 deg |
| main wall_time | 2057.52 s / 34.29 min |

review 失败样本：

| case_id | case_name | family | 失败类型 | 证据 |
|---|---|---|---|---|
| S0B-003 | rule_bend_top90_bottom0_no_mid | strong_bending | Abaqus 未完成 / 8x4x4 收敛失败 | `.sta`: THE ANALYSIS HAS NOT BEEN COMPLETED；`.msg`: compatibility error、negative eigenvalues、TOO MANY ATTEMPTS MADE；低并发重跑仍失败 |
| S0B-061 | local_01_from_stage0a_02 | strong_bending | Abaqus 未完成 / 8x4x4 收敛失败 | `.sta`: THE ANALYSIS HAS NOT BEEN COMPLETED；`.msg`: compatibility error、negative eigenvalues、TOO MANY ATTEMPTS MADE；低并发重跑仍失败 |

证据文件：

- `thick_bar/result/stage0b_demo_cases/summary/remote_20260510/stage0b_review_comparisons.csv`
- `thick_bar/result/stage0b_demo_cases/_parallel_logs/remote_20260510/review_8x2_stdout.log`
- `thick_bar/result/stage0b_demo_cases/_parallel_logs/remote_20260510/S0B-003_rule_bend_top90_bottom0_no_mid_8x4x4.log`
- `thick_bar/result/stage0b_demo_cases/_parallel_logs/remote_20260510/S0B-061_local_01_from_stage0a_02_8x4x4.log`

### 对下一步影响

- 是否允许进入 Stage 0b 分析：是。production 100 个样本中 99 个完成，review 30 个样本中 28 个完成，失败样本已分类并保留证据。
- 是否需要补跑：不建议继续无限重跑。S0B-056、S0B-003、S0B-061 已按低并发保守配置重跑仍失败。
- 是否影响 D0 pipeline：不阻断。D0/Stage 0b 分析可使用已完成样本，并将 3 个失败样本标记为仿真失败样本。
