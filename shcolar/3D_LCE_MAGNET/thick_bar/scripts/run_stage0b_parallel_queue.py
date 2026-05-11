# -*- coding: utf-8 -*-
"""Parallel Stage 0b Abaqus job queue.

This is the production queue runner used after `test_abaqus_parallel_capacity.py`
identifies a stable `workers x job_cpus` combination. It keeps one Abaqus job per
process and delegates the actual Abaqus + extraction work to
`run_anisotropic_mesh_convergence.py`, so it stays consistent with the existing
Stage 0b serial runner.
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
SUMMARIZER = THICK_BAR / "scripts" / "run_stage0b_batch.py"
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
    case_id_by_index = {int(row["index"]): row["case_id"] for row in rows}
    valid_case_ids = {row["case_id"] for row in rows}
    selected: set[str] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        upper = part.upper()
        if upper in valid_case_ids:
            selected.add(upper)
        elif "-" in part and not upper.startswith("S0B-"):
            start, end = part.split("-", 1)
            for idx in range(int(start), int(end) + 1):
                selected.add(case_id_by_index[idx])
        else:
            selected.add(case_id_by_index[int(part)])
    return selected


def should_review(row: dict[str, str]) -> bool:
    return row.get("run_8x4x4", "0") == "1"


def output_folder(row: dict[str, str], mesh: str) -> Path:
    return RESULT_ROOT / f"{row['case_id']}_{row['case_name']}_{mesh}"


def is_completed(folder: Path) -> bool:
    summary = folder / "anisotropic_mesh_run_summary.json"
    if not summary.exists():
        return False
    try:
        data = json.loads(summary.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return bool(data.get("abaqus_completed")) and int(data.get("extract_return_code") or 0) == 0


def build_tasks(rows: list[dict[str, str]], args: argparse.Namespace) -> list[dict[str, Any]]:
    selected = parse_indices(args.indices, rows)
    tasks: list[dict[str, Any]] = []
    for row in rows:
        if row["case_id"] not in selected:
            continue
        if args.smoke and row.get("smoke_test", "0") != "1":
            continue
        if args.only in {"production", "both"}:
            tasks.append({"row": row, "mesh": PRODUCTION_MESH, "kind": "production"})
        if args.only in {"review", "both"} and should_review(row):
            tasks.append({"row": row, "mesh": REVIEW_MESH, "kind": "review"})
    return tasks


def run_task(task: dict[str, Any], job_cpus: int, timeout: int, resume: bool) -> dict[str, Any]:
    row = task["row"]
    mesh = task["mesh"]
    folder = output_folder(row, mesh)
    if resume and is_completed(folder):
        return {
            "case_id": row["case_id"],
            "case_name": row["case_name"],
            "mesh": mesh,
            "kind": task["kind"],
            "status": "skipped_existing",
            "output_dir": str(folder),
            "return_code": 0,
        }

    design_path = DESIGN_DIR / row["npy_file"]
    log_dir = RESULT_ROOT / "_parallel_logs"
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
        "--job-cpus",
        str(job_cpus),
    ]

    start = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), stdout=handle, stderr=subprocess.STDOUT)
    completed = is_completed(folder)
    return {
        "case_id": row["case_id"],
        "case_name": row["case_name"],
        "mesh": mesh,
        "kind": task["kind"],
        "job_cpus": job_cpus,
        "status": "completed" if proc.returncode == 0 and completed else "failed",
        "output_dir": str(folder),
        "return_code": int(proc.returncode),
        "completed": bool(completed),
        "elapsed_seconds": round(time.time() - start, 3),
        "log_path": str(log_path),
    }


def write_records(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    if not records:
        return
    csv_path = path.with_suffix(".csv")
    fieldnames: list[str] = []
    for record in records:
        for key in record:
            if key not in fieldnames:
                fieldnames.append(key)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def run_summarizer() -> int:
    cmd = [sys.executable, str(SUMMARIZER), "--mode", "summarize"]
    proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    return int(proc.returncode)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--job-cpus", type=int, default=1)
    parser.add_argument("--only", choices=["production", "review", "both"], default="production")
    parser.add_argument("--indices", default=None, help="Case ids or numeric ranges, e.g. S0B-002,31-35")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--timeout", type=int, default=14400)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-summarize", action="store_true")
    args = parser.parse_args()

    rows = read_manifest()
    tasks = build_tasks(rows, args)
    queue_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = RESULT_ROOT / "summary" / f"stage0b_parallel_queue_{queue_id}.json"

    if args.dry_run:
        planned = [
            {
                "case_id": task["row"]["case_id"],
                "case_name": task["row"]["case_name"],
                "kind": task["kind"],
                "mesh": task["mesh"],
                "output_dir": str(output_folder(task["row"], task["mesh"])),
            }
            for task in tasks
        ]
        write_records(planned, log_path)
        print(json.dumps({"task_count": len(planned), "tasks": planned}, indent=2, ensure_ascii=False))
        return 0

    print(
        f"[stage0b-parallel] tasks={len(tasks)} workers={args.workers} job_cpus={args.job_cpus} only={args.only}",
        flush=True,
    )
    records: list[dict[str, Any]] = []
    start = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures: list[Future[dict[str, Any]]] = [
            executor.submit(run_task, task, args.job_cpus, args.timeout, args.resume) for task in tasks
        ]
        for future in as_completed(futures):
            record = future.result()
            records.append(record)
            print(
                f"[{record['status']}] {record['case_id']} {record['mesh']} elapsed={record.get('elapsed_seconds')}",
                flush=True,
            )

    records.sort(key=lambda item: (item["case_id"], item["mesh"]))
    completed = [item for item in records if item.get("status") in {"completed", "skipped_existing"}]
    failed = [item for item in records if item.get("status") == "failed"]
    aggregate = {
        "queue_id": queue_id,
        "workers": args.workers,
        "job_cpus": args.job_cpus,
        "only": args.only,
        "task_count": len(records),
        "completed_or_skipped_count": len(completed),
        "failed_count": len(failed),
        "elapsed_seconds": round(time.time() - start, 3),
        "records": records,
    }
    write_records([aggregate], log_path.with_name(f"stage0b_parallel_queue_summary_{queue_id}.json"))
    write_records(records, log_path)

    if not args.no_summarize:
        aggregate["summarizer_return_code"] = run_summarizer()

    print(json.dumps({k: v for k, v in aggregate.items() if k != "records"}, indent=2, ensure_ascii=False))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())

