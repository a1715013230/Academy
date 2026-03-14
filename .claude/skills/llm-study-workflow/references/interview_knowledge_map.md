# 面试知识点速查图谱

> 按面试频率排序，标注所属 Phase，方便快速定位复习。

## Tier 0: 必问题（每场面试大概率出现）

### Transformer 整体架构

- **Phase**: 0a（概念 01）
- **30秒回答**: Transformer 原始论文是 Encoder-Decoder 结构，但现代 LLM（GPT、Qwen）只用 Decoder 部分。因为语言生成本质是自回归（逐 token 预测下一个），Encoder 的双向注意力反而会"偷看答案"。Decoder-Only 用 causal mask 保证只看左边。
- **追问防御**: 为什么 BERT 用 Encoder？→ BERT 做理解任务（完形填空），需要双向上下文；GPT 做生成任务，需要单向。

### Self-Attention 机制

- **Phase**: 0a（概念 03）
- **30秒回答**: 每个 token 生成 Q/K/V 三个向量。Q 和 K 做点积算"谁跟谁相关"，softmax 归一化后加权 V 得到输出。除以 √d 是防止点积太大导致 softmax 饱和。
- **追问防御**: 为什么不直接用输入向量做点积？→ Q/K/V 投影让模型学到"用什么视角去查询"和"提供什么信息"的分离。

### Attention 复杂度

- **Phase**: 0a（概念 04）
- **30秒回答**: QK^T 和 AV 都是 O(n²d)，softmax 是 O(n²)。序列长度翻倍，计算量约 4x。这是为什么不能无脑喂全文的根本原因。
- **追问防御**: Flash Attention 怎么优化？→ 不降复杂度，降 IO：用 tiling 把 n×n 矩阵分块在 SRAM 上算，减少 HBM 读写。

### KV Cache

- **Phase**: 0b（概念 12）
- **30秒回答**: 自回归解码时，每步重算历史 K/V 浪费算力。KV Cache 存历史 K/V，每步只算新 token 的 QKV。vLLM 的 PagedAttention 进一步用分页管理减少显存碎片。
- **追问防御**: GQA 怎么影响 KV Cache？→ Qwen2.5-7B 用 28 Q heads / 4 KV heads，KV cache 只有 MHA 的 1/7。

### 预训练与后训练

- **Phase**: 0（已学）
- **30秒回答**: 预训练在海量无标注语料上做 next-token prediction，学通用表示；后训练用 SFT + RL 信号对齐到具体任务。预训练定能力天花板，后训练定任务适配度。
- **追问防御**: 为什么不从头预训练？→ 成本（7B 模型预训练约百万美元级），我们用 Qwen2.5-7B-Instruct 起步。

### LoRA / QLoRA

- **Phase**: 1a（概念 15）
- **30秒回答**: LoRA 把权重更新分解为两个低秩矩阵 BA，只训练 BA 不动原始权重，显存从全量的 28GB 降到几 GB。QLoRA 进一步把基座量化到 4bit，LoRA 部分保持 fp16。
- **追问防御**: rank 怎么选？→ SFT 用 64（学格式需要更多容量），GRPO 用 16（行为微调不需要大更新）。alpha 通常设为 2×rank。

### GRPO vs PPO vs DPO

- **Phase**: 1b（概念 20-21）
- **30秒回答**: PPO 需要 critic model + reward model，工程复杂；DPO 用离线偏好对直接优化，简单但信号不新鲜；GRPO 对每个 prompt 采样一组回答，用组内相对优势做梯度，不需要 critic，适合可验证任务。
- **追问防御**: 什么时候 DPO 更好？→ 主观质量评价、无法自动打分的任务。

### Reward 设计

- **Phase**: 1b（概念 22）
- **30秒回答**: MathOwl 用 rule-based reward：0.1 格式 + 0.9 正确性。正确性用 is_equivalent（数值容差 + sympy 符号等价）。四条防 hacking 硬规则：格式 gating、think 内禁答案段、答案段长度上限、只取最后答案段。
- **追问防御**: reward hacking 怎么防？→ 四条硬规则任一触发即 reward=0，杜绝投机。

## Tier 1: 高频追问（展示深度）

### RoPE

- **Phase**: 0b（概念 08）
- **核心**: 对 Q/K 施加位置相关旋转，内积自然编码相对距离。YaRN 分频段处理做外推。

### GQA / MQA

- **Phase**: 0b（概念 09）
- **核心**: GQA 让多个 Q head 共享一组 KV head，减少 KV Cache 大小。Qwen2.5-7B 用 28Q/4KV。

### Flash Attention

- **Phase**: 0b（概念 13）
- **核心**: 不降计算复杂度，降 IO 开销。用 tiling + online softmax 在 SRAM 上分块计算，避免 n×n 矩阵写回 HBM。

### SwiGLU + RMSNorm

- **Phase**: 0b（概念 10-11）
- **核心**: SwiGLU 用门控机制替代 ReLU/GELU，效果更好。RMSNorm 去掉均值中心化，只做缩放，计算更快。

### Scaling Laws

- **Phase**: 0b（概念 14）
- **核心**: Chinchilla 建议 token 数 ≈ 20× 参数量。实际 LLaMA-3 等用更多数据。我们不重推 scaling law，但用它指导模型选型。

### 数据飞轮

- **Phase**: 2-4（MathOwl Week 4）
- **核心**: 用当前模型采样 → reward 打分 → 选高分样本回流训练。改进：uncertainty-aware 采样，优先选"高分但高不确定性"的样本。

## Tier 2: 冷门但可能被问

### MoE

- **核心**: 稀疏专家路由，DeepSeek-V3 约 671B 总参数 / 37B 活跃。我们不用因为 7B dense 够用且 LoRA 更简单。

### Speculative Decoding

- **核心**: 小模型先生成候选，大模型一次验证。7B 已经很小，难找更小 draft model。

### SimPO / KTO / ORPO

- **核心**: DPO 变体。SimPO 去掉 reference model；KTO 只需二元反馈；ORPO 合并 SFT 和偏好学习。我们用标准 DPO 做消融基线够用。

### AWQ 量化

- **核心**: 识别显著权重通道保护，其余做低位量化。校准数据要与线上分布一致。量化后必测准确率。
