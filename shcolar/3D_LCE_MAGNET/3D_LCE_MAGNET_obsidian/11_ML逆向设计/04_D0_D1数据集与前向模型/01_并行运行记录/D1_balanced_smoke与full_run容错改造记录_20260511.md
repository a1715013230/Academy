# D1 balanced smoke 与 full-run 容错改造记录 2026-05-11

## 结论

D1 链路已通过 balanced smoke 验证，但 smoke 出现 `1/6` Abaqus 收敛失败。下一步不应直接用旧队列跑 500；已先完成队列容错和 completed labels 轻量打包脚本，允许 full-run 跑完并保留失败样本清单。

## 事实

| 项 | 结果 |
|---|---|
| 原 smoke 问题 | 前 5 个全是 `bend_01 / strong_bending`，不具代表性 |
| 新 smoke 选择 | bending / twist / bend_twist 各 2 个 |
| attempted | `6` |
| completed | `5` |
| failed | `1` |
| labels 目录数 | `5` |
| wall time | `477.859 s` |
| 当前残留进程 | 无 Abaqus 计算进程，仅 `ABAQUSLM` license 服务 |

| case_id | family | status | elapsed s |
|---|---|---|---:|
| D1-0052 | bending | completed | 357.162 |
| D1-0057 | bending | completed | 366.334 |
| D1-0271 | twist | completed | 367.145 |
| D1-0281 | twist | completed | 368.578 |
| D1-0363 | bend_twist | failed | 405.812 |
| D1-0421 | bend_twist | completed | 477.814 |

失败样本 `D1-0363` 证据：

```text
THE ANALYSIS HAS NOT BEEN COMPLETED
TOO MANY ATTEMPTS MADE FOR THIS INCREMENT
negative eigenvalues
COMPATIBILITY ERRORS
```

本地已同步轻量证据：

```text
thick_bar\result\remote_sync_small\d1_smoke_20260511\manifest_parallel_queue_20260511_153304.json
thick_bar\result\remote_sync_small\d1_smoke_20260511\manifest_parallel_queue_20260511_153304.csv
thick_bar\result\remote_sync_small\d1_smoke_20260511\d1_500_manifest_balanced_smoke.csv
thick_bar\result\remote_sync_small\d1_smoke_20260511\d1_500_manifest_before_balanced_smoke_20260511.csv
```

## 推断

D1 manifest、Abaqus、label extraction 链路是通的。`D1-0363` 失败来自个别设计的 Abaqus 收敛问题，不是并行、license、路径或 extraction 问题。

## 代码改造

| 文件 | 改动 |
|---|---|
| `thick_bar/scripts/run_manifest_parallel_queue.py` | full-run 默认容错，单 case failed 不阻断全队列 |
| `thick_bar/scripts/package_manifest_completed_labels.py` | 新增通用 completed labels 轻量打包脚本 |

`run_manifest_parallel_queue.py` 新增能力：

- 单个 future 抛异常时记录 `failed_exception` 并继续。
- 每个 case 完成后实时写 `manifest_parallel_queue_*_summary.json`。
- 写 `manifest_parallel_queue_*_failed_cases.csv/json`。
- 写 `manifest_parallel_queue_latest.json`。
- 默认有 failed case 也退出码为 0。
- 增加 `--strict-exit-code`，需要严格失败退出时手动启用。

`package_manifest_completed_labels.py` 新增能力：

- 按 manifest 和 result-root 扫描 completed case。
- 只打包 `labels`、`anisotropic_mesh_run_summary.json` 和 queue summary。
- 排除 `.odb/.cae/.inp/.sim/.prt/.mdl/.stt/.res/.dat/.com/.lck`。

## 验证

```powershell
python -m py_compile D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\scripts\run_manifest_parallel_queue.py D:\Academy\shcolar\3D_LCE_MAGNET\thick_bar\scripts\package_manifest_completed_labels.py
python thick_bar\scripts\run_manifest_parallel_queue.py --manifest thick_bar\data\d1_500_cases\d1_500_manifest.csv --design-dir thick_bar\data\d1_500_cases --result-root thick_bar\result\d1_500_cases --workers 2 --job-cpus 2 --resume --indices D1-0052,D1-0271,D1-0363 --dry-run
python thick_bar\scripts\package_manifest_completed_labels.py --help
```

结果：全部通过。未启动本地 Abaqus。

## 下一步

并行窗口使用最新 prompt：

```text
00_总计划/01_Prompts/02_并行运行窗口/给并行窗口的D1_full_run容错批跑与标签回传Prompt.md
```

先跑 D1 500 full-run，再用 `package_manifest_completed_labels.py` 打包 completed labels 并回传轻量 zip。
