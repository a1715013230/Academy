"""项目配置"""
from pathlib import Path
from typing import Optional
import os


def _load_env_var_from_dotenv(key: str, dotenv_path: Optional[Path] = None) -> str:
    """从 .env 文件读取指定环境变量（无外部依赖）。"""
    path = dotenv_path or (Path(__file__).resolve().parent / ".env")
    if not path.exists():
        return ""

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        name, value = line.split("=", 1)
        if name.strip() != key:
            continue

        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        return value

    return ""


# tushare token（优先环境变量，其次项目根目录 .env）
# Windows: set TUSHARE_TOKEN=你的token
# Linux/Mac: export TUSHARE_TOKEN=你的token
TUSHARE_TOKEN = os.environ.get("TUSHARE_TOKEN") or _load_env_var_from_dotenv("TUSHARE_TOKEN")

# 回测默认参数（小资金适配）
BACKTEST_CONFIG = {
    "capital": 100_000,         # 初始资金10万
    "rate": 0.0003,             # 手续费率（万三）
    "slippage": 0.2,            # 滑点
    "size": 100,                # 合约乘数（股票1手=100股）
    "pricetick": 0.01,          # 最小价格变动
}

# 数据配置
DATA_CONFIG = {
    "data_dir": "csv_data",
    "default_adjust": "qfq",
    "source": "tushare",        # "tushare" 或 "akshare"
}

# 小市值选股配置
PICKER_CONFIG = {
    "market_cap_min": 20.0,     # 最小市值（亿）
    "market_cap_max": 100.0,    # 最大市值（亿）
    "turnover_min": 2.0,        # 最低换手率(%)
    "turnover_max": 15.0,       # 最高换手率(%)
    "exclude_st": True,         # 排除ST
    "min_list_days": 365,       # 最少上市天数
}

# 量价突破策略参数
STRATEGY_CONFIG = {
    "breakout_window": 20,      # N日突破周期
    "vol_ratio_threshold": 1.5, # 量比阈值
    "vol_ma_window": 20,        # 成交量均线周期
    "turnover_min": 2.0,        # 最低换手率
    "turnover_max": 15.0,       # 最高换手率
    "ma_short": 10,             # 短期均线
    "ma_mid": 20,               # 中期均线
    "atr_window": 14,           # ATR周期
    "atr_multiplier": 2.0,      # ATR止损倍数
    "fixed_size": 1,            # 交易手数
}

# 风控配置（小资金更保守）
RISK_CONFIG = {
    "max_position_pct": 0.5,    # 单股最大仓位50%（小资金集中持仓）
    "max_total_position_pct": 0.8,
    "max_drawdown_pct": 0.10,   # 最大回撤止损10%（小资金承受力低）
    "single_loss_pct": 0.05,
    "daily_loss_limit": 0.03,
}
