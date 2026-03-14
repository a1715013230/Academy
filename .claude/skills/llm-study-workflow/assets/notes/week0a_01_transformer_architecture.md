# 概念 01：Transformer 整体架构

> Phase 0 Week 0a | 面试频率：★★★★★

---

## 核心结论

1. Transformer 解决的核心问题是 **长距离依赖**（不是梯度消失）——RNN 串行传递信息会衰减，Transformer 让任意两个 token 直接"对话"，距离从 O(n) 变成 O(1)
2. 原始 Transformer（2017）是 **Encoder-Decoder** 结构，用于翻译等 seq2seq 任务
3. 现代 LLM（GPT/Qwen）都用 **Decoder-Only**，因为语言生成是自回归任务——输入输出在同一序列，不需要 Encoder
4. Decoder-Only 用 **causal mask**（下三角矩阵）防止模型看到未来 token——防作弊，不是防梯度消失
5. Qwen2.5-7B 结构：Embedding → 28 × (Self-Attention + FFN) → 输出概率

## 白话讲解

- **RNN 的问题**：像传话游戏，第 1 个人的话传到第 1000 个人就面目全非了
- **Transformer 的解法**：开一个大会议室，所有人同时在场，谁都能直接跟谁说话
- **Encoder vs Decoder**：Encoder 是听力（理解输入），Decoder 是嘴巴（生成输出）。翻译需要两个，续写只需要嘴巴
- **causal mask**：写作文时用一张纸挡住后面的答案，只能看已经写好的部分

## 三种架构对比

| 架构 | 代表模型 | 注意力方向 | 典型任务 |
|------|----------|-----------|----------|
| Encoder-Only | BERT | 双向（看左看右） | 理解/分类/完形填空 |
| Decoder-Only | GPT/Qwen/LLaMA | 单向（只看左边） | 文本生成/对话 |
| Encoder-Decoder | T5/BART | Encoder 双向 + Decoder 单向 | 翻译/摘要 |

## 项目关联

- MathOwl / AgentOwl 都用 Qwen2.5-7B-Instruct（28 层 Decoder-Only）
- LoRA 微调时 `lora_target: all` 就是在这 28 层的 Attention + FFN 权重矩阵上加低秩适配器

## 30 秒面试话术

> "Transformer 原始论文是 Encoder-Decoder 结构，用于翻译这类 seq2seq 任务。但现代 LLM 都用 Decoder-Only，因为语言生成本质是自回归——给定前文预测下一个 token，输入输出在同一序列里，不需要 Encoder。Decoder 用 causal mask 保证只看左边不看右边。我项目用的 Qwen2.5-7B 就是 28 层 Decoder-Only，每层是 Self-Attention + FFN。"

## 追问防御

- **Q: Transformer 解决了 RNN 的什么问题？**
  - A: 长距离依赖。RNN 串行传递信息会衰减，Transformer 通过 Self-Attention 让任意 token 直接交互，路径长度从 O(n) 降到 O(1)。
- **Q: 为什么 BERT 用 Encoder？**
  - A: BERT 做理解任务（完形填空），需要双向上下文；GPT/Qwen 做生成，只需要单向。
- **Q: Encoder-Decoder 还有人用吗？**
  - A: T5、BART 还在用，适合翻译/摘要这类输入输出明确分离的任务。但主流 LLM 都是 Decoder-Only。
- **Q: causal mask 具体怎么实现？**
  - A: 一个下三角矩阵，上三角部分设为负无穷，softmax 后变成 0，这样每个位置只能 attend 到自己和前面的位置。

## 理解修正记录

| 原始理解 | 修正后 |
|----------|--------|
| Transformer 解决梯度消失/爆炸 | Transformer 解决长距离依赖；梯度问题主要靠残差连接解决 |
| causal mask 防止梯度消失 | causal mask 防止模型看到未来 token（防作弊） |
| Decoder-Only 是因为"逐词翻译" | 是因为自回归生成任务中输入输出在同一序列，不需要 Encoder |
