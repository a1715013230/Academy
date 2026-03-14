# QuantOwl 2 周执行清单

## 目标

在 14 天内把 `QuantOwl` 从冻结架构推进到“有第一版 tool-use policy 结果”的状态。

这 2 周不追求做全，只追求主结论闭环：

1. 学会统一协议
2. 跑出 text-only baseline
3. 跑出 tool-augmented baseline
4. 初步证明工具使用是否真的必要
5. 初步观察是否出现 over-reliance

## 2 周结束时必须有

- [ ] `SFT checkpoint`
- [ ] `text-only RL` 第一版结果
- [ ] `tool-augmented RL` 第一版结果
- [ ] `Tool Necessity Rate` 第一版统计
- [ ] `Selection Quality` 第一版统计
- [ ] `Over-Reliance Rate` 第一版统计
- [ ] 至少 1 张主对比图
- [ ] 至少 2 条 failure analysis 观察

## 数据冻结

- `GSM8K`：只做 text-only baseline
- `TabMWP`：主训练
- `WikiTableQuestions`：OOD eval
- `TableBench`：复杂 OOD eval

## 工具冻结

主线只允许：

- `calculator`
- `table_ops`

`python_exec` 延后，不在这 2 周主线里做。

## 成功标准

### 最小闭环

- 模型能稳定输出 `think + tool_call + observation + answer`
- text-only 与 tool-augmented 两条线都能评测
- tool-augmented 结果不仅有 Accuracy，还有 `necessity / selection / over-reliance`

### 面试可讲版本

- 你能明确说出：
  - 工具是否真的提升了正确率
  - 工具是否被乱用
  - tool-available 训练是否伤害了 no-tool eval

## 优先级

### P0

1. 协议稳定的 SFT 冷启动
2. text-only RL baseline
3. tool-augmented RL baseline

### P1

4. decomposed reward
5. tool overuse regularization
6. OOD eval

### P2

7. heuristic tool policy 对照
8. python_exec 增强 ablation

## 第 1 周

### Day 1：冻结任务与数据

- [ ] 确认 `GSM8K / TabMWP / WTQ / TableBench`
- [ ] 固定主训练和 OOD eval 边界
- [ ] 更新 `dataset_inventory.md`

交付物：

- `dataset_inventory.md`
- `data_scope_note.md`

### Day 2：统一协议和工具接口

- [ ] 固定输出协议
- [ ] 定义 `calculator` 接口
- [ ] 定义 `table_ops` 接口

交付物：

- `protocol_spec.md`
- `tool_api_spec.md`

### Day 3：SFT 冷启动

- [ ] 构建 `think + tool_call + observation + answer` 样本
- [ ] 跑第一版 SFT

交付物：

- `sft_data_preview.jsonl`
- `sft_run_start.md`

### Day 4：SFT 评估

- [ ] 评估 protocol validity
- [ ] 检查工具字段是否可解析

交付物：

- `metrics_sft.json`
- `protocol_audit.md`

### Day 5：text-only RL baseline

- [ ] 跑 text-only RL
- [ ] 固定 reward decomposition 里的 primary / secondary / regularizer 结构

交付物：

- `text_only_rl_run.md`
- `metrics_text_only.json`

### Day 6：tool-augmented RL baseline

- [ ] 跑 `calculator + table_ops`
- [ ] 统计 execution success

交付物：

- `tool_rl_run.md`
- `metrics_tool_augmented.json`

### Day 7：第一轮主对比

- [ ] 对比 text-only vs tool-augmented
- [ ] 看第一版 `Tool Necessity Rate`
- [ ] 留 10 条 failure case

交付物：

- `compare_text_vs_tool.md`
- `failure_cases_week1.md`

## 第 2 周

### Day 8：partial reward 对照

- [ ] no partial reward
- [ ] decomposed reward

交付物：

- `partial_reward_compare.csv`

### Day 9：overuse penalty 对照

- [ ] no overuse penalty
- [ ] with overuse penalty

交付物：

- `overuse_penalty_compare.csv`

### Day 10：tool-available vs no-tool eval

- [ ] 对同一模型做 no-tool eval
- [ ] 统计 `Over-Reliance Rate`

交付物：

- `over_reliance_report.md`

### Day 11：OOD eval on WTQ

- [ ] 跑外部泛化评测
- [ ] 不追高分，只看迁移趋势

交付物：

- `wtq_eval.json`

### Day 12：OOD eval on TableBench

- [ ] 跑复杂 OOD eval
- [ ] 只做 hold-out，不反哺训练

交付物：

- `tablebench_eval.json`

### Day 13：heuristic 对照

- [ ] 加一个弱 heuristic policy
- [ ] 对比 learned policy

交付物：

- `heuristic_vs_learned.csv`

### Day 14：收口

- [ ] 汇总主指标
- [ ] 汇总 failure taxonomy
- [ ] 写 3 分钟讲稿

交付物：

- `quantowl_two_week_summary.md`
- `quantowl_3min_pitch.md`

## 必做图表

1. text-only vs tool-augmented
2. overuse penalty ablation
3. tool-available vs no-tool eval
4. learned policy vs heuristic policy

## 禁止扩项

这 2 周不要做：

- `python_exec` 主线化
- 多工具扩展
- SQL / DS-1000 / 多模态
- 通用 agent 框架
- benchmark 堆砌
