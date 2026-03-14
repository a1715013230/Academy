# QuantOwl + SupportOwl v2 两周推进总控计划

## 总目标

在 14 天内：

1. 把主项目推进到有第一版 `tool-use policy` 结果
2. 把副项目推进到有第一版 `grounded troubleshooting` 闭环

## 时间分配

- `QuantOwl`：`70%`
- `SupportOwl v2`：`30%`

## QuantOwl 必须拿到

- `SFT checkpoint`
- `text-only RL`
- `tool-augmented RL`
- `Tool Necessity Rate`
- `Selection Quality`
- `Over-Reliance Rate`
- `WTQ / TableBench` 外推结果

## SupportOwl v2 必须拿到

- route policy
- docs + changelog retrieval
- executable verifier
- claim grounding report
- retry / recovery report
- `Pass^1 / Pass^k`

## 停手条件

只要主项目还没拿到下面 4 个，就不能把主要时间转给副项目：

1. `metrics_text_only.json`
2. `metrics_tool_augmented.json`
3. `tool_policy_metrics.csv`
4. `over_reliance_report.md`

## 最终输出

- 一个研究 `verifiable tool-use policy` 的主项目
- 一个研究 `grounded recovery under executable verification` 的副项目
