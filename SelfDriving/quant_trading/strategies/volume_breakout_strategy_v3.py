"""小市值量价突破策略 V3

V1问题：假突破多，止损太紧
V2问题：双日创新高+量比2.0太严格，几乎不交易

V3改进：
1. 突破确认改为"前日突破+今日不跌回"（比V2的连续创新高宽松）
2. 量比保持1.5（V2的2.0过滤掉太多机会）
3. 动态ATR止损：高波动3倍，低波动2倍
"""
from vnpy.trader.object import BarData
from vnpy.trader.utility import ArrayManager
from .base_strategy import BaseStrategy


class VolumeBreakoutStrategyV3(BaseStrategy):
    """小市值量价突破策略 V3"""

    author = "quant_trading"

    # === 策略参数 ===
    breakout_window = 20
    vol_ratio_threshold = 1.5   # 保持1.5
    vol_ma_window = 20
    turnover_min = 2.0
    turnover_max = 15.0
    ma_short = 10
    ma_mid = 20
    atr_window = 14
    atr_multiplier_low = 2.0    # 低波动
    atr_multiplier_high = 3.0   # 高波动
    volatility_threshold = 0.03
    fixed_size = 1

    # === 策略变量 ===
    highest_price = 0.0
    vol_ratio = 0.0
    current_atr = 0.0
    trailing_stop = 0.0
    entry_price = 0.0
    prev_breakout = False       # 前日是否突破
    prev_close = 0.0            # 前日收盘价
    prev_highest = 0.0          # 前日的N日高点
    current_atr_mult = 2.0

    parameters = [
        "breakout_window", "vol_ratio_threshold", "vol_ma_window",
        "turnover_min", "turnover_max",
        "ma_short", "ma_mid",
        "atr_window", "atr_multiplier_low", "atr_multiplier_high",
        "volatility_threshold", "fixed_size",
    ]
    variables = [
        "highest_price", "vol_ratio", "current_atr",
        "trailing_stop", "entry_price",
        "prev_breakout", "prev_close", "prev_highest", "current_atr_mult",
    ]

    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)
        self.am = ArrayManager(max(self.breakout_window, self.ma_mid) + 50)

    def on_init(self):
        self.write_log("V3策略初始化")
        self.load_bar(max(self.breakout_window, self.ma_mid) + 50)

    def on_bar(self, bar: BarData):
        self.cancel_all()
        self.am.update_bar(bar)
        if not self.am.inited:
            return

        # --- 计算指标 ---
        high_array = self.am.high[-self.breakout_window - 1:-1]
        self.highest_price = high_array.max()

        vol_array = self.am.volume[-self.vol_ma_window - 1:-1]
        vol_ma = vol_array.mean()
        self.vol_ratio = bar.volume / vol_ma if vol_ma > 0 else 0

        turnover_ok = self.vol_ratio >= (self.turnover_min / 5.0)
        turnover_not_too_high = self.vol_ratio <= (self.turnover_max / 5.0)

        ma_s = self.am.sma(self.ma_short)
        ma_m = self.am.sma(self.ma_mid)

        self.current_atr = self.am.atr(self.atr_window)

        # 波动率
        close_array = self.am.close[-21:]
        if len(close_array) >= 2:
            returns = (close_array[1:] - close_array[:-1]) / close_array[:-1]
            volatility = returns.std()
        else:
            volatility = 0.02

        # 动态ATR倍数
        if volatility > self.volatility_threshold:
            self.current_atr_mult = self.atr_multiplier_high
        else:
            self.current_atr_mult = self.atr_multiplier_low

        # 今日是否突破
        today_breakout = bar.close_price > self.highest_price

        # --- 开仓：前日突破 + 今日不跌回前日高点 ---
        if self.pos == 0:
            volume_confirm = self.vol_ratio >= self.vol_ratio_threshold
            trend_up = ma_s > ma_m

            # V3核心：前日突破了，今日收盘仍站在前日高点之上（不跌回）
            confirm = self.prev_breakout and bar.close_price > self.prev_highest

            if (confirm and volume_confirm and trend_up and
                    turnover_ok and turnover_not_too_high):
                self.buy(bar.close_price, self.fixed_size)
                self.entry_price = bar.close_price
                self.trailing_stop = bar.close_price - self.current_atr_mult * self.current_atr
                self.write_log(
                    f"V3买入: {bar.close_price:.2f}, "
                    f"量比{self.vol_ratio:.2f}, "
                    f"ATR倍数{self.current_atr_mult:.1f}"
                )

        # --- 持仓管理 ---
        elif self.pos > 0:
            new_stop = bar.close_price - self.current_atr_mult * self.current_atr
            self.trailing_stop = max(self.trailing_stop, new_stop)

            should_exit = False
            exit_reason = ""

            if bar.close_price <= self.trailing_stop:
                should_exit = True
                exit_reason = f"跟踪止损 {bar.close_price:.2f} <= {self.trailing_stop:.2f}"
            elif ma_s < ma_m:
                should_exit = True
                exit_reason = f"均线死叉 MA{self.ma_short}<MA{self.ma_mid}"
            elif bar.close_price < ma_m and self.vol_ratio < 0.8:
                should_exit = True
                exit_reason = "缩量跌破均线"

            if should_exit:
                self.sell(bar.close_price, abs(self.pos))
                self.write_log(f"V3平仓: {exit_reason}")
                self.entry_price = 0.0
                self.trailing_stop = 0.0

        # 记录今日状态供下一日使用
        self.prev_breakout = today_breakout
        self.prev_close = bar.close_price
        self.prev_highest = self.highest_price

        self.put_event()
