# D1 Forward Model 计划

## 阶段目标

用约 500 个 Abaqus 样本训练第一版可用前向模型，建立 learning curve 起点，并判断是否进入 D2/D3 扩展。

## 前置条件

D0 pipeline debug 通过。数据格式、标签提取、train/val/test split 已冻结。

## 数据分布建议

| 类型 | 比例 | 目的 |
|---|---:|---|
| 规则结构样本 | 20% | 覆盖 bending/twist/passive/void 物理模式 |
| 分层随机样本 | 40% | 覆盖不同材料比例 |
| 局部连续扰动样本 | 20% | 提升响应连续性学习 |
| active learning 候选 | 20% | 补模型不确定区域 |

## 模型路线

| 版本 | 模型 | 目的 |
|---|---|---|
| v0 | MLP baseline | 验证数据可学习 |
| v1 | LSTM | 利用长度方向序列结构 |
| v2 | BiLSTM | 对比双向序列是否有收益 |
| v3 | physics-aware encoding | 加入热膨胀张量、director 等物理输入 |

## 输出建议

主输出为 centerline 和 twist。tip position、tip tangent 从 centerline 后处理得到，不作为独立主标签，避免冗余 loss。

## 验收标准

| 指标 | 标准 |
|---|---|
| train/val/test split | 按 design split，不按温度样本 split |
| baseline | 明显优于均值预测 |
| learning curve | 误差随样本数下降趋势清晰 |
| OOD 测试 | 至少保留一种材料分布外测试 |
| 是否扩展 | 根据 D1 误差和 learning curve 决定 D2/D3 样本量 |
