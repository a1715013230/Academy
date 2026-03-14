"""双均线策略 - 示例策略"""
from vnpy.trader.object import BarData
from vnpy_ctastrategy import StopOrder
from .base_strategy import BaseStrategy


class DualMaStrategy(BaseStrategy):
    """双均线交叉策略

    当短期均线上穿长期均线时买入，下穿时卖出。
    """

    author = "quant_trading"

    # 策略参数
    fast_window = 10
    slow_window = 30
    fixed_size = 1

    # 策略变量
    fast_ma = 0.0
    slow_ma = 0.0

    parameters = ["fast_window", "slow_window", "fixed_size"]
    variables = ["fast_ma", "slow_ma"]

    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)

        self.bg = None
        self.am = None

    def on_init(self):
        self.write_log("策略初始化")
        self.load_bar(self.slow_window + 10)

    def on_bar(self, bar: BarData):
        """K线回调 - 核心策略逻辑"""
        # 撤销之前未成交的委托
        self.cancel_all()

        # 使用ArrayManager计算指标
        if not self.am:
            from vnpy.trader.utility import ArrayManager
            self.am = ArrayManager(self.slow_window + 10)

        self.am.update_bar(bar)
        if not self.am.inited:
            return

        # 计算双均线
        self.fast_ma = self.am.sma(self.fast_window)
        self.slow_ma = self.am.sma(self.slow_window)

        # 交叉判断
        cross_over = (
            self.am.sma(self.fast_window, array=True)[-1] > self.am.sma(self.slow_window, array=True)[-1]
            and self.am.sma(self.fast_window, array=True)[-2] <= self.am.sma(self.slow_window, array=True)[-2]
        )
        cross_below = (
            self.am.sma(self.fast_window, array=True)[-1] < self.am.sma(self.slow_window, array=True)[-1]
            and self.am.sma(self.fast_window, array=True)[-2] >= self.am.sma(self.slow_window, array=True)[-2]
        )

        if cross_over:
            if self.pos == 0:
                self.buy(bar.close_price, self.fixed_size)
            elif self.pos < 0:
                self.cover(bar.close_price, abs(self.pos))
                self.buy(bar.close_price, self.fixed_size)

        elif cross_below:
            if self.pos == 0:
                self.short(bar.close_price, self.fixed_size)
            elif self.pos > 0:
                self.sell(bar.close_price, abs(self.pos))
                self.short(bar.close_price, self.fixed_size)

        self.put_event()
