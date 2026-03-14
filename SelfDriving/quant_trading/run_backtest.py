"""回测入口脚本 - 小市值量价突破策略

使用流程：
1. 先运行 pick_stocks.py 筛选股票池
2. 再运行本脚本对选中的股票逐一回测
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from strategies.volume_breakout_strategy import VolumeBreakoutStrategy
from backtest import BacktestEngine
from config import BACKTEST_CONFIG, STRATEGY_CONFIG


def main():
    # 回测标的（替换为 pick_stocks.py 筛选出的股票）
    symbols = [
        ("300750.SZSE", "宁德时代"),
        ("002475.SZSE", "立讯精密"),
        ("300059.SZSE", "东方财富"),
    ]

    for vt_symbol, name in symbols:
        print(f"\n{'='*50}")
        print(f"回测: {name} ({vt_symbol})")
        print(f"{'='*50}")

        engine = BacktestEngine()
        engine.setup(
            vt_symbol=vt_symbol,
            interval="1d",
            start="20210101",
            end="20231231",
            **BACKTEST_CONFIG,
        )

        engine.run(VolumeBreakoutStrategy, STRATEGY_CONFIG)

        stats = engine.get_statistics()
        if stats:
            print(f"\n  总收益: {stats.get('total_return', 'N/A')}%")
            print(f"  年化收益: {stats.get('annual_return', 'N/A')}%")
            print(f"  夏普比率: {stats.get('sharpe_ratio', 'N/A')}")
            print(f"  最大回撤: {stats.get('max_ddpercent', 'N/A')}%")
            print(f"  总交易次数: {stats.get('total_trade_count', 'N/A')}")
            print(f"  胜率: {stats.get('winning_rate', 'N/A')}")


if __name__ == "__main__":
    main()
