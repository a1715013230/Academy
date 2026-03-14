# QuantOwl 概览文档

> 仓库路径暂时保留为 `projects/MathOwl/`，对外项目名统一为：
>
> **`QuantOwl: Strategic Tool Use for Quantitative and Table Reasoning`**

## 一句话定位

我做了一个研究 **verifiable tool-use policy** 的后训练项目。核心问题不是“数学题能不能做对”，而是：

1. 什么时候该用工具
2. 什么时候不该用工具
3. 工具可用性是否会诱导 over-reliance，并伤害无工具推理

## 为什么不再把它讲成纯数学 RLVR

- 标准数学 RLVR 赛道已经拥挤，单讲 `GRPO + 数学推理` 区分度不够。
- QuantOwl 保留了可验证奖励的优点，但把研究焦点转成 **战略性工具使用**。
- 这个 framing 更接近 2025-2026 的热点：tool-integrated RL、agentic RL 的窄问题、table reasoning 外推。

## 任务边界

### 固定任务域

- `GSM8K`：text-only baseline
- `TabMWP`：主训练集
- `WikiTableQuestions`：外部泛化评测
- `TableBench`：复杂 OOD eval

### 固定工具

主线只允许两个工具：

- `calculator(expr)`
- `table_ops(op, table, args)`

说明：

- `python_exec` 只允许作为后期增强 ablation
- 不引入 SQL、web search、memory、planner、多工具 orchestration

## 输入输出协议

统一协议固定为：

```text
<think>...</think>
<tool_call>{"name": "...", "args": ...}</tool_call>
<observation>...</observation>
The answer is X
```

要求：

- 无工具样本也必须遵守统一协议
- protocol validity 单独统计
- 自由格式回答不进入主评测

## 研究问题冻结版

只保留这 3 个研究问题：

1. **When to use tools**
2. **When not to use tools**
3. **Whether tool availability induces over-reliance and harms no-tool reasoning**

除此之外不再立新题。

## 项目结构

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

## 必须模块

以下模块缺一项都不算完成：

1. `SFT` 冷启动
2. `text-only RL baseline`
3. `tool-augmented RL` 主实验
4. `decomposed reward` 机制
5. `tool overuse regularization`
6. `protocol / execution checker`
7. `reward hacking audit`
8. `OOD eval`

## Reward 叙事

对外只讲这一套：

- primary objective: `final correctness`
- secondary objectives:
  - `execution validity`
  - `partial progress / intermediate correctness`
  - `protocol validity`
- regularizers:
  - `tool overuse penalty`
  - `reward hacking penalty`

不把某组固定权重包装成创新。对外只讲：

**reward decomposition + sensitivity analysis**

## 核心指标

主项目最终只看这些：

- `Final Accuracy`
- `Tool Necessity Rate`
- `Selection Quality`
- `Over-Reliance Rate`
- `Execution Success Rate`
- `Avg Tool Calls per Sample`
- `Cost-Accuracy Pareto`
- `Hack%`

## 必做 ablation

- text-only RL vs tool-augmented RL
- no partial reward vs decomposed reward
- no overuse penalty vs with overuse penalty
- tool-available eval vs no-tool eval
- train on `TabMWP` only vs mixed exposure
- calculator only vs calculator + table_ops

说明：

- `python_exec` 只允许作为后期额外 ablation
- 不允许让它干扰主结论

## 统一 failure taxonomy

主项目重点分析：

- `reasoning failure`
- `tool selection failure`
- `tool execution failure`

不把 `grounding failure` 当主项目核心错误。

## 预期面试价值

QuantOwl 的卖点不是“我做了一个会调工具的模型”，而是：

- 我研究了模型是否真的学会了 **战略性工具使用**
- 我能证明工具是帮助了推理，还是诱导了依赖
- 我有可验证奖励、可执行检查、OOD eval 和 failure analysis

## 禁止扩展项

以下一律不做：

- SQL 主线
- 多模态输入
- web/search agent
- 通用 planner
- memory / long-horizon agent
- DS-1000 式代码生成主线
- test-time compute allocator
- 新增第三、第四主工具
- benchmark 堆砌
