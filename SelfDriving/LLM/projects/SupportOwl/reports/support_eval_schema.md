# SupportOwl v2 Eval Schema

## Task fields

每个 eval task 必须包含：

- `task_id`
- `library`
- `version`
- `error_message`
- `minimal_failing_snippet`
- `expected_behavior`
- `gold_route`
- `gold_evidence`
- `gold_fix`
- `gold_verification`

## Output fields

agent 输出必须包含：

- `route`
- `retrieved_evidence`
- `claims`
- `fix_snippet`
- `verification_result`
- `final_answer`

## Evidence policy

关键 claim 必须绑定到以下三类证据之一：

1. `docs`
2. `changelog`
3. `issue`

默认优先级：

`docs > changelog > issue`

## Primary metrics

- `Grounding Rate`
- `Unsupported Claim Rate`
- `Verification Success`
- `Retry Recovery Rate`
- `Pass^1`
- `Pass^k`
- `Unnecessary Tool Rate`

## Failure taxonomy mapping

- 没检索或错检索：`tool selection failure`
- 执行修复片段失败：`tool execution failure`
- claim 无证据或错证据：`grounding failure`
- 解释逻辑本身错：`reasoning failure`
