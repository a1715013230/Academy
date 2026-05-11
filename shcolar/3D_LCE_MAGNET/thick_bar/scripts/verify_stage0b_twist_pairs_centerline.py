# -*- coding: utf-8 -*-
"""Verify Stage 0b twist-encoding pairs using full centerline labels.

`analyze_stage0b_results.py` can only search candidate pairs from summary-level
tip and twist metrics. This script is the second gate: it loads each pair's
per-section centerline labels and rejects pairs whose full centerlines are not
similar enough.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
RESULT_ROOT = THICK_BAR / "result" / "stage0b_demo_cases"
SUMMARY_DIR = RESULT_ROOT / "summary"
ANALYSIS_DIR = RESULT_ROOT / "analysis"
PAIRS_CSV = ANALYSIS_DIR / "twist_encoding_pairs.csv"
METRICS_CSV = SUMMARY_DIR / "stage0b_case_metrics.csv"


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


def float_or_none(value: str | None) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except ValueError:
        return None


def metrics_by_case() -> dict[str, dict[str, str]]:
    if not METRICS_CSV.exists():
        return {}
    return {row["case_id"]: row for row in read_csv(METRICS_CSV)}


def case_folder(case_id: str, metrics: dict[str, dict[str, str]]) -> Path | None:
    row = metrics.get(case_id)
    if row:
        path = Path(row.get("production_output_dir", ""))
        if path.exists():
            return path
        # Remote summaries use C:\..., while the local workspace may be D:\...
        name = path.name
        fallback = RESULT_ROOT / name
        if fallback.exists():
            return fallback
    matches = sorted(RESULT_ROOT.glob(f"{case_id}_*_6x4x4"))
    return matches[0] if matches else None


def load_final_centerline(case_id: str, metrics: dict[str, dict[str, str]]) -> tuple[list[tuple[float, float, float]], Path | None]:
    folder = case_folder(case_id, metrics)
    if folder is None:
        return [], None
    labels = folder / "labels"
    candidates = sorted(labels.glob("*_centerline.csv"))
    if not candidates:
        return [], None
    path = candidates[0]
    rows = read_csv(path)
    frame_ids = [int(float(r["frame_id"])) for r in rows if r.get("frame_id")]
    if not frame_ids:
        return [], path
    final_frame = max(frame_ids)
    final_rows = [r for r in rows if int(float(r["frame_id"])) == final_frame]
    final_rows.sort(key=lambda r: int(float(r["ix"])))
    pts: list[tuple[float, float, float]] = []
    for row in final_rows:
        x = float_or_none(row.get("x"))
        y = float_or_none(row.get("y"))
        z = float_or_none(row.get("z"))
        if x is None or y is None or z is None:
            return [], path
        pts.append((x, y, z))
    return pts, path


def centerline_metrics(a: list[tuple[float, float, float]], b: list[tuple[float, float, float]]) -> dict[str, float] | None:
    if not a or not b or len(a) != len(b):
        return None
    dists = [
        math.sqrt((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 + (pa[2] - pb[2]) ** 2)
        for pa, pb in zip(a, b)
    ]
    rmse = math.sqrt(sum(d * d for d in dists) / len(dists))
    mean = sum(dists) / len(dists)
    return {
        "centerline_rmse_mm": rmse,
        "centerline_mean_abs_mm": mean,
        "centerline_max_abs_mm": max(dists),
        "sections": float(len(dists)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pairs-csv", default=str(PAIRS_CSV))
    parser.add_argument("--top-n", type=int, default=20)
    parser.add_argument("--max-centerline-rmse-mm", type=float, default=2.0)
    parser.add_argument("--max-centerline-max-mm", type=float, default=5.0)
    parser.add_argument("--output-csv", default=str(ANALYSIS_DIR / "twist_pair_centerline_verification.csv"))
    parser.add_argument("--output-md", default=str(ANALYSIS_DIR / "twist_pair_centerline_verification_summary.md"))
    args = parser.parse_args()

    pairs_path = Path(args.pairs_csv)
    if not pairs_path.exists():
        raise FileNotFoundError(pairs_path)

    pairs = read_csv(pairs_path)[: args.top_n]
    metrics = metrics_by_case()
    out_rows: list[dict[str, Any]] = []

    for pair in pairs:
        case_a = pair["case_a"]
        case_b = pair["case_b"]
        a_pts, a_path = load_final_centerline(case_a, metrics)
        b_pts, b_path = load_final_centerline(case_b, metrics)
        cm = centerline_metrics(a_pts, b_pts)
        row: dict[str, Any] = dict(pair)
        row["case_a_label_path"] = str(a_path) if a_path else ""
        row["case_b_label_path"] = str(b_path) if b_path else ""
        if cm is None:
            row["verification_status"] = "missing_labels"
            row["centerline_similarity_pass"] = ""
        else:
            row.update(cm)
            passed = cm["centerline_rmse_mm"] <= args.max_centerline_rmse_mm and cm["centerline_max_abs_mm"] <= args.max_centerline_max_mm
            row["verification_status"] = "verified"
            row["centerline_similarity_pass"] = "yes" if passed else "no"
        out_rows.append(row)

    output_csv = Path(args.output_csv)
    write_csv(output_csv, out_rows)

    verified = [r for r in out_rows if r.get("verification_status") == "verified"]
    passed = [r for r in verified if r.get("centerline_similarity_pass") == "yes"]
    missing = [r for r in out_rows if r.get("verification_status") == "missing_labels"]

    best = sorted(
        passed,
        key=lambda r: (-float(r["twist_range_diff_deg"]), float(r["centerline_rmse_mm"])),
    )[:5]

    md_lines = [
        "# Stage 0b twist encoding pair centerline verification",
        "",
        "## Summary",
        "",
        f"- candidate_pairs_checked: {len(out_rows)}",
        f"- verified_pairs: {len(verified)}",
        f"- centerline_similarity_passed: {len(passed)}",
        f"- missing_label_pairs: {len(missing)}",
        f"- pass_threshold_centerline_rmse_mm: {args.max_centerline_rmse_mm}",
        f"- pass_threshold_centerline_max_mm: {args.max_centerline_max_mm}",
        "",
        "## Best Verified Pairs",
        "",
        "| Case A | Case B | centerline RMSE (mm) | max section diff (mm) | twist diff (deg) | tip dist (mm) | tangent diff (deg) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    if best:
        for row in best:
            md_lines.append(
                "| {case_a} | {case_b} | {centerline_rmse_mm:.3f} | {centerline_max_abs_mm:.3f} | "
                "{twist_range_diff_deg:.3f} | {tip_position_distance_mm:.3f} | {tip_tangent_angle_diff_deg:.3f} |".format(
                    **{k: (float(v) if k.endswith("_deg") or k.endswith("_mm") or k in {"centerline_rmse_mm", "centerline_max_abs_mm"} else v) for k, v in row.items()}
                )
            )
    else:
        md_lines.append("| 无 | 无 |  |  |  |  |  |")
    if missing:
        md_lines.extend(["", "## Missing Label Pairs", ""])
        for row in missing:
            md_lines.append(f"- {row['case_a']} / {row['case_b']}")

    Path(args.output_md).write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(json.dumps({"output_csv": str(output_csv), "verified": len(verified), "passed": len(passed), "missing": len(missing)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
