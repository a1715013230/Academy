# SupportOwl v2 面试速查卡

## 一句话定位

我做了一个 `Versioned Migration Troubleshooting Agent`。它不是普通 docs QA，而是输入报错、版本号和最小失败片段，先检索版本化文档和 changelog，再给修复建议，最后用 executable verification 检查修复是否真的成功。

## 30 秒版本

这个项目研究的是 `grounded recovery under executable verification`。我关心的不是回答像不像，而是：该不该检索、claim 是否有证据、失败后能不能恢复、系统多次运行是否稳定。为此我把 route policy、claim grounding、retry policy 和 `pass^k` 评测串成了一条闭环。

## 核心输入

- `error message`
- `library version`
- `minimal failing snippet`

## 核心工具

- `doc_search`
- `version_lookup`
- `changelog_lookup`
- `snippet_exec`
- `escalate`

## 证据层级

1. docs
2. changelog / migration guide / release notes
3. issue thread

## verifier 能做什么

- 最小片段执行
- import / API surface check
- expected exception disappearance
- unit assertion pass

## 核心指标

- `Grounding Rate`
- `Unsupported Claim Rate`
- `Verification Success`
- `Retry Recovery Rate`
- `Pass^1`
- `Pass^k`
- `Unnecessary Tool Rate`

## 必讲差异点

- 不是普通 RAG：因为最终要过 executable verifier
- 不是普通 function calling：因为关注 recovery 和 stability
- 不是客服 demo：因为场景是版本迁移排障，目标是修复成功而不是回答自然

## 必讲 ablation

- no retrieval vs retrieval
- docs-only vs docs + changelog
- no grounding vs claim-level grounding
- no retry vs retry / recovery
- answer-only vs answer + executable verification
- `Pass^1` vs `Pass^k`

## failure taxonomy

- `tool selection failure`
- `tool execution failure`
- `grounding failure`

## 最后一句

SupportOwl v2 的价值在于：我不是只让 agent “会说”，而是让它在版本化排障场景里，能基于证据做修复，并且把修复结果验证出来。
