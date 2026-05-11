# -*- coding: utf-8 -*-
"""Analyze Stage 0b summary CSV/JSON and decide supported demos.

This script intentionally consumes only lightweight summary artifacts. It does
not read or copy Abaqus ODB/CAE files. Centerline-level pair validation is
therefore marked as "needs verification" when only summary CSVs are available.
"""

from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
SUMMARY_DIR = THICK_BAR / "result" / "stage0b_demo_cases" / "summary"
ANALYSIS_DIR = THICK_BAR / "result" / "stage0b_demo_cases" / "analysis"
MANIFEST = THICK_BAR / "data" / "stage0b_demo_cases" / "stage0b_demo_manifest.csv"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fieldnames: list[str] = []
    for row in rows:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def f(row: dict[str, str], key: str) -> float | None:
    value = row.get(key, "")
    if value in {"", None}:  # type: ignore[comparison-overlap]
        return None
    try:
        return float(value)
    except ValueError:
        return None


def is_completed(row: dict[str, str]) -> bool:
    return str(row.get("completed", "")).lower() == "true" and row.get("run_status") == "completed"


def angle_between(v1: tuple[float, float, float], v2: tuple[float, float, float]) -> float | None:
    n1 = math.sqrt(sum(x * x for x in v1))
    n2 = math.sqrt(sum(x * x for x in v2))
    if n1 <= 1e-12 or n2 <= 1e-12:
        return None
    dot = sum(a * b for a, b in zip(v1, v2)) / (n1 * n2)
    dot = max(-1.0, min(1.0, dot))
    return math.degrees(math.acos(dot))


def tip_vector_from_angle(row: dict[str, str]) -> tuple[float, float, float] | None:
    """Approximate tangent vector from available summary.

    Stage 0b summary currently stores only angle from +x, not full tangent
    direction. For pair search we can only use angle difference conservatively.
    """
    angle = f(row, "tip_tangent_angle_from_x_deg")
    if angle is None:
        return None
    rad = math.radians(angle)
    return (math.cos(rad), math.sin(rad), 0.0)


def group_stats(rows: list[dict[str, str]], key: str) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        buckets[row.get(key, "")].append(row)
    out: list[dict[str, Any]] = []
    for name, group in sorted(buckets.items()):
        completed = [r for r in group if is_completed(r)]
        tip_vals = [f(r, "tip_tangent_angle_from_x_deg") for r in completed]
        twist_vals = [f(r, "twist_range_deg") for r in completed]
        tip_vals = [x for x in tip_vals if x is not None]
        twist_vals = [x for x in twist_vals if x is not None]
        out.append(
            {
                key: name,
                "count": len(group),
                "completed_count": len(completed),
                "completion_rate": len(completed) / len(group) if group else None,
                "max_tip_angle_deg": max(tip_vals) if tip_vals else None,
                "max_twist_range_deg": max(twist_vals) if twist_vals else None,
                "mean_tip_angle_deg": sum(tip_vals) / len(tip_vals) if tip_vals else None,
                "mean_twist_range_deg": sum(twist_vals) / len(twist_vals) if twist_vals else None,
            }
        )
    return out


def plot_tip_cloud(rows: list[dict[str, str]], path: Path) -> None:
    completed = [r for r in rows if is_completed(r)]
    xs = [f(r, "final_tip_x_mm") for r in completed]
    ys = [f(r, "final_tip_y_mm") for r in completed]
    zs = [f(r, "final_tip_z_mm") for r in completed]
    families = [r.get("design_family", "") for r in completed]
    uniq = {name: i for i, name in enumerate(sorted(set(families)))}
    colors = [uniq[name] for name in families]

    fig = plt.figure(figsize=(8, 6))
    ax = fig.add_subplot(111, projection="3d")
    ax.scatter(xs, ys, zs, c=colors, cmap="tab20", s=28)
    ax.set_xlabel("tip x (mm)")
    ax.set_ylabel("tip y (mm)")
    ax.set_zlabel("tip z (mm)")
    ax.set_title("Stage 0b tip position reachable cloud")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_tip_angle_vs_twist(rows: list[dict[str, str]], path: Path) -> None:
    completed = [r for r in rows if is_completed(r)]
    tip = [f(r, "tip_tangent_angle_from_x_deg") for r in completed]
    twist = [f(r, "twist_range_deg") for r in completed]
    families = [r.get("design_family", "") for r in completed]
    uniq = {name: i for i, name in enumerate(sorted(set(families)))}
    colors = [uniq[name] for name in families]
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(tip, twist, c=colors, cmap="tab20", s=32)
    ax.set_xlabel("tip tangent angle from +x (deg)")
    ax.set_ylabel("twist range (deg)")
    ax.set_title("Stage 0b tip angle vs twist range")
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def plot_family_response(grouped: list[dict[str, Any]], path: Path) -> None:
    names = [str(r["design_family"]) for r in grouped]
    tip = [r["max_tip_angle_deg"] or 0.0 for r in grouped]
    twist = [r["max_twist_range_deg"] or 0.0 for r in grouped]
    x = list(range(len(names)))
    fig, ax = plt.subplots(figsize=(10, 5))
    width = 0.38
    ax.bar([i - width / 2 for i in x], tip, width=width, label="max tip angle")
    ax.bar([i + width / 2 for i in x], twist, width=width, label="max twist range")
    ax.set_xticks(x)
    ax.set_xticklabels(names, rotation=35, ha="right")
    ax.set_ylabel("deg")
    ax.set_title("Stage 0b family response map")
    ax.legend()
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200)
    plt.close(fig)


def find_twist_pairs(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    completed = [r for r in rows if is_completed(r)]
    pairs: list[dict[str, Any]] = []
    for i, a in enumerate(completed):
        ax = f(a, "final_tip_x_mm")
        ay = f(a, "final_tip_y_mm")
        az = f(a, "final_tip_z_mm")
        aa = f(a, "tip_tangent_angle_from_x_deg")
        at = f(a, "twist_range_deg")
        if None in {ax, ay, az, aa, at}:
            continue
        for b in completed[i + 1 :]:
            bx = f(b, "final_tip_x_mm")
            by = f(b, "final_tip_y_mm")
            bz = f(b, "final_tip_z_mm")
            ba = f(b, "tip_tangent_angle_from_x_deg")
            bt = f(b, "twist_range_deg")
            if None in {bx, by, bz, ba, bt}:
                continue
            tip_dist = math.sqrt((ax - bx) ** 2 + (ay - by) ** 2 + (az - bz) ** 2)  # type: ignore[operator]
            angle_diff = abs(aa - ba)  # type: ignore[operator]
            twist_diff = abs(at - bt)  # type: ignore[operator]
            if tip_dist <= 2.0 and angle_diff <= 10.0 and twist_diff >= 45.0:
                pairs.append(
                    {
                        "case_a": a["case_id"],
                        "case_a_name": a["case_name"],
                        "case_b": b["case_id"],
                        "case_b_name": b["case_name"],
                        "tip_position_distance_mm": tip_dist,
                        "tip_tangent_angle_diff_deg": angle_diff,
                        "twist_range_diff_deg": twist_diff,
                        "case_a_twist_deg": at,
                        "case_b_twist_deg": bt,
                        "case_a_family": a.get("design_family", ""),
                        "case_b_family": b.get("design_family", ""),
                        "centerline_similarity_status": "needs_verification",
                    }
                )
    pairs.sort(key=lambda row: (-float(row["twist_range_diff_deg"]), float(row["tip_position_distance_mm"])))
    return pairs


def review_stats(rows: list[dict[str, str]]) -> dict[str, Any]:
    ok = [r for r in rows if r.get("status") == "ok"]
    failed = [r for r in rows if r.get("status") != "ok"]
    def vals(key: str) -> list[float]:
        out = []
        for r in ok:
            v = f(r, key)
            if v is not None:
                out.append(v)
        return out

    voxel = vals("voxel_rmse_over_voxel_percent")
    tip = vals("tip_position_error_mm")
    tangent = vals("tip_tangent_angle_diff_deg")
    twist = vals("twist_section_rmse_deg")
    max_case = max(ok, key=lambda r: f(r, "voxel_rmse_over_voxel_percent") or -1) if ok else None
    return {
        "review_attempted": len(rows),
        "review_completed": len(ok),
        "review_failed": len(failed),
        "mean_voxel_rmse_over_voxel_percent": sum(voxel) / len(voxel) if voxel else None,
        "max_voxel_rmse_over_voxel_percent": max(voxel) if voxel else None,
        "max_voxel_rmse_case_id": max_case.get("case_id") if max_case else None,
        "max_voxel_rmse_case_name": max_case.get("case_name") if max_case else None,
        "max_tip_position_error_mm": max(tip) if tip else None,
        "max_tip_tangent_angle_error_deg": max(tangent) if tangent else None,
        "max_twist_section_rmse_deg": max(twist) if twist else None,
        "failed_review_cases": [r.get("case_id") for r in failed],
    }


def demo_decisions(summary: dict[str, Any], rows: list[dict[str, str]], pairs: list[dict[str, Any]], review: dict[str, Any]) -> list[dict[str, Any]]:
    gates = summary.get("gates", {})
    completed = [r for r in rows if is_completed(r)]
    coupled = [
        r
        for r in completed
        if (f(r, "tip_tangent_angle_from_x_deg") or 0.0) >= 20.0 and (f(r, "twist_range_deg") or 0.0) >= 45.0
    ]
    max_tip = gates.get("tip_angle_range_deg")
    max_twist = gates.get("max_twist_range_deg")
    return [
        {
            "demo": "Demo 1: tip pose control",
            "decision": "Go",
            "evidence": f"Stage 0b completed {summary.get('completed_count')}/{summary.get('attempted_count')}; tip angle range {max_tip:.2f} deg.",
            "risk": "还未训练 surrogate；当前只证明 Abaqus 可达域，不证明 ML 逆设计成功率。",
            "next_step": "在 D0/D1 中围绕 tip pose 可达域采样并验证 forward surrogate。",
        },
        {
            "demo": "Demo 2: twist encoding",
            "decision": "Conditional Go" if pairs else "No-Go",
            "evidence": (
                f"max twist range {max_twist:.2f} deg; tip-pose-based twist pair count {len(pairs)}."
                if pairs
                else f"max twist range {max_twist:.2f} deg, but no tip-pose-similar pair found under current thresholds."
            ),
            "risk": "当前 pair search 只用 tip pose 和 tangent angle；centerline similarity 需逐截面 label 验证。",
            "next_step": "读取逐截面 centerline label 后复核 top twist pairs。",
        },
        {
            "demo": "Demo 3: coupled pose control",
            "decision": "Conditional Go" if len(coupled) >= 10 else "No-Go",
            "evidence": f"completed samples with tip angle >=20 deg and twist >=45 deg: {len(coupled)}.",
            "risk": "三约束可行域可能窄；需要 ML 搜索和 Abaqus re-ranking 验证。",
            "next_step": "先作为扩展 demo，不作为首个主 demo。",
        },
        {
            "demo": "Demo 4: multi-target pose map",
            "decision": "Conditional Go",
            "evidence": "Stage 0b shows broad tip/twist response distribution; multi-target requires surrogate after D1.",
            "risk": "当前没有 surrogate 排序可靠性证据。",
            "next_step": "等待 D1 forward surrogate 后再决定。",
        },
        {
            "demo": "Demo 5: obstacle-aware shape morphing",
            "decision": "No-Go",
            "evidence": "Current summary lacks centerline middle-path clearance and obstacle metrics.",
            "risk": "只凭 tip pose 不能证明 obstacle-aware shape control。",
            "next_step": "除非补做 centerline path quality analysis，否则不承诺该 demo。",
        },
    ]


def main() -> int:
    ANALYSIS_DIR.mkdir(parents=True, exist_ok=True)
    summary_path = SUMMARY_DIR / "stage0b_summary.json"
    metrics_path = SUMMARY_DIR / "stage0b_case_metrics.csv"
    review_path = SUMMARY_DIR / "stage0b_review_comparisons.csv"

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    metrics = read_csv(metrics_path)
    review_rows = read_csv(review_path)

    completed = [r for r in metrics if is_completed(r)]
    tip_vals = [f(r, "tip_tangent_angle_from_x_deg") for r in completed]
    twist_vals = [f(r, "twist_range_deg") for r in completed]
    tip_vals = [x for x in tip_vals if x is not None]
    twist_vals = [x for x in twist_vals if x is not None]

    source_stats = group_stats(metrics, "source_type")
    family_stats = group_stats(metrics, "design_family")
    risk_stats = group_stats(metrics, "risk_tags")

    write_csv(ANALYSIS_DIR / "stage0b_source_stats.csv", source_stats)
    write_csv(ANALYSIS_DIR / "stage0b_family_stats.csv", family_stats)
    write_csv(ANALYSIS_DIR / "stage0b_risk_tag_stats.csv", risk_stats)

    plot_tip_cloud(metrics, ANALYSIS_DIR / "stage0b_tip_position_cloud.png")
    plot_tip_angle_vs_twist(metrics, ANALYSIS_DIR / "stage0b_tip_angle_vs_twist.png")
    plot_family_response(family_stats, ANALYSIS_DIR / "stage0b_family_response_map.png")

    pairs = find_twist_pairs(metrics)
    write_csv(ANALYSIS_DIR / "twist_encoding_pairs.csv", pairs[:100])

    review = review_stats(review_rows)
    decisions = demo_decisions(summary, metrics, pairs, review)
    write_csv(ANALYSIS_DIR / "stage0b_demo_decision_table.csv", decisions)

    analysis = {
        "inputs": {
            "summary": str(summary_path),
            "metrics": str(metrics_path),
            "review": str(review_path),
            "manifest": str(MANIFEST),
        },
        "overall": {
            "attempted_count": summary.get("attempted_count"),
            "completed_count": summary.get("completed_count"),
            "failed_count": summary.get("failed_count"),
            "convergence_rate": (summary.get("gates") or {}).get("convergence_rate_attempted"),
            "max_tip_angle_deg": max(tip_vals) if tip_vals else None,
            "max_twist_range_deg": max(twist_vals) if twist_vals else None,
            "mean_tip_angle_deg": sum(tip_vals) / len(tip_vals) if tip_vals else None,
            "mean_twist_range_deg": sum(twist_vals) / len(twist_vals) if twist_vals else None,
        },
        "review": review,
        "twist_pair_search": {
            "method": "tip pose + tangent angle only; centerline similarity needs verification",
            "thresholds": {
                "tip_position_distance_mm": 2.0,
                "tip_tangent_angle_diff_deg": 10.0,
                "twist_range_diff_deg": 45.0,
            },
            "pair_count": len(pairs),
            "top_pairs": pairs[:10],
        },
        "demo_decisions": decisions,
        "artifacts": {
            "tip_cloud_png": str(ANALYSIS_DIR / "stage0b_tip_position_cloud.png"),
            "tip_angle_vs_twist_png": str(ANALYSIS_DIR / "stage0b_tip_angle_vs_twist.png"),
            "family_response_png": str(ANALYSIS_DIR / "stage0b_family_response_map.png"),
            "twist_pairs_csv": str(ANALYSIS_DIR / "twist_encoding_pairs.csv"),
            "decision_table_csv": str(ANALYSIS_DIR / "stage0b_demo_decision_table.csv"),
        },
    }

    (ANALYSIS_DIR / "stage0b_analysis_summary.json").write_text(
        json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    pair_md = ["# Stage 0b Twist Encoding Pair Search", ""]
    pair_md.append("当前版本只使用 tip position、tip tangent angle 和 twist range；centerline 相似性需后续逐截面 label 验证。")
    pair_md.append("")
    pair_md.append(f"候选 pair 数量：{len(pairs)}")
    pair_md.append("")
    pair_md.append("| Case A | Case B | tip distance mm | tangent diff deg | twist diff deg | 状态 |")
    pair_md.append("|---|---|---:|---:|---:|---|")
    for row in pairs[:20]:
        pair_md.append(
            f"| {row['case_a']} | {row['case_b']} | {row['tip_position_distance_mm']:.3f} | "
            f"{row['tip_tangent_angle_diff_deg']:.3f} | {row['twist_range_diff_deg']:.3f} | centerline 需验证 |"
        )
    (ANALYSIS_DIR / "twist_encoding_pair_summary.md").write_text("\n".join(pair_md), encoding="utf-8")
    print(json.dumps(analysis["overall"], indent=2, ensure_ascii=False))
    print(json.dumps(review, indent=2, ensure_ascii=False))
    print("pairs", len(pairs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

