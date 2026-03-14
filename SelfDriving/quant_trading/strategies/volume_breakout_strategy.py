"""小市值量价突破策略 - 右侧交易

适合小资金账户，专注小市值股票的量价突破机会。

入场条件（全部满足）：
1. 价格突破N日最高价（右侧确认趋势启动）
2. 突破当日成交量 > N日均量 * 量比阈值（放量确认）
3. 量比在合理区间（量比近似过滤，非真实换手率）
4. 短期均线 > 中期均线（趋势向上）

出场条件（任一触发）：
1. ATR跟踪止损（保护利润）
2. 短期均线跌破中期均线（趋势破坏）
3. 缩量跌破中期均线（量价背离）
"""
from vnpy.trader.object import BarData
from vnpy.trader.utility import ArrayManager
from .base_strategy import BaseStrategy


class VolumeBreakoutStrategy(BaseStrategy):
    """小市值量价突破策略"""

    author = "quant_trading"

    # === 策略参数 ===
    breakout_window = 20        # 突破回看周期（N日新高）
    vol_ratio_threshold = 1.5   # 量比阈值（当日量 / N日均量）
    vol_ma_window = 20          # 成交量均线周期
    turnover_min = 2.0          # 最低换手率(%)，小市值股低于此值流动性不足
    turnover_max = 15.0         # 最高换手率(%)，过高可能是短期炒作
    ma_short = 10               # 短期均线
    ma_mid = 20                 # 中期均线
    atr_window = 14             # ATR周期
    atr_multiplier = 2.0        # ATR止损倍数
    fixed_size = 1              # 交易手数（小资金建议1手）

    # === 策略变量 ===
    highest_price = 0.0
    vol_ratio = 0.0
    current_atr = 0.0
    trailing_stop = 0.0
    entry_price = 0.0

    parameters = [
        "breakout_window", "vol_ratio_threshold", "vol_ma_window",
        "turnover_min", "turnover_max",
        "ma_short", "ma_mid",
        "atr_window", "atr_multiplier", "fixed_size",
    ]
    variables = [
        "highest_price", "vol_ratio", "current_atr",
        "trailing_stop", "entry_price",
    ]

    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)
        self.am = ArrayManager(max(self.breakout_window, self.ma_mid) + 50)

    def on_init(self):
        self.write_log("小市值量价突破策略初始化")
        self.load_bar(max(self.breakout_window, self.ma_mid) + 50)

    def on_bar(self, bar: BarData):
        self.cancel_all()
        self.am.update_bar(bar)
        if not self.am.inited:
            return

        # --- 计算指标 ---
        # N日最高价（不含当日）
        high_array = self.am.high[-self.breakout_window - 1:-1]
        self.highest_price = high_array.max()

        # 量比
        vol_array = self.am.volume[-self.vol_ma_window - 1:-1]
        vol_ma = vol_array.mean()
        self.vol_ratio = bar.volume / vol_ma if vol_ma > 0 else 0

        # 换手率：用当日成交量相对近期均量的比例来近似判断
        # 实际换手率需要流通股本数据，这里用量比间接过滤
        # turnover_ok 在选股阶段由 stock_picker 保证
        turnover_ok = self.vol_ratio >= (self.turnover_min / 5.0)  # 近似过滤
        turnover_not_too_high = self.vol_ratio <= (self.turnover_max / 5.0)

        # 均线
        ma_s = self.am.sma(self.ma_short)
        ma_m = self.am.sma(self.ma_mid)

        # ATR
        self.current_atr = self.am.atr(self.atr_window)

        # --- 开仓 ---
        if self.pos == 0:
            breakout = bar.close_price > self.highest_price
            volume_confirm = self.vol_ratio >= self.vol_ratio_threshold
            trend_up = ma_s > ma_m

            if breakout and volume_confirm and trend_up and turnover_ok and turnover_not_too_high:
                self.buy(bar.close_price, self.fixed_size)
                self.entry_price = bar.close_price
                self.trailing_stop = bar.close_price - self.atr_multiplier * self.current_atr
                self.write_log(
                    f"突破买入: {bar.close_price:.2f} > "
                    f"N日高{self.highest_price:.2f}, "
                    f"量比{self.vol_ratio:.2f}"
                )

        # --- 持仓管理 ---
        elif self.pos > 0:
            # 更新跟踪止损（只上移不下移）
            new_stop = bar.close_price - self.atr_multiplier * self.current_atr
            self.trailing_stop = max(self.trailing_stop, new_stop)

            should_exit = False
            exit_reason = ""

            # 1. ATR跟踪止损
            if bar.close_price <= self.trailing_stop:
                should_exit = True
                exit_reason = f"跟踪止损 {bar.close_price:.2f} <= {self.trailing_stop:.2f}"

            # 2. 均线死叉
            elif ma_s < ma_m:
                should_exit = True
                exit_reason = f"均线死叉 MA{self.ma_short}<MA{self.ma_mid}"

            # 3. 缩量跌破中期均线
            elif bar.close_price < ma_m and self.vol_ratio < 0.8:
                should_exit = True
                exit_reason = "缩量跌破均线"

            if should_exit:
                self.sell(bar.close_price, abs(self.pos))
                self.write_log(f"平仓: {exit_reason}")
                self.entry_price = 0.0
                self.trailing_stop = 0.0

        self.put_event()
