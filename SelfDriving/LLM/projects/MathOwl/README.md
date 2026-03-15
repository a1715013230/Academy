# QuantOwl

**正式名称：**
`QuantOwl: Post-Training for Verifiable Tool Use on Structured Reasoning Tasks`

## 项目定位

QuantOwl 是一个面向**可验证工具使用**的后训练与评测项目。

它不是把 tool use 当成“模型碰巧会不会调用工具”的松散行为，而是把它收口成一个**可训练、可评测、可审计**的目标：模型需要在固定协议下输出结构化工具轨迹，并接受协议有效性、工具使用质量和失败模式分析的检查。

当前任务域选择的是结构化推理任务，因此会落在表格、计算、答案锚点这类可验证场景上；但对外表述的重点不是“表格问答”，而是 **post-training for verifiable tool use**。

## 这个项目研究什么

QuantOwl 当前重点研究三个问题：

1. 模型能否通过后训练学会稳定、可审计的工具使用协议
2. 工具使用行为能否被当成策略对象来评测，而不只是看最终答案对不对
3. 失败案例能否通过协议层分析被显式暴露出来，而不是藏在自由格式输出里

## 它不是什么

QuantOwl 不是：

- 通用聊天机器人 demo
- 松散的 function calling 包装层
- 只会输出固定壳格式的“格式工程”
- 已经完成的 RLHF / agent training 系统
- 只能讲成 “spreadsheet QA 项目” 的狭窄数据集题

## 当前项目 framing

在当前阶段，QuantOwl 最准确的 framing 是：

- **post-training**：冻结任务边界、数据边界、协议和训练路线
- **evaluation**：检查输出是否协议有效、是否可审计、是否便于失败分析

这个项目当前最重要的价值，不是“模型会不会调工具”，而是：

> **工具使用行为能否变得可检查、可比较、可辩护。**

## 当前证据边界

README 当前只覆盖已经冻结或已经验证到位的主线内容：

- `SpreadSheetQA` 已被冻结为当前 active main-training candidate
- 主线训练路线冻结为 `QLoRA`
- 本地 real-target offline `QLoRA` smoke 已完成
- `--resume-from-checkpoint` 与 output-dir protection 已补齐
- 正式首发约束已冻结为 `2xA100 80GB` 主机上的 `single A100`
- host-independent 的 preflight / migration / manifest 已准备完成

以下内容当前**不在 README 的“已完成”口径里**：

- 正式 `SFT` 结果
- RL baseline 结果
- tool policy 指标结果
- distributed dual-GPU `QLoRA`

## 当前最重要文档

1. [reports/protocol_spec.md](reports/protocol_spec.md)
2. [reports/tool_api_spec.md](reports/tool_api_spec.md)
3. [reports/sft_launch_spec.md](reports/sft_launch_spec.md)
4. [reports/phase0_sft_smoke_error_playbook.md](reports/phase0_sft_smoke_error_playbook.md)
5. [reports/local_training_asset_manifest.md](reports/local_training_asset_manifest.md)
6. [reports/rented_host_preflight.md](reports/rented_host_preflight.md)
7. [reports/rented_host_migration_experience.md](reports/rented_host_migration_experience.md)

## 和 SupportOwl v2 的关系

QuantOwl 与 `SupportOwl v2` 共同构成一组围绕 **LLM post-training + evaluation** 的项目：

- `QuantOwl` 研究可验证工具使用
- `SupportOwl v2` 研究带可执行验证的 grounded recovery

统一讲法的重点不是“大而全的 reliability stack”，而是：

> **一组面向 LLM 后训练与评测的项目：一个研究 verifiable tool use，另一个研究 grounded recovery under executable verification。**
