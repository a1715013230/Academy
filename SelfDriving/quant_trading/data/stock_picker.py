"""小市值选股模块 - 通过tushare筛选符合条件的小市值股票

筛选条件：
1. 总市值在指定范围内（默认20亿-100亿）
2. 换手率在合理区间
3. 排除ST、*ST、停牌股
4. 排除上市不满1年的次新股
"""
import os
from datetime import datetime, timedelta

import pandas as pd


class StockPicker:
    """小市值股票筛选器"""

    def __init__(self, token: str = ""):
        import tushare as ts
        tok = token or os.environ.get("TUSHARE_TOKEN", "")
        if not tok:
            raise ValueError("请设置tushare token")
        ts.set_token(tok)
        self.pro = ts.pro_api()

    def get_stock_pool(
        self,
        trade_date: str,
        market_cap_min: float = 20.0,
        market_cap_max: float = 100.0,
        turnover_min: float = 2.0,
        turnover_max: float = 15.0,
        exclude_st: bool = True,
        min_list_days: int = 365,
    ) -> pd.DataFrame:
        """获取某日符合条件的小市值股票池

        Args:
            trade_date: 交易日 "20231201"
            market_cap_min: 最小总市值（亿元）
            market_cap_max: 最大总市值（亿元）
            turnover_min: 最低换手率(%)
            turnover_max: 最高换手率(%)
            exclude_st: 是否排除ST
            min_list_days: 最少上市天数

        Returns:
            筛选后的DataFrame，包含 ts_code, name, total_mv, turnover_rate 等
        """
        # 获取每日指标（市值、换手率、PE等）
        df = self.pro.daily_basic(
            trade_date=trade_date,
            fields="ts_code,close,turnover_rate,total_mv,pe,pb,circ_mv"
        )
        if df.empty:
            print(f"  {trade_date} 无数据，可能非交易日")
            return pd.DataFrame()

        # 总市值单位：万元 -> 亿元
        df["total_mv_yi"] = df["total_mv"] / 10000

        # 市值筛选
        df = df[
            (df["total_mv_yi"] >= market_cap_min)
            & (df["total_mv_yi"] <= market_cap_max)
        ]

        # 换手率筛选
        df = df[
            (df["turnover_rate"] >= turnover_min)
            & (df["turnover_rate"] <= turnover_max)
        ]

        # 排除ST
        if exclude_st:
            stock_info = self.pro.stock_basic(
                fields="ts_code,name,list_date"
            )
            st_codes = stock_info[
                stock_info["name"].str.contains("ST", na=False)
            ]["ts_code"].tolist()
            df = df[~df["ts_code"].isin(st_codes)]

            # 排除次新股
            if min_list_days > 0:
                cutoff = (
                    datetime.strptime(trade_date, "%Y%m%d") - timedelta(days=min_list_days)
                ).strftime("%Y%m%d")
                old_enough = stock_info[stock_info["list_date"] <= cutoff]["ts_code"]
                df = df[df["ts_code"].isin(old_enough)]

            # 合并名称
            df = df.merge(
                stock_info[["ts_code", "name"]], on="ts_code", how="left"
            )

        # 按市值从小到大排序
        df.sort_values("total_mv_yi", inplace=True)
        df.reset_index(drop=True, inplace=True)

        return df

    def print_pool(self, df: pd.DataFrame, top_n: int = 20):
        """打印股票池"""
        if df.empty:
            print("股票池为空")
            return
        show = df.head(top_n)
        print(f"\n===== 小市值股票池 (共{len(df)}只，显示前{top_n}) =====")
        for _, row in show.iterrows():
            name = row.get("name", "")
            print(
                f"  {row['ts_code']}  {name:<6s}  "
                f"市值{row['total_mv_yi']:.1f}亿  "
                f"换手{row['turnover_rate']:.1f}%  "
                f"PE{row.get('pe', 0):.1f}"
            )
