# SupportOwl v2

**正式名称：**
`SupportOwl v2: Versioned Migration Troubleshooting Agent with Executable Verification`

## 项目定位

SupportOwl v2 是副项目，目标不是做泛化客服系统，而是做一个收口的、可评测的排障 agent。

输入：

- `error message`
- `library version`
- `minimal failing snippet`

输出：

- 有证据支持的修复建议
- 结构化 route / retrieval / verification 决策
- 最终 verifier 结果

## 它研究什么

只研究四个问题：

1. 是否需要检索
2. claim 是否有证据支持
3. 失败后能否恢复
4. 多次运行是否稳定

## 它不是什么

它不是：

- 通用客服工单机器人
- 泛化文档问答系统
- 复杂 browser agent
- 多行业 helpdesk demo

## 当前固定技术栈

主工具：

- `doc_search`
- `version_lookup`
- `changelog_lookup`
- `snippet_exec`
- `escalate`

证据层级：

1. docs
2. changelog / migration guide / release notes
3. issue thread

verifier：

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

## 当前最重要文档

1. [plan.md](D:/Academy/LLM/projects/SupportOwl/plan.md)
2. [execution_plan_2weeks.md](D:/Academy/LLM/projects/SupportOwl/execution_plan_2weeks.md)
3. [interview_quick.md](D:/Academy/LLM/projects/SupportOwl/interview_quick.md)
4. [interview_deep.md](D:/Academy/LLM/projects/SupportOwl/interview_deep.md)
5. [support_eval_schema.md](D:/Academy/LLM/projects/SupportOwl/reports/support_eval_schema.md)

## 当前完成标准

至少要有：

- route policy
- claim-level grounding
- executable verifier
- retry / recovery policy
- `Pass^1 / Pass^k`
- unsupported claim audit
