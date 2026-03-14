"""回测引擎 - 封装vnpy回测功能，支持从CSV直接加载数据"""
import os
from datetime import datetime
from typing import Dict, Any, Type

import pandas as pd
from vnpy_ctastrategy.backtesting import BacktestingEngine as VnpyBacktestEngine
from vnpy.trader.constant import Interval, Exchange
from vnpy.trader.object import BarData


BJ_EXCHANGE_ENUM = getattr(Exchange, "BJSE", getattr(Exchange, "BSE", Exchange.SSE))
BJ_EXCHANGE_CODE = "BJSE" if hasattr(Exchange, "BJSE") else "BSE"


class BacktestEngine:
    """回测引擎，简化vnpy回测流程"""

    def __init__(self):
        self.engine = VnpyBacktestEngine()
        self.result = None
        self.csv_dir = ""

    def setup(
        self,
        vt_symbol: str,
        interval: str = "1d",
        start: str = "20200101",
        end: str = "20231231",
        rate: float = 0.0003,
        slippage: float = 0.2,
        size: int = 100,
        pricetick: float = 0.01,
        capital: float = 1_000_000,
        csv_dir: str = "csv_data",
    ):
        """配置回测参数"""
        self.csv_dir = csv_dir

        # Convert exchange codes to vnpy format
        exchange_convert = {
            "SZ": "SZSE",
            "SH": "SSE",
            "BJ": BJ_EXCHANGE_CODE,  # 北交所
        }

        if "." in vt_symbol:
            symbol, exchange = vt_symbol.split(".")
            exchange = exchange_convert.get(exchange, exchange)
            vt_symbol = f"{symbol}.{exchange}"

        interval_map = {
            "1m": Interval.MINUTE,
            "1h": Interval.HOUR,
            "1d": Interval.DAILY,
        }

        self.engine.set_parameters(
            vt_symbol=vt_symbol,
            interval=interval_map.get(interval, Interval.DAILY),
            start=datetime.strptime(start, "%Y%m%d"),
            end=datetime.strptime(end, "%Y%m%d"),
            rate=rate,
            slippage=slippage,
            size=size,
            pricetick=pricetick,
            capital=capital,
        )

    def _load_csv_data(self) -> list:
        """从CSV文件加载数据，转换为vnpy BarData列表"""
        vt_symbol = self.engine.vt_symbol
        symbol, exchange_str = vt_symbol.split(".")

        exchange_map = {
            "SSE": Exchange.SSE,
            "SZSE": Exchange.SZSE,
            "BJSE": BJ_EXCHANGE_ENUM,
            "BSE": BJ_EXCHANGE_ENUM,
            # 兼容旧写法
            "SH": Exchange.SSE,
            "SZ": Exchange.SZSE,
            "BJ": BJ_EXCHANGE_ENUM,
        }
        exchange = exchange_map.get(exchange_str, Exchange.SSE)

        # Try to find CSV file with different naming patterns
        csv_path = os.path.join(self.csv_dir, f"{symbol}_2025_2026.csv")
        if not os.path.exists(csv_path):
            csv_path = os.path.join(self.csv_dir, f"{symbol}.csv")
        if not os.path.exists(csv_path):
            raise FileNotFoundError(f"数据文件不存在: {csv_path}")

        df = pd.read_csv(csv_path, parse_dates=["datetime"])
        df = df[(df["datetime"] >= pd.Timestamp(self.engine.start))
                & (df["datetime"] <= pd.Timestamp(self.engine.end))]
        df.sort_values("datetime", inplace=True)

        bars = []
        for _, row in df.iterrows():
            bar = BarData(
                symbol=symbol,
                exchange=exchange,
                datetime=row["datetime"].to_pydatetime().replace(tzinfo=None),
                interval=Interval.DAILY,
                open_price=float(row["open"]),
                high_price=float(row["high"]),
                low_price=float(row["low"]),
                close_price=float(row["close"]),
                volume=float(row["volume"]),
                turnover=float(row.get("turnover", 0)),
                gateway_name="BACKTEST",
            )
            bars.append(bar)
        return bars

    def run(self, strategy_class: Type, setting: Dict[str, Any] = None):
        """运行回测（从CSV加载数据，绕过vnpy数据库）"""
        setting = setting or {}
        self.engine.add_strategy(strategy_class, setting)

        # 直接从CSV加载数据，注入到引擎中
        bars = self._load_csv_data()
        self.engine.history_data = bars
        print(f"  从CSV加载 {len(bars)} 条K线数据")

        self.engine.run_backtesting()
        self.result = self.engine.calculate_result()

        # 获取统计数据
        try:
            stats = self.engine.calculate_statistics()
            if isinstance(stats, dict):
                return stats
            else:
                # 如果返回的不是字典，尝试转换
                return dict(stats) if stats is not None else None
        except Exception as e:
            print(f"  Warning: Failed to get statistics: {e}")
            return None

    def get_statistics(self) -> Dict[str, Any]:
        """获取回测统计指标"""
        if self.result is None:
            raise RuntimeError("请先运行回测")
        return self.engine.calculate_statistics()

    def show_chart(self):
        """显示回测结果图表"""
        if self.result is None:
            raise RuntimeError("请先运行回测")
        self.engine.show_chart()

    def run_optimization(
        self,
        strategy_class: Type,
        setting: Dict[str, Any],
        target_name: str = "sharpe_ratio",
    ):
        """参数优化

        Args:
            strategy_class: 策略类
            setting: 参数范围字典，如 {"fast_window": range(5, 20, 5)}
            target_name: 优化目标指标
        """
        self.engine.add_strategy(strategy_class, {})
        return self.engine.run_optimization(
            strategy_class, setting, target_name=target_name
        )
