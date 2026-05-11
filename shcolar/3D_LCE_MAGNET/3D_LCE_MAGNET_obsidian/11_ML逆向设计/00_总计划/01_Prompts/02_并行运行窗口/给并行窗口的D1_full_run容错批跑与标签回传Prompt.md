# 给并行窗口的 Prompt：D1 full-run 容错批跑与标签回传

## 你的角色

你只负责远端 Abaqus 批量运行、轻量标签打包和结果回传。不要改 demo 设计、不要改 ML 模型、不要打包 `.odb/.cae/.inp/.sim` 等 heavy files。

## 固定环境

| 项 | 设置 |
|---|---|
| 远端项目根目录 | `C:\Academy\shcolar\3D_LCE_MAGNET` |
| Abaqus | `C:\SIMULIA\Commands\abaqus.bat` |
| D1 manifest | `thick_bar\data\d1_500_cases\d1_500_manifest.csv` |
| D1 design dir | `thick_bar\data\d1_500_cases` |
| D1 result dir | `thick_bar\result\d1_500_cases` |
| production 网格 | `6x4x4 C3D8H / voxel` |
| 边界 | `left_clamped` |
| 推荐并行 | `workers=16, job_cpus=2` |

## 已知 smoke 结果

事实：新的 D1 balanced smoke 已完成。

| case_id | family | status | elapsed s |
|---|---|---|---:|
| D1-0052 | bending | completed | 357.162 |
| D1-0057 | bending | completed | 366.334 |
| D1-0271 | twist | completed | 367.145 |
| D1-0281 | twist | completed | 368.578 |
| D1-0363 | bend_twist | failed | 405.812 |
| D1-0421 | bend_twist | completed | 477.814 |

失败样本 `D1-0363` signature：

```text
THE ANALYSIS HAS NOT BEEN COMPLETED
TOO MANY ATTEMPTS MADE FOR THIS INCREMENT
negative eigenvalues
COMPATIBILITY ERRORS
```

推断：D1 链路可用；失败来自个别设计的 Abaqus 收敛问题，不是并行、license、路径或 label extraction 问题。

## 关键要求

新版 `run_manifest_parallel_queue.py` 已支持容错：

- 单个 case failed 不阻断全队列。
- 默认 full-run 即使有 failed case 也退出码为 0。
- 失败样本写入 `manifest_parallel_queue_*_failed_cases.csv/json`。
- 汇总写入 `manifest_parallel_queue_*_summary.json` 和 `manifest_parallel_queue_latest.json`。

因此 full-run 不要因为少量 Abaqus 收敛失败而中止。只要不是 license、路径、脚本崩溃或大量失败，就继续跑完 500。

## 1. 代码同步检查

运行：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
python thick_bar\scripts\run_manifest_parallel_queue.py --help
python thick_bar\scripts\package_manifest_completed_labels.py --help
```

必须看到：

```text
--strict-exit-code
--manifest
--result-root
--output
```

## 2. D1 full-run

运行：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
python thick_bar\scripts\run_manifest_parallel_queue.py `
  --manifest thick_bar\data\d1_500_cases\d1_500_manifest.csv `
  --design-dir thick_bar\data\d1_500_cases `
  --result-root thick_bar\result\d1_500_cases `
  --workers 16 `
  --job-cpus 2 `
  --resume
```

不要加 `--strict-exit-code`。这次需要容错跑完队列。

完成后检查：

```powershell
Get-ChildItem thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_summary.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-ChildItem thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_failed_cases.csv | Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_latest.json
```

记录：

- attempted
- completed_or_existing
- failed
- completion_rate
- failed_cases
- wall time

## 3. D1 completed labels 轻量打包

运行：

```powershell
python thick_bar\scripts\package_manifest_completed_labels.py `
  --manifest thick_bar\data\d1_500_cases\d1_500_manifest.csv `
  --result-root thick_bar\result\d1_500_cases `
  --output thick_bar\result\remote_sync_small\d1_500_completed_labels.zip `
  --mesh 6x4x4
```

检查 zip：

```powershell
@'
import zipfile
from pathlib import Path
p = Path(r"thick_bar\result\remote_sync_small\d1_500_completed_labels.zip")
with zipfile.ZipFile(p) as z:
    names = z.namelist()
heavy = [n for n in names if n.lower().endswith((".odb", ".cae", ".inp", ".sim", ".prt", ".mdl", ".stt", ".res", ".dat", ".com", ".lck"))]
print("file_count", len(names))
print("heavy_files", heavy)
print("\n".join(names[:20]))
'@ | python -
```

通过标准：

```text
heavy_files []
```

## 4. 必须回传的轻量文件

回传以下文件，不要回传 heavy files：

```text
thick_bar\result\remote_sync_small\d1_500_completed_labels.zip
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_latest.json
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_summary.json
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_failed_cases.csv
thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_failed_cases.json
```

## 5. 最终回复格式

按下面格式回复：

### 事实

| 项 | 结果 |
|---|---|
| D1 attempted | |
| completed_or_existing | |
| failed | |
| completion_rate | |
| wall time | |
| zip path | |
| zip file_count | |
| heavy_files | |

### 失败样本

列出 failed case，并给出 `.msg/.sta` 关键 signature。

### 推断

说明失败是否集中在某个 family，是否像 `D1-0363` 一样属于 Abaqus 收敛问题。

### 已回传文件

列出实际回传的轻量文件路径。

### 需验证

指出 full-run 吞吐量外推是否成立，以及 D1 数据集是否足够进入 forward surrogate pilot。
