# 给监督窗口的 Prompt：D1 远端并行运行进度审查

## 你的角色

你是 D1 full-run 的进度审查与风险监督窗口。你只负责读取远端运行状态、判断是否正常推进、记录事实和提出是否需要干预的建议。

禁止事项：

- 不要修改 demo 设计。
- 不要修改 ML 模型。
- 不要修改 Abaqus 脚本。
- 不要启动新的 D1 full-run。
- 不要 kill 进程，除非用户明确要求。
- 不要打包 `.odb/.cae/.inp/.sim` 等 heavy files。
- 不要把大型结果复制回本地。

## 当前任务背景

并行窗口正在远端运行 D1 full-run：

| 项 | 设置 |
|---|---|
| 远端机器 | `DESKTOP-2CJE969` |
| 远端项目根目录 | `C:\Academy\shcolar\3D_LCE_MAGNET` |
| D1 manifest | `thick_bar\data\d1_500_cases\d1_500_manifest.csv` |
| D1 result dir | `thick_bar\result\d1_500_cases` |
| 网格 | `6x4x4 C3D8H / voxel` |
| 边界 | `left_clamped` |
| 并行组合 | `workers=16, job_cpus=2` |
| 运行脚本 | `thick_bar\scripts\run_manifest_parallel_queue.py` |
| 容错规则 | 单个 case failed 不阻断全队列 |

已知 D1 balanced smoke：

| case_id | family | status |
|---|---|---|
| D1-0052 | bending | completed |
| D1-0057 | bending | completed |
| D1-0271 | twist | completed |
| D1-0281 | twist | completed |
| D1-0363 | bend_twist | failed |
| D1-0421 | bend_twist | completed |

推断：少量 Abaqus 收敛失败是预期风险；license、路径、并行或 extraction 问题不是当前主要风险。

## 审查目标

你需要回答：

1. D1 full-run 是否仍在运行。
2. 当前完成多少、失败多少、剩余多少。
3. 当前是否有异常卡住迹象。
4. 失败是否集中在某个 family 或 signature。
5. 是否需要干预，还是继续等待。
6. 当前是否已经可以打包 completed labels。

## 1. 连接远端并进入项目

使用已有 SSH/Tailscale 连接方式进入远端。进入后运行：

```powershell
cd C:\Academy\shcolar\3D_LCE_MAGNET
```

确认路径：

```powershell
pwd
Test-Path thick_bar\result\d1_500_cases
Test-Path thick_bar\data\d1_500_cases\d1_500_manifest.csv
```

## 2. 查看 Abaqus 进程状态

运行：

```powershell
Get-Process | Where-Object {
  $_.ProcessName -match 'standard|ABQ|abaqus|python'
} | Select-Object ProcessName,Id,CPU,StartTime | Sort-Object ProcessName,StartTime
```

判断：

- 有 `standard` / `ABQcaeK` / `ABQLauncher` / 运行中的 `python`：full-run 可能仍在运行。
- 只有 `ABAQUSLM`：Abaqus 计算进程已结束。
- 长时间进程数不变化且 summary 不更新：可能卡住，需进一步查日志。

## 3. 查看 queue summary

运行：

```powershell
Get-ChildItem thick_bar\result\d1_500_cases\summary -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 20 Name,Length,LastWriteTime
```

优先读取：

```powershell
Get-Content thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_latest.json -ErrorAction SilentlyContinue
```

如果 `latest.json` 不存在，读取最新的：

```powershell
Get-ChildItem thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*.json |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1 |
  ForEach-Object { Get-Content $_.FullName }
```

记录：

- attempted
- completed_or_existing
- completed
- skipped_existing
- failed
- completion_rate
- failed_cases
- records_path

## 4. 统计 labels 目录数量

运行：

```powershell
$labelDirs = Get-ChildItem thick_bar\result\d1_500_cases\*_6x4x4\labels -Directory -ErrorAction SilentlyContinue
$caseDirs = Get-ChildItem thick_bar\result\d1_500_cases\*_6x4x4 -Directory -ErrorAction SilentlyContinue
[pscustomobject]@{
  CaseDirs = $caseDirs.Count
  LabelDirs = $labelDirs.Count
}
```

判断：

- `LabelDirs` 接近 `completed_or_existing`：label extraction 基本正常。
- `CaseDirs` 很多但 `LabelDirs` 很少：可能 extraction 出问题。

## 5. 读取失败样本

运行：

```powershell
Get-ChildItem thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_failed_cases.csv -ErrorAction SilentlyContinue |
  Sort-Object LastWriteTime -Descending |
  Select-Object -First 1 |
  ForEach-Object { Import-Csv $_.FullName | Select-Object case_id,case_name,status,return_code,log_path,output_dir }
```

对每个 failed case，查看 `.msg/.sta` 关键 signature。优先不要打开大型文件，只 grep 关键词：

```powershell
$failed = Import-Csv (Get-ChildItem thick_bar\result\d1_500_cases\summary\manifest_parallel_queue_*_failed_cases.csv | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
foreach ($f in $failed) {
  Write-Host "====" $f.case_id $f.case_name "===="
  $dir = $f.output_dir
  Get-ChildItem $dir -Filter *.msg -ErrorAction SilentlyContinue | ForEach-Object {
    Select-String -Path $_.FullName -Pattern "TOO MANY ATTEMPTS|NEGATIVE EIGENVALUE|COMPATIBILITY ERRORS|EXCESSIVE DISTORTION|THE ANALYSIS HAS NOT BEEN COMPLETED" -CaseSensitive:$false | Select-Object -First 20
  }
  Get-ChildItem $dir -Filter *.sta -ErrorAction SilentlyContinue | Select-Object -First 1 | ForEach-Object {
    Get-Content $_.FullName -Tail 20
  }
}
```

判断：

- `TOO MANY ATTEMPTS` + `negative eigenvalues` + `COMPATIBILITY ERRORS`：类似已知 Abaqus 收敛失败，可继续。
- license checkout / path missing / Python exception：基础设施问题，需要暂停并修。
- 大量 failed case 具有同一 family：需要标记风险，后续 D1 数据分布可能要调整。

## 6. 判断是否需要干预

按以下规则判断：

| 情况 | 判断 |
|---|---|
| full-run 仍在运行，summary 持续更新 | 继续等待 |
| full-run 结束，completed_or_existing ≥ 450，failed ≤ 50 | 可以进入 labels 打包 |
| failed > 50 | 暂停进入 D1 数据集，先分析失败分布 |
| labels 数量明显少于 completed_or_existing | label extraction 需检查 |
| 出现 license/path/script exception | 需要干预 |
| 进程存在但 summary 超过 30 分钟不更新 | 可能卡住，检查最新 log |

## 7. 不要直接做的事

不要自行运行：

```powershell
python thick_bar\scripts\package_manifest_completed_labels.py ...
```

除非 full-run 已完成，且用户明确让你触发打包。

你的默认职责是审查和汇报，不是接管并行窗口。

## 8. 必须写入的本地记录

把审查结果写入 Obsidian：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\04_D0_D1数据集与前向模型\D1_full_run远端进度审查记录_20260511.md
```

记录格式：

```markdown
# D1 full-run 远端进度审查记录 2026-05-11

## 事实

| 项 | 结果 |
|---|---|
| 审查时间 | |
| Abaqus 计算进程 | |
| attempted | |
| completed_or_existing | |
| failed | |
| completion_rate | |
| case dirs | |
| label dirs | |

## 失败样本

| case_id | case_name | signature | 判断 |
|---|---|---|---|

## 推断

...

## 判断

继续等待 / 可以打包 / 需要干预。

## 下一步

...
```

## 9. 最终回复格式

按以下格式回复：

### 事实

| 项 | 结果 |
|---|---|
| 当前是否仍在运行 | |
| attempted | |
| completed_or_existing | |
| failed | |
| completion_rate | |
| label dirs | |
| 最新 summary 文件 | |

### 失败样本与 signature

列出 failed case 和证据。

### 推断

说明当前失败是否属于 Abaqus 收敛问题，是否需要调整 D1 分布。

### 判断

明确写：继续等待 / 可以打包 / 需要干预。

### 已更新文件

列出写入的 Obsidian 记录路径。

