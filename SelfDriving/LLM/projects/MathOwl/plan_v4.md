# QuantOwl v1 冻结架构文档

> 仓库路径仍为 `projects/MathOwl/`，但当前项目的正式对外名称固定为：
>
> **`QuantOwl: Strategic Tool Use for Quantitative and Table Reasoning`**

## 1. 核心定位

### 1.1 一句话面试定位

我做了一个后训练项目，研究模型在数值推理和表格推理中何时该调用工具、何时不该调用工具，以及工具可用性是否会诱导 over-reliance。与标准数学 RLVR 不同，QuantOwl 的重点不是单纯提分，而是研究 **verifiable tool-use policy**。

### 1.2 这不是哪类项目

它不是：

- 又一个纯数学 `GRPO` 复现
- 通用多工具 agent
- SQL / 数据分析 / 代码生成大杂烩
- 多模态 reasoning 项目

它只研究一个窄问题：

> 在可验证的 quantitative / table reasoning 任务里，模型如何学会合理而克制地使用工具。

## 2. 固定研究问题

项目范围冻结为三个问题：

1. **When to use tools**
2. **When not to use tools**
3. **Whether tool availability induces over-reliance and harms no-tool reasoning**

所有新增模块都必须直接服务于这三个问题之一。

## 3. 固定任务域

### 3.1 三层任务结构

- `GSM8K`
  - 作用：text-only baseline
  - 不承担主训练任务
- `TabMWP`
  - 作用：主训练集
  - 承担主要 tool-policy 学习
- `WikiTableQuestions` + `TableBench`
  - 作用：OOD / generalization eval
  - 只评测，不反哺训练

### 3.2 为什么这样分层

- `GSM8K` 提供最稳的无工具推理基线
- `TabMWP` 既有数值推理又有表格结构，最适合主线训练
- `WTQ` 的价值在 schema 和表格分布外推
- `TableBench` 的价值在更复杂的 OOD eval，而不是当主训练锅炉房

### 3.3 明确不做

- 不引入 SQL 数据集
- 不引入 DS-1000 / 通用代码生成 benchmark 做主线
- 不引入多模态图像表格任务

## 4. 固定工具集

### 4.1 主线工具

主线只允许两个工具：

1. `calculator(expr)`
2. `table_ops(op, table, args)`

### 4.2 工具设计原则

- `calculator` 解决多步数值计算
- `table_ops` 解决结构化表格操作，如 filter / select / sort / aggregate
- 不把工具系统做成通用 agent shell

### 4.3 被降级的工具

`python_exec` 不进入主线，只允许作为后期增强 ablation：

- 用途：测试更强工具是否会进一步提高性能
- 风险：会把问题扩成代码生成与沙箱执行问题
- 结论：不允许影响主叙事

## 5. 输入输出协议

协议固定为：

```text
<think>...</think>
<tool_call>{"name": "...", "args": ...}</tool_call>
<observation>...</observation>
The answer is X
```

约束：

- 不使用工具时，`tool_call` 和 `observation` 允许为空占位，但格式仍需合法
- protocol validity 必须单独统计
- 所有主评测都基于统一协议，不允许自由格式混入

## 6. 训练路线

### Stage A：冷启动与无工具基线

目标：

- 学会稳定协议
- 建立 text-only baseline
- 建立 `calculator-only` 简单对照

内容：

- SFT 冷启动
- text-only RL baseline
- calculator-only baseline

### Stage B：主线 tool-policy 学习

目标：

- 在 `TabMWP` 上学习何时使用 `calculator / table_ops`
- 比较工具带来的增益与副作用

内容：

- tool-augmented RL
- decomposed reward
- tool overuse regularization

### Eval Stage：外推与鲁棒性

目标：

- 评估 learned tool policy 是否能迁移
- 评估 tool availability 是否伤害无工具推理

内容：

- WTQ eval
- TableBench eval
- no-tool eval

## 7. Reward 设计

### 7.1 叙事冻结版

对外不讲“某组 magical coefficients”，只讲：

- primary objective: `final correctness`
- secondary objectives:
  - `execution validity`
  - `partial progress / intermediate correctness`
  - `protocol validity`
- regularizers:
  - `tool overuse penalty`
  - `reward hacking penalty`

### 7.2 实现分解

内部实现可拆成：

- `R_correct`
- `R_exec`
- `R_partial`
- `R_protocol`
- `P_overuse`
- `P_hack`

但最终叙事必须落到：

**reward decomposition + sensitivity analysis**

### 7.3 为什么必须有 overuse penalty

如果不给 overuse penalty，模型可能出现：

- 不需要工具时乱调工具
- 用工具替代本来能自己完成的简单推理
- 在 tool-available setting 下形成依赖

所以 overuse penalty 不是优化小技巧，而是本项目研究问题的一部分。

## 8. 核心指标

主表只保留这些：

- `Final Accuracy`
- `Tool Necessity Rate`
- `Selection Quality`
- `Over-Reliance Rate`
- `Execution Success Rate`
- `Avg Tool Calls per Sample`
- `Cost-Accuracy Pareto`
- `Hack%`

### 指标说明

#### Tool Necessity Rate

当删除工具调用后，当前样本是否失去正确性。  
作用：判断工具是不是“真的必要”。

#### Selection Quality

该用工具时用了，不该用时没乱用。  
作用：衡量 learned policy 是否优于简单“总是调用”。

#### Over-Reliance Rate

在 tool-available 设置学出来的模型，在 no-tool eval 下是否明显退化。  
作用：衡量工具是否伤害了模型本体 reasoning。

## 9. 必做实验

### 9.1 Baselines

- SFT only
- text-only RL
- calculator-only
- calculator + table_ops

### 9.2 必做 ablation

- text-only RL vs tool-augmented RL
- no partial reward vs decomposed reward
- no overuse penalty vs with overuse penalty
- tool-available eval vs no-tool eval
- train on `TabMWP` only vs mixed exposure
- calculator only vs calculator + table_ops

### 9.3 后期可选 ablation

- `python_exec` 加入主线工具后是否提升
- heuristic / oracle-assisted policy vs learned policy

说明：

- 可选 ablation 不能阻塞主线完成

## 10. Oracle / Heuristic 上界

为了避免只证明“RL 比 text-only 强”，需要加入一个简单启发式或弱 oracle：

- 例如：检测到多步数值计算或表格聚合需求时强制调用工具

目的：

- 判断 learned tool policy 是否真的优于简单规则
- 明确当前方法距离启发式上界还有多远

## 11. 失败分析

统一 taxonomy 固定为四类中的前三类：

1. `reasoning failure`
2. `tool selection failure`
3. `tool execution failure`

主项目不把 `grounding failure` 作为主分析对象。

每轮实验至少保留：

- 10 条成功样本
- 10 条失败样本
- 10 条边界样本（是否该用工具不明显）

## 12. 项目结构

```text
MathOwl/
  ├─ configs/
  │   ├─ sft.yaml
  │   ├─ rl_text_only.yaml
  │   ├─ rl_tool_augmented.yaml
  │   └─ eval.yaml
  ├─ data/
  │   ├─ raw/
  │   ├─ processed/
  │   └─ eval/
  ├─ logs/
  ├─ reports/
  ├─ runs/
  ├─ scripts/
  │   ├─ 01_download_data.py
  │   ├─ 02_build_sft_data.py
  │   ├─ 03_build_tool_env.py
  │   ├─ 04_build_eval_sets.py
  │   ├─ 05_train_sft.py
  │   ├─ 06_train_text_only_rl.py
  │   ├─ 07_train_tool_rl.py
  │   ├─ 08_run_audit.py
  │   ├─ 09_run_ood_eval.py
  │   ├─ 10_run_ablation.py
  │   └─ 11_error_analysis.py
  ├─ execution_plan_2weeks.md
  ├─ experiment_record_template.md
  ├─ plan.md
  ├─ plan_v4.md
  ├─ reports/tool_api_spec.md
  └─ reports/protocol_spec.md
```

## 13. 完成标准

以下都不算完成：

- 只有 demo，没有系统评测
- 只有最终正确率，没有 tool-use 质量指标
- 没有 ablation
- 没有 over-reliance 评测
- 没有 failure analysis

最低完成标准：

- 主实验跑通
- 核心指标齐全
- 必做 ablation 齐全
- 至少 3 类 failure case 分析

## 14. 对外话术

### 30 秒版本

我做了一个研究 strategic tool use 的后训练项目。它不再是纯数学 GRPO，而是研究模型在数值和表格推理中何时该用工具、何时不该用工具，以及工具可用性是否会诱导 over-reliance。我用可验证奖励、执行检查和 OOD eval 去证明 learned tool policy 是否真的成立。

### 3 分钟版本骨架

1. 为什么标准数学 RLVR 不够区分方法
2. 为什么把问题转成 tool-use policy
3. 为什么只保留两个工具
4. reward decomposition 怎么设计
5. necessity / over-reliance / OOD eval 怎么证明方法有效
