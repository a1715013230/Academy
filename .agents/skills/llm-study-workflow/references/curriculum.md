# LLM 学习大纲（零基础 → 面试就绪）

> 本大纲服务于 MathOwl + AgentOwl 两个项目，目标是 2026 年大模型算法实习。
> 教学原则：白话先行 → 公式推导 → 数值手算 → 项目连接 → 面试话术。

---

## Phase 0: Transformer 基础速通（2 周）

> 目标：把 Transformer 从"黑盒"变成"能手算每一步"的透明结构。
> 每个概念三层深度 + 高频概念加 Layer 4 手撕代码：
> - Layer 1：白话 + 生活类比（5 分钟能讲清）
> - Layer 2：公式推导 + 数值例子（能在纸上手算）
> - Layer 3：项目连接 + 面试话术（能回答追问）
> - Layer 4：手撕代码（标 🔥 的概念必须用 PyTorch 从零实现，不能调高层封装）

### Week 0a：Transformer 核心机制（7 个概念）

| # | 概念 | 核心问题 | 面试频率 | 手撕 |
|---|------|----------|----------|------|
| 01 | Transformer 整体架构 | Encoder-Decoder 到 Decoder-Only 的演变 | ★★★★★ | — |
| 02 | Embedding + Positional Encoding | token 怎么变成向量？位置信息怎么注入？ | ★★★ | — |
| 03 | Self-Attention 机制 🔥 | Q/K/V 到底在干什么？为什么要除以 √d？ | ★★★★★ | P0 必撕：scaled_dot_product_attention + softmax |
| 04 | Self-Attention 复杂度 | O(n²d) 怎么来的？长度翻倍慢多少？ | ★★★★★ | — |
| 05 | Multi-Head Attention 🔥 | 为什么要多头？头数和维度的关系？ | ★★★★ | P0 必撕：MultiHeadAttention(nn.Module) |
| 06 | FFN 🔥 | 两层线性 + 激活，为什么中间要扩大 4 倍？ | ★★★ | P2 简单撕：FFN(nn.Module) |
| 07 | Layer Norm + Residual 🔥 | 为什么要残差连接？Pre-Norm vs Post-Norm？ | ★★★★ | P0 必撕：LayerNorm 手写 |

### Week 0b：现代 LLM 架构改进（8 个概念）

| # | 概念 | 核心问题 | 面试频率 | 手撕 |
|---|------|----------|----------|------|
| 08 | RoPE 🔥 | 为什么取代绝对位置编码？旋转矩阵的直觉？ | ★★★★★ | P1 必撕：apply_rotary_pos_emb |
| 09 | GQA / MQA 🔥 | 为什么不用标准 MHA？KV Cache 怎么省？ | ★★★★★ | P1 加分撕：在 MHA 基础上改 KV head |
| 10 | SwiGLU 🔥 | 为什么取代 ReLU/GELU？GLU 门控的直觉？ | ★★★ | P2 简单撕：5 行代码 |
| 11 | RMSNorm 🔥 | 为什么取代 LayerNorm？省了什么？ | ★★★ | P2 简单撕：5 行代码 |
| 12 | KV Cache | 推理时为什么不用重算？省了多少计算？ | ★★★★★ | 讲原理 + 写缓存拼接逻辑 |
| 13 | Flash Attention | 为什么标准 Attention 慢？IO-bound 是什么意思？ | ★★★★ | 讲原理即可，不要求完整实现 |
| 14 | BPE Tokenizer（已学） | 复习：token 化对 cutoff_len 的影响 | ★★★ | — |
| 15 | 预训练 vs 后训练（已学） | 复习：能力天花板 vs 任务适配 | ★★★★★ | — |

### Week 0a-0b 验收标准

- [ ] 能画出 Decoder-Only Transformer 的完整数据流图（手画）
- [ ] 能手算一个 2-token、d=4 的 Self-Attention 例子
- [ ] 能解释 Qwen2.5-7B 用了哪些现代改进（RoPE + GQA + SwiGLU + RMSNorm）
- [ ] 每个概念都有面试话术（30 秒版 + 2 分钟版）
- [ ] 🔥 手撕通过：scaled_dot_product_attention（含数值稳定 softmax）
- [ ] 🔥 手撕通过：MultiHeadAttention(nn.Module)（含 split/concat heads）
- [ ] 🔥 手撕通过：LayerNorm 手写（从零实现，不用 nn.LayerNorm）
- [ ] 🔥 手撕通过：FFN(nn.Module)
- [ ] 🔥 手撕通过：RoPE apply_rotary_pos_emb
- [ ] 🔥 手撕通过：RMSNorm（5 行）
- [ ] 🔥 手撕通过：SwiGLU（5 行）
- [ ] 🔥 手撕通过：完整 Transformer Block（Pre-Norm，组合以上模块）

---

## Phase 1: 后训练核心技术（2 周）

> 目标：理解 LoRA、SFT、GRPO、DPO 的原理，为写代码做准备。
> 这些概念直接对应你项目里的每个训练阶段。

### Week 1a：微调基础（4 个概念）

| # | 概念 | 核心问题 | 项目连接 | 手撕 |
|---|------|----------|----------|------|
| 16 | LoRA 原理 🔥 | 低秩分解怎么省参数？r 和 alpha 怎么选？ | MathOwl/AgentOwl SFT 配置 | P1 必撕：LoRALinear(nn.Module) |
| 17 | QLoRA | 量化基座 + LoRA，为什么能更省显存？ | 备选方案 | — |
| 18 | SFT 目标函数 🔥 | 交叉熵 loss 在干什么？为什么只算输出部分？ | MathOwl/AgentOwl Week 2 | P2 必撕：CrossEntropyLoss |
| 19 | 聊天模板与对齐 | chat_template 为什么关键？不对齐会怎样？ | 三处模板一致性 | — |

### Week 1b：强化学习对齐（5 个概念）

| # | 概念 | 核心问题 | 项目连接 |
|---|------|----------|----------|
| 20 | RLHF 总览 | 为什么需要 RL？SFT 不够吗？ | 理解 GRPO 的动机 |
| 21 | PPO 基础 | critic + actor，为什么工程复杂？ | 理解 GRPO 为什么更简单 |
| 22 | GRPO 原理 | 去掉 critic，用 group 内比较，怎么算优势？ | MathOwl/AgentOwl 核心 |
| 23 | DPO 原理 | Bradley-Terry 模型，为什么不需要 reward model？ | 消融实验 |
| 24 | Reward 设计 | 可验证奖励 vs 模型打分，reward hacking 怎么防？ | math_reward / tool_reward |

### Week 1a-1b 验收标准
- [ ] 能手算 LoRA 的参数量（给定 d_model, r）
- [ ] 能解释 GRPO 和 PPO 的核心区别（一句话 + 展开版）
- [ ] 能解释 DPO 的 loss 公式每一项的含义
- [ ] 能讲清 MathOwl 的 reward 设计为什么这样做

---

## Phase 2: MathOwl 代码实战（5 周）

> 目标：手写全链路代码，填满消融表，积累 debug 故事。

### Week 2-1: 数据工程
- 01_download_data.py — 下载 GSM8K + MATH + NuminaMath-CoT
- 02_build_sft_data.py — 统一格式并切分 train/val
- 03_quality_filter.py — 过滤无效样本
- 验收：三份数据样本数正确，格式校验通过

### Week 2-2: SFT 训练
- configs/sft_lora.yaml — LoRA 配置
- 05_train_sft.py — 跑通 SFT
- 06_merge_sft.py — LoRA 合并
- 验收：Training finished，合并后可推理

### Week 2-3: Reward + GRPO
- rewards/math_reward.py — 含 is_equivalent + 防 hacking
- 10_train_grpo.py — GRPO 训练
- 验收：reward 曲线上升，准确率提升

### Week 2-4: DPO 消融 + 飞轮
- 08_build_dpo_pairs.py — 构造偏好对
- 09_train_dpo.py — DPO 训练
- 11_flywheel.py — 数据飞轮
- 验收：DPO vs GRPO 对比数据

### Week 2-5: 评估 + 部署
- 12_evaluate.py — 评估脚本（3 seeds）
- 13_merge_and_deploy.sh — 合并部署
- 14_demo.py — Gradio Demo
- 验收：消融表全部填入真实数字

---

## Phase 3: AgentOwl 代码实战（5 周）

> 结构与 MathOwl 平行，重点在工具调用的差异。

### Week 3-1 ~ 3-5
- 与 MathOwl 同构，差异在数据（Glaive/ToolBench/AgentInstruct）、reward（三分量）、评估（BFCL V3）
- 详见 AgentOwl plan.tex

---

## Phase 4: 面试冲刺（1 周）

- [ ] 两个项目的 30 秒电梯演讲
- [ ] 消融表讲解（每行为什么这样）
- [ ] 6 个 debug 故事（每项目 3 个）
- [ ] P0 概念全部能讲清
- [ ] 30 分钟完整模拟面试

---

## 概念总表（按学习顺序）

| # | 概念 | Phase | 手撕 | 状态 |
|---|------|-------|------|------|
| -- | 预训练 vs 后训练 | 0 | — | ✅ 已学 |
| -- | BPE Tokenizer | 0 | — | ✅ 已学 |
| 01 | Transformer 整体架构 | 0a | — | ✅ 已学 |
| 02 | Embedding + Positional Encoding | 0a | — | ✅ 已学 |
| 03 | Self-Attention 机制 | 0a | 🔥 P0 | ⬜ |
| 04 | Self-Attention 复杂度 | 0a | — | ⬜ |
| 05 | Multi-Head Attention | 0a | 🔥 P0 | ⬜ |
| 06 | FFN | 0a | 🔥 P2 | ⬜ |
| 07 | Layer Norm + Residual | 0a | 🔥 P0 | ⬜ |
| 08 | RoPE | 0b | 🔥 P1 | ⬜ |
| 09 | GQA / MQA | 0b | 🔥 P1 | ⬜ |
| 10 | SwiGLU | 0b | 🔥 P2 | ⬜ |
| 11 | RMSNorm | 0b | 🔥 P2 | ⬜ |
| 12 | KV Cache | 0b | 讲+写 | ⬜ |
| 13 | Flash Attention | 0b | 讲原理 | ⬜ |
| 14 | Scaling Laws | 0b | — | ⬜ |
| 15 | LoRA / QLoRA | 1a | 🔥 P1 | ⬜ |
| 16 | SFT 目标函数 | 1a | 🔥 P2 | ⬜ |
| 17 | 聊天模板与对齐 | 1a | — | ⬜ |
| 18 | RLHF 总览 | 1b | — | ⬜ |
| 19 | PPO 基础 | 1b | — | ⬜ |
| 20 | GRPO 原理 | 1b | — | ⬜ |
| 21 | DPO 原理 | 1b | — | ⬜ |
| 22 | Reward 设计 | 1b | — | ⬜ |
| 23 | vLLM / PagedAttention | 2-5 | — | ⬜ |
| 24 | AWQ 量化 | 2-5 | — | ⬜ |
