from __future__ import annotations

import ast
import json
import math
import operator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST_PATH = PROJECT_ROOT / "data" / "processed" / "tool_env" / "manifest.json"
DEFAULT_REPORT_PATH = PROJECT_ROOT / "reports" / "tool_env_smoke_test.md"

_ALLOWED_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_ALLOWED_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_ALLOWED_COMPARE_OPS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}


class ToolEnvError(ValueError):
    """Raised when a tool call cannot be executed under the frozen API."""


@dataclass(frozen=True)
class NormalizedTable:
    columns: list[str]
    rows: list[dict[str, Any]]
    source_shape: str


def _coerce_number(value: Any) -> float | int:
    if isinstance(value, bool):
        raise ToolEnvError("Boolean values are not valid numeric inputs.")
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if text.endswith("%"):
            text = text[:-1]
        try:
            numeric = float(text)
        except ValueError as exc:
            raise ToolEnvError(f"Value `{value}` is not numeric.") from exc
        if numeric.is_integer():
            return int(numeric)
        return numeric
    raise ToolEnvError(f"Unsupported numeric value type: {type(value).__name__}")


def _normalize_scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    return value


def _safe_eval(node: ast.AST) -> float | int:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ToolEnvError("Calculator only accepts int/float literals.")
        return node.value
    if isinstance(node, ast.BinOp):
        op_type = type(node.op)
        if op_type not in _ALLOWED_BIN_OPS:
            raise ToolEnvError(f"Operator `{op_type.__name__}` is not allowed.")
        left = _safe_eval(node.left)
        right = _safe_eval(node.right)
        try:
            value = _ALLOWED_BIN_OPS[op_type](left, right)
        except ZeroDivisionError as exc:
            raise ToolEnvError("Division by zero.") from exc
        if isinstance(value, complex):
            raise ToolEnvError("Complex values are not allowed.")
        if isinstance(value, float) and math.isfinite(value) and value.is_integer():
            return int(value)
        return value
    if isinstance(node, ast.UnaryOp):
        op_type = type(node.op)
        if op_type not in _ALLOWED_UNARY_OPS:
            raise ToolEnvError(f"Unary operator `{op_type.__name__}` is not allowed.")
        return _ALLOWED_UNARY_OPS[op_type](_safe_eval(node.operand))
    raise ToolEnvError("Only arithmetic expressions are allowed.")


def calculator(expr: str) -> dict[str, Any]:
    try:
        parsed = ast.parse(expr, mode="eval")
        value = _safe_eval(parsed)
        return {"value": value, "error": None}
    except (SyntaxError, ToolEnvError) as exc:
        return {"value": None, "error": str(exc)}


def normalize_table(table: Any) -> NormalizedTable:
    if isinstance(table, str):
        text = table.strip()
        if text.startswith("{") or text.startswith("["):
            try:
                table = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ToolEnvError("Inline table JSON is not valid.") from exc
        else:
            raise ToolEnvError("Table identifier is not registered in the current tool environment.")

    if not isinstance(table, dict):
        raise ToolEnvError(f"Unsupported table type: {type(table).__name__}")

    if "header" in table and "rows" in table:
        columns = [str(item) for item in table["header"]]
        raw_rows = table["rows"]
        source_shape = "header_rows"
    elif "columns" in table and "data" in table:
        columns = [str(item) for item in table["columns"]]
        raw_rows = table["data"]
        source_shape = "columns_data"
    else:
        raise ToolEnvError("Table must use either {header, rows} or {columns, data}.")

    rows: list[dict[str, Any]] = []
    for row in raw_rows:
        if isinstance(row, dict):
            normalized_row = {column: row.get(column) for column in columns}
        else:
            if len(row) != len(columns):
                raise ToolEnvError("Row length does not match table columns.")
            normalized_row = dict(zip(columns, row))
        rows.append(normalized_row)

    return NormalizedTable(columns=columns, rows=rows, source_shape=source_shape)


def _resolve_table(table: Any, registry: dict[str, Any]) -> NormalizedTable:
    if isinstance(table, str) and table in registry:
        return normalize_table(registry[table])
    return normalize_table(table)


def _require_column(table: NormalizedTable, column: str) -> None:
    if column not in table.columns:
        raise ToolEnvError(f"Unknown column `{column}`. Available columns: {table.columns}")


def _iter_where_clauses(args: dict[str, Any]) -> list[dict[str, Any]]:
    where = args.get("where")
    if where is None and {"column", "operator", "value"} <= set(args):
        where = [{"column": args["column"], "operator": args["operator"], "value": args["value"]}]
    elif isinstance(where, dict):
        where = [where]
    elif where is None:
        where = []
    elif not isinstance(where, list):
        raise ToolEnvError("`where` must be an object or a list of objects.")
    return where


def _row_matches(row: dict[str, Any], clauses: list[dict[str, Any]]) -> bool:
    for clause in clauses:
        try:
            column = clause["column"]
            op_name = clause["operator"]
            expected = clause["value"]
        except KeyError as exc:
            raise ToolEnvError("Each filter clause needs `column`, `operator`, and `value`.") from exc

        if op_name not in _ALLOWED_COMPARE_OPS:
            raise ToolEnvError(f"Unsupported filter operator `{op_name}`.")

        current = row.get(column)
        if op_name in {"==", "!="}:
            left = _normalize_scalar(current)
            right = _normalize_scalar(expected)
        else:
            left = _coerce_number(current)
            right = _coerce_number(expected)

        if not _ALLOWED_COMPARE_OPS[op_name](left, right):
            return False
    return True


def _apply_filters(table: NormalizedTable, args: dict[str, Any]) -> list[dict[str, Any]]:
    clauses = _iter_where_clauses(args)
    for clause in clauses:
        _require_column(table, clause["column"])
    return [row for row in table.rows if _row_matches(row, clauses)]


def _result_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def table_ops(op: str, table: Any, args: dict[str, Any], registry: dict[str, Any] | None = None) -> dict[str, Any]:
    registry = registry or {}

    try:
        normalized = _resolve_table(table, registry)
        filtered_rows = _apply_filters(normalized, args)

        if op == "select_column":
            column = args.get("column")
            if not isinstance(column, str):
                raise ToolEnvError("`select_column` needs a string `column`.")
            _require_column(normalized, column)
            result = [row[column] for row in filtered_rows]
        elif op == "filter_rows":
            result = _result_rows(filtered_rows)
        elif op == "sort_rows":
            column = args.get("column")
            reverse = bool(args.get("reverse", False))
            if not isinstance(column, str):
                raise ToolEnvError("`sort_rows` needs a string `column`.")
            _require_column(normalized, column)

            def sort_key(row: dict[str, Any]) -> tuple[int, Any]:
                value = row[column]
                try:
                    return (0, _coerce_number(value))
                except ToolEnvError:
                    return (1, _normalize_scalar(value))

            result = _result_rows(sorted(filtered_rows, key=sort_key, reverse=reverse))
        elif op == "count":
            result = len(filtered_rows)
        elif op in {"sum", "max", "min"}:
            column = args.get("column")
            if not isinstance(column, str):
                raise ToolEnvError(f"`{op}` needs a string `column`.")
            _require_column(normalized, column)
            numeric_values = [_coerce_number(row[column]) for row in filtered_rows]
            if not numeric_values:
                raise ToolEnvError(f"`{op}` received an empty row set.")
            if op == "sum":
                result = sum(numeric_values)
            elif op == "max":
                result = max(numeric_values)
            else:
                result = min(numeric_values)
        elif op in {"argmax", "argmin"}:
            column = args.get("column")
            return_column = args.get("return_column")
            if not isinstance(column, str):
                raise ToolEnvError(f"`{op}` needs a string `column`.")
            _require_column(normalized, column)
            if return_column is not None:
                if not isinstance(return_column, str):
                    raise ToolEnvError("`return_column` must be a string when provided.")
                _require_column(normalized, return_column)
            if not filtered_rows:
                raise ToolEnvError(f"`{op}` received an empty row set.")

            ranked = [(index, row, _coerce_number(row[column])) for index, row in enumerate(filtered_rows)]
            index, row, value = max(ranked, key=lambda item: item[2]) if op == "argmax" else min(
                ranked, key=lambda item: item[2]
            )
            result = {
                "row_index": index,
                "value": value,
                "row": dict(row),
            }
            if return_column is not None:
                result["return_value"] = row[return_column]
        else:
            raise ToolEnvError(f"Unsupported table op `{op}`.")

        return {"result": result, "error": None}
    except ToolEnvError as exc:
        return {"result": None, "error": str(exc)}


class ToolEnvironment:
    def __init__(self, registry: dict[str, Any] | None = None) -> None:
        self.registry = registry or {}

    def calculator(self, expr: str) -> dict[str, Any]:
        return calculator(expr)

    def table_ops(self, op: str, table: Any, args: dict[str, Any]) -> dict[str, Any]:
        return table_ops(op=op, table=table, args=args, registry=self.registry)


def build_demo_registry() -> dict[str, Any]:
    return {
        "wtq_demo": {
            "header": ["Year", "Division", "League", "Regular Season", "Avg. Attendance"],
            "rows": [
                ["2001", "2", "USL A-League", "4th, Western", "7,169"],
                ["2002", "2", "USL A-League", "2nd, Pacific", "6,260"],
                ["2003", "2", "USL A-League", "3rd, Pacific", "5,871"],
            ],
        },
        "tablebench_demo": {
            "columns": ["season", "tropical lows", "tropical cyclones", "severe tropical cyclones"],
            "data": [
                ["1990 - 91", "10", "10", "7"],
                ["1991 - 92", "11", "10", "9"],
                ["1992 - 93", "6", "3", "1"],
            ],
        },
    }


def run_smoke_tests(env: ToolEnvironment) -> list[dict[str, Any]]:
    tests = [
        {
            "name": "calculator_arithmetic",
            "call": {"tool": "calculator", "expr": "2 * (3 + 4) - 5 / 5"},
            "expected": 13,
            "runner": lambda: env.calculator("2 * (3 + 4) - 5 / 5"),
            "extract": lambda result: result["value"],
        },
        {
            "name": "calculator_division_by_zero",
            "call": {"tool": "calculator", "expr": "1 / 0"},
            "expected_error": "Division by zero.",
            "runner": lambda: env.calculator("1 / 0"),
        },
        {
            "name": "wtq_select_column",
            "call": {"tool": "table_ops", "op": "select_column", "table": "wtq_demo", "args": {"column": "Year"}},
            "expected": ["2001", "2002", "2003"],
            "runner": lambda: env.table_ops("select_column", "wtq_demo", {"column": "Year"}),
            "extract": lambda result: result["result"],
        },
        {
            "name": "wtq_count_filtered_rows",
            "call": {
                "tool": "table_ops",
                "op": "count",
                "table": "wtq_demo",
                "args": {"where": {"column": "League", "operator": "==", "value": "USL A-League"}},
            },
            "expected": 3,
            "runner": lambda: env.table_ops(
                "count",
                "wtq_demo",
                {"where": {"column": "League", "operator": "==", "value": "USL A-League"}},
            ),
            "extract": lambda result: result["result"],
        },
        {
            "name": "tablebench_sum_numeric_column",
            "call": {
                "tool": "table_ops",
                "op": "sum",
                "table": "tablebench_demo",
                "args": {"column": "tropical cyclones"},
            },
            "expected": 23,
            "runner": lambda: env.table_ops("sum", "tablebench_demo", {"column": "tropical cyclones"}),
            "extract": lambda result: result["result"],
        },
        {
            "name": "tablebench_argmax_return_column",
            "call": {
                "tool": "table_ops",
                "op": "argmax",
                "table": "tablebench_demo",
                "args": {"column": "tropical lows", "return_column": "season"},
            },
            "expected": "1991 - 92",
            "runner": lambda: env.table_ops(
                "argmax",
                "tablebench_demo",
                {"column": "tropical lows", "return_column": "season"},
            ),
            "extract": lambda result: result["result"]["return_value"],
        },
        {
            "name": "invalid_table_op",
            "call": {"tool": "table_ops", "op": "join_tables", "table": "wtq_demo", "args": {}},
            "expected_error": "Unsupported table op `join_tables`.",
            "runner": lambda: env.table_ops("join_tables", "wtq_demo", {}),
        },
    ]

    results: list[dict[str, Any]] = []
    for test in tests:
        response = test["runner"]()
        actual = test.get("extract", lambda value: value)(response)
        error = response.get("error")
        expected = test.get("expected")
        expected_error = test.get("expected_error")
        passed = error == expected_error if expected_error is not None else error is None and actual == expected
        results.append(
            {
                "name": test["name"],
                "call": test["call"],
                "expected": expected,
                "expected_error": expected_error,
                "actual": actual,
                "error": error,
                "passed": passed,
            }
        )
    return results


def build_manifest(smoke_tests: list[dict[str, Any]], registry: dict[str, Any]) -> dict[str, Any]:
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "tools": {
            "calculator": {
                "signature": 'calculator(expr: str) -> {"value": number | null, "error": str | null}',
                "allowed_operators": ["+", "-", "*", "/", "//", "%", "**", "unary +", "unary -"],
            },
            "table_ops": {
                "signature": 'table_ops(op: str, table: str | object, args: object) -> {"result": object, "error": str | null}',
                "supported_ops": [
                    "select_column",
                    "filter_rows",
                    "sort_rows",
                    "count",
                    "sum",
                    "max",
                    "min",
                    "argmax",
                    "argmin",
                ],
                "supported_table_shapes": ["header_rows", "columns_data"],
            },
        },
        "demo_registry": {
            key: {
                "source_shape": normalize_table(value).source_shape,
                "row_count": len(normalize_table(value).rows),
                "columns": normalize_table(value).columns,
            }
            for key, value in registry.items()
        },
        "smoke_tests": smoke_tests,
    }


def write_manifest(manifest: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def write_smoke_report(smoke_tests: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# QuantOwl Tool Environment Smoke Test",
        "",
        f"- Generated at: `{datetime.now(timezone.utc).isoformat()}`",
        f"- Result: `{'PASS' if all(item['passed'] for item in smoke_tests) else 'FAIL'}`",
        "",
        "| Test | Status | Actual | Error |",
        "| --- | --- | --- | --- |",
    ]
    for item in smoke_tests:
        actual = json.dumps(item["actual"], ensure_ascii=False) if item["actual"] is not None else "null"
        error = item["error"] or ""
        status = "PASS" if item["passed"] else "FAIL"
        lines.append(f"| `{item['name']}` | `{status}` | `{actual}` | `{error}` |")
    lines.extend(
        [
            "",
            "## Coverage",
            "",
            "- `calculator`: safe arithmetic only",
            "- `table_ops`: `select_column / filter_rows / sort_rows / count / sum / max / min / argmax / argmin`",
            "- Supported table shapes: `header + rows` and `columns + data`",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
