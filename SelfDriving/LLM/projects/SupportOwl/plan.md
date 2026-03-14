# SupportOwl v2 方案文档

## 一句话定位

我做了一个 **版本迁移排障 agent**，输入是 `error + version + minimal failing snippet`，输出是带证据的修复建议，并通过可执行 verifier 检查修复是否真的成功。这个项目不是泛化 docs QA，也不是普通 RAG demo，而是一个研究 **grounded recovery under executable verification** 的副项目。

## 核心目标

只研究一个闭环问题：

> 给定报错、版本号和最小失败片段，agent 是否能基于版本化文档与变更记录提出有证据支持的修复，并通过执行验证完成 recovery。

## 固定场景

只做一个收口场景：

**Python library migration / deprecation / API breakage troubleshooting**

推荐技术栈只选一个，不并行多栈：

- `FastAPI / Pydantic`
- 或 `Transformers`

原则：

- 选一个，做深
- 不再做泛化客服
- 不再做开放域帮助台

## 和主项目的关系

- `QuantOwl` 研究：模型在可验证任务中如何学习合理工具使用策略
- `SupportOwl v2` 研究：agent 在版本化排障环境中如何做有证据支持的恢复与验证

统一总结句固定为：

> 我做的不是两个散项目，而是一条从 verifiable tool-use policy 到 grounded recovery 的 reliability stack。

## 固定输入定义

每个任务样本固定包含：

- `error message`
- `library version`
- `minimal failing snippet`

可选：

- `expected behavior`
- `environment note`

不增加复杂工程环境描述。

## 固定工具集

主工具固定为：

- `doc_search`
- `version_lookup`
- `changelog_lookup`
- `snippet_exec`
- `escalate`

说明：

- `issue_lookup` 不进主工具集，只可作为三级证据回退路径
- 不引入 browser use 主线
- 不引入复杂外部 API 编排

## 固定证据层级

证据层级必须固定为：

1. `docs`
2. `changelog / migration guide / release notes`
3. `issue thread`

原则：

- 一级证据优先
- 只有一级、二级不足时才允许使用三级
- 每个关键 claim 必须绑定具体证据来源

## 固定 verifier

verifier 能力只允许这四种：

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

禁止：

- 复杂 integration test
- Docker 化全环境复现
- 大规模依赖求解
- 长链部署验证

## 固定研究问题

只保留 4 个问题：

1. **Whether to retrieve**
2. **Whether claims are evidence-supported**
3. **Whether the agent can recover after failure**
4. **Whether behavior is stable across repeated trials**

## 必须模块

缺一项都不算完成：

1. `structured route policy`
2. `claim-level grounding`
3. `version-aware retrieval`
4. `retry / recovery policy`
5. `executable verifier`
6. `pass^k / stability evaluation`
7. `unsupported claim audit`

## 核心指标

副项目最终只看这些：

- `Grounding Rate`
- `Unsupported Claim Rate`
- `Verification Success`
- `Retry Recovery Rate`
- `Pass^1`
- `Pass^k`
- `Unnecessary Tool Rate`

`latency / cost` 可以记录，但不进入主表。

## 必做 ablation

- no retrieval vs retrieval
- docs-only vs docs + changelog
- no grounding constraint vs claim-level grounding
- no retry policy vs retry / recovery policy
- answer-only vs answer + executable verification
- pass^1 vs pass^k stability comparison

## 统一 failure taxonomy

副项目重点分析：

- `tool selection failure`
- `tool execution failure`
- `grounding failure`

必要时可以引用 `reasoning failure`，但不是主统计对象。

## 项目结构

```text
SupportOwl/
  ├─ configs/
  ├─ data/
  │   ├─ raw/
  │   ├─ processed/
  │   └─ eval/
  ├─ evals/
  ├─ logs/
  ├─ reports/
  ├─ retriever/
  ├─ runs/
  ├─ scripts/
  ├─ tools/
  ├─ verifier/
  ├─ README.md
  ├─ execution_plan_2weeks.md
  ├─ interview_quick.md
  ├─ interview_deep.md
  ├─ plan.md
  └─ reports/support_eval_schema.md
```

## 禁止扩展项

以下不做：

- 泛化 docs QA
- 通用 customer support assistant
- 多行业工单系统
- 复杂 web agent
- browser use 主线
- 大型环境复现 / Docker orchestration
- 多技术栈并行支持

## 预期面试价值

这个项目的价值不是“我做了一个文档助手”，而是：

- 我研究 agent 该不该检索
- 我控制 claim 是否有证据
- 我让修复建议进入 executable verification 闭环
- 我用 `pass^k` 和 retry policy 证明系统是否稳定
