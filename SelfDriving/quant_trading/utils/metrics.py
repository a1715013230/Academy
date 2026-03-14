"""绩效指标计算工具"""
import numpy as np
import pandas as pd


def calculate_sharpe(returns: pd.Series, risk_free_rate: float = 0.03, periods: int = 252) -> float:
    """计算夏普比率

    Args:
        returns: 日收益率序列
        risk_free_rate: 年化无风险利率
        periods: 年化交易日数
    """
    if returns.empty or returns.std() == 0:
        return 0.0
    excess = returns.mean() - risk_free_rate / periods
    return float(np.sqrt(periods) * excess / returns.std())


def calculate_max_drawdown(equity_curve: pd.Series) -> tuple[float, int]:
    """计算最大回撤及持续天数

    Returns:
        (最大回撤比例, 最大回撤持续天数)
    """
    if equity_curve.empty:
        return 0.0, 0

    peak = equity_curve.expanding().max()
    drawdown = (equity_curve - peak) / peak

    max_dd = float(drawdown.min())

    # 计算最长回撤持续期
    is_dd = drawdown < 0
    groups = (~is_dd).cumsum()
    if is_dd.any():
        max_duration = int(is_dd.groupby(groups).sum().max())
    else:
        max_duration = 0

    return abs(max_dd), max_duration


def calculate_annual_return(equity_curve: pd.Series, periods: int = 252) -> float:
    """计算年化收益率"""
    if len(equity_curve) < 2:
        return 0.0
    total_return = equity_curve.iloc[-1] / equity_curve.iloc[0] - 1
    n_years = len(equity_curve) / periods
    if n_years <= 0:
        return 0.0
    return float((1 + total_return) ** (1 / n_years) - 1)


def calculate_win_rate(trades: pd.DataFrame) -> float:
    """计算胜率，trades需包含pnl列"""
    if trades.empty or "pnl" not in trades.columns:
        return 0.0
    return float((trades["pnl"] > 0).sum() / len(trades))


def generate_report(equity_curve: pd.Series, trades: pd.DataFrame = None) -> dict:
    """生成完整绩效报告"""
    returns = equity_curve.pct_change().dropna()
    max_dd, dd_duration = calculate_max_drawdown(equity_curve)

    report = {
        "年化收益率": f"{calculate_annual_return(equity_curve):.2%}",
        "夏普比率": f"{calculate_sharpe(returns):.2f}",
        "最大回撤": f"{max_dd:.2%}",
        "最大回撤持续天数": dd_duration,
        "总收益率": f"{(equity_curve.iloc[-1] / equity_curve.iloc[0] - 1):.2%}",
    }

    if trades is not None and not trades.empty:
        report["胜率"] = f"{calculate_win_rate(trades):.2%}"
        report["交易次数"] = len(trades)

    return report
