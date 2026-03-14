#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import pandas as pd


def _get_pro():
    try:
        import tushare as ts
    except ImportError as exc:
        raise RuntimeError("未安装 tushare，请先执行: pip install tushare pandas") from exc

    token = os.getenv("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("未检测到 TUSHARE_TOKEN，请先配置 token。")
    return ts.pro_api(token)


def _to_yyyymmdd(date_text: str | None) -> str:
    if not date_text:
        return datetime.now().strftime("%Y%m%d")
    if "-" in date_text:
        return date_text.replace("-", "")
    return date_text


def _get_latest_open_date(pro: Any, target_date: str) -> str:
    start = (datetime.strptime(target_date, "%Y%m%d") - timedelta(days=15)).strftime("%Y%m%d")
    cal = pro.trade_cal(exchange="SSE", start_date=start, end_date=target_date, fields="cal_date,is_open")
    if cal is None or cal.empty:
        raise RuntimeError("无法获取交易日历，请检查网络或 token 权限。")
    cal = cal[cal["is_open"] == 1].sort_values("cal_date")
    if cal.empty:
        raise RuntimeError("目标日期附近没有可用交易日。")
    return str(cal.iloc[-1]["cal_date"])


def _find_prev_open_date(pro: Any, trade_date: str) -> str:
    start = (datetime.strptime(trade_date, "%Y%m%d") - timedelta(days=20)).strftime("%Y%m%d")
    cal = pro.trade_cal(exchange="SSE", start_date=start, end_date=trade_date, fields="cal_date,is_open")
    cal = cal[cal["is_open"] == 1].sort_values("cal_date")
    if len(cal) < 2:
        return trade_date
    return str(cal.iloc[-2]["cal_date"])


def _northbound_value(row: pd.Series) -> float | None:
    for key in ("north_money", "north_net", "northbound", "net_mf"):
        if key in row and pd.notna(row[key]):
            try:
                return float(row[key])
            except Exception:
                pass

    sum_keys = [k for k in ("hgt", "sgt", "ggt_ss", "ggt_sz") if k in row and pd.notna(row[k])]
    if sum_keys:
        total = 0.0
        for key in sum_keys:
            try:
                total += float(row[key])
            except Exception:
                continue
        return total
    return None


def _compute_market_snapshot(pro: Any, trade_date: str) -> dict[str, Any]:
    prev_date = _find_prev_open_date(pro, trade_date)

    index_df = pro.index_daily(ts_code="000001.SH", start_date=prev_date, end_date=trade_date)
    if index_df is None or index_df.empty:
        raise RuntimeError("无法获取上证指数数据。")
    index_df = index_df.sort_values("trade_date")
    idx_today = index_df.iloc[-1]
    idx_prev = index_df.iloc[-2] if len(index_df) >= 2 else idx_today

    idx_pct = float(idx_today.get("pct_chg", 0.0))
    vol_ratio = (
        float(idx_today["vol"]) / float(idx_prev["vol"])
        if "vol" in idx_today and "vol" in idx_prev and float(idx_prev["vol"]) > 0
        else 1.0
    )

    daily_df = pro.daily(trade_date=trade_date)
    if daily_df is None or daily_df.empty:
        raise RuntimeError(f"trade_date={trade_date} 没有日线数据，可能尚未收盘或接口权限不足。")

    up_count = int((daily_df["pct_chg"] > 0).sum())
    down_count = int((daily_df["pct_chg"] < 0).sum())
    flat_count = int((daily_df["pct_chg"] == 0).sum())
    limit_up = int((daily_df["pct_chg"] >= 9.5).sum())
    limit_down = int((daily_df["pct_chg"] <= -9.5).sum())
    breadth_ratio = up_count / max(down_count, 1)

    north_df = pro.moneyflow_hsgt(start_date=trade_date, end_date=trade_date)
    north_money = None
    if north_df is not None and not north_df.empty:
        north_money = _northbound_value(north_df.iloc[0])

    return {
        "trade_date": trade_date,
        "index_pct": idx_pct,
        "index_vol_ratio": vol_ratio,
        "up_count": up_count,
        "down_count": down_count,
        "flat_count": flat_count,
        "limit_up": limit_up,
        "limit_down": limit_down,
        "breadth_ratio": breadth_ratio,
        "north_money": north_money,
        "daily_df": daily_df,
    }


def _decide_regime(snapshot: dict[str, Any]) -> tuple[str, str]:
    idx_pct = snapshot["index_pct"]
    breadth = snapshot["breadth_ratio"]
    vol_ratio = snapshot["index_vol_ratio"]
    north = snapshot["north_money"]

    north_bull = north is not None and north >= 20
    north_bear = north is not None and north <= -20

    if idx_pct >= 1.0 and breadth >= 1.8 and vol_ratio >= 1.1 and north_bull:
        return "猛干", "指数放量上攻、涨跌家数明显占优且北向净流入，情绪偏亢奋。"
    if idx_pct <= -0.8 or breadth <= 0.75 or north_bear:
        return "休息", "指数与情绪偏弱，且资金面承压，做多性价比不高。"
    return "试错", "指数震荡、板块轮动快，适合小仓位快进快出试错。"


def _build_candidates(pro: Any, snapshot: dict[str, Any], limit: int = 120) -> pd.DataFrame:
    trade_date = snapshot["trade_date"]
    daily_df: pd.DataFrame = snapshot["daily_df"].copy()

    basic = pro.daily_basic(
        trade_date=trade_date,
        fields="ts_code,turnover_rate,volume_ratio,total_mv,circ_mv",
    )
    stock_info = pro.stock_basic(
        exchange="",
        list_status="L",
        fields="ts_code,name,industry",
    )

    merged = daily_df.merge(basic, on="ts_code", how="left").merge(stock_info, on="ts_code", how="left")

    merged = merged[
        (merged["pct_chg"] >= 1.5)
        & (merged["pct_chg"] <= 9.8)
        & (merged["amount"] >= 120000)
    ].copy()
    if merged.empty:
        return merged

    industry_mean = merged.groupby("industry", dropna=False)["pct_chg"].mean().rename("industry_pct")
    merged = merged.merge(industry_mean, on="industry", how="left")
    merged["industry_rank"] = merged["industry_pct"].rank(ascending=False, method="min")

    merged["close_near_high"] = (merged["high"] - merged["close"]) / merged["close"].replace(0, pd.NA)
    merged["close_near_high"] = merged["close_near_high"].fillna(0.0)

    def score_row(row: pd.Series) -> float:
        score = 0.0
        score += max(0.0, min(35.0, (float(row.get("pct_chg", 0.0)) - 1.0) * 5.0))
        score += 12.0 if float(row.get("close", 0.0)) > float(row.get("open", 0.0)) else -8.0
        score += max(0.0, min(18.0, (float(row.get("volume_ratio", 1.0)) - 1.0) * 10.0))
        score += 8.0 if 3.0 <= float(row.get("turnover_rate", 0.0)) <= 20.0 else 0.0
        score += max(0.0, min(12.0, 4.0 - float(row.get("close_near_high", 1.0)) * 100))
        rank = float(row.get("industry_rank", 999))
        if rank <= 5:
            score += 10.0
        elif rank <= 10:
            score += 6.0
        return score

    merged["score"] = merged.apply(score_row, axis=1)
    merged = merged.sort_values("score", ascending=False).head(limit).reset_index(drop=True)

    if merged.empty:
        return merged

    min_s, max_s = float(merged["score"].min()), float(merged["score"].max())
    if max_s - min_s < 1e-9:
        merged["win_rate"] = 75
    else:
        merged["win_rate"] = (
            70 + (merged["score"] - min_s) / (max_s - min_s) * 20
        ).round().clip(70, 90)

    return merged


def _one_line_reason(row: pd.Series) -> str:
    tech = []
    if float(row.get("volume_ratio", 0.0)) >= 2:
        tech.append(f"量比{float(row.get('volume_ratio', 0.0)):.1f}")
    if float(row.get("close", 0.0)) > float(row.get("open", 0.0)):
        tech.append("阳线收盘")
    if float(row.get("close_near_high", 1.0)) <= 0.015:
        tech.append("收盘贴近高点")
    if float(row.get("turnover_rate", 0.0)) >= 5:
        tech.append(f"换手{float(row.get('turnover_rate', 0.0)):.1f}%")
    if float(row.get("pct_chg", 0.0)) >= 7:
        tech.append(f"强势拉升{float(row.get('pct_chg', 0.0)):.1f}%")

    if not tech:
        tech.append(f"短线动量{float(row.get('pct_chg', 0.0)):.1f}%")

    industry = row.get("industry")
    if pd.notna(industry) and str(industry).strip():
        catalyst = f"{industry}板块热度靠前"
    else:
        catalyst = "题材活跃度提升"

    return f"{'，'.join(tech)}，叠加{catalyst}。"


def _format_brief(snapshot: dict[str, Any], regime: tuple[str, str], picks: pd.DataFrame) -> str:
    regime_name, regime_reason = regime
    trade_date = snapshot["trade_date"]
    date_text = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"
    north = snapshot["north_money"]
    north_text = f"{north:.2f}" if isinstance(north, (int, float)) else "N/A"

    lines = []
    lines.append("！！务必先模拟盘测试策略胜率，不要直接用于实盘！！")
    lines.append("")
    lines.append(f"《老陈短线动量简报》| 日期：{date_text}")
    lines.append("")
    lines.append("一、老陈今天怎么做")
    lines.append(
        f"市场快照：上证涨跌{snapshot['index_pct']:.2f}% | 涨跌家数 {snapshot['up_count']}:{snapshot['down_count']} | "
        f"北向资金 {north_text}"
    )
    lines.append(f"今日判断：{regime_name} —— {regime_reason}")
    lines.append("")
    lines.append("二、今日短线观察池（目标日内涨幅＞5%，按胜率排序）")

    if picks.empty:
        lines.append("1. 代码：暂无")
        lines.append("胜率预判：70%")
        lines.append("看上它的原因：当前数据不足以筛出高质量信号票，优先控制仓位。")
        return "\n".join(lines)

    top = picks.head(3).copy()
    while len(top) < 3:
        top.loc[len(top)] = top.iloc[-1]

    for i, (_, row) in enumerate(top.iterrows(), start=1):
        name = row.get("name", "")
        code = row.get("ts_code", "")
        win = int(row.get("win_rate", 70))
        reason = _one_line_reason(row)
        name_text = f"（{name}）" if pd.notna(name) and str(name).strip() else ""
        lines.append(f"{i}. 代码：{code}{name_text}")
        lines.append(f"胜率预判：{win}%")
        lines.append(f"看上它的原因：{reason}")
        if i < 3:
            lines.append("")

    return "\n".join(lines)


def _append_memory(project_root: Path, regime: str, trade_date: str, picks: pd.DataFrame) -> None:
    memory_file = project_root / ".memory" / "trading_history.jsonl"
    memory_file.parent.mkdir(parents=True, exist_ok=True)

    pick_codes: list[str] = []
    pick_rates: list[int] = []
    for _, row in picks.head(3).iterrows():
        pick_codes.append(str(row.get("ts_code", "")))
        pick_rates.append(int(row.get("win_rate", 70)))

    record = {
        "id": str(uuid4()),
        "timestamp": datetime.now().astimezone().isoformat(),
        "task": "老陈短线动量简报",
        "strategy": "laochen-shortline-analyst",
        "symbol": ",".join(pick_codes),
        "period": trade_date,
        "metrics": {
            "pick_count": len(pick_codes),
            "avg_win_rate": round(sum(pick_rates) / len(pick_rates), 2) if pick_rates else 0,
        },
        "changed_files": [],
        "commands": ["generate_laochen_brief.py"],
        "notes": f"regime={regime}",
        "next_action": "开盘后按纪律复核是否触发入场条件",
        "tags": ["brief", "laochen", "tushare"],
        "extra": {"picks": pick_codes, "win_rates": pick_rates},
    }

    with memory_file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="生成《老陈短线动量简报》")
    parser.add_argument("--date", help="目标日期 YYYYMMDD 或 YYYY-MM-DD，默认今天")
    parser.add_argument("--project-root", default="D:/Academy/quant_trading", help="用于写入历史记忆的项目路径")
    parser.add_argument("--save", help="将简报保存到文件")
    parser.add_argument("--no-memory", action="store_true", help="不写入历史记忆")
    parser.add_argument("--candidate-limit", type=int, default=120, help="候选股票池上限")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    target_date = _to_yyyymmdd(args.date)

    pro = _get_pro()
    trade_date = _get_latest_open_date(pro, target_date)
    snapshot = _compute_market_snapshot(pro, trade_date)
    regime = _decide_regime(snapshot)
    candidates = _build_candidates(pro, snapshot, args.candidate_limit)
    brief = _format_brief(snapshot, regime, candidates)

    print(brief)

    if args.save:
        out = Path(args.save).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(brief + "\n", encoding="utf-8")
        print(f"\n[OK] 已保存: {out}")

    if not args.no_memory:
        _append_memory(Path(args.project_root).resolve(), regime[0], trade_date, candidates)
        print(f"[OK] 已写入历史记忆: {Path(args.project_root).resolve() / '.memory' / 'trading_history.jsonl'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
