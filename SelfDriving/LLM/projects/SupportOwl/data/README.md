# Data Layout

- `raw/`: 官方文档、版本说明、迁移指南、最小失败样例
- `processed/`: 规范化 chunk、版本索引、路由训练数据、评测 schema
- `eval/`: 版本化排障 held-out 任务与评测输出

Expected core files:

- `raw/docs_raw.jsonl`
- `raw/changelog_raw.jsonl`
- `raw/migration_guides.jsonl`
- `raw/minimal_failure_cases.jsonl`
- `processed/chunks.jsonl`
- `processed/version_index.jsonl`
- `processed/router_train.jsonl`
- `eval/eval_tasks.jsonl`
- `eval/eval_results.jsonl`

Notes:

- 只支持一个 Python 技术栈，不并行多栈。
- 不做复杂真实项目环境复现，数据始终围绕最小失败片段展开。
