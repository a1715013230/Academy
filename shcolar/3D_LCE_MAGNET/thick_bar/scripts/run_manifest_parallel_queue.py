# -*- coding: utf-8 -*-
"""Generic Abaqus parallel queue runner for manifest-based design sets.

This reuses the same Abaqus execution backend as Stage 0b but allows later
datasets such as D1 to use their own manifest and output directory.
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
RUNNER = THICK_BAR / "scripts" / "run_anisotropic_mesh_convergence.py"


def read_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    for idx, row in enumerate(rows, start=1):
        row["_index"] = str(idx)
    return rows


def parse_indices(text: str | None, rows: list[dict[str, str]]) -> set[str]:
    if not text:
        return {row["case_id"] for row in rows}
    by_index = {int(row["_index"]): row["case_id"] for row in rows}
    valid = {row["case_id"] for row in rows}
    selected: set[str] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        upper = part.upper()
        if upper in valid:
            selected.add(upper)
        elif "-" in part and not upper.startswith(("S0B-", "D1-")):
            start, end = part.split("-", 1)
            for idx in range(int(start), int(end) + 1):
                selected.add(by_index[idx])
        else:
            selected.add(by_index[int(part)])
    return selected


def output_folder(result_root: Path, row: dict[str, str], mesh: str) -> Path:
    return result_root / f"{row['case_id']}_{row['case_name']}_{mesh}"


def is_completed(folder: Path) -> bool:
    summary = folder / "anisotropic_mesh_run_summary.json"
    if not summary.exists():
        return False
    try:
        data = json.loads(summary.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return bool(data.get("abaqus_completed")) and int(data.get("extract_return_code") or 0) == 0


def run_task(task: dict[str, Any], args: argparse.Namespace, design_dir: Path, result_root: Path) -> dict[str, Any]:
    row = task["row"]
    mesh = task["mesh"]
    folder = output_folder(result_root, row, mesh)
    if args.resume and is_completed(folder):
        return {"case_id": row["case_id"], "case_name": row["case_name"], "mesh": mesh, "status": "skipped_existing", "output_dir": str(folder)}

    log_dir = result_root / "_parallel_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{row['case_id']}_{row['case_name']}_{mesh}.log"
    design_path = design_dir / row["npy_file"]
    cmd = [
        sys.executable,
        str(RUNNER),
        "--design-npy",
        str(design_path),
        "--case-label",
        f"{row['case_id']}_{row['case_name']}",
        "--result-root",
        str(result_root),
        "--mesh",
        mesh,
        "--element-type",
        args.element_type,
        "--bc-type",
        args.bc_type,
        "--timeout",
        str(args.timeout),
        "--job-cpus",
        str(args.job_cpus),
    ]
    start = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), stdout=handle, stderr=subprocess.STDOUT)
    completed = is_completed(folder)
    return {
        "case_id": row["case_id"],
        "case_name": row["case_name"],
        "mesh": mesh,
        "job_cpus": args.job_cpus,
        "status": "completed" if proc.returncode == 0 and completed else "failed",
        "completed": bool(completed),
        "return_code": int(proc.returncode),
        "elapsed_seconds": round(time.time() - start, 3),
        "output_dir": str(folder),
        "log_path": str(log_path),
    }


def write_records(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8")
    if not records:
        return
    fields: list[str] = []
    for record in records:
        for key in record:
            if key not in fields:
                fields.append(key)
    with path.with_suffix(".csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def write_queue_summary(records: list[dict[str, Any]], path: Path) -> dict[str, Any]:
    """Write aggregate queue status without assuming every Abaqus case converges.

    D1/D2 datasets are expected to contain a small number of physically or
    numerically invalid designs. A single failed case should be recorded and
    skipped, not abort the remaining queue.
    """

    completed_status = {"completed", "skipped_existing"}
    failed_records = [record for record in records if record.get("status") not in completed_status]
    summary = {
        "records_path": str(path),
        "records_csv": str(path.with_suffix(".csv")),
        "attempted": len(records),
        "completed_or_existing": sum(1 for r in records if r.get("status") in completed_status),
        "completed": sum(1 for r in records if r.get("status") == "completed"),
        "skipped_existing": sum(1 for r in records if r.get("status") == "skipped_existing"),
        "failed": len(failed_records),
        "completion_rate": (sum(1 for r in records if r.get("status") in completed_status) / len(records)) if records else 0.0,
        "failed_cases": [
            {
                "case_id": record.get("case_id"),
                "case_name": record.get("case_name"),
                "mesh": record.get("mesh"),
                "status": record.get("status"),
                "return_code": record.get("return_code"),
                "log_path": record.get("log_path"),
                "output_dir": record.get("output_dir"),
                "error": record.get("error", ""),
            }
            for record in failed_records
        ],
    }
    summary_path = path.parent / f"{path.stem}_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    if failed_records:
        write_records(summary["failed_cases"], path.parent / f"{path.stem}_failed_cases.json")
    latest_path = path.parent / "manifest_parallel_queue_latest.json"
    latest_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--design-dir", required=True)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--job-cpus", type=int, default=2)
    parser.add_argument("--mesh", default="6x4x4")
    parser.add_argument("--indices", default=None)
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--timeout", type=int, default=14400)
    parser.add_argument("--element-type", default="C3D8H")
    parser.add_argument("--bc-type", default="left_clamped")
    parser.add_argument(
        "--strict-exit-code",
        action="store_true",
        help="Return non-zero when any case fails. Default records failures but exits 0 so long queues can finish.",
    )
    args = parser.parse_args()

    manifest = Path(args.manifest)
    design_dir = Path(args.design_dir)
    result_root = Path(args.result_root)
    rows = read_manifest(manifest)
    selected = parse_indices(args.indices, rows)
    tasks = []
    for row in rows:
        if row["case_id"] not in selected:
            continue
        if args.smoke and row.get("smoke_test", "0") != "1":
            continue
        tasks.append({"row": row, "mesh": args.mesh})

    queue_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    records_path = result_root / "summary" / f"manifest_parallel_queue_{queue_id}.json"

    if args.dry_run:
        planned = [
            {
                "case_id": task["row"]["case_id"],
                "case_name": task["row"]["case_name"],
                "mesh": task["mesh"],
                "design_path": str(design_dir / task["row"]["npy_file"]),
                "output_dir": str(output_folder(result_root, task["row"], task["mesh"])),
            }
            for task in tasks
        ]
        write_records(planned, records_path)
        print(json.dumps({"task_count": len(planned), "records_path": str(records_path)}, indent=2, ensure_ascii=False))
        return 0

    records: list[dict[str, Any]] = []
    print(f"[manifest-queue] tasks={len(tasks)} workers={args.workers} job_cpus={args.job_cpus} mesh={args.mesh}", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        future_map = {executor.submit(run_task, task, args, design_dir, result_root): task for task in tasks}
        for future in as_completed(future_map):
            task = future_map[future]
            try:
                record = future.result()
            except Exception as exc:  # noqa: BLE001 - queue must record the failed case and continue.
                row = task["row"]
                record = {
                    "case_id": row.get("case_id", ""),
                    "case_name": row.get("case_name", ""),
                    "mesh": task.get("mesh", ""),
                    "status": "failed_exception",
                    "completed": False,
                    "return_code": "",
                    "elapsed_seconds": "",
                    "output_dir": str(output_folder(result_root, row, task["mesh"])),
                    "log_path": "",
                    "error": repr(exc),
                }
            records.append(record)
            print(f"[manifest-queue] {record['case_id']} {record['mesh']} {record['status']} {record.get('elapsed_seconds', '')}", flush=True)
            write_records(records, records_path)
            write_queue_summary(records, records_path)

    summary = write_queue_summary(records, records_path)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 2 if args.strict_exit_code and summary["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
