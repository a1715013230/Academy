# SupportOwl v2 面试深度讲解

## Topic 0：项目真正研究什么

SupportOwl v2 研究的不是普通文档问答，而是：

> agent 在版本迁移与 API breakage 场景里，如何基于证据做恢复，并通过执行验证闭环。

所以它的核心不是“回答像不像”，而是：

- 要不要检索
- 证据是否够硬
- 修复后是否真的成功
- 多次运行是否稳定

## Topic 1：任务定义

### 输入

- error message
- library version
- minimal failing snippet

### 输出

```json
{
  "decision": "retrieve|verify|escalate",
  "citations": ["doc_12", "changelog_03"],
  "fix_plan": "replace old import with new API",
  "patch": "...",
  "verification_result": "pass|fail"
}
```

### 为什么必须带 version

很多排障错误不是“功能不会”，而是：

- 版本不兼容
- API 已弃用
- changelog 明确写了 breaking change

如果不把 version 当成一等输入，检索很容易找对文档、但找错版本。

## Topic 2：证据层级

证据层级固定为：

1. official docs
2. changelog / migration guide / release notes
3. issue thread

### 为什么 issue thread 不能提前

因为 issue 的噪声远大于 docs 和 changelog。

如果过早使用 issue：

- unsupported claim rate 会升高
- grounding 会变脏
- 很难解释“为什么你信这条修复”

所以三级证据只做回退路径。

## Topic 3：route policy

SupportOwl v2 的 route 不是在做 open-ended planning，而是在做受控决策：

- 是否检索 docs
- 是否先看版本信息
- 是否需要 changelog
- 是否进入 snippet_exec
- 是否应该 escalate

这个 route policy 的价值在于：

- 降低无意义检索
- 降低 unsupported claims
- 避免 verifier 前就过度自信输出

## Topic 4：claim-level grounding

不是只看 citation id 是否命中，而是看关键修复 claim 是否有证据绑定。

例如：

- “`parse_obj` 在 v2 被替换成 `model_validate`”
- “这个报错来自 import path 变化”

这些 claim 都必须绑定到具体文档或 changelog 条目。

### 为什么这比 citation-level 更强

因为一个回答整体引用对了文档，不代表其中最关键的一句是对的。

企业最怕的是：

- 大部分都对
- 关键一步是编的

所以 claim-level grounding 是必要的。

## Topic 5：retry / recovery policy

这个项目必须有 recovery。

因为真实排障场景里，第一次尝试失败是常态。

失败后系统必须能区分：

- 是检索错了
- 是 patch 错了
- 是执行环境问题
- 还是当前应当升级人工

所以 recovery policy 是这个项目的关键卖点之一。

## Topic 6：executable verification

最终闭环由 verifier 完成。

verifier 只做四种事：

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

### 为什么故意不做复杂环境复现

因为复杂 integration / Docker / 全项目部署会把 scope 撑爆。

本项目要证明的是：

- 修复建议是否正确
- agent 是否能闭环验证

不是复现真实生产集群。

## Topic 7：核心指标

主指标只看：

- `Grounding Rate`
- `Unsupported Claim Rate`
- `Verification Success`
- `Retry Recovery Rate`
- `Pass^1`
- `Pass^k`
- `Unnecessary Tool Rate`

### 为什么要 `Pass^k`

单次成功率不能说明系统稳定。

`Pass^k` 能直接暴露：

- 同一问题多次运行的波动
- route policy 是否稳定
- grounding 与 recovery 是否鲁棒

## Topic 8：必做 ablation

必须完成：

- no retrieval vs retrieval
- docs-only vs docs + changelog
- no grounding constraint vs claim-level grounding
- no retry policy vs retry / recovery
- answer-only vs answer + executable verification
- pass^1 vs pass^k

## Topic 9：failure taxonomy

副项目重点只看三类：

1. `tool selection failure`
2. `tool execution failure`
3. `grounding failure`

如果需要和主项目统一，可放进总 taxonomy：

- reasoning failure
- tool selection failure
- tool execution failure
- grounding failure

## Topic 10：和 QuantOwl 的统一叙事

- `QuantOwl` 研究 verifiable tool-use policy
- `SupportOwl v2` 研究 grounded recovery under executable verification

统一总结句固定为：

> 我做的不是两个散项目，而是一条从 verifiable tool-use policy 到 grounded recovery 的 reliability stack。
