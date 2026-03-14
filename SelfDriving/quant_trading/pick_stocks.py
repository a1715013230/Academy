"""选股脚本 - 筛选小市值股票池"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from data.stock_picker import StockPicker
from config import TUSHARE_TOKEN, PICKER_CONFIG


def main():
    picker = StockPicker(token=TUSHARE_TOKEN)

    # 筛选日期（改成你想看的交易日）
    trade_date = "20231229"

    print(f"正在筛选 {trade_date} 的小市值股票池...")
    print(f"条件: 市值{PICKER_CONFIG['market_cap_min']}-{PICKER_CONFIG['market_cap_max']}亿, "
          f"换手率{PICKER_CONFIG['turnover_min']}-{PICKER_CONFIG['turnover_max']}%")

    df = picker.get_stock_pool(trade_date=trade_date, **PICKER_CONFIG)

    if df.empty:
        print("未筛选到符合条件的股票，请检查日期是否为交易日")
        return

    picker.print_pool(df, top_n=30)

    # 保存到CSV
    os.makedirs("csv_data", exist_ok=True)
    df.to_csv(f"csv_data/stock_pool_{trade_date}.csv", index=False)
    print(f"\n股票池已保存: csv_data/stock_pool_{trade_date}.csv")


if __name__ == "__main__":
    main()
