# 学习进度追踪

> 每完成一个学习单元后立即更新。状态：[ ] 未开始 | [~] 进行中 | [x] 已完成 | [!] 受阻

## 总览

- **当前阶段**: Phase 0 — Transformer 基础速通
- **当前周**: Week 0a（Transformer 核心机制）
- **总体进度**: 4/24 概念已完成
- **上次学习**: 2026-02-22
- **下一步**: 概念 03 — Self-Attention 机制 + 🔥手撕

---

## Phase 0: Transformer 基础速通

### Week 0a：Transformer 核心机制

- [x] 概念：预训练 vs 后训练（2026-02-09）
- [x] 概念：BPE Tokenizer（2026-02-09）
- [x] 概念 01：Transformer 整体架构（2026-02-16）
- [x] 概念 02：Embedding + Positional Encoding（2026-02-22）
- [ ] 概念 03：Self-Attention 机制 + 🔥手撕 scaled_dot_product_attention
- [ ] 概念 04：Self-Attention 复杂度
- [ ] 概念 05：Multi-Head Attention + 🔥手撕 MultiHeadAttention
- [ ] 概念 06：FFN + 🔥手撕 FFN
- [ ] 概念 07：Layer Norm + Residual + 🔥手撕 LayerNorm
- [ ] 验收：能画出 Decoder-Only 完整数据流图
- [ ] 🔥验收：完整 Transformer Block 手撕（组合以上模块）

### Week 0b：现代 LLM 架构改进

- [ ] 概念 08：RoPE + 🔥手撕 apply_rotary_pos_emb
- [ ] 概念 09：GQA / MQA + 🔥手撕 GQA
- [ ] 概念 10：SwiGLU + 🔥手撕
- [ ] 概念 11：RMSNorm + 🔥手撕
- [ ] 概念 12：KV Cache（讲原理+写缓存拼接）
- [ ] 概念 13：Flash Attention（讲原理）
- [ ] 概念 14：Scaling Laws
- [ ] 验收：能解释 Qwen2.5-7B 的全部现代改进

---

## Phase 1: 后训练核心技术

### Week 1a：微调基础

- [ ] 概念 15：LoRA / QLoRA + 🔥手撕 LoRALinear
- [ ] 概念 16：SFT 目标函数 + 🔥手撕 CrossEntropyLoss
- [ ] 概念 17：聊天模板与对齐

### Week 1b：强化学习对齐

- [ ] 概念 18：RLHF 总览
- [ ] 概念 19：PPO 基础
- [ ] 概念 20：GRPO 原理
- [ ] 概念 21：DPO 原理
- [ ] 概念 22：Reward 设计

---

## Phase 2: MathOwl 代码实战

### Week 2-1 ~ 2-5

- [ ] 全部待 Phase 0-1 完成后开始

---

## Phase 3: AgentOwl 代码实战

### Week 3-1 ~ 3-5

- [ ] 全部待 Phase 2 完成后开始

---

## 验收记录

| 日期 | 模块 | 结果 | 备注 |
| ---- | ---- | ---- | ---- |
| 2026-02-09 | 概念：预训练 vs 后训练 | 通过 | 理解本质区别、成本差异、面试话术 |
| 2026-02-09 | 概念：BPE Tokenizer | 通过 | 理解 trade-off、三种算法对比、面试话术 |
