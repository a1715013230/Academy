# -*- coding: utf-8 -*-
"""Run and summarize Stage 0b Abaqus demo cases.

Stage 0b uses the frozen production setting validated by Stage 0a:
6x4x4 C3D8H per voxel with left_clamped boundary conditions. The manifest has
explicit smoke-test, review, source, family, and risk fields; this runner keeps
those fields in every summary row so failures can be analyzed by design family.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
RUNNER = THICK_BAR / "scripts" / "run_anisotropic_mesh_convergence.py"
MANIFEST = THICK_BAR / "data" / "stage0b_demo_cases" / "stage0b_demo_manifest.csv"
DESIGN_DIR = MANIFEST.parent
RESULT_ROOT = THICK_BAR / "result" / "stage0b_demo_cases"

PRODUCTION_MESH = "6x4x4"
REVIEW_MESH = "8x4x4"


def read_manifest() -> list[dict[str, str]]:
    with MANIFEST.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for i, row in enumerate(rows, start=1):
        row["index"] = str(i)
    return rows


def parse_indices(text: str | None, rows: list[dict[str, str]]) -> set[str]:
    if not text:
        return {row["case_id"] for row in rows}
    result: set[str] = set()
    case_id_by_index = {int(row["index"]): row["case_id"] for row in rows}
    valid_case_ids = {row["case_id"] for row in rows}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        upper = part.upper()
        if upper in valid_case_ids:
            result.add(upper)
            continue
        if "-" in part and not upper.startswith("S0B-"):
            start, end = part.split("-", 1)
            for idx in range(int(start), int(end) + 1):
                result.add(case_id_by_index[idx])
        else:
            result.add(case_id_by_index[int(part)])
    return result


def summary_path(folder: Path) -> Path:
    return folder / "anisotropic_mesh_run_summary.json"


def is_completed(folder: Path) -> bool:
    path = summary_path(folder)
    if not path.exists():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return bool(data.get("abaqus_completed"))


def output_folder(row: dict[str, str], mesh: str) -> Path:
    return RESULT_ROOT / f"{row['case_id']}_{row['case_name']}_{mesh}"


def run_one(row: dict[str, str], mesh: str, timeout: int, skip_abaqus: bool = False) -> dict[str, Any]:
    folder = output_folder(row, mesh)
    if is_completed(folder):
        return {
            "case_id": row["case_id"],
            "case_name": row["case_name"],
            "mesh": mesh,
            "status": "skipped_existing",
            "output_dir": str(folder),
            "return_code": 0,
        }

    design_path = DESIGN_DIR / row["npy_file"]
    log_dir = RESULT_ROOT / "_batch_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{row['case_id']}_{row['case_name']}_{mesh}.log"
    cmd = [
        sys.executable,
        str(RUNNER),
        "--design-npy",
        str(design_path),
        "--case-label",
        f"{row['case_id']}_{row['case_name']}",
        "--result-root",
        str(RESULT_ROOT),
        "--mesh",
        mesh,
        "--element-type",
        "C3D8H",
        "--bc-type",
        "left_clamped",
        "--timeout",
        str(timeout),
    ]
    if skip_abaqus:
        cmd.append("--skip-abaqus")

    t0 = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), stdout=handle, stderr=subprocess.STDOUT)

    return {
        "case_id": row["case_id"],
        "case_name": row["case_name"],
        "mesh": mesh,
        "status": "completed" if proc.returncode == 0 and is_completed(folder) else "failed",
        "output_dir": str(folder),
        "return_code": int(proc.returncode),
        "elapsed_seconds": round(time.time() - t0, 3),
        "log_path": str(log_path),
    }


def find_single(folder: Path, pattern: str) -> Path | None:
    matches = sorted(folder.glob(pattern))
    return matches[0] if matches else None


def read_json(path: Path | None) -> dict[str, Any] | None:
    if not path or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def final_centerline(folder: Path) -> tuple[np.ndarray | None, np.ndarray | None]:
    csv_path = find_single(folder / "labels", "*_centerline.csv")
    if not csv_path:
        return None, None
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return None, None
    final_frame = max(int(float(row["frame_id"])) for row in rows)
    selected = [row for row in rows if int(float(row["frame_id"])) == final_frame]
    selected.sort(key=lambda item: int(item["ix"]))
    xyz = np.array([[float(row["x"]), float(row["y"]), float(row["z"])] for row in selected], dtype=float)
    tangents = np.array([[float(row["tx"]), float(row["ty"]), float(row["tz"])] for row in selected], dtype=float)
    return xyz, tangents


def final_twist_deg(folder: Path) -> np.ndarray | None:
    csv_path = find_single(folder / "labels", "*_twist.csv")
    if not csv_path:
        return None
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return None
    final_frame = max(int(float(row["frame_id"])) for row in rows)
    selected = [
        row
        for row in rows
        if int(float(row["frame_id"])) == final_frame and int(float(row.get("valid", "1"))) == 1
    ]
    selected.sort(key=lambda item: int(item["ix"]))
    return np.array([math.degrees(float(row["twist_unwrapped_rad"])) for row in selected], dtype=float)


def load_final_voxel_frame(csv_path: Path) -> dict[tuple[int, int, int], np.ndarray]:
    with csv_path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return {}
    final_frame = max(int(float(row["frame_id"])) for row in rows)
    result: dict[tuple[int, int, int], np.ndarray] = {}
    for row in rows:
        if int(float(row["frame_id"])) != final_frame:
            continue
        key = (int(row["ix"]), int(row["iy"]), int(row["iz"]))
        result[key] = np.array([float(row["ux"]), float(row["uy"]), float(row["uz"])], dtype=float)
    return result


def compare_voxels(folder_a: Path, folder_b: Path, voxel_size: float = 2.0) -> dict[str, Any]:
    csv_a = find_single(folder_a, "*_voxel_centers.csv")
    csv_b = find_single(folder_b, "*_voxel_centers.csv")
    if not csv_a or not csv_b:
        return {"status": "missing_voxel_csv"}
    a = load_final_voxel_frame(csv_a)
    b = load_final_voxel_frame(csv_b)
    keys = sorted(set(a).intersection(b))
    if not keys:
        return {"status": "no_common_voxels"}
    diffs = np.array([b[key] - a[key] for key in keys])
    norms = np.linalg.norm(diffs, axis=1)
    rmse = float(math.sqrt(np.mean(norms**2)))
    return {
        "status": "ok",
        "common_voxels": len(keys),
        "voxel_rmse_mm": rmse,
        "voxel_rmse_over_voxel_percent": rmse / voxel_size * 100.0,
        "max_voxel_error_mm": float(np.max(norms)),
    }


def angle_between(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    denom = float(np.linalg.norm(vec_a) * np.linalg.norm(vec_b))
    if denom <= 0.0:
        return float("nan")
    cosine = float(np.clip(np.dot(vec_a, vec_b) / denom, -1.0, 1.0))
    return math.degrees(math.acos(cosine))


def compare_labels(folder_a: Path, folder_b: Path) -> dict[str, Any]:
    center_a, tangents_a = final_centerline(folder_a)
    center_b, tangents_b = final_centerline(folder_b)
    twist_a = final_twist_deg(folder_a)
    twist_b = final_twist_deg(folder_b)
    result: dict[str, Any] = {}

    if center_a is not None and center_b is not None:
        n = min(len(center_a), len(center_b))
        diff = center_b[:n] - center_a[:n]
        result["centerline_rmse_mm"] = float(math.sqrt(np.mean(np.sum(diff**2, axis=1))))
        result["tip_position_error_mm"] = float(np.linalg.norm(center_b[n - 1] - center_a[n - 1]))
    else:
        result["centerline_rmse_mm"] = None
        result["tip_position_error_mm"] = None

    if tangents_a is not None and tangents_b is not None:
        n = min(len(tangents_a), len(tangents_b))
        result["tip_tangent_angle_diff_deg"] = angle_between(tangents_a[n - 1], tangents_b[n - 1])
    else:
        result["tip_tangent_angle_diff_deg"] = None

    if twist_a is not None and twist_b is not None:
        n = min(len(twist_a), len(twist_b))
        diff = twist_b[:n] - twist_a[:n]
        result["twist_section_rmse_deg"] = float(math.sqrt(np.mean(diff**2)))
        result["twist_range_a_deg"] = float(np.max(twist_a[:n]) - np.min(twist_a[:n]))
        result["twist_range_b_deg"] = float(np.max(twist_b[:n]) - np.min(twist_b[:n]))
        result["twist_range_diff_deg"] = result["twist_range_b_deg"] - result["twist_range_a_deg"]
    else:
        result["twist_section_rmse_deg"] = None
        result["twist_range_a_deg"] = None
        result["twist_range_b_deg"] = None
        result["twist_range_diff_deg"] = None

    return result


def summarize_case(row: dict[str, str], production_folder: Path) -> dict[str, Any]:
    run_summary = read_json(summary_path(production_folder)) or {}
    has_run_summary = bool(run_summary)
    label_summary = read_json(find_single(production_folder / "labels", "*_label_summary.json"))
    center, tangents = final_centerline(production_folder)
    twist = final_twist_deg(production_folder)

    tip_angle_deg = None
    tip_position = [None, None, None]
    if center is not None and len(center):
        tip_position = [float(v) for v in center[-1]]
    if tangents is not None and len(tangents):
        tip_angle_deg = angle_between(tangents[-1], np.array([1.0, 0.0, 0.0]))

    final_label = None
    if label_summary and label_summary.get("frames"):
        final_label = label_summary["frames"][-1]

    return {
        "case_id": row["case_id"],
        "case_name": row["case_name"],
        "source_type": row["source_type"],
        "design_family": row["design_family"],
        "risk_tags": row["risk_tags"],
        "review_priority": row["review_priority"],
        "run_8x4x4": int(row["run_8x4x4"]),
        "smoke_test": int(row["smoke_test"]),
        "production_output_dir": str(production_folder),
        "run_status": "completed" if run_summary.get("abaqus_completed") else ("failed" if has_run_summary else "not_run"),
        "completed": bool(run_summary.get("abaqus_completed")),
        "abaqus_elapsed_seconds": run_summary.get("abaqus_elapsed_seconds"),
        "inp_nodes": run_summary.get("inp_nodes"),
        "inp_elements": run_summary.get("inp_elements"),
        "void_fraction": float(row["void_fraction"]),
        "passive_fraction": float(row["passive_fraction"]),
        "lce_fraction": float(row["lce_fraction"]),
        "final_tip_x_mm": tip_position[0],
        "final_tip_y_mm": tip_position[1],
        "final_tip_z_mm": tip_position[2],
        "tip_tangent_angle_from_x_deg": tip_angle_deg,
        "twist_range_deg": None if twist is None else float(np.max(twist) - np.min(twist)),
        "valid_twist_sections": None if final_label is None else final_label.get("valid_twist_sections"),
        "label_temperature_C": None if final_label is None else final_label.get("temperature"),
    }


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


def should_review(row: dict[str, str]) -> bool:
    return row.get("run_8x4x4", "0") == "1"


def build_summary(rows: list[dict[str, str]]) -> dict[str, Any]:
    case_rows: list[dict[str, Any]] = []
    review_rows: list[dict[str, Any]] = []
    for row in rows:
        prod = output_folder(row, PRODUCTION_MESH)
        case_rows.append(summarize_case(row, prod))
        if should_review(row):
            review = output_folder(row, REVIEW_MESH)
            if is_completed(prod) and is_completed(review):
                comp = {
                    "case_id": row["case_id"],
                    "case_name": row["case_name"],
                    "source_type": row["source_type"],
                    "design_family": row["design_family"],
                    "risk_tags": row["risk_tags"],
                    "production_dir": str(prod),
                    "review_dir": str(review),
                }
                comp.update(compare_voxels(prod, review))
                comp.update(compare_labels(prod, review))
                review_rows.append(comp)
            else:
                review_rows.append(
                    {
                        "case_id": row["case_id"],
                        "case_name": row["case_name"],
                        "source_type": row["source_type"],
                        "design_family": row["design_family"],
                        "risk_tags": row["risk_tags"],
                        "production_dir": str(prod),
                        "review_dir": str(review),
                        "status": "missing_completed_run",
                    }
                )

    attempted = [row for row in case_rows if row["run_status"] != "not_run"]
    completed = [row for row in case_rows if row["completed"]]
    failed = [row for row in attempted if not row["completed"]]
    tip_angles = [row["tip_tangent_angle_from_x_deg"] for row in completed if row["tip_tangent_angle_from_x_deg"] is not None]
    twist_ranges = [row["twist_range_deg"] for row in completed if row["twist_range_deg"] is not None]
    elapsed = [row["abaqus_elapsed_seconds"] for row in completed if row["abaqus_elapsed_seconds"] is not None]
    strong_both = [
        row for row in case_rows if "strong_twist" in row["risk_tags"] and "strong_bending" in row["risk_tags"]
    ]
    strong_both_failed = [row for row in strong_both if not row["completed"]]

    gates = {
        "convergence_rate_attempted": len(completed) / len(attempted) if attempted else None,
        "coverage_rate": len(completed) / len(case_rows) if case_rows else 0.0,
        "tip_angle_range_deg": None if not tip_angles else max(tip_angles) - min(tip_angles),
        "max_twist_range_deg": None if not twist_ranges else max(twist_ranges),
        "strong_twist_and_bending_count": len(strong_both),
        "strong_twist_and_bending_failed_count": len(strong_both_failed),
        "passes_convergence_rate_90pct": (len(completed) / len(attempted) >= 0.9) if attempted else False,
    }

    return {
        "production_mesh": PRODUCTION_MESH,
        "review_mesh": REVIEW_MESH,
        "element_type": "C3D8H",
        "boundary_condition": "left_clamped",
        "case_count": len(case_rows),
        "attempted_count": len(attempted),
        "not_run_count": len(case_rows) - len(attempted),
        "completed_count": len(completed),
        "failed_count": len(failed),
        "review_marked_count": sum(should_review(row) for row in rows),
        "mean_abaqus_elapsed_seconds": None if not elapsed else float(np.mean(elapsed)),
        "max_abaqus_elapsed_seconds": None if not elapsed else float(np.max(elapsed)),
        "gates": gates,
        "cases": case_rows,
        "review_comparisons": review_rows,
    }


def write_summary(summary: dict[str, Any]) -> None:
    summary_dir = RESULT_ROOT / "summary"
    summary_dir.mkdir(parents=True, exist_ok=True)
    (summary_dir / "stage0b_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_csv(summary_dir / "stage0b_case_metrics.csv", summary["cases"])
    write_csv(summary_dir / "stage0b_review_comparisons.csv", summary["review_comparisons"])


def filter_rows(rows: list[dict[str, str]], args: argparse.Namespace) -> list[dict[str, str]]:
    selected = parse_indices(args.indices, rows)
    filtered = [row for row in rows if row["case_id"] in selected]
    if args.smoke:
        filtered = [row for row in filtered if row.get("smoke_test", "0") == "1"]
    return filtered


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["run", "summarize", "all"], default="all")
    parser.add_argument("--only", choices=["production", "review", "both"], default="both")
    parser.add_argument("--indices", default=None, help="Case ids or numeric ranges, e.g. S0B-002,31-35")
    parser.add_argument("--smoke", action="store_true", help="Run only manifest rows marked smoke_test=1")
    parser.add_argument("--timeout", type=int, default=14400)
    parser.add_argument("--skip-abaqus", action="store_true", help="Reuse existing Abaqus files and only run extraction/summary")
    args = parser.parse_args()

    rows = read_manifest()
    selected_rows = filter_rows(rows, args)

    run_records: list[dict[str, Any]] = []
    if args.mode in {"run", "all"}:
        if args.only in {"production", "both"}:
            for row in selected_rows:
                print(f"[production] {row['case_id']} {row['case_name']} {PRODUCTION_MESH}", flush=True)
                run_records.append(run_one(row, PRODUCTION_MESH, timeout=args.timeout, skip_abaqus=args.skip_abaqus))
        if args.only in {"review", "both"}:
            for row in selected_rows:
                if not should_review(row):
                    continue
                print(f"[review] {row['case_id']} {row['case_name']} {REVIEW_MESH}", flush=True)
                run_records.append(run_one(row, REVIEW_MESH, timeout=args.timeout, skip_abaqus=args.skip_abaqus))

        run_log = RESULT_ROOT / "summary" / "stage0b_batch_run_log.json"
        run_log.parent.mkdir(parents=True, exist_ok=True)
        run_log.write_text(json.dumps(run_records, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.mode in {"summarize", "all"}:
        summary = build_summary(rows)
        write_summary(summary)
        print(json.dumps(summary["gates"], indent=2, ensure_ascii=False))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
