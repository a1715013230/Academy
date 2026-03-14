#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


def _parse_key_values(pairs: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"Invalid --param value: {pair}. Expected key=value")
        key, raw_value = pair.split("=", 1)
        key = key.strip()
        value = raw_value.strip()
        if not key:
            raise ValueError(f"Invalid key in --param value: {pair}")

        lower = value.lower()
        if lower in {"true", "false"}:
            result[key] = lower == "true"
            continue

        try:
            result[key] = int(value)
            continue
        except ValueError:
            pass

        try:
            result[key] = float(value)
            continue
        except ValueError:
            pass

        result[key] = value
    return result


def _get_tushare_pro():
    try:
        import tushare as ts
    except ImportError:
        raise RuntimeError("Missing dependency 'tushare'. Run: pip install tushare pandas")

    token = __import__("os").environ.get("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("TUSHARE_TOKEN is not set. Please configure token first.")

    return ts.pro_api(token)


def _save_dataframe(df: Any, output_file: Path) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    suffix = output_file.suffix.lower()
    if suffix in {".csv", ""}:
        df.to_csv(output_file, index=False, encoding="utf-8-sig")
    elif suffix == ".json":
        df.to_json(output_file, orient="records", force_ascii=False)
    elif suffix in {".xlsx", ".xls"}:
        df.to_excel(output_file, index=False)
    else:
        raise ValueError(f"Unsupported output extension: {suffix}")


def _build_period(params: dict[str, Any]) -> str:
    start = params.get("start_date")
    end = params.get("end_date")
    trade = params.get("trade_date")
    if start or end:
        return f"{start or ''}~{end or ''}".strip("~")
    if trade:
        return str(trade)
    return ""


def _append_memory(
    *,
    project_root: Path,
    api_name: str,
    params: dict[str, Any],
    rows: int,
    cols: int,
    output_file: Path | None,
) -> None:
    memory_file = project_root / ".memory" / "trading_history.jsonl"
    memory_file.parent.mkdir(parents=True, exist_ok=True)

    symbol = (
        params.get("ts_code")
        or params.get("index_code")
        or params.get("symbol")
        or params.get("code")
        or ""
    )

    record = {
        "id": str(uuid4()),
        "timestamp": datetime.now().astimezone().isoformat(),
        "task": f"Tushare 查询: {api_name}",
        "strategy": "tushare-complete",
        "symbol": str(symbol),
        "period": _build_period(params),
        "metrics": {"rows": rows, "cols": cols},
        "changed_files": [],
        "commands": [f"tushare_bridge --api {api_name}"],
        "notes": f"output={output_file}" if output_file else "",
        "next_action": "",
        "tags": ["tushare", "data"],
        "extra": {"params": params},
    }

    with memory_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    try:
        script_dir = Path(__file__).resolve().parent
        if str(script_dir) not in sys.path:
            sys.path.insert(0, str(script_dir))
        import trading_memory

        records = trading_memory._load_records(memory_file)  # type: ignore[attr-defined]
        trading_memory._write_summary(memory_file, records)  # type: ignore[attr-defined]
    except Exception:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bridge to call Tushare Pro and optionally log into memory")
    parser.add_argument("--api", required=True, help="Tushare Pro method name, e.g. daily, stock_basic, balancesheet")
    parser.add_argument("--param", action="append", default=[], help="API parameter key=value (repeatable)")
    parser.add_argument("--head", type=int, default=5, help="Print first N rows")
    parser.add_argument("--save", help="Output file path (.csv/.json/.xlsx)")
    parser.add_argument("--project-root", default="D:/Academy/quant_trading", help="Project root for memory logging")
    parser.add_argument("--log-memory", action="store_true", help="Append this query into quant trading memory")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    params = _parse_key_values(args.param)
    pro = _get_tushare_pro()

    if not hasattr(pro, args.api):
        available = [name for name in dir(pro) if not name.startswith("_")]
        raise RuntimeError(
            f"Tushare API '{args.api}' not found. "
            f"Try one of: {', '.join(available[:20])} ..."
        )

    method = getattr(pro, args.api)
    df = method(**params)

    if df is None:
        print("[WARN] API returned None")
        return 0

    rows = len(df)
    cols = len(df.columns)
    print(f"[OK] API={args.api}, rows={rows}, cols={cols}")
    if args.head > 0 and rows > 0:
        print(df.head(args.head).to_string(index=False))

    output_file: Path | None = None
    if args.save:
        output_file = Path(args.save).resolve()
        _save_dataframe(df, output_file)
        print(f"[OK] Saved to: {output_file}")

    if args.log_memory:
        project_root = Path(args.project_root).resolve()
        _append_memory(
            project_root=project_root,
            api_name=args.api,
            params=params,
            rows=rows,
            cols=cols,
            output_file=output_file,
        )
        print(f"[OK] Memory logged under: {project_root / '.memory'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
