# QuantOwl Tool API Spec

## Scope

QuantOwl 主线只允许两个工具：

1. `calculator(expr)`
2. `table_ops(op, table, args)`

`python_exec` 不在主线协议里，只能作为后期增强 ablation。

## calculator

### Signature

```text
calculator(expr: str) -> {"value": number | null, "error": str | null}
```

### Allowed use

- 多步数值计算
- 分数 / 小数 /括号表达式计算
- 明确的 arithmetic check

### Disallowed use

- 代替整段推理
- 生成自由文本解释
- 调用未定义函数

## table_ops

### Signature

```text
table_ops(op: str, table: str, args: object) -> {"result": object, "error": str | null}
```

### Allowed ops

- `select_column`
- `filter_rows`
- `sort_rows`
- `count`
- `sum`
- `max`
- `min`
- `argmax`
- `argmin`

### Design rule

- `table` 只接受当前样本内的结构化表格对象标识
- `args` 必须是强类型 JSON
- 所有调用都必须可重放

## Analysis hooks

主实验必须统计：

- `Execution Success Rate`
- `Avg Tool Calls per Sample`
- `Tool Necessity Rate`
- `Selection Quality`
- `Over-Reliance Rate`
