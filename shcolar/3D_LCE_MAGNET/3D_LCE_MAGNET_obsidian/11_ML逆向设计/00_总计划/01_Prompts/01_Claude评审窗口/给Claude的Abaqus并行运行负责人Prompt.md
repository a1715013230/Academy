# 给 Claude 的执行 Prompt：Abaqus 并行运行方案安装与压测负责人

## 你的角色

你是本项目的 Abaqus 批量计算与并行队列负责人。你的任务不是重新设计 ML 路线，也不是改 demo 目标，而是把当前已经冻结的 Abaqus 生产设置稳定地并行跑起来，确认每次开多少个 Abaqus job 最合适，并把所有压测、失败、吞吐量记录清楚。

请严格区分：

- 事实：脚本、日志、JSON、CSV 中已经出现的数据。
- 推断：基于日志和压测结果的合理判断。
- 估计：对并行数、耗时、内存、license 的经验估计。
- 需验证：没有经过实际运行确认的内容。

不能只给理论建议。必须实际执行压测脚本、读取结果、给出推荐并行数。

## 项目固定设置

| 项目 | 当前设置 |
|---|---|
| 项目根目录 | `D:\Academy\shcolar\3D_LCE_MAGNET` |
| 当前生产任务 | `30×3×3` LCE 厚条 Abaqus 数据生成 |
| 生产网格 | `6×4×4 C3D8H / voxel` |
| 复核网格 | `8×4×4 C3D8H / voxel` |
| 边界条件 | `left_clamped` |
| 温度路径 | `25→80 °C` |
| 当前阶段 | Stage 0b 全量运行前 |
| 正式运行脚本 | `thick_bar/scripts/run_stage0b_batch.py` |
| 并行压测脚本 | `thick_bar/scripts/test_abaqus_parallel_capacity.py` |
| Stage 0b manifest | `thick_bar/data/stage0b_demo_cases/stage0b_demo_manifest.csv` |
| 正式 Stage 0b 输出 | `thick_bar/result/stage0b_demo_cases/` |
| 并行压测输出 | `thick_bar/result/parallel_capacity_test/` |

注意：并行压测结果必须写到 `parallel_capacity_test/`，不能污染正式 Stage 0b 输出目录。

## 当前已知事实

Stage 0a 已完成：

- 30 个 demo，29 个完成。
- 收敛率 `96.67%`。
- 最大 tip angle `177.67°`。
- 最大 twist range `225.81°`。

Stage 0b 已生成 100 个设计，并已完成 5 个 smoke test：

| Case | 类型 | 结果 |
|---|---|---|
| S0B-002 | rule bending | 完成 |
| S0B-031 | LHS bend-twist | 完成 |
| S0B-061 | local perturbation | 完成 |
| S0B-078 | boundary twist | 完成 |
| S0B-091 | risk passive-edge coupled | 完成 |

当前剩余任务：

1. 确定服务器或本机并行 Abaqus job 数。
2. 跑完 Stage 0b 剩余生产样本。
3. 跑 Stage 0b 中标记的 `8×4×4` review 样本。
4. 生成汇总并更新 Obsidian 实验记录。

## 你需要执行的任务

### 1. 环境检查

先确认以下内容：

```powershell
where python
python --version
where abaqus
```

若 `where abaqus` 不可用，检查项目当前使用的路径：

```text
D:\program\ABAQUS2022\commands\abaqus.bat
```

然后用一个极小命令确认 Abaqus 可启动：

```powershell
D:\program\ABAQUS2022\commands\abaqus.bat information=system
```

记录：

- Python 路径。
- Abaqus 路径。
- Abaqus 是否能启动。
- license checkout 是否正常。
- 当前机器 CPU 核心数、线程数、内存。

### 2. 并行容量 dry-run

先不要直接启动 Abaqus。运行：

```powershell
cd D:\Academy\shcolar\3D_LCE_MAGNET
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1,2,4 --job-cpus 1,2 --dry-run
```

确认脚本能读取 manifest，能够测试 `workers × job_cpus` 矩阵，并且测试 case 包含：

- `S0B-002`
- `S0B-031`
- `S0B-061`
- `S0B-078`
- `S0B-091`

### 3. 小规模并行压测

先跑：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 1,2 --job-cpus 1,2 --timeout 14400
```

读取：

```text
thick_bar/result/parallel_capacity_test/parallel_capacity_summary.json
thick_bar/result/parallel_capacity_test/parallel_capacity_summary.csv
```

判断：

- `workers=1/2` 是否 100% 成功。
- `job_cpus=1/2` 是否改善单 case 时间。
- 吞吐量是否随 `workers × job_cpus` 组合增长。
- 是否有 license / memory / timeout / extraction failure。

### 4. 扩展并发压测

在 `workers=1,2` 都成功后，继续：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 4 --job-cpus 1,2 --timeout 14400
```

若成功，再继续：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 8 --job-cpus 1,2 --timeout 14400
```

若机器核心数足够且 license 正常，再测试：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 16 --job-cpus 1,2 --timeout 14400
```

若服务器核心数很多，可以额外测试：

```powershell
python thick_bar\scripts\test_abaqus_parallel_capacity.py --workers 4,8 --job-cpus 4 --timeout 14400
```

停止规则：

- 任一 workers 出现失败，停止继续增加 workers。
- workers 增加后吞吐量提升低于 10%，停止继续增加 workers。
- `job_cpus` 增加后单 case 耗时没有明显下降，后续固定为较小 `job_cpus`。
- 内存占用接近上限，停止继续增加 workers。
- license checkout 失败，停止并记录。

### 5. 推荐正式并行数

根据压测结果给出推荐：

| 场景 | 推荐 workers | 推荐 job_cpus | 总请求核心 |
|---|---:|---:|---:|
| Stage 0b 剩余生产样本 | ? | ? | ? |
| Stage 0b `8×4×4` review 样本 | ? | ? | ? |
| D1 500 样本 | ? | ? | ? |
| D2 1500 样本 | ? | ? | ? |

推荐规则：

- 选择最大稳定吞吐量组合，而不是最大理论核心数。
- 若 `workers=8, job_cpus=1` 和 `workers=4, job_cpus=2` 吞吐量接近，优先选失败率更低、日志更干净的组合。
- 若 `job_cpus=2/4` 对单 job 加速不明显，正式数据生成固定 `job_cpus=1`，用更多独立 job 并行。
- review mesh `8×4×4` 比 production mesh 更重，推荐 workers 应比 production 少一档，或保持 workers 不变但降低 job_cpus。

### 6. 正式 Stage 0b 运行

压测完成并确认推荐 workers 后，正式运行 Stage 0b。

当前脚本 `run_stage0b_batch.py` 是串行脚本。你需要做二选一：

1. 写一个新的 `run_stage0b_parallel_queue.py`，读取 manifest，多进程启动 `run_anisotropic_mesh_convergence.py`。
2. 或者用现有 `test_abaqus_parallel_capacity.py` 的并发逻辑改造成正式队列脚本。

正式队列脚本要求：

- 支持 `--workers`
- 支持 `--only production|review|both`
- 支持 `--resume`
- 支持 `--indices`
- 每个 job 独立日志
- 已完成 job 自动跳过
- 最终调用 `run_stage0b_batch.py --mode summarize` 生成 summary
- 不覆盖已有成功结果

建议命令形式：

```powershell
python thick_bar\scripts\run_stage0b_parallel_queue.py --only production --workers <推荐workers> --job-cpus <推荐job_cpus> --resume
python thick_bar\scripts\run_stage0b_parallel_queue.py --only review --workers <推荐workers> --job-cpus <推荐job_cpus> --resume
python thick_bar\scripts\run_stage0b_batch.py --mode summarize
```

### 7. 记录要求

必须更新 Obsidian：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_实验记录.md
```

记录内容：

- 并行压测日期。
- 机器配置。
- workers 测试表。
- job_cpus 测试表。
- `workers × job_cpus` 矩阵结果。
- 每档 workers 的成功率、耗时、吞吐量。
- 推荐正式 workers 和 job_cpus。
- 失败原因。
- 是否进入正式 Stage 0b 批量运行。

如果完成正式 Stage 0b，还要更新：

```text
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\03_Stage0_姿态可控性验证\Stage0b_阶段总结.md
D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian\11_ML逆向设计\00_总计划\当前状态与下一步.md
```

## 输出要求

请按以下结构输出：

1. 环境检查结果。
2. 并行压测结果表。
3. 推荐正式 workers。
4. 是否发现 license / 内存 / Abaqus 并发问题。
5. 是否已写或修改正式并行队列脚本。
6. Stage 0b 正式运行状态。
7. 已更新的 Obsidian 文件。
8. 下一步。

必须明确区分事实、推断、估计、需验证。
