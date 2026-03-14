# 小市值量价突破交易系统

基于 vnpy 框架的 A 股小市值量化回测项目，支持量价突破（V1/V3）与 KDJ 超卖策略。

## 策略逻辑

```text
选股（小市值筛选） -> 择时（量价信号） -> 风控（ATR止损）
```

## 项目结构

```text
quant_trading/
├── strategies/
│   ├── base_strategy.py
│   ├── volume_breakout_strategy.py
│   ├── volume_breakout_strategy_v3.py
│   ├── kdj_oversold_strategy.py
│   └── dual_ma_strategy.py
├── backtest/
│   └── engine.py
├── data/
│   ├── data_loader.py
│   └── stock_picker.py
├── csv_data/
├── batch_backtest.py
├── run_backtest.py
├── config.py
└── requirements.txt
```

## 快速开始

### 1) 安装依赖

```bash
pip install -r requirements.txt
```

### 2) 配置 Tushare Token

推荐方式：在项目目录使用 `.env`

```bash
# Windows
copy .env.example .env
# Linux/Mac
cp .env.example .env
```

然后编辑 `.env` 填入：

```text
TUSHARE_TOKEN=你的token
```

也可用系统环境变量：

```bash
# Windows
set TUSHARE_TOKEN=你的token

# Linux/Mac
export TUSHARE_TOKEN=你的token
```

### 3) 选股

```bash
python pick_stocks.py
```

### 4) 下载数据

```bash
python download_data.py
```

### 5) 运行回测

```bash
python run_backtest.py
```

批量回测（无前视筛选版本）：

```bash
python batch_backtest.py v1
python batch_backtest.py v3
python batch_backtest.py kdj
```

输出文件：
- `results_v1_nofwd.csv`
- `results_v3_nofwd.csv`
- `results_kdj_nofwd.csv`

## Quant Skill + 历史记忆

已在项目内创建技能：
- `d:/Academy/quant_trading/.codex/skills/quant-trading-memory/SKILL.md`
- `d:/Academy/quant_trading/.codex/skills/laochen-shortline-analyst/SKILL.md`

历史记忆文件：
- `d:/Academy/quant_trading/.memory/trading_history.jsonl`
- `d:/Academy/quant_trading/.memory/trading_history_summary.md`

常用命令：

```bash
# 记录一次工作历史
python .codex/skills/quant-trading-memory/scripts/trading_memory.py add --task "修复回测口径" --strategy "v3" --metric return_pct=-11.24 --changed-file "batch_backtest.py"

# 查看最近记录
python .codex/skills/quant-trading-memory/scripts/trading_memory.py list --limit 10

# 重新生成摘要
python .codex/skills/quant-trading-memory/scripts/trading_memory.py summary

# 通过桥接脚本调用 Tushare（并自动写入历史记忆）
python .codex/skills/quant-trading-memory/scripts/tushare_bridge.py --api daily --param ts_code=000001.SZ --param start_date=20240101 --param end_date=20240131 --save .memory/000001_daily.csv --log-memory

# 生成《老陈短线动量简报》（默认今天）
python .codex/skills/laochen-shortline-analyst/scripts/generate_laochen_brief.py --project-root D:/Academy/quant_trading --save .memory/laochen_brief_today.md
```

## 配置说明（config.py）

### 回测参数
- `capital`: 初始资金
- `rate`: 手续费率
- `slippage`: 滑点
- `size`: 合约乘数（A股 1 手 = 100 股）

### 策略参数
- `breakout_window`: 突破窗口
- `vol_ratio_threshold`: 放量阈值
- `ma_short` / `ma_mid`: 均线周期
- `atr_multiplier`: ATR 止损倍数

## 指标单位说明

`vnpy_ctastrategy` 的 `total_return` / `annual_return` / `max_ddpercent` 默认就是百分比口径。
例如 `12.34` 表示 `+12.34%`，不要再乘 100。
