# SupportOwl v2 2 周执行清单

## 目标

在 14 天内把 `SupportOwl v2` 从冻结架构推进到“有可讲结果的 grounded troubleshooting 副项目”。

这 2 周只追求一个闭环：

1. route policy
2. evidence-backed fixes
3. executable verification
4. retry / recovery
5. pass^k stability

## 2 周结束时必须有

- [ ] docs / version / changelog 检索闭环
- [ ] `snippet_exec` verifier
- [ ] route policy 第一版
- [ ] claim-level grounding 报告
- [ ] retry / recovery 报告
- [ ] `Pass^1 / Pass^k` 报告

## 固定场景

只做：

**versioned Python library migration / deprecation troubleshooting**

只选一个技术栈，不并行多栈。

## 工具冻结

- `doc_search`
- `version_lookup`
- `changelog_lookup`
- `snippet_exec`
- `escalate`

`issue_lookup` 只允许作为三级证据回退，不进入主工具链。

## 证据层级冻结

1. docs
2. changelog / migration guide / release notes
3. issue thread

## 成功标准

### 最小闭环

- 对每个任务能决定是否检索
- 修复建议有证据绑定
- 修复后可以执行验证
- 失败后可以进入 retry / recovery

### 面试可讲版本

- 能明确说出：
  - 检索是否有必要
  - changelog 是否比 docs-only 更强
  - grounding constraint 是否降低 unsupported claims
  - retry policy 是否提高 recovery
  - `Pass^1 / Pass^k` 差多少

## 第 1 周

### Day 1：冻结任务样本结构

- [ ] 固定 `error + version + minimal snippet`
- [ ] 固定 eval schema

交付物：

- `eval_schema.md`

### Day 2：构建一级、二级证据库

- [ ] docs
- [ ] changelog / migration guide

交付物：

- `docs_index_ready.md`

### Day 3：version-aware retrieval

- [ ] 跑 docs-only
- [ ] 跑 docs + changelog

交付物：

- `retrieval_compare.json`

### Day 4：route policy baseline

- [ ] 先做最小 route policy
- [ ] 决定 retrieve / verify / escalate

交付物：

- `route_policy_v1.md`

### Day 5：snippet_exec verifier

- [ ] 最小片段执行
- [ ] import / API surface check
- [ ] expected exception disappearance

交付物：

- `verifier_v1.md`

### Day 6：answer-only vs answer + verification

- [ ] 跑 answer-only baseline
- [ ] 跑 answer + verifier

交付物：

- `verification_compare.json`

### Day 7：周总结

- [ ] 固定周内最有价值的发现
- [ ] 确认 grounding / retry / pass^k 路线

交付物：

- `week1_summary.md`

## 第 2 周

### Day 8：claim-level grounding

- [ ] 关键修复 claim 绑定证据
- [ ] 统计 unsupported claims

交付物：

- `grounding_report_v1.json`

### Day 9：docs-only vs docs + changelog

- [ ] 对照 grounding
- [ ] 对照 verification success

交付物：

- `docs_vs_changelog.csv`

### Day 10：retry / recovery

- [ ] 定义失败后的回退决策
- [ ] 比较 no retry vs retry

交付物：

- `retry_policy_report.json`

### Day 11：unsupported claim audit

- [ ] 抽样 50 条人工检查

交付物：

- `unsupported_claim_audit_50.csv`

### Day 12：pass^k runner

- [ ] 固定 temperature / prompt 变体
- [ ] 固定 repeated trial runner

交付物：

- `passk_runner_config.yaml`

### Day 13：Pass^1 / Pass^k

- [ ] 同一任务重复运行
- [ ] 对比稳定性

交付物：

- `passk_report.json`

### Day 14：收口

- [ ] 汇总主指标
- [ ] 汇总 failure taxonomy
- [ ] 写 3 分钟讲稿

交付物：

- `supportowl_v2_summary.md`
- `supportowl_v2_3min_pitch.md`

## 必做图表

1. docs-only vs docs + changelog
2. answer-only vs answer + verification
3. no retry vs retry
4. `Pass^1` vs `Pass^k`

## 禁止扩项

这 2 周不要做：

- 泛化 docs QA
- 多技术栈并行
- browser use 主线
- 复杂 Docker / integration 复现
- UI 美化
- 多行业 helpdesk 场景
