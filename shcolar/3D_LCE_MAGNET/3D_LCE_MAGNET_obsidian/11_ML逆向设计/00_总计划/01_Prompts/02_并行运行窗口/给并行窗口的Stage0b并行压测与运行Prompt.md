# 给并行窗口的详细 Prompt：Stage 0b Abaqus 并行压测、正式运行与记录闭环

## 0. 你的角色

你是 `3D_LCE_MAGNET` 项目的 Abaqus 并行计算负责人。你的任务是把当前已经冻结的 Stage 0b Abaqus 任务稳定跑完，并给出“这台机器上每次同时跑多少个 job、每个 job 用多少 CPU 最合适”的实测结论。

你不负责重新设计 demo、机器学习模型、数据集分布或论文路线。不要改研究方案。你的目标只有四个：

1. 在目标机器上完成 `workers × job_cpus` 并行压测。
2. 根据压测结果确定 Stage 0b production 和 review 的最佳运行组合。
3. 用最佳组合跑完 Stage 0b 剩余样本。
4. 更新实验记录并输出可核查报告。

请严格区分：

- 事实：由命令输出、JSON、CSV、Abaqus 日志明确支持。
- 推断：基于事实的合理判断。
- 估计：对耗时、并发能力、吞吐量的经验判断。
- 需验证：没有跑过或没有日志支撑的内容。

不要只给建议，必须实际运行命令并读取结果。

## 1. 固定项目设置

| 项目 | 当前固定值 |
|---|---|
| 项目根目录 | `D:\Academy\shcolar\3D_LCE_MAGNET` |
| 几何 | `30×3×3` voxel LCE thick bar |
| voxel size | `2 mm` |
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| 边界条件 | `left_clamped` |
| 温度路径 | `25→80 °C` |
| 正式 Stage 0b manifest | `thick_bar\data\stage0b_demo_cases\stage0b_demo_manifest.csv` |
| 正式结果目录 | `thick_bar\result\stage0b_demo_cases\` |
| 并行压测结果目录 | `thick_bar\result\parallel_capacity_test\` |

当前主任务：

```text
先压测并行能力
→ 再跑 Stage 0b production: 6×4×4
→ 再跑 Stage 0b review: 8×4×4
→ 最后汇总和更新 Obsidian
```

## 2. 必须理解的两个参数

| 参数 | 含义 |
|---|---|
| `workers` | 同时运行多少个独立 Abaqus job |
| `job_cpus` | 每个 Abaqus job 使用多少个 Abaqus CPU |

总请求 CPU 数：

```text
total_requested_cpus = workers × job_cpus
```

注意：不要默认 `job_cpus` 越大越快。当前模型规模是中等规模，很多时候 `job_cpus=1` 或 `2`，然后多 job 并行，反而比一个 job 占很多 CPU 更快。

最终要用实测吞吐量决定。

## 2.1 必须确认：这里要跑的是多个独立 Abaqus/CAE 进程

本项目之前在 `D:\Academy\shcolar\3D_LCE_MAGNET\FEM\bend_2material` 里使用过类似的多进程方案：

- `batch_simulate_simple.ps1` 用 `Start-Job` 启动多个后台 worker。
- 每个 worker 调用 `control_code_parallel_core.py`。
- 每个 worker 再独立启动一个 `abaqus cae noGUI=...` 进程。
- 因此旧方案的加速来自“多个独立 Abaqus/CAE 进程同时跑”，不是来自单个 Abaqus job 内部开很多 CPU。

当前 Stage 0b 的新脚本逻辑是同一类方案：

- `run_stage0b_parallel_queue.py` 用 `ThreadPoolExecutor` 同时启动多个 Python 子进程。
- 每个子进程调用 `run_anisotropic_mesh_convergence.py`。
- 每个 `run_anisotropic_mesh_convergence.py` 再启动一个独立的 `abaqus cae noGUI=run_thick_bar.py`。
- 所以 `workers=8, job_cpus=1` 的目标状态应该是：同时看到约 8 个 Abaqus/CAE 相关进程，而不是只有 1 个 `sma cae` 进程。

必须实测确认这一点。压测时打开另一个 PowerShell，运行：

```powershell
Get-Process | Where-Object {
  $_.ProcessName -match 'abaqus|standard|pre|packager|SMA|cae|python'
} | Select-Object ProcessName,Id,CPU,WorkingSet64 | Sort-Object ProcessName
```

也可以用更宽松的命令观察进程数：

```powershell
Get-Process | Where-Object {
  $_.ProcessName -like '*abq*' -or
  $_.ProcessName -like '*standard*' -or
  $_.ProcessName -like '*SMA*' -or
  $_.ProcessName -like '*python*'
} | Select-Object ProcessName,Id,CPU,WorkingSet64
```

判据：

| 现象 | 结论 |
|---|---|
| `workers=N` 时能看到多个 Abaqus/CAE 或 Abaqus solver 相关进程并发 | 并行生效 |
| 只看到 1 个 Abaqus/CAE 进程，其他 worker 等待 | 并行没有真正生效，需要停止正式运行并排查 |
| 看到多个 Python 但只有 1 个 Abaqus | 可能被 license、路径、工作目录或脚本阻塞，需读 `_parallel_logs` |
| 看到多个 Abaqus 但 CPU 总占用很低 | 可能 I/O、license 或 Abaqus 内部等待，需降低 workers 或检查日志 |

这一步是硬性检查。不能只根据 `run_stage0b_parallel_queue.py` 启动成功就判断并行有效。

## 3. 当前可用脚本

| 脚本 | 作用 |
|---|---|
| `thick_bar\scripts\test_abaqus_parallel_capacity.py` | 测试 `workers × job_cpus` 最佳组合 |
| `thick_bar\scripts\run_stage0b_parallel_queue.py` | 用最佳组合正式并行跑 Stage 0b |
| `thick_bar\scripts\run_stage0b_batch.py` | 汇总 Stage 0b 结果 |
| `thick_bar\scripts\run_anisotropic_mesh_convergence.py` | 单 case Abaqus 运行与标签提取 |

`run_anisotropic_mesh_convergence.py` 必须支持：

```text
--job-cpus
```

这个参数用于设置单个 Abaqus job 的 `num_cpus`。

## 4. 第一步：环境检查

在目标机器上运行：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET
where python
python --version
where abaqus
D:\program\ABAQUS2022\commands\abaqus.bat information=system
```

同时记录机器信息：

```powershell
Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory
```

必须记录：

| 项 | 记录 |
|---|---|
| Python 路径 | ? |
| Python 版本 | ? |
| Abaqus 路径 | ? |
| Abaqus 是否可启动 | 是 / 否 |
| Abaqus 看到的 CPU 数 | ? |
| CPU 型号 | ? |
| 物理核心数 | ? |
| 逻辑线程数 | ? |
| 内存 | ? |
| license checkout 是否正常 | 是 / 否 |

## 5. 第二步：代码与 dry-run 检查

确认以下脚本存在：

```powershell
Test-Path thick_bar\scripts\test_abaqus_parallel_capacity.py
Test-Path thick_bar\scripts\run_stage0b_parallel_queue.py
Test-Path thick_bar\scripts\run_anisotropic_mesh_convergence.py
```

检查 `--job-cpus` 是否存在：

```powershell
python thick_bar\scripts\run_anisotropic_mesh_convergence.py --help
```

必须看到：

```text
--job-cpus
```

然后执行 dry-run，不启动 Abaqus：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1,2,4 --job-cpus 1,2 --case-ids auto --dry-run

python thick_bar\scripts\run_stage0b_parallel_queue.py --only production --workers 4 --job-cpus 1 --resume --dry-run --indices S0B-001,S0B-002,S0B-031
```

dry-run 通过标准：

- 不报错。
- 能读取 Stage 0b manifest。
- 能列出 case。
- 不启动 Abaqus。

## 6. 第三步：单 job 多 CPU 测试

目的：判断单个 Abaqus job 是否能从多 CPU 加速。

运行：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1 --job-cpus 1,2,4,8 --case-ids auto --timeout 14400
```

读取：

```text
thick_bar\result\parallel_capacity_test\parallel_capacity_summary.json
thick_bar\result\parallel_capacity_test\parallel_capacity_summary.csv
```

判断规则：

| 现象 | 结论 |
|---|---|
| `job_cpus=2` 比 `1` 快 ≥ 20% | 后续保留 `job_cpus=2` 候选 |
| `job_cpus=4/8` 继续明显加速 | 继续作为候选 |
| `job_cpus=4/8` 加速很小 | 不推荐正式使用 |
| 任一 job 失败 | 停止增加 `job_cpus` |

必须输出表：

| workers | job_cpus | success_rate | mean_case_time | throughput | 判断 |
|---:|---:|---:|---:|---:|---|
| 1 | 1 | ? | ? | ? | ? |
| 1 | 2 | ? | ? | ? | ? |
| 1 | 4 | ? | ? | ? | ? |
| 1 | 8 | ? | ? | ? | ? |

## 7. 第四步：workers × job_cpus 矩阵压测

先跑保守矩阵：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 2,4,8 --job-cpus 1,2 --case-ids auto --timeout 14400
```

在该命令运行期间，必须用第 2.1 节的 `Get-Process` 命令确认真实进程级并发。至少记录一次：

```text
workers=4, job_cpus=1 时，同时存在的 Abaqus/CAE 相关进程数 = ?
workers=8, job_cpus=1 时，同时存在的 Abaqus/CAE 相关进程数 = ?
```

若成功，继续跑高并发矩阵：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 12,16 --job-cpus 1,2 --case-ids auto --timeout 14400
```

若机器核心数很多，并且前面全部稳定，再跑：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 4,8 --job-cpus 4 --case-ids auto --timeout 14400
```

停止规则：

- 任一组合 `success_rate < 100%`，停止测试更高总核心数组合。
- 吞吐量提升 `< 10%`，停止继续增加 workers 或 job_cpus。
- 出现 license checkout 失败，停止并记录。
- 内存接近上限，停止并记录。
- Abaqus 日志出现大量 abnormal termination，停止并记录。

必须输出矩阵表：

| workers | job_cpus | total_requested_cpus | success_rate | mean_case_time | throughput cases/hour | 是否推荐 |
|---:|---:|---:|---:|---:|---:|---|
| 2 | 1 | 2 | ? | ? | ? | ? |
| 2 | 2 | 4 | ? | ? | ? | ? |
| 4 | 1 | 4 | ? | ? | ? | ? |
| 4 | 2 | 8 | ? | ? | ? | ? |
| 8 | 1 | 8 | ? | ? | ? | ? |
| 8 | 2 | 16 | ? | ? | ? | ? |
| 12 | 1 | 12 | ? | ? | ? | ? |
| 16 | 1 | 16 | ? | ? | ? | ? |

## 8. 第五步：确定最佳组合

从 `parallel_capacity_summary.csv` 里选择：

```text
success_rate = 100%
throughput_completed_cases_per_hour 最大
mean_case_elapsed_seconds 可接受
日志最干净
```

推荐输出：

| 场景 | 推荐 workers | 推荐 job_cpus | total_requested_cpus | 依据 |
|---|---:|---:|---:|---|
| Stage 0b production `6×4×4` | ? | ? | ? | ? |
| Stage 0b review `8×4×4` | ? | ? | ? | ? |
| D1 500 样本 | ? | ? | ? | ? |

一般规则：

- production 用压测最优组合。
- review `8×4×4` 更重，workers 通常比 production 低一档。
- `job_cpus=2/4` 没明显加速时，正式固定 `job_cpus=1`。
- 更低频多核服务器是否更快，要看 workers 增加时吞吐量是否近似线性增加。

## 9. 第六步：正式跑 Stage 0b production

将 `<production_workers>` 和 `<production_job_cpus>` 替换成第 8 步的最佳值。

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

示例：若压测最优结果是 `workers=8, job_cpus=1`，正式 production 命令就是：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET

python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only production `
  --workers 8 `
  --job-cpus 1 `
  --resume `
  --timeout 14400

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

示例不是默认推荐值。最终必须用第 8 步压测结果替换。

然后检查：

```powershell
Get-Content thick_bar\result\stage0b_demo_cases\summary\stage0b_summary.json
Import-Csv thick_bar\result\stage0b_demo_cases\summary\stage0b_case_metrics.csv | Group-Object run_status
```

必须记录：

- attempted_count。
- completed_count。
- failed_count。
- convergence_rate_attempted。
- failed case 列表。
- 是否集中在某个 design family。

## 10. 第七步：正式跑 Stage 0b review

review 用比 production 保守一档的组合。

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

示例：若 production 最优是 `workers=8, job_cpus=1`，review 先保守用 `workers=4, job_cpus=1`：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET

python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only review `
  --workers 4 `
  --job-cpus 1 `
  --resume `
  --timeout 14400

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

review 更重，不能直接假设和 production 用同样 workers。若压测显示 `8×4×4` 也稳定，再提高 review workers。

然后检查：

```powershell
Import-Csv thick_bar\result\stage0b_demo_cases\summary\stage0b_review_comparisons.csv | Group-Object status
```

必须记录：

- review 完成数。
- review 失败数。
- voxel RMSE / voxel size 分布。
- tip position error 分布。
- tip tangent angle error 分布。
- twist section RMSE 分布。

## 11. 失败样本重跑规则

失败样本不要全量重跑。使用 `--indices` 指定样本，降低并发：

```powershell
python thick_bar\scripts\run_stage0b_parallel_queue.py `
  --only production `
  --workers 2 `
  --job-cpus <production_job_cpus> `
  --indices S0B-024,S0B-057 `
  --resume `
  --timeout 21600

python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

失败分类：

| 类型 | 判据 |
|---|---|
| license 失败 | log 中出现 checkout / license error |
| timeout | 超过 timeout |
| Abaqus 未完成 | `.sta` 未出现 completed successfully |
| extraction failed | ODB 有但 voxel/label 提取失败 |
| C3D8H u-p 失败 | `.msg` 中 compatibility / volumetric / correction too large 反复出现 |
| excessive distortion | `.msg` 中出现 excessive distortion |

## 12. 必须更新的 Obsidian 记录

更新：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_实验记录.md
```

记录：

- 环境检查结果。
- 压测矩阵。
- 推荐组合。
- production 运行状态。
- review 运行状态。
- 失败样本和失败原因。

Stage 0b 全部完成后，更新：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_阶段总结.md
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\00_总计划\当前状态与下一步.md
```

## 13. 最终回复格式

请按这个结构回复：

### 1. 环境检查结果

表格列出 CPU、核心、线程、内存、Abaqus CPU、license 状态。

### 2. 并行压测结果

给出 `workers × job_cpus` 表。

同时必须写明真实进程观察结果：

```text
workers=4 时实际同时 Abaqus/CAE 相关进程数：?
workers=8 时实际同时 Abaqus/CAE 相关进程数：?
结论：进程级并发是否生效。
```

### 3. 最佳组合结论

明确写：

```text
production 推荐：workers=?, job_cpus=?
review 推荐：workers=?, job_cpus=?
D1 推荐：workers=?, job_cpus=?
```

### 4. Stage 0b production 结果

列出 attempted、completed、failed、失败样本。

### 5. Stage 0b review 结果

列出 review 完成数和误差统计。

### 6. 失败样本与原因

按失败类型分类。

### 7. 已更新文件

列出写入/更新的 Obsidian 文件和 JSON/CSV 结果路径。

### 8. 下一步

只写下一步，不扩展新方案。

## 14. 输出约束

- 所有判断必须区分事实、推断、估计、需验证。
- 不要修改 demo 或 ML 方案。
- 不要把大型 `.odb/.cae/.npy` 放入 Obsidian。
- 不要删除历史结果。
- 正式运行必须使用 `--resume`。
- production 和 review 分开跑，不要混在一起。
