"""数据加载模块 - 支持从多种数据源获取股票数据"""
import os
from datetime import datetime
from typing import List, Optional

import pandas as pd


class DataLoader:
    """股票数据加载器

    支持:
    - 本地CSV文件
    - tushare接口
    - akshare接口
    """

    def __init__(self, data_dir: str = "csv_data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)

    def load_csv(self, filepath: str) -> pd.DataFrame:
        """从CSV加载数据"""
        df = pd.read_csv(filepath, parse_dates=["datetime"])
        df.set_index("datetime", inplace=True)
        return df

    def fetch_from_akshare(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """通过akshare获取A股日线数据

        Args:
            symbol: 股票代码，如 "000001"
            start_date: 开始日期 "20200101"
            end_date: 结束日期 "20231231"
            adjust: 复权类型 qfq前复权 / hfq后复权 / 空字符串不复权
        """
        import akshare as ak

        df = ak.stock_zh_a_hist(
            symbol=symbol,
            period="daily",
            start_date=start_date,
            end_date=end_date,
            adjust=adjust,
        )
        # 统一列名
        df.rename(columns={
            "日期": "datetime",
            "开盘": "open",
            "收盘": "close",
            "最高": "high",
            "最低": "low",
            "成交量": "volume",
            "成交额": "turnover",
        }, inplace=True)
        df["datetime"] = pd.to_datetime(df["datetime"])
        df.set_index("datetime", inplace=True)
        return df

    def fetch_from_tushare(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        token: str = "",
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """通过tushare获取A股日线数据

        Args:
            symbol: 股票代码，如 "000001.SZ" 或 "600519.SH"
            start_date: 开始日期 "20200101"
            end_date: 结束日期 "20231231"
            token: tushare token，不传则从环境变量TUSHARE_TOKEN读取
            adjust: 复权类型 qfq前复权 / hfq后复权 / 空字符串不复权
        """
        import tushare as ts

        tok = token or os.environ.get("TUSHARE_TOKEN", "")
        if not tok:
            raise ValueError("请设置tushare token：传入参数或设置环境变量TUSHARE_TOKEN")
        ts.set_token(tok)
        pro = ts.pro_api()

        # 获取未复权行情
        df = pro.daily(ts_code=symbol, start_date=start_date, end_date=end_date)

        if df.empty:
            raise ValueError(f"未获取到数据: {symbol}")

        # 获取复权因子
        if adjust:
            adj = pro.adj_factor(ts_code=symbol, start_date=start_date, end_date=end_date)
            df = df.merge(adj[["trade_date", "adj_factor"]], on="trade_date", how="left")

            if adjust == "qfq":
                latest_factor = df["adj_factor"].iloc[0]
                for col in ["open", "high", "low", "close"]:
                    df[col] = df[col] * df["adj_factor"] / latest_factor
            elif adjust == "hfq":
                for col in ["open", "high", "low", "close"]:
                    df[col] = df[col] * df["adj_factor"]

            df.drop(columns=["adj_factor"], inplace=True)

        # 统一列名和格式
        df.rename(columns={
            "trade_date": "datetime",
            "vol": "volume",
            "amount": "turnover",
        }, inplace=True)
        df["datetime"] = pd.to_datetime(df["datetime"])
        df.sort_values("datetime", inplace=True)
        df.set_index("datetime", inplace=True)

        # 只保留需要的列
        keep_cols = ["open", "high", "low", "close", "volume", "turnover"]
        df = df[[c for c in keep_cols if c in df.columns]]
        return df

    def fetch_daily_basic(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        token: str = "",
    ) -> pd.DataFrame:
        """通过tushare获取每日指标（换手率、市值等）

        Args:
            symbol: 股票代码 "000001.SZ"
            start_date: 开始日期
            end_date: 结束日期
        """
        import tushare as ts

        tok = token or os.environ.get("TUSHARE_TOKEN", "")
        if not tok:
            raise ValueError("请设置tushare token")
        ts.set_token(tok)
        pro = ts.pro_api()

        df = pro.daily_basic(
            ts_code=symbol,
            start_date=start_date,
            end_date=end_date,
            fields="trade_date,turnover_rate,total_mv,circ_mv,pe,pb"
        )
        if df.empty:
            return df

        df.rename(columns={"trade_date": "datetime"}, inplace=True)
        df["datetime"] = pd.to_datetime(df["datetime"])
        df.sort_values("datetime", inplace=True)
        df.set_index("datetime", inplace=True)
        return df

    def fetch_with_turnover(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        token: str = "",
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """获取行情+换手率合并数据，用于回测"""
        price_df = self.fetch_from_tushare(
            symbol=symbol, start_date=start_date,
            end_date=end_date, token=token, adjust=adjust,
        )
        basic_df = self.fetch_daily_basic(
            symbol=symbol, start_date=start_date,
            end_date=end_date, token=token,
        )
        if not basic_df.empty:
            price_df = price_df.join(basic_df[["turnover_rate", "total_mv"]], how="left")
        return price_df

    def save_csv(self, df: pd.DataFrame, filename: str):
        """保存数据到CSV"""
        filepath = os.path.join(self.data_dir, filename)
        df.to_csv(filepath)
        print(f"数据已保存: {filepath}")

    def to_vnpy_bars(self, df: pd.DataFrame, symbol: str, exchange: str) -> list:
        """将DataFrame转换为vnpy的BarData列表，用于回测"""
        from vnpy.trader.object import BarData
        from vnpy.trader.constant import Exchange, Interval

        exchange_map = {
            "SSE": Exchange.SSE,
            "SZSE": Exchange.SZSE,
        }
        bars = []
        for dt, row in df.iterrows():
            bar = BarData(
                symbol=symbol,
                exchange=exchange_map.get(exchange, Exchange.SSE),
                datetime=dt,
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
