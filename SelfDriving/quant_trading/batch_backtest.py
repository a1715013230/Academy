#!/usr/bin/env python3
"""
批量回测脚本
用法: python batch_backtest.py [v1|v3|kdj]

修正：
1) 去掉前视偏差：价格过滤使用回测起始日附近价格，而不是全样本均价。
2) 统一收益单位：直接使用 vnpy 返回的百分比字段，不再二次 *100。
"""
import os
import sys
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))

from backtest.engine import BacktestEngine

# 指定必测股票（不受价格过滤）
MUST_TEST = [
    ("600570.SH", "恒生电子"),
    ("300760.SZ", "迈瑞医疗"),
    ("002223.SZ", "鱼跃医疗"),
]

# 小盘股池
SMALL_CAP_STOCKS = [
    ("920870.BJ", "恒进感应"), ("300449.SZ", "汉邦高科"), ("300640.SZ", "德艺文创"),
    ("300823.SZ", "建科智能"), ("002205.SZ", "国统股份"), ("688655.SH", "迅捷兴"),
    ("002719.SZ", "麦趣尔"),   ("002890.SZ", "弘宇股份"), ("300845.SZ", "捷安高科"),
    ("300106.SZ", "西部牧业"), ("600697.SH", "欧亚集团"), ("300931.SZ", "通用电梯"),
    ("301300.SZ", "远翔新材"), ("002856.SZ", "美芝股份"), ("003003.SZ", "天元股份"),
    ("003017.SZ", "大洋生物"), ("301001.SZ", "凯淳股份"), ("688616.SH", "西力科技"),
    ("002295.SZ", "精艺股份"), ("002316.SZ", "亚联发展"), ("301198.SZ", "喜悦智行"),
    ("688501.SH", "青达环保"), ("603320.SH", "迪贝电气"), ("603860.SH", "中公高科"),
    ("605069.SH", "正和生态"), ("001231.SZ", "农心科技"), ("001259.SZ", "利仁科技"),
    ("000889.SZ", "中嘉博创"), ("300971.SZ", "博亚精工"), ("002828.SZ", "贝肯能源"),
    ("000985.SZ", "大庆华科"), ("920271.BJ", "邦德股份"), ("301156.SZ", "美农生物"),
    ("605155.SH", "西大门"),   ("000632.SZ", "三木集团"), ("603161.SH", "科华控股"),
    ("920533.BJ", "骏创科技"), ("301075.SZ", "多瑞医药"), ("003023.SZ", "彩虹集团"),
    ("002591.SZ", "恒大高新"), ("603045.SH", "福达合金"), ("300807.SZ", "天迈科技"),
    ("002921.SZ", "联诚精密"), ("300984.SZ", "金沃股份"), ("301231.SZ", "荣信文化"),
    ("001210.SZ", "金房能源"), ("688517.SH", "金冠电气"), ("000856.SZ", "冀东装备"),
    ("000702.SZ", "正虹科技"), ("300935.SZ", "盈建科"),
]

PRICE_MIN = 10.0
PRICE_MAX = 35.0
BACKTEST_START = "20250101"
BACKTEST_END = "20260211"


def get_strategy(version):
    if version == "v1":
        from strategies.volume_breakout_strategy import VolumeBreakoutStrategy
        return VolumeBreakoutStrategy, "v1"
    elif version == "v3":
        from strategies.volume_breakout_strategy_v3 import VolumeBreakoutStrategyV3
        return VolumeBreakoutStrategyV3, "v3"
    elif version == "kdj":
        from strategies.kdj_oversold_strategy import KDJOversoldStrategy
        return KDJOversoldStrategy, "kdj"
    else:
        print("Unknown version: {}, use v1/v3/kdj".format(version))
        sys.exit(1)


def get_start_price(csv_path, backtest_start):
    """使用回测起始日附近价格，避免用全样本均价造成前视偏差。"""
    try:
        df = pd.read_csv(csv_path, encoding="utf-8-sig", parse_dates=["datetime"])
    except Exception:
        return None

    if len(df) == 0 or "close" not in df.columns:
        return None

    start_ts = pd.Timestamp(backtest_start)
    df = df[df["datetime"] >= start_ts].sort_values("datetime")
    if len(df) == 0:
        return None

    return float(df["close"].iloc[0])


def backtest_one(ts_code, name, strategy_class):
    """回测单只股票，返回结果dict或None"""
    code = ts_code.split(".")[0]
    csv_path = os.path.join("csv_data", "{}_2025_2026.csv".format(code))

    if not os.path.exists(csv_path):
        return None

    engine = BacktestEngine()
    engine.setup(
        vt_symbol=ts_code,
        start=BACKTEST_START,
        end=BACKTEST_END,
        capital=100_000,
        rate=0.0003,
        slippage=0.2,
        csv_dir="csv_data"
    )
    stats = engine.run(strategy_class)

    # vnpy 字段默认就是百分比口径（例如 total_return=12.34 表示 +12.34%）
    if stats is not None and isinstance(stats, dict):
        return {
            "stock": name,
            "code": code,
            "return_pct": round(float(stats.get("total_return", 0)), 2),
            "annual_pct": round(float(stats.get("annual_return", 0)), 2),
            "sharpe": round(float(stats.get("sharpe_ratio", 0)), 2),
            "max_dd_pct": round(float(stats.get("max_ddpercent", 0)), 2),
            "trades": int(stats.get("total_trade_count", 0)),
        }
    return None


def run(version="v3"):
    strategy_class, tag = get_strategy(version)
    output_file = "results_{}_nofwd.csv".format(tag)

    # 筛选10-35元区间（使用回测起始日价格，无前视）
    filtered = []
    must_codes = set(c.split(".")[0] for c, _ in MUST_TEST)

    for ts_code, name in SMALL_CAP_STOCKS:
        code = ts_code.split(".")[0]
        if code in must_codes:
            continue

        csv_path = os.path.join("csv_data", "{}_2025_2026.csv".format(code))
        start_price = get_start_price(csv_path, BACKTEST_START)
        if start_price is not None and PRICE_MIN <= start_price <= PRICE_MAX:
            filtered.append((ts_code, name, start_price))

    # 加上必测股票
    for ts_code, name in MUST_TEST:
        code = ts_code.split(".")[0]
        csv_path = os.path.join("csv_data", "{}_2025_2026.csv".format(code))
        start_price = get_start_price(csv_path, BACKTEST_START)
        filtered.append((ts_code, name, start_price if start_price is not None else 0.0))

    print("Strategy: {} ({})".format(strategy_class.__name__, tag))
    print("Price filter: {}-{} yuan at backtest start + 3 specified stocks".format(PRICE_MIN, PRICE_MAX))
    print("Stocks after filter: {}".format(len(filtered)))
    print("=" * 70)

    results = []
    for ts_code, name, start_price in filtered:
        try:
            r = backtest_one(ts_code, name, strategy_class)
            if r:
                r["start_price"] = round(float(start_price), 2)
                results.append(r)
                t = "OK" if r["return_pct"] > 0 else "NG"
                print("  {} {:10} | start {:6.2f} | ret {:7.2f}% | sharpe {:6.2f} | trades {:2d}".format(
                    t, name, start_price, r["return_pct"], r["sharpe"], r["trades"]))
            else:
                print("  NG {:10} | no stats".format(name))
        except Exception as e:
            print("  NG {:10} | {}".format(name, str(e)[:60]))

    if not results:
        print("No results")
        return

    df = pd.DataFrame(results)

    # 汇总
    win = len(df[df["return_pct"] > 0])
    total = len(df)
    print("\n" + "=" * 70)
    print("Avg return:    {:8.2f}%".format(df["return_pct"].mean()))
    print("Avg Sharpe:    {:8.2f}".format(df["sharpe"].mean()))
    print("Avg max DD:    {:8.2f}%".format(df["max_dd_pct"].mean()))
    print("Win rate:      {}/{} ({:.1f}%)".format(win, total, win / total * 100))
    print("Total trades:  {}".format(df["trades"].sum()))

    df.to_csv(output_file, index=False, encoding="utf-8-sig")
    print("\nSaved: {}".format(output_file))


if __name__ == "__main__":
    ver = sys.argv[1] if len(sys.argv) > 1 else "v3"
    run(ver)
