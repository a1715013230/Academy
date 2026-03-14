"""数据下载脚本 - 支持tushare和akshare"""
from data import DataLoader
from config import DATA_CONFIG, TUSHARE_TOKEN


def main():
    source = DATA_CONFIG["source"]
    loader = DataLoader(data_dir=DATA_CONFIG["data_dir"])

    # 股票列表（回测标的：小市值/中盘成长股）
    symbols = {
        "300750": "宁德时代",
        "002475": "立讯精密",
        "300059": "东方财富",
    }

    # tushare代码格式: 000001.SZ / 600519.SH
    def to_ts_code(code):
        return f"{code}.SZ" if code.startswith(("0", "3")) else f"{code}.SH"

    for code, name in symbols.items():
        print(f"正在下载 {name}({code})... [数据源: {source}]")
        try:
            if source == "tushare":
                df = loader.fetch_from_tushare(
                    symbol=to_ts_code(code),
                    start_date="20200101",
                    end_date="20231231",
                    token=TUSHARE_TOKEN,
                )
            else:
                df = loader.fetch_from_akshare(
                    symbol=code,
                    start_date="20200101",
                    end_date="20231231",
                )
            loader.save_csv(df, f"{code}.csv")
            print(f"  {name}: {len(df)} 条数据")
        except Exception as e:
            print(f"  下载失败: {e}")


if __name__ == "__main__":
    main()
