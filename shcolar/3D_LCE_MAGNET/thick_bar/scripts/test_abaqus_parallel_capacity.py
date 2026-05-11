# -*- coding: utf-8 -*-
"""Benchmark safe Abaqus parallel job counts for the thick-bar workflow.

This script launches small batches of existing Stage 0b designs under the
frozen production setup (6x4x4 C3D8H + left_clamped). It is intentionally a
capacity test, not a dataset generator: every result is written under
``thick_bar/result/parallel_capacity_test`` with a unique trial tag so official
Stage 0b/D1 outputs are not polluted.

The tested unit is "many independent Abaqus jobs", because this project is
embarrassingly parallel. For the current medium-size model, the useful decision
is usually the number of simultaneous one-core jobs, not the number of cores per
single Abaqus job.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
RUNNER = THICK_BAR / "scripts" / "run_anisotropic_mesh_convergence.py"
MANIFEST = THICK_BAR / "data" / "stage0b_demo_cases" / "stage0b_demo_manifest.csv"
DESIGN_DIR = MANIFEST.parent
RESULT_ROOT = THICK_BAR / "result" / "parallel_capacity_test"

DEFAULT_CASE_IDS = ["S0B-002", "S0B-031", "S0B-061", "S0B-078", "S0B-091"]


def read_manifest() -> dict[str, dict[str, str]]:
    with MANIFEST.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    return {row["case_id"]: row for row in rows}


def parse_list(text: str) -> list[str]:
    result: list[str] = []
    for item in text.split(","):
        item = item.strip()
        if item:
            result.append(item)
    return result


def choose_auto_cases(manifest: dict[str, dict[str, str]], needed: int) -> list[str]:
    """Choose a deterministic mixed case pool large enough for high-worker tests.

    Capacity tests should include hard and easy jobs, but they should also be
    reproducible. The priority order uses smoke tests first, then high-priority
    review cases, then the remaining manifest order until enough cases exist.
    """
    rows = list(manifest.values())
    smoke = [row for row in rows if row.get("smoke_test", "0") == "1"]
    high = [row for row in rows if row.get("review_priority") == "high" and row not in smoke]
    rest = [row for row in rows if row not in smoke and row not in high]
    selected: list[str] = []
    for row in smoke + high + rest:
        case_id = row["case_id"]
        if case_id not in selected:
            selected.append(case_id)
        if len(selected) >= needed:
            break
    return selected


def completed_from_summary(summary_path: Path) -> bool:
    if not summary_path.exists():
        return False
    try:
        data = json.loads(summary_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return bool(data.get("abaqus_completed")) and int(data.get("extract_return_code") or 0) == 0


def find_summary(output_dir: Path) -> Path | None:
    candidates = sorted(output_dir.glob("anisotropic_mesh_run_summary.json"))
    return candidates[0] if candidates else None


def run_one(row: dict[str, str], trial_dir: Path, trial_name: str, timeout: int, job_cpus: int) -> dict[str, Any]:
    """Run one production-mesh Abaqus job and return a compact status record."""
    case_id = row["case_id"]
    case_name = row["case_name"]
    # Keep capacity-test paths short. Abaqus/CAE on Windows can fail before
    # solving when the working directory approaches legacy path-length limits.
    # The trial directory already records workers/job_cpus/timestamp, so the
    # per-case label only needs the case id plus the compact trial name.
    case_label = f"{case_id}_{trial_name}"
    design_path = DESIGN_DIR / row["npy_file"]
    log_dir = trial_dir / "_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{case_id}_{case_name}.log"

    cmd = [
        sys.executable,
        str(RUNNER),
        "--design-npy",
        str(design_path),
        "--case-label",
        case_label,
        "--result-root",
        str(trial_dir),
        "--mesh",
        "6x4x4",
        "--element-type",
        "C3D8H",
        "--bc-type",
        "left_clamped",
        "--timeout",
        str(timeout),
        "--job-cpus",
        str(job_cpus),
    ]

    start = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), stdout=handle, stderr=subprocess.STDOUT)

    output_dir = trial_dir / f"{case_label}_6x4x4"
    summary_path = find_summary(output_dir)
    completed = completed_from_summary(summary_path) if summary_path else False
    summary_data: dict[str, Any] = {}
    if summary_path:
        summary_data = json.loads(summary_path.read_text(encoding="utf-8"))

    return {
        "case_id": case_id,
        "case_name": case_name,
        "job_cpus": int(job_cpus),
        "return_code": int(proc.returncode),
        "completed": bool(completed),
        "elapsed_seconds": round(time.time() - start, 3),
        "output_dir": str(output_dir),
        "summary_path": str(summary_path) if summary_path else None,
        "log_path": str(log_path),
        "abaqus_return_code": summary_data.get("abaqus_return_code"),
        "extract_return_code": summary_data.get("extract_return_code"),
        "label_return_code": summary_data.get("label_return_code"),
        "inp_nodes": summary_data.get("inp_nodes"),
        "inp_elements": summary_data.get("inp_elements"),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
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


def run_trial(
    rows: list[dict[str, str]],
    workers: int,
    job_cpus: int,
    timeout: int,
    repeat: int,
    dry_run: bool,
) -> dict[str, Any]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # Compact trial names reduce Windows Abaqus path-length risk while keeping
    # all information required to interpret throughput results.
    trial_name = f"w{workers}_c{job_cpus}_r{repeat}_{timestamp}"
    trial_dir = RESULT_ROOT / trial_name
    trial_dir.mkdir(parents=True, exist_ok=True)

    selected_rows = rows[:workers]
    if dry_run:
        planned = [
            {
                "case_id": row["case_id"],
                "case_name": row["case_name"],
                "job_cpus": job_cpus,
                "design_npy": str(DESIGN_DIR / row["npy_file"]),
            }
            for row in selected_rows
        ]
        return {
            "trial_name": trial_name,
            "workers": workers,
            "job_cpus": job_cpus,
            "total_requested_cpus": workers * job_cpus,
            "repeat": repeat,
            "dry_run": True,
            "selected_cases": planned,
        }

    start = time.time()
    records: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures: list[Future[dict[str, Any]]] = [
            executor.submit(run_one, row, trial_dir, trial_name, timeout, job_cpus) for row in selected_rows
        ]
        for future in as_completed(futures):
            records.append(future.result())

    records.sort(key=lambda item: item["case_id"])
    completed = [row for row in records if row["completed"]]
    failed = [row for row in records if not row["completed"]]
    total_elapsed = round(time.time() - start, 3)
    mean_case_time = sum(row["elapsed_seconds"] for row in records) / len(records) if records else None
    throughput = len(completed) / (total_elapsed / 3600.0) if total_elapsed > 0 else None

    trial_summary = {
        "trial_name": trial_name,
        "workers": workers,
        "job_cpus": job_cpus,
        "total_requested_cpus": workers * job_cpus,
        "repeat": repeat,
        "case_count": len(records),
        "completed_count": len(completed),
        "failed_count": len(failed),
        "success_rate": len(completed) / len(records) if records else None,
        "total_elapsed_seconds": total_elapsed,
        "mean_case_elapsed_seconds": mean_case_time,
        "throughput_completed_cases_per_hour": throughput,
        "result_dir": str(trial_dir),
        "records": records,
    }

    (trial_dir / "capacity_trial_summary.json").write_text(
        json.dumps(trial_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_csv(trial_dir / "capacity_trial_records.csv", records)
    return trial_summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", default="1,2,4,8", help="Comma-separated worker counts to test.")
    parser.add_argument("--job-cpus", default="1", help="Comma-separated Abaqus num_cpus values per job.")
    parser.add_argument(
        "--case-ids",
        default=",".join(DEFAULT_CASE_IDS),
        help="Case ids used as the test pool. Use 'auto' to choose enough mixed cases for max(--workers).",
    )
    parser.add_argument("--timeout", type=int, default=14400)
    parser.add_argument("--repeat", type=int, default=1, help="Repeat each worker-count trial this many times.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned cases without launching Abaqus.")
    args = parser.parse_args()

    manifest = read_manifest()
    worker_counts = [int(item) for item in parse_list(args.workers)]
    job_cpu_counts = [int(item) for item in parse_list(args.job_cpus)]
    if args.case_ids.strip().lower() == "auto":
        case_ids = choose_auto_cases(manifest, max(worker_counts))
    else:
        case_ids = parse_list(args.case_ids)
    missing = [case_id for case_id in case_ids if case_id not in manifest]
    if missing:
        raise SystemExit(f"case ids not found in manifest: {missing}")

    case_pool = [manifest[case_id] for case_id in case_ids]
    if max(worker_counts) > len(case_pool):
        raise SystemExit(
            f"max workers ({max(worker_counts)}) exceeds available test cases ({len(case_pool)}). "
            "Provide more --case-ids or fewer --workers."
        )

    RESULT_ROOT.mkdir(parents=True, exist_ok=True)
    all_trials: list[dict[str, Any]] = []
    for repeat_idx in range(1, args.repeat + 1):
        for workers in worker_counts:
            for job_cpus in job_cpu_counts:
                print(f"[capacity] workers={workers} job_cpus={job_cpus} repeat={repeat_idx}", flush=True)
                trial = run_trial(case_pool, workers, job_cpus, args.timeout, repeat_idx, args.dry_run)
                all_trials.append(trial)

    summary = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "workers_tested": worker_counts,
        "job_cpus_tested": job_cpu_counts,
        "case_ids": case_ids,
        "timeout_seconds": args.timeout,
        "repeat": args.repeat,
        "dry_run": bool(args.dry_run),
        "recommendation_rule": (
            "Choose the workers/job_cpus pair with success_rate == 1.0 and best throughput. "
            "If two pairs have similar throughput, choose the one with fewer total_requested_cpus "
            "and lower mean_case_elapsed_seconds."
        ),
        "trials": all_trials,
    }
    (RESULT_ROOT / "parallel_capacity_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_csv(
        RESULT_ROOT / "parallel_capacity_summary.csv",
        [
            {
                "trial_name": trial.get("trial_name"),
                "workers": trial.get("workers"),
                "job_cpus": trial.get("job_cpus"),
                "total_requested_cpus": trial.get("total_requested_cpus"),
                "repeat": trial.get("repeat"),
                "case_count": trial.get("case_count"),
                "completed_count": trial.get("completed_count"),
                "failed_count": trial.get("failed_count"),
                "success_rate": trial.get("success_rate"),
                "total_elapsed_seconds": trial.get("total_elapsed_seconds"),
                "mean_case_elapsed_seconds": trial.get("mean_case_elapsed_seconds"),
                "throughput_completed_cases_per_hour": trial.get("throughput_completed_cases_per_hour"),
                "result_dir": trial.get("result_dir"),
            }
            for trial in all_trials
            if not trial.get("dry_run")
        ],
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
