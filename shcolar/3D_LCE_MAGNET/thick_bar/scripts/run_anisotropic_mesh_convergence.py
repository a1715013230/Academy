# -*- coding: utf-8 -*-
"""Run Stage -1c anisotropic Abaqus mesh convergence cases.

This runner is intentionally narrow: it creates one runtime JSON per
case/mesh, runs Abaqus, and extracts voxel-center labels. Raw Abaqus files stay
under thick_bar/result; human-readable interpretation is written separately
into Obsidian.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
# Allow the remote execution host to select its installed Abaqus version without
# editing the frozen Stage 0b scripts. The project workstation uses Abaqus 2022
# on D:, while the remote server currently exposes Abaqus 2021 under C:\SIMULIA.
ABAQUS = Path(os.environ.get("ABAQUS_BAT", r"D:\program\ABAQUS2022\commands\abaqus.bat"))
RUNNER = THICK_BAR / "scripts" / "run_thick_bar.py"
EXTRACTOR = PROJECT_ROOT / "FEM" / "bend_2material" / "extract_voxel_centers.py"
LABEL_EXTRACTOR = THICK_BAR / "scripts" / "extract_centerline_twist_labels.py"
RESULT_ROOT = THICK_BAR / "result" / "stage_minus1_abaqus" / "stage_minus1c_left_clamped_mesh"


CASE_TABLE = {
    "case02": {
        "label": "case02_bend_top0_bot90",
        "npy": THICK_BAR / "data" / "pilot_case02_bend_top0_bot90.npy",
        "reference_csv": THICK_BAR / "result" / "stage_minus1_abaqus" / "stage_minus1b_canonical" / "case02_bend_top0_bot90_rerun" / "stage_m1b_case02_bend_top0_bot90_voxel_centers.csv",
    },
    "case03": {
        "label": "case03_bend_passive_core",
        "npy": THICK_BAR / "data" / "pilot_case03_bend_passive_core.npy",
        "reference_csv": THICK_BAR / "result" / "stage_minus1_abaqus" / "stage_minus1b_canonical" / "case03_bend_passive_core_rerun" / "stage_m1b_case03_bend_passive_core_voxel_centers.csv",
    },
    "case04": {
        "label": "case04_twist_45_135",
        "npy": THICK_BAR / "data" / "pilot_case04_twist_45_135.npy",
        "reference_csv": THICK_BAR / "result" / "stage_minus1_abaqus" / "stage_minus1b_canonical" / "case04_twist_45_135_rerun" / "stage_m1b_case04_twist_45_135_voxel_centers.csv",
    },
}


def parse_mesh(text: str) -> tuple[int, int, int]:
    parts = text.lower().replace("*", "x").split("x")
    if len(parts) != 3:
        raise ValueError("mesh must be like 6x3x3")
    return tuple(int(p) for p in parts)  # type: ignore[return-value]


def sanitize_job_name(name: str) -> str:
    """Match the job-name sanitization used inside run_thick_bar.py.

    Abaqus files are written by run_thick_bar.py, not by this helper. If the two
    scripts disagree on dash/space/dot handling, Abaqus can finish successfully
    while this script looks for the wrong `.sta/.odb` names and marks the run as
    failed. Keep this function in sync with run_thick_bar.py.
    """
    return str(name).replace(" ", "_").replace(".", "_").replace("-", "_")[:80]


def count_inp_mesh(inp_path: Path) -> tuple[int, int]:
    nodes = 0
    elements = 0
    section = None
    with inp_path.open(errors="ignore") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("*"):
                lower = stripped.lower()
                if lower.startswith("*node"):
                    section = "node"
                elif lower.startswith("*element"):
                    section = "element"
                else:
                    section = None
                continue
            if section == "node":
                nodes += 1
            elif section == "element":
                elements += 1
    return nodes, elements


def write_runtime_config(
    case_key: str,
    case: dict[str, object],
    mesh_xyz: tuple[int, int, int],
    output_dir: Path,
    element_type: str = "C3D8H",
    bc_type: str = "left_clamped",
    job_suffix: str | None = None,
    job_cpus: int = 1,
) -> tuple[Path, str]:
    mx, my, mz = mesh_xyz
    voxel_size = 2.0
    x_seed = voxel_size / mx
    y_seed = voxel_size / my
    z_seed = voxel_size / mz

    # Use the coarsest seed as baseline, then refine selected directions by
    # edge override. Using the finest seed globally silently creates near
    # uniform 6x6x6/8x8x8 meshes instead of the intended anisotropic mesh.
    global_seed = max(x_seed, y_seed, z_seed)

    suffix = f"_{job_suffix}" if job_suffix else ""
    job_name = sanitize_job_name(f"stage_m1c_{case_key}_{mx}x{my}x{mz}{suffix}")
    runtime = {
        "npy_file": str(case["npy"]),
        "design_index": 0,
        "job_name": job_name,
        "output_dir": str(output_dir),
        "save_csv": False,
        "config_overrides": {
            "geometry": {"voxel_size": voxel_size},
            "temperature": {"initial": 25.0, "final": 80.0},
            "mesh": {
                "global_seed": global_seed,
                "thickness_seed": z_seed,
                "z_divisions_per_voxel": mz,
                "element_type": element_type,
                "x_seed": x_seed,
                "y_seed": y_seed,
                "z_seed": z_seed,
            },
            "boundary_condition": {"type": bc_type},
            # Keep this configurable for capacity tests. For the production
            # dataset, many independent jobs usually outperform one large
            # multi-core job, but the optimal value must be measured per server.
            "simulation": {"num_cpus": int(job_cpus)},
            "contact": {"enable_contact": False},
        },
    }
    config_path = output_dir / f"runtime_config_{mx}x{my}x{mz}.json"
    output_dir.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(runtime, indent=2), encoding="utf-8")
    return config_path, job_name


def resolve_case(args: argparse.Namespace) -> tuple[str, dict[str, object], Path]:
    """Resolve either a built-in Stage -1 case or an arbitrary design file.

    The built-in case table is kept for regression comparability. Stage 0a
    smoke tests need arbitrary `.npy` designs, so `--design-npy` plus
    `--case-label` creates the same runtime config without adding more hard-coded
    cases to this Stage -1 helper.
    """
    if args.case:
        case = CASE_TABLE[args.case]
        return args.case, case, RESULT_ROOT

    if not args.design_npy or not args.case_label:
        raise ValueError("Use either --case, or both --design-npy and --case-label.")

    design_path = Path(args.design_npy).resolve()
    if not design_path.exists():
        raise FileNotFoundError(f"design npy not found: {design_path}")

    result_root = Path(args.result_root).resolve() if args.result_root else RESULT_ROOT
    case = {
        "label": args.case_label,
        "npy": design_path,
        "reference_csv": None,
    }
    safe_key = args.case_label.replace(" ", "_")
    return safe_key, case, result_root


def run_command(command: list[str], cwd: Path, log_path: Path, timeout: int | None = None) -> int:
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        proc = subprocess.run(command, cwd=str(cwd), stdout=handle, stderr=subprocess.STDOUT, timeout=timeout)
    return int(proc.returncode)


def abaqus_completed_successfully(sta_path: Path) -> bool:
    """Return True only when Abaqus explicitly reports successful completion.

    Abaqus can leave a partial ODB behind even when the `.sta` file ends with
    "THE ANALYSIS HAS NOT BEEN COMPLETED". Treating that ODB as valid corrupts
    mesh-convergence evidence, so convergence comparisons must be gated by the
    status file instead of by ODB existence alone.
    """
    if not sta_path.exists():
        return False
    text = sta_path.read_text(encoding="utf-8", errors="ignore").upper()
    return "THE ANALYSIS HAS COMPLETED SUCCESSFULLY" in text


def load_final_frame(csv_path: Path) -> dict[tuple[int, int, int], np.ndarray]:
    rows = []
    with csv_path.open(newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            rows.append(row)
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


def compare_voxel_csv(reference_csv: Path, candidate_csv: Path, voxel_size: float = 2.0) -> dict[str, float | int]:
    ref = load_final_frame(reference_csv)
    cand = load_final_frame(candidate_csv)
    keys = sorted(set(ref).intersection(cand))
    if not keys:
        raise ValueError("no common voxels for comparison")
    diffs = np.array([cand[key] - ref[key] for key in keys])
    norms = np.linalg.norm(diffs, axis=1)
    ref_norms = np.array([np.linalg.norm(ref[key]) for key in keys])
    rmse = float(math.sqrt(np.mean(norms ** 2)))
    comp_rmse = np.sqrt(np.mean(diffs ** 2, axis=0))
    rel = norms / np.maximum(ref_norms, 1.0e-12)
    return {
        "common_voxels": len(keys),
        "rmse_mm": rmse,
        "rmse_over_voxel_percent": rmse / voxel_size * 100.0,
        "rmse_x_mm": float(comp_rmse[0]),
        "rmse_y_mm": float(comp_rmse[1]),
        "rmse_z_mm": float(comp_rmse[2]),
        "mean_relative_error": float(np.mean(rel)),
        "max_error_mm": float(np.max(norms)),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", choices=sorted(CASE_TABLE), default=None)
    parser.add_argument("--design-npy", default=None, help="Optional custom design npy for Stage 0a smoke tests")
    parser.add_argument("--case-label", default=None, help="Label used for custom design output folders/jobs")
    parser.add_argument("--result-root", default=None, help="Optional result root for custom design runs")
    parser.add_argument("--mesh", required=True, help="mesh per voxel, e.g. 6x3x3")
    parser.add_argument("--timeout", type=int, default=7200)
    parser.add_argument("--skip-abaqus", action="store_true")
    parser.add_argument("--element-type", default="C3D8H", help="Abaqus element type, e.g. C3D8H or C3D8I")
    parser.add_argument("--bc-type", default="left_clamped", help="Boundary condition type")
    parser.add_argument("--result-tag", default=None, help="Optional result subfolder/job suffix for sensitivity runs")
    parser.add_argument("--job-cpus", type=int, default=1, help="Abaqus num_cpus used by this single job")
    parser.add_argument(
        "--reference-csv",
        default=None,
        help="Optional reference voxel-center CSV. Omit when BC or solver settings differ.",
    )
    args = parser.parse_args()

    mesh_xyz = parse_mesh(args.mesh)
    case_key, case, result_root = resolve_case(args)
    tag = args.result_tag
    folder_suffix = f"_{tag}" if tag else ""
    case_dir = result_root / f"{case['label']}_{args.mesh}{folder_suffix}"
    config_path, job_name = write_runtime_config(
        case_key,
        case,
        mesh_xyz,
        case_dir,
        element_type=args.element_type,
        bc_type=args.bc_type,
        job_suffix=tag,
        job_cpus=args.job_cpus,
    )

    summary = {
        "case": args.case or case_key,
        "case_label": case["label"],
        "mesh": args.mesh,
        "element_type": args.element_type,
        "bc_type": args.bc_type,
        "result_tag": args.result_tag,
        "job_name": job_name,
        "job_cpus": args.job_cpus,
        "output_dir": str(case_dir),
        "runtime_config": str(config_path),
        "design_npy": str(case["npy"]),
        "abaqus_return_code": None,
        "extract_return_code": None,
        "label_return_code": None,
        "abaqus_completed": None,
        "reference_csv": args.reference_csv,
        "inp_nodes": None,
        "inp_elements": None,
        "comparison": None,
    }

    if not args.skip_abaqus:
        t0 = time.time()
        abaqus_log = case_dir / "abaqus_console.log"
        cmd = [str(ABAQUS), "cae", f"noGUI={RUNNER}", "--", str(config_path)]
        summary["abaqus_return_code"] = run_command(cmd, PROJECT_ROOT.parent, abaqus_log, timeout=args.timeout)
        summary["abaqus_elapsed_seconds"] = round(time.time() - t0, 3)

    inp_path = case_dir / f"{job_name}.inp"
    if inp_path.exists():
        nodes, elements = count_inp_mesh(inp_path)
        summary["inp_nodes"] = nodes
        summary["inp_elements"] = elements

    odb_path = case_dir / f"{job_name}.odb"
    sta_path = case_dir / f"{job_name}.sta"
    summary["abaqus_completed"] = abaqus_completed_successfully(sta_path)
    candidate_csv = case_dir / f"{job_name}_voxel_centers.csv"
    if odb_path.exists() and summary["abaqus_completed"]:
        extract_log = case_dir / "extract_voxel_centers_console.log"
        extract_cmd = [
            str(ABAQUS), "python", str(EXTRACTOR), "--",
            str(odb_path), str(case["npy"]), str(candidate_csv),
            "--voxel_size", "2.0",
            "--design_index", "0",
            "--all_frames",
            "--temp_initial", "25",
            "--temp_final", "80",
        ]
        summary["extract_return_code"] = run_command(extract_cmd, PROJECT_ROOT.parent, extract_log, timeout=3600)

    if candidate_csv.exists() and summary["abaqus_completed"]:
        label_dir = case_dir / "labels"
        label_log = case_dir / "extract_labels_console.log"
        label_cmd = [
            sys.executable, str(LABEL_EXTRACTOR),
            "--csv", str(candidate_csv),
            "--output-dir", str(label_dir),
            "--case-name", f"{case['label']}_{args.mesh}",
        ]
        summary["label_return_code"] = run_command(label_cmd, PROJECT_ROOT.parent, label_log, timeout=600)
        if args.reference_csv:
            summary["comparison"] = compare_voxel_csv(Path(args.reference_csv), candidate_csv)

    summary_path = case_dir / "anisotropic_mesh_run_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
