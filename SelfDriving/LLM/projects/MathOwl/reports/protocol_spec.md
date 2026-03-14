# QuantOwl Protocol Spec

## Frozen Output Protocol

所有主线样本统一采用：

```text
<think>...</think>
<tool_call>{"name": "...", "args": ...}</tool_call>
<observation>...</observation>
The answer is X
```

## Rules

1. 无工具样本也必须遵守统一协议。
2. 如果没有调用工具，`tool_call` 和 `observation` 可留空，但标签不能消失。
3. `tool_call` 必须是合法 JSON。
4. `The answer is X` 是最终答案落点，主评测只从这里抽取答案。
5. 自由格式回答不进入主评测主表。

## Protocol validity checks

- 标签是否齐全
- JSON 是否可解析
- 工具名是否在白名单内
- 参数 schema 是否匹配
- 最终答案锚点是否存在

## Failure mapping

- 推理链错误：`reasoning failure`
- 工具选择错误：`tool selection failure`
- 工具调用格式或执行失败：`tool execution failure`
- 主项目默认不把证据错配作为核心错误；`grounding failure` 仅保留给跨项目统一 taxonomy
