# 训练集分布设计与 Abaqus 并行运行方案

更新时间：2026-05-08

## 1. 当前固定设置

事实：厚条几何为 `30×3×3 voxel`，voxel size = `2.0 mm`，总尺寸为 `60×6×6 mm`。

事实：生产 Abaqus 网格冻结为 `6×4×4 C3D8H / voxel`。每个 voxel 内部 96 个 C3D8H 单元，整条约 25,920 单元、30,589 节点。

事实：边界条件为左端完全固支（left-end fully clamped boundary condition），即 `x=0` 端面所有 solid 节点固定 `U1/U2/U3`。

事实：温度快照建议保留 6 个：`30, 40, 50, 60, 70, 80 °C`。Abaqus 只需要跑一次 `25→80 °C` ramp，然后从 ODB 中提取每个温度帧。

## 2. 数据集阶段划分

| 阶段 | 样本数 | 目的 | 是否进入最终训练集 |
|---|---:|---|---|
| Stage 0a | 30 | 姿态可控性 Go/No-Go，验证 tip angle、twist、收敛率 | 可作为 demo pool，不直接作为正式训练主集 |
| Stage 0b | 100 | 量化可控包络，评估设计空间覆盖和响应连续性 | 可进入 D0/D1，但需标记来源 |
| D0 | 100 | pipeline debug：Abaqus→ODB→label→dataset→训练→逆向验证全链路 | 是，但主要用于调试 |
| D1 | 500 | pilot forward model，做 learning curve 起点 | 是 |
| D2 | 1500 | 中等规模训练，判断样本量是否继续增长 | 是 |
| D3 | 3000 | 第一版完整论文级数据集 | 是 |
| D4 | 5000-7000 | 需要冲更强结果时扩展 | 是，条件触发 |

推断：3000 样本对 `30×3×3`、6 类材料的设计空间偏少，但可以作为第一版完整数据集。最终是否扩到 5000-7000，必须由 D1/D2 learning curve 决定。

## 3. 推荐训练集分布

### 3.1 D1 = 500 的分布

| 类别 | 数量 | 占比 | 目的 |
|---|---:|---:|---|
| 规则 bending / twist / bend-twist demo 扩展 | 80 | 16% | 保证基本物理模式被覆盖 |
| 分段结构设计 | 100 | 20% | 沿 x 方向 3-6 个 block，每段一种截面模式，适合 LSTM 学习 |
| 截面模板库组合 | 120 | 24% | 使用 3×3 截面模板生成可解释设计，覆盖手性、偏心、上下层差异 |
| 随机平滑设计 | 100 | 20% | 每个 voxel 随机但加长度方向平滑约束，避免纯噪声 |
| passive / void 约束设计 | 60 | 12% | 学习 passive/void 对姿态的调控作用 |
| 极端/OOD stress test | 40 | 8% | checkerboard、passive-rich、void-rich、45/135 dominated，用于稳定性与泛化 |

### 3.2 D3 = 3000 的分布

| 类别 | 数量 | 占比 | 目的 |
|---|---:|---:|---|
| 规则与半规则设计 | 360 | 12% | 保留可解释模式，便于论文展示 |
| 分段结构设计 | 660 | 22% | 主体分布之一，符合梁式累积形变物理 |
| 截面模板库组合 | 720 | 24% | 主体分布之一，增强截面姿态控制能力 |
| 随机平滑设计 | 600 | 20% | 提供多样性，避免模型只会规则模式 |
| passive / void 约束设计 | 360 | 12% | 覆盖多材料约束调控 |
| active learning 追加样本 | 240 | 8% | 由模型不确定性和逆向失败案例决定 |
| OOD / 极端设计 | 60 | 2% | 只用于测试和鲁棒性，不宜过多污染训练分布 |

## 4. 材料比例约束

材料编码：`0=void, 1=passive, 2=LCE 0°, 3=LCE 45°, 4=LCE 90°, 5=LCE 135°`。

建议训练分布约束：

| 项 | 推荐范围 | 理由 |
|---|---:|---|
| void 比例 | 0-12%，常规样本不超过 15% | 避免结构断裂和 Abaqus 收敛失败 |
| passive 比例 | 0-25%，常规样本不超过 30% | passive 是调姿约束，但过多会抑制形变 |
| active LCE 比例 | ≥ 60% | 保证热驱动响应足够强 |
| 单一 director 主导比例 | 20-40% 样本允许 | 保留强 bending/twist 模式 |
| 45/135 off-axis 比例 | 至少 25% 样本出现 | 姿态和 twist 控制的关键来源 |

推断：完全独立随机 voxel 采样会产生大量噪声设计，不适合小样本训练。更合理的是“规则模板 + 分段组合 + 平滑随机 + 少量极端”的混合分布。

## 5. Train / validation / test 划分

推荐按 design 级别划分，不按温度帧划分。一个 design 的 6 个温度帧必须全部落在同一 split。

| Split | 比例 | 用途 |
|---|---:|---|
| train | 70% | 模型训练 |
| validation | 15% | 超参数与 early stopping |
| test-ID | 10% | 同分布测试 |
| test-OOD | 5% | 不同材料比例、不同模板类型、极端设计测试 |

事实：温度帧不是独立样本；把同一设计的不同温度拆到 train/test 会造成数据泄漏。

## 6. 批量并行运行方式

### 6.1 并行原则

Abaqus 单 job 建议先用 `num_cpus=1`。原因是当前模型规模中等，多个单核 job 并行通常比单 job 多核更稳定，也更容易断点续跑。

建议并行数：

| 机器资源 | 推荐并行 job 数 | 说明 |
|---|---:|---|
| 4 核 / 16 GB | 2 | 保守稳定 |
| 8 核 / 32 GB | 4 | 当前推荐 |
| 16 核 / 64 GB | 6-8 | 需要确认 Abaqus license token 和内存 |

估计：`6×4×4` 单个 job 在代表 case 上约 400-650 s；按 8-12 min/case 估算，500 case 单线程约 67-100 小时，4 并行约 17-25 小时。

### 6.2 批量脚本结构

建议新增以下脚本，不直接把所有逻辑写进一个大脚本：

| 脚本 | 作用 |
|---|---|
| `scripts/generate_ml_designs.py` | 按分布生成 design `.npy` 和 manifest `.csv/.json` |
| `scripts/build_abaqus_job_queue.py` | 把 manifest 转成 runtime JSON 队列 |
| `scripts/run_abaqus_job_queue.py` | 多进程并行运行 Abaqus，支持 resume 和失败记录 |
| `scripts/extract_label_queue.py` | 对成功 ODB 批量提取 voxel centers / centerline / twist |
| `scripts/package_ml_dataset.py` | 打包为 `designs.npy, centerlines.npy, twist.npy, temperatures.npy, metadata.json` |
| `scripts/validate_ml_dataset.py` | 检查 NaN、Inf、收敛率、材料分布、标签范围 |

### 6.3 队列运行规则

每个 job 独立目录，目录内至少包含：

| 文件 | 作用 |
|---|---|
| `runtime_config.json` | Abaqus 运行参数 |
| `job_status.json` | pending/running/success/failed/incomplete |
| `abaqus_console.log` | Abaqus 控制台日志 |
| `.sta/.msg/.dat/.odb` | Abaqus 原始输出 |
| `voxel_centers.csv` | ODB 提取后的 voxel center 位移 |
| `labels/` | centerline、twist、summary |

完成状态必须以 `.sta` 为准：只有包含 `THE ANALYSIS HAS COMPLETED SUCCESSFULLY` 才标记为 success。只存在 `.odb` 不等于成功。

### 6.4 推荐命令形式

建议脚本支持如下命令：

```bash
python scripts/generate_ml_designs.py --stage D1 --n 500 --seed 20260508 --output thick_bar/data/ml_datasets/D1_designs
python scripts/build_abaqus_job_queue.py --design-manifest thick_bar/data/ml_datasets/D1_designs/manifest.csv --mesh 6x4x4 --bc left_clamped --output thick_bar/result/ml_dataset_runs/D1_queue
python scripts/run_abaqus_job_queue.py --queue thick_bar/result/ml_dataset_runs/D1_queue --workers 4 --resume
python scripts/extract_label_queue.py --queue thick_bar/result/ml_dataset_runs/D1_queue --workers 4
python scripts/package_ml_dataset.py --queue thick_bar/result/ml_dataset_runs/D1_queue --output thick_bar/data/ml_datasets/D1_packaged
python scripts/validate_ml_dataset.py --dataset thick_bar/data/ml_datasets/D1_packaged
```

## 7. 失败处理

| 失败类型 | 判据 | 处理 |
|---|---|---|
| Abaqus 未完成 | `.sta` 未含 completed successfully | 标记 incomplete，不提取标签 |
| 无 ODB | `.odb` 缺失 | 标记 failed |
| 提取失败 | extractor return code 非 0 | 标记 extraction_failed |
| 标签异常 | NaN/Inf 或 frame 数不全 | 标记 invalid_label |
| 几何失稳但完成 | 位移异常大或局部自交 | 保留但标记 unstable_candidate，后续可放入 OOD |

建议 D1 阶段允许失败率不超过 10%。超过 10% 时先调 Abaqus 设置或收紧设计分布，不继续盲目扩样本。

## 8. 抽样复核策略

主生产网格：`6×4×4 C3D8H`。

复核网格：`8×4×4 C3D8H`。

规则：每 10 个成功样本抽 1 个用 `8×4×4` 复核；每类极端设计必须至少复核 2 个。

通过标准建议：

| 指标 | 通过标准 |
|---|---:|
| centerline tip error | < 0.2 mm |
| tip tangent error | < 1° |
| twist RMSE | < 1° |
| voxel RMSE/voxel size | < 5%，仅作辅助 |

原因：ML 任务主标签是姿态级输出，voxel 级误差不应作为唯一决策标准。

## 9. 当前下一步

1. 先生成 Stage 0a 的 30 个 demo，并全部用 `6×4×4 C3D8H + left_clamped` 跑通。
2. 从 Stage 0a 中抽 3-5 个代表设计用 `8×4×4` 复核。
3. Stage 0a 通过后，进入 D0=100 的 pipeline debug。
4. D0 pipeline 完整跑通后，再启动 D1=500，不直接跳到 3000。
