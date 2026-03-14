#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4


def _default_memory_path(project_root: Path | None = None) -> Path:
    root = project_root or Path.cwd()
    return root / ".memory" / "trading_history.jsonl"


def _to_float_if_possible(value: str) -> Any:
    try:
        if value.lower() in {"nan", "inf", "-inf"}:
            return value
    except Exception:
        pass
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return value


def _parse_key_values(pairs: list[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for pair in pairs:
        if "=" not in pair:
            raise ValueError(f"Invalid key-value '{pair}', expected key=value")
        key, raw_value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError(f"Invalid key in '{pair}'")
        result[key] = _to_float_if_possible(raw_value.strip())
    return result


def _load_records(memory_file: Path) -> list[dict[str, Any]]:
    if not memory_file.exists():
        return []

    records: list[dict[str, Any]] = []
    with memory_file.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def _write_summary(memory_file: Path, records: list[dict[str, Any]]) -> Path:
    summary_file = memory_file.parent / "trading_history_summary.md"
    if not records:
        summary_file.write_text("# Trading History Summary\n\nNo records yet.\n", encoding="utf-8")
        return summary_file

    by_strategy: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        strategy = rec.get("strategy", "unknown") or "unknown"
        by_strategy[str(strategy)].append(rec)

    lines: list[str] = []
    lines.append("# Trading History Summary")
    lines.append("")
    lines.append(f"- Total records: {len(records)}")
    lines.append(f"- Last updated: {datetime.now().astimezone().isoformat()}")
    lines.append("")
    lines.append("## Recent 5")
    lines.append("")

    for rec in records[-5:][::-1]:
        lines.append(
            f"- `{rec.get('timestamp', '')}` | `{rec.get('strategy', 'unknown')}` | "
            f"{rec.get('task', '')}"
        )

    lines.append("")
    lines.append("## By Strategy")
    lines.append("")
    for strategy, recs in sorted(by_strategy.items(), key=lambda item: len(item[1]), reverse=True):
        lines.append(f"### {strategy}")
        lines.append(f"- Records: {len(recs)}")

        metric_acc: dict[str, list[float]] = defaultdict(list)
        for rec in recs:
            metrics = rec.get("metrics", {})
            if not isinstance(metrics, dict):
                continue
            for key, value in metrics.items():
                if isinstance(value, (int, float)):
                    metric_acc[key].append(float(value))

        if metric_acc:
            for key, values in sorted(metric_acc.items()):
                avg = sum(values) / len(values)
                lines.append(f"- Avg `{key}`: {avg:.4f} (n={len(values)})")
        lines.append("")

    summary_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary_file


def cmd_add(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve() if args.project_root else None
    memory_file = Path(args.memory_file).resolve() if args.memory_file else _default_memory_path(project_root)
    memory_file.parent.mkdir(parents=True, exist_ok=True)

    metrics = _parse_key_values(args.metric or [])
    extra = _parse_key_values(args.extra or [])

    record = {
        "id": str(uuid4()),
        "timestamp": datetime.now().astimezone().isoformat(),
        "task": args.task,
        "strategy": args.strategy or "",
        "symbol": args.symbol or "",
        "period": args.period or "",
        "metrics": metrics,
        "changed_files": args.changed_file or [],
        "commands": args.command or [],
        "notes": args.note or "",
        "next_action": args.next or "",
        "tags": args.tag or [],
        "extra": extra,
    }

    with memory_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    records = _load_records(memory_file)
    summary_file = _write_summary(memory_file, records)
    print(f"[OK] Recorded memory: {memory_file}")
    print(f"[OK] Updated summary: {summary_file}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve() if args.project_root else None
    memory_file = Path(args.memory_file).resolve() if args.memory_file else _default_memory_path(project_root)
    records = _load_records(memory_file)
    if not records:
        print(f"No records in {memory_file}")
        return 0

    filtered = records
    if args.strategy:
        filtered = [rec for rec in filtered if rec.get("strategy") == args.strategy]
    if args.tag:
        filtered = [rec for rec in filtered if args.tag in (rec.get("tags") or [])]

    limit = max(1, args.limit)
    for rec in filtered[-limit:][::-1]:
        metrics = rec.get("metrics", {})
        metric_str = ", ".join(f"{k}={v}" for k, v in metrics.items()) if isinstance(metrics, dict) else ""
        print(
            f"{rec.get('timestamp', '')} | {rec.get('strategy', '') or 'n/a'} | "
            f"{rec.get('task', '')} | {metric_str}"
        )
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    project_root = Path(args.project_root).resolve() if args.project_root else None
    memory_file = Path(args.memory_file).resolve() if args.memory_file else _default_memory_path(project_root)
    records = _load_records(memory_file)
    summary_file = _write_summary(memory_file, records)
    print(f"[OK] Summary written: {summary_file}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Quant trading history memory helper")
    parser.add_argument("--project-root", help="Project root. Default: current working directory")
    parser.add_argument("--memory-file", help="Override memory file path")

    subparsers = parser.add_subparsers(dest="command_name", required=True)

    add_parser = subparsers.add_parser("add", help="Append one memory record")
    add_parser.add_argument("--task", required=True, help="Task summary")
    add_parser.add_argument("--strategy", help="Strategy identifier")
    add_parser.add_argument("--symbol", help="Symbol or symbols")
    add_parser.add_argument("--period", help="Backtest period")
    add_parser.add_argument("--metric", action="append", help="Metric key=value, repeatable")
    add_parser.add_argument("--changed-file", action="append", help="Changed file path, repeatable")
    add_parser.add_argument("--command", action="append", help="Executed command, repeatable")
    add_parser.add_argument("--note", help="Additional notes")
    add_parser.add_argument("--next", help="Next action")
    add_parser.add_argument("--tag", action="append", help="Tag, repeatable")
    add_parser.add_argument("--extra", action="append", help="Any extra key=value, repeatable")
    add_parser.set_defaults(func=cmd_add)

    list_parser = subparsers.add_parser("list", help="Show recent records")
    list_parser.add_argument("--limit", type=int, default=10, help="How many records to show")
    list_parser.add_argument("--strategy", help="Filter by strategy")
    list_parser.add_argument("--tag", help="Filter by one tag")
    list_parser.set_defaults(func=cmd_list)

    summary_parser = subparsers.add_parser("summary", help="Regenerate markdown summary")
    summary_parser.set_defaults(func=cmd_summary)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
