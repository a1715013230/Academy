# -*- coding: utf-8 -*-
"""Pack completed Stage 0b labels into a D0 ML-ready dataset.

The D0 goal is pipeline validation, not model performance. This packer creates
small NumPy arrays from existing Abaqus labels:

    designs.npy       (N, 30, 3, 3) uint8
    centerlines.npy   (N, 30, 3) float32, final temperature frame
    tangents.npy      (N, 30, 3) float32, final temperature frame
    twist.npy         (N, 30) float32 radians, final temperature frame
    metadata.json     schema/version/source summary
    manifest.csv      per-sample traceability

Heavy Abaqus outputs stay in `thick_bar/result/`; this script only reads label
CSV files and design NPY files.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
ML_ROOT = PROJECT_ROOT / "thick_bar_ml"
STAGE0B_DATA = THICK_BAR / "data" / "stage0b_demo_cases"
STAGE0B_RESULTS = THICK_BAR / "result" / "stage0b_demo_cases"
SUMMARY_CSV = STAGE0B_RESULTS / "summary" / "stage0b_case_metrics.csv"
DEFAULT_OUT = ML_ROOT / "data" / "d0_stage0b_debug"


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


def resolve_result_dir(row: dict[str, str]) -> Path | None:
    path = Path(row.get("production_output_dir", ""))
    if path.exists():
        return path
    fallback = STAGE0B_RESULTS / path.name
    if fallback.exists():
        return fallback
    matches = sorted(STAGE0B_RESULTS.glob(f"{row['case_id']}_*_6x4x4"))
    return matches[0] if matches else None


def resolve_design(row: dict[str, str]) -> Path | None:
    direct = STAGE0B_DATA / f"{row['case_id']}_{row['case_name']}.npy"
    if direct.exists():
        return direct
    matches = sorted(STAGE0B_DATA.glob(f"{row['case_id']}_*.npy"))
    return matches[0] if matches else None


def load_final_labels(labels_dir: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, int]:
    centerline_files = sorted(labels_dir.glob("*_centerline.csv"))
    twist_files = sorted(labels_dir.glob("*_twist.csv"))
    if not centerline_files or not twist_files:
        raise FileNotFoundError(f"Missing label CSV under {labels_dir}")

    center_rows = read_csv(centerline_files[0])
    twist_rows = read_csv(twist_files[0])

    final_frame = max(int(float(row["frame_id"])) for row in center_rows)
    center_final = [row for row in center_rows if int(float(row["frame_id"])) == final_frame]
    twist_final = [row for row in twist_rows if int(float(row["frame_id"])) == final_frame]
    center_final.sort(key=lambda row: int(float(row["ix"])))
    twist_final.sort(key=lambda row: int(float(row["ix"])))

    if len(center_final) != 30 or len(twist_final) != 30:
        raise ValueError(f"Expected 30 sections, got center={len(center_final)}, twist={len(twist_final)}")

    centerline = np.array([[float(r["x"]), float(r["y"]), float(r["z"])] for r in center_final], dtype=np.float32)
    tangent = np.array([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in center_final], dtype=np.float32)
    twist = np.array([float(r["twist_unwrapped_rad"]) for r in twist_final], dtype=np.float32)
    return centerline, tangent, twist, final_frame


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--max-samples", type=int, default=None)
    parser.add_argument("--allow-partial", action="store_true", help="Pack available labels instead of failing when labels are missing.")
    args = parser.parse_args()

    if not SUMMARY_CSV.exists():
        raise FileNotFoundError(SUMMARY_CSV)

    rows = [row for row in read_csv(SUMMARY_CSV) if row.get("completed") == "True" and row.get("run_status") == "completed"]
    if args.max_samples is not None:
        rows = rows[: args.max_samples]

    designs: list[np.ndarray] = []
    centerlines: list[np.ndarray] = []
    tangents: list[np.ndarray] = []
    twists: list[np.ndarray] = []
    manifest: list[dict[str, Any]] = []
    missing: list[dict[str, str]] = []

    for row in rows:
        design_path = resolve_design(row)
        result_dir = resolve_result_dir(row)
        if design_path is None or result_dir is None:
            missing.append({"case_id": row["case_id"], "reason": "missing_design_or_result_dir"})
            continue
        labels_dir = result_dir / "labels"
        try:
            centerline, tangent, twist, final_frame = load_final_labels(labels_dir)
        except Exception as exc:  # noqa: BLE001 - keep traceability in manifest instead of hiding cases.
            missing.append({"case_id": row["case_id"], "reason": f"label_load_failed: {exc}"})
            continue

        design = np.load(design_path).astype(np.uint8)
        if design.shape != (30, 3, 3):
            missing.append({"case_id": row["case_id"], "reason": f"bad_design_shape: {design.shape}"})
            continue

        sample_index = len(designs)
        designs.append(design)
        centerlines.append(centerline)
        tangents.append(tangent)
        twists.append(twist)
        manifest.append(
            {
                "sample_index": sample_index,
                "case_id": row["case_id"],
                "case_name": row["case_name"],
                "source_type": row.get("source_type", ""),
                "design_family": row.get("design_family", ""),
                "risk_tags": row.get("risk_tags", ""),
                "design_path": str(design_path.relative_to(PROJECT_ROOT)),
                "result_dir": str(result_dir.relative_to(PROJECT_ROOT)),
                "final_frame": final_frame,
                "label_temperature_C": row.get("label_temperature_C", ""),
                "tip_tangent_angle_from_x_deg": row.get("tip_tangent_angle_from_x_deg", ""),
                "twist_range_deg": row.get("twist_range_deg", ""),
            }
        )

    if missing and not args.allow_partial:
        raise RuntimeError(f"Missing labels/designs for {len(missing)} cases. Use --allow-partial for D0 local smoke pack.")
    if not designs:
        raise RuntimeError("No samples packed.")

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "designs.npy", np.stack(designs, axis=0))
    np.save(out / "centerlines.npy", np.stack(centerlines, axis=0))
    np.save(out / "tangents.npy", np.stack(tangents, axis=0))
    np.save(out / "twist.npy", np.stack(twists, axis=0))
    write_csv(out / "manifest.csv", manifest)
    write_csv(out / "missing_cases.csv", missing)

    metadata = {
        "dataset_name": "d0_stage0b_debug",
        "schema_version": "d0_v1",
        "sample_count": len(designs),
        "missing_count": len(missing),
        "design_shape": [30, 3, 3],
        "centerline_shape": [30, 3],
        "tangent_shape": [30, 3],
        "twist_shape": [30],
        "units": {
            "design": "material code",
            "centerline": "mm",
            "tangent": "unit vector",
            "twist": "radian, unwrapped, material frame relative to Bishop frame",
        },
        "source_summary_csv": str(SUMMARY_CSV.relative_to(PROJECT_ROOT)),
    }
    (out / "metadata.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    print(json.dumps({"output_dir": str(out), "sample_count": len(designs), "missing_count": len(missing)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
