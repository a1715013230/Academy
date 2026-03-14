"""风控管理模块"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class RiskConfig:
    """风控参数配置"""
    max_position_pct: float = 0.3       # 单只股票最大仓位占比
    max_total_position_pct: float = 0.8  # 总仓位上限
    max_drawdown_pct: float = 0.15       # 最大回撤止损线
    single_loss_pct: float = 0.05        # 单笔止损比例
    daily_loss_limit: float = 0.03       # 日内最大亏损比例


class RiskManager:
    """风控管理器"""

    def __init__(self, config: Optional[RiskConfig] = None):
        self.config = config or RiskConfig()
        self.peak_capital = 0.0
        self.daily_pnl = 0.0

    def check_position_limit(self, current_value: float, total_capital: float) -> bool:
        """检查单只股票仓位是否超限"""
        if total_capital <= 0:
            return False
        return (current_value / total_capital) <= self.config.max_position_pct

    def check_total_position(self, total_position_value: float, total_capital: float) -> bool:
        """检查总仓位是否超限"""
        if total_capital <= 0:
            return False
        return (total_position_value / total_capital) <= self.config.max_total_position_pct

    def check_drawdown(self, current_capital: float) -> bool:
        """检查是否触发最大回撤止损"""
        self.peak_capital = max(self.peak_capital, current_capital)
        if self.peak_capital <= 0:
            return True
        drawdown = (self.peak_capital - current_capital) / self.peak_capital
        return drawdown < self.config.max_drawdown_pct

    def check_single_loss(self, entry_price: float, current_price: float, direction: int) -> bool:
        """检查单笔是否触发止损

        Args:
            direction: 1多头 / -1空头
        """
        if entry_price <= 0:
            return True
        pnl_pct = direction * (current_price - entry_price) / entry_price
        return pnl_pct > -self.config.single_loss_pct

    def check_daily_loss(self, daily_pnl: float, total_capital: float) -> bool:
        """检查日内亏损是否超限"""
        if total_capital <= 0:
            return False
        return abs(daily_pnl) / total_capital < self.config.daily_loss_limit

    def can_trade(
        self,
        position_value: float,
        total_position_value: float,
        current_capital: float,
        daily_pnl: float,
    ) -> tuple[bool, str]:
        """综合风控检查，返回(是否允许交易, 原因)"""
        if not self.check_position_limit(position_value, current_capital):
            return False, "单股仓位超限"
        if not self.check_total_position(total_position_value, current_capital):
            return False, "总仓位超限"
        if not self.check_drawdown(current_capital):
            return False, "触发最大回撤止损"
        if not self.check_daily_loss(daily_pnl, current_capital):
            return False, "日内亏损超限"
        return True, "通过"
