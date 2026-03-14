# QuantOwl Tool Environment Smoke Test

- Generated at: `2026-03-12T12:48:24.217700+00:00`
- Result: `PASS`

| Test | Status | Actual | Error |
| --- | --- | --- | --- |
| `calculator_arithmetic` | `PASS` | `13` | `` |
| `calculator_division_by_zero` | `PASS` | `{"value": null, "error": "Division by zero."}` | `Division by zero.` |
| `wtq_select_column` | `PASS` | `["2001", "2002", "2003"]` | `` |
| `wtq_count_filtered_rows` | `PASS` | `3` | `` |
| `tablebench_sum_numeric_column` | `PASS` | `23` | `` |
| `tablebench_argmax_return_column` | `PASS` | `"1991 - 92"` | `` |
| `invalid_table_op` | `PASS` | `{"result": null, "error": "Unsupported table op `join_tables`."}` | `Unsupported table op `join_tables`.` |

## Coverage

- `calculator`: safe arithmetic only
- `table_ops`: `select_column / filter_rows / sort_rows / count / sum / max / min / argmax / argmin`
- Supported table shapes: `header + rows` and `columns + data`
