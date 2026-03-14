"""策略基类 - 所有策略继承此类"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from vnpy.trader.object import BarData, TickData, OrderData, TradeData
from vnpy_ctastrategy import CtaTemplate, StopOrder


class BaseStrategy(CtaTemplate):
    """策略基类，封装vnpy的CtaTemplate"""

    author = ""

    # 参数
    parameters = []
    # 变量
    variables = []

    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)

    @abstractmethod
    def on_bar(self, bar: BarData):
        """K线回调，子类必须实现"""
        pass

    def on_init(self):
        """策略初始化"""
        self.write_log("策略初始化")
        self.load_bar(10)

    def on_start(self):
        """策略启动"""
        self.write_log("策略启动")

    def on_stop(self):
        """策略停止"""
        self.write_log("策略停止")

    def on_tick(self, tick: TickData):
        """Tick回调"""
        pass

    def on_order(self, order: OrderData):
        """委托回调"""
        pass

    def on_trade(self, trade: TradeData):
        """成交回调"""
        pass

    def on_stop_order(self, stop_order: StopOrder):
        """停止单回调"""
        pass
