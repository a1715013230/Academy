"""KDJ超卖抄底策略

左侧交易：在KDJ的J值极度超卖时买入

买入条件：
  J < 0 且当日非放量下跌 且距上次卖出>=冷却期

卖出条件（任一触发）：
  1. J > 90 且开始回落（超买见顶）
  2. ATR跟踪止损
"""
from vnpy.trader.object import BarData
from vnpy.trader.utility import ArrayManager
from .base_strategy import BaseStrategy
import numpy as np


class KDJOversoldStrategy(BaseStrategy):
    """KDJ超卖抄底策略"""

    author = "quant_trading"

    # === 参数 ===
    kdj_window = 9
    kdj_m1 = 3
    kdj_m2 = 3
    j_oversold = 0
    j_overbought = 90
    j_low_lookback = 20
    vol_ma_window = 20
    vol_spike = 1.5
    atr_window = 14
    atr_multiplier = 2.5
    cooldown = 10            # 卖出后冷却10个交易日
    fixed_size = 1

    # === 变量 ===
    j_value = 0.0
    k_value = 0.0
    d_value = 0.0
    vol_ratio = 0.0
    current_atr = 0.0
    trailing_stop = 0.0
    entry_price = 0.0
    prev_j = 0.0
    bars_since_exit = 999    # 距上次卖出的天数

    parameters = [
        "kdj_window", "kdj_m1", "kdj_m2",
        "j_oversold", "j_overbought", "j_low_lookback",
        "vol_ma_window", "vol_spike",
        "atr_window", "atr_multiplier", "cooldown", "fixed_size",
    ]
    variables = [
        "j_value", "k_value", "d_value",
        "vol_ratio", "current_atr", "trailing_stop", "entry_price",
        "prev_j", "bars_since_exit",
    ]

    def __init__(self, cta_engine, strategy_name, vt_symbol, setting):
        super().__init__(cta_engine, strategy_name, vt_symbol, setting)
        self.am = ArrayManager(self.kdj_window + self.j_low_lookback + 60)

    def on_init(self):
        self.write_log("KDJ超卖策略初始化")
        self.load_bar(self.kdj_window + self.j_low_lookback + 60)

    def calc_kdj(self):
        """计算KDJ指标"""
        n = self.kdj_window
        high = self.am.high
        low = self.am.low
        close = self.am.close

        calc_len = self.j_low_lookback + self.kdj_m1 + self.kdj_m2 + 10
        total_need = calc_len + n
        size = len(close)
        if size < total_need:
            return None, None, None

        start = size - calc_len
        rsv_list = []
        for i in range(start, size):
            h_max = high[i - n + 1:i + 1].max()
            l_min = low[i - n + 1:i + 1].min()
            if h_max == l_min:
                rsv_list.append(50.0)
            else:
                rsv_list.append((close[i] - l_min) / (h_max - l_min) * 100)

        rsv_arr = np.array(rsv_list)
        k_arr = np.zeros(len(rsv_arr))
        d_arr = np.zeros(len(rsv_arr))
        k_arr[0] = 50.0
        d_arr[0] = 50.0

        for i in range(1, len(rsv_arr)):
            k_arr[i] = (self.kdj_m1 - 1) / self.kdj_m1 * k_arr[i - 1] + 1 / self.kdj_m1 * rsv_arr[i]
            d_arr[i] = (self.kdj_m2 - 1) / self.kdj_m2 * d_arr[i - 1] + 1 / self.kdj_m2 * k_arr[i]

        j_arr = 3 * k_arr - 2 * d_arr
        return k_arr[-1], d_arr[-1], j_arr

    def on_bar(self, bar: BarData):
        self.cancel_all()
        self.am.update_bar(bar)
        if not self.am.inited:
            return

        # 冷却计数
        self.bars_since_exit += 1

        # --- 计算KDJ ---
        result = self.calc_kdj()
        if result[0] is None:
            return
        k_val, d_val, j_arr = result
        j_val = j_arr[-1]

        self.prev_j = self.j_value
        self.k_value = k_val
        self.d_value = d_val
        self.j_value = j_val

        # 量比
        vol_array = self.am.volume[-self.vol_ma_window - 1:-1]
        vol_ma = vol_array.mean()
        self.vol_ratio = bar.volume / vol_ma if vol_ma > 0 else 0

        # 当日是否放量下跌
        is_down = bar.close_price < bar.open_price
        is_vol_spike = self.vol_ratio >= self.vol_spike
        is_vol_down = is_down and is_vol_spike

        # ATR
        self.current_atr = self.am.atr(self.atr_window)

        # --- 开仓 ---
        if self.pos == 0:
            # J < 0 且非放量下跌 且过了冷却期
            if (j_val < self.j_oversold
                    and not is_vol_down
                    and self.bars_since_exit >= self.cooldown):
                self.buy(bar.close_price, self.fixed_size)
                self.entry_price = bar.close_price
                self.trailing_stop = bar.close_price - self.atr_multiplier * self.current_atr
                self.write_log("买入: J={:.1f}<0 @ {:.2f}".format(j_val, bar.close_price))

        # --- 持仓管理 ---
        elif self.pos > 0:
            new_stop = bar.close_price - self.atr_multiplier * self.current_atr
            self.trailing_stop = max(self.trailing_stop, new_stop)

            should_exit = False
            exit_reason = ""

            # 1. J超买回落
            if self.prev_j > self.j_overbought and j_val < self.prev_j:
                should_exit = True
                exit_reason = "J超买回落 {:.1f}->{:.1f}".format(self.prev_j, j_val)

            # 2. ATR跟踪止损
            elif bar.close_price <= self.trailing_stop:
                should_exit = True
                exit_reason = "跟踪止损 {:.2f}<={:.2f}".format(bar.close_price, self.trailing_stop)

            if should_exit:
                self.sell(bar.close_price, abs(self.pos))
                self.write_log("平仓: {}".format(exit_reason))
                self.entry_price = 0.0
                self.trailing_stop = 0.0
                self.bars_since_exit = 0  # 重置冷却

        self.put_event()
