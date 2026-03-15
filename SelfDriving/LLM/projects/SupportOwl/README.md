# SupportOwl v2

**正式名称：**
`SupportOwl v2: Version-Aware Grounded Recovery Benchmark with Executable Verification`

## 项目定位

SupportOwl v2 是一个面向**版本迁移排障**的 benchmark 与评测框架。

它的目标不是做一个“看起来会回答问题”的文档助手，而是研究：在版本变化、API breakage 和 migration 场景里，系统能否检索到正确证据、给出有证据支持的修复建议，并通过可执行 verifier 验证修复是否真的成立。

因此，SupportOwl v2 当前最准确的对外 framing 不是“通用 agent”，而是：

> **version-aware grounded recovery benchmark with executable verification**

## 这个项目研究什么

SupportOwl v2 当前主问题收口为三个：

1. 一个排障任务到底是否真的需要检索
2. 模型给出的 claim 是否有版本相关证据支持
3. 提出的 fix 能否通过 executable verification 被验证

稳定性、retry 和 `Pass^k` 仍然重要，但它们属于次级分析层，不再作为 README headline。

## 它不是什么

SupportOwl v2 不是：

- 泛化 docs QA 机器人
- 通用 customer support assistant
- browser-based agent demo
- 大而全的 helpdesk product
- 只靠回答表面看起来“像对了”的 RAG 项目

## 为什么这个项目有区分度

很多排障类 demo 停在“生成一个看起来合理的答案”。

SupportOwl v2 要求再往前走一步：

- 检索必须有理由
- claim 必须绑定证据
- 修复必须通过 verifier 检查

真正的项目价值不是“像个 agent”，而是：

> **系统能否在 version-aware 证据约束下完成 grounded recovery。**

## 当前固定边界

当前固定输入：

- `error message`
- `library version`
- `minimal failing snippet`

当前固定工具：

- `doc_search`
- `version_lookup`
- `changelog_lookup`
- `snippet_exec`
- `escalate`

当前固定证据层级：

1. `docs`
2. `changelog / migration guide / release notes`
3. `issue thread`

当前固定 verifier：

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

## 当前项目 framing

在当前阶段，SupportOwl v2 更准确的 framing 是：

- 一个版本迁移排障 benchmark 定义
- 一个 grounded recovery 评测设置
- 一个带 executable verification 的最小闭环框架

它当前还**不是**“结果已经跑满的 agent 项目”。

## 当前证据边界

README 当前只覆盖已经冻结的设计边界：

- 任务输入定义已冻结
- 工具集已冻结
- 证据层级已冻结
- verifier 能力已冻结
- eval schema 与主指标已冻结

以下内容当前**不在 README 的“已完成”口径里**：

- retrieval 结果表
- grounding 结果表
- `Pass^1 / Pass^k` 结果
- unsupported claim audit 结果
- route policy / retry policy 的完整实验结论

## 当前最重要文档

1. [plan.md](plan.md)
2. [execution_plan_2weeks.md](execution_plan_2weeks.md)
3. [reports/support_eval_schema.md](reports/support_eval_schema.md)
4. [interview_quick.md](interview_quick.md)
5. [interview_deep.md](interview_deep.md)

## 和 QuantOwl 的关系

SupportOwl v2 与 `QuantOwl` 共同构成一组围绕 **LLM post-training + evaluation** 的项目：

- `QuantOwl` 研究可验证工具使用
- `SupportOwl v2` 研究带可执行验证的 grounded recovery

统一讲法的重点不是“大而全的 reliability stack”，而是：

> **一组面向 LLM 后训练与评测的项目：一个研究 verifiable tool use，另一个研究 grounded recovery under executable verification。**
