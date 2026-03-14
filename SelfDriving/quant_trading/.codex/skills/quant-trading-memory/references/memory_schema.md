# Memory Schema

## File Location

- Default log: `.memory/trading_history.jsonl`
- Default summary: `.memory/trading_history_summary.md`

## JSONL Record

Each line is one JSON object:

```json
{
  "id": "uuid",
  "timestamp": "2026-03-04T12:34:56+08:00",
  "task": "修复回测收益口径并移除前视偏差",
  "strategy": "volume_breakout_v3",
  "symbol": "300760.SZ",
  "period": "2025-01-01~2026-02-11",
  "metrics": {
    "return_pct": -11.24,
    "sharpe": -0.43,
    "max_dd_pct": -30.52,
    "trades": 131
  },
  "changed_files": [
    "batch_backtest.py",
    "backtest/engine.py"
  ],
  "commands": [
    "python batch_backtest.py v3"
  ],
  "notes": "统一 vnpy 百分比口径，移除前视偏差",
  "next_action": "重跑 v1/v3/kdj 并更新策略报告",
  "tags": ["bugfix", "backtest"],
  "extra": {
    "data_source": "csv_data/*_2025_2026.csv"
  }
}
```

## Conventions

- `task` should be one-sentence and concrete.
- `metrics` should use numeric values when possible.
- `changed_files` should use project-relative paths.
- `next_action` should be actionable and short.
