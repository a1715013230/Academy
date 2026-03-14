---
name: quant-trading-memory
description: Use when working on quant_trading strategy/backtest code and you need persistent history memory. Handles strategy diagnostics, script updates, and records each run/change into a local JSONL memory log.
---

# Quant Trading Memory

## Overview

This skill is for `D:/Academy/quant_trading` workflow: analyze and improve strategies/backtest scripts, then save a structured memory record for every meaningful run/change.  
It ensures decisions, metrics, and changed files are not lost between sessions.

## When to Use

Use this skill when the user asks to:
- Analyze/fix quant strategy scripts (`strategies/*.py`, `backtest/*.py`, `batch_backtest.py`)
- Compare backtest results or diagnose poor performance
- Record historical notes of what was changed and what metrics were observed
- Continue work based on prior backtest history

## Workflow

1. Confirm project root (default: current directory if it is `quant_trading`).
2. Complete the requested quant task (analysis/code/backtest support).
3. If market data is needed, call `tushare-complete` or use this bridge script:
   - `scripts/tushare_bridge.py --api ... --param ...`
4. Record memory using `scripts/trading_memory.py add` (or `--log-memory` in bridge) with:
   - task summary
   - strategy name
   - symbols/time range (if available)
   - key metrics (return/sharpe/max drawdown/trades)
   - changed files
   - next action
5. Before new tasks, review recent memory using:
   - `scripts/trading_memory.py list`
   - `scripts/trading_memory.py summary`

## Quick Commands

Run from `D:/Academy/quant_trading`.

1) Add a history record
```powershell
python .codex/skills/quant-trading-memory/scripts/trading_memory.py add `
  --task "修复回测收益口径并移除前视偏差" `
  --strategy "volume_breakout_v3" `
  --symbol "300760.SZ" `
  --period "2025-01-01~2026-02-11" `
  --metric return_pct=-11.24 `
  --metric sharpe=-0.43 `
  --metric max_dd_pct=-30.52 `
  --changed-file "batch_backtest.py" `
  --changed-file "backtest/engine.py" `
  --next "重跑三策略并更新报告"
```

2) Read recent memory
```powershell
python .codex/skills/quant-trading-memory/scripts/trading_memory.py list --limit 10
```

3) Generate summary
```powershell
python .codex/skills/quant-trading-memory/scripts/trading_memory.py summary
```

4) Query Tushare and auto-log into memory
```powershell
python .codex/skills/quant-trading-memory/scripts/tushare_bridge.py `
  --api daily `
  --param ts_code=000001.SZ `
  --param start_date=20240101 `
  --param end_date=20241231 `
  --save .memory/data_000001_daily.csv `
  --log-memory
```

## Memory Files

- Log file: `.memory/trading_history.jsonl`
- Auto summary: `.memory/trading_history_summary.md`
- Schema details: `references/memory_schema.md`

## Notes

- Memory logging is required unless user explicitly asks not to record.
- Keep entries factual and concise; avoid sensitive secrets in notes.
- Tushare calls require `TUSHARE_TOKEN` and `pip install tushare pandas`.
