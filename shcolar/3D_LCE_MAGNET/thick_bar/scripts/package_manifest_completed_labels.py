# -*- coding: utf-8 -*-
"""Package completed manifest-based Abaqus labels without heavy files.

This is the generic lightweight handoff script for D1/D2 runs. It scans a
manifest and result root, packages only completed case labels plus small JSON
summaries, and explicitly excludes Abaqus heavy artifacts.
"""

from __future__ import annotations

import argparse
import csv
import json
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[2]
HEAVY_SUFFIXES = {".odb", ".cae", ".inp", ".sim", ".prt", ".mdl", ".stt", ".res", ".dat", ".com", ".lck"}


def resolve_project_path(text: str) -> Path:
    """Resolve CLI paths relative to the project root.

    Remote PowerShell prompts pass project-relative paths such as
    `thick_bar/data/...`; resolving them here keeps archive paths stable and
    prevents `relative_to(PROJECT_ROOT)` failures.
    """

    path = Path(text)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path.resolve()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def case_folder(result_root: Path, row: dict[str, str], mesh: str) -> Path:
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


def package_files(folder: Path) -> Iterable[Path]:
    labels = folder / "labels"
    if labels.exists():
        yield from labels.glob("*")
    summary = folder / "anisotropic_mesh_run_summary.json"
    if summary.exists():
        yield summary


def zip_add_safe(zf: zipfile.ZipFile, path: Path, records: list[dict[str, object]], case_id: str) -> bool:
    if path.suffix.lower() in HEAVY_SUFFIXES:
        records.append({"case_id": case_id, "status": "heavy_skipped", "path": str(path)})
        return False
    zf.write(path, arcname=str(path.relative_to(PROJECT_ROOT)))
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mesh", default="6x4x4")
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()

    manifest = resolve_project_path(args.manifest)
    result_root = resolve_project_path(args.result_root)
    output = resolve_project_path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    rows = read_csv(manifest)
    if args.limit is not None:
        rows = rows[: args.limit]

    records: list[dict[str, object]] = []
    completed_count = 0
    failed_or_missing_count = 0

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(manifest, arcname=str(manifest.relative_to(PROJECT_ROOT)))
        summary_dir = result_root / "summary"
        if summary_dir.exists():
            for path in summary_dir.glob("manifest_parallel_queue_*.*"):
                if path.is_file() and path.suffix.lower() in {".json", ".csv"}:
                    zip_add_safe(zf, path, records, "QUEUE")

        for row in rows:
            folder = case_folder(result_root, row, args.mesh)
            if not folder.exists():
                failed_or_missing_count += 1
                records.append({"case_id": row["case_id"], "case_name": row["case_name"], "status": "missing_case_dir", "files": 0})
                continue
            if not is_completed(folder):
                failed_or_missing_count += 1
                records.append({"case_id": row["case_id"], "case_name": row["case_name"], "status": "not_completed", "files": 0, "case_dir": str(folder)})
                continue
            count = 0
            for path in package_files(folder):
                if path.is_file() and zip_add_safe(zf, path, records, row["case_id"]):
                    count += 1
            status = "ok" if count >= 3 else "missing_label_files"
            if status == "ok":
                completed_count += 1
            else:
                failed_or_missing_count += 1
            records.append({"case_id": row["case_id"], "case_name": row["case_name"], "status": status, "files": count, "case_dir": str(folder)})

        package_manifest = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "project_root": str(PROJECT_ROOT),
            "source_manifest": str(manifest),
            "result_root": str(result_root),
            "mesh": args.mesh,
            "row_count": len(rows),
            "completed_packaged_count": completed_count,
            "failed_or_missing_count": failed_or_missing_count,
            "records": records,
            "note": "Lightweight label package. Heavy Abaqus artifacts are excluded.",
        }
        zf.writestr(
            str((Path("thick_bar") / "result" / "remote_sync_small" / f"{output.stem}_manifest.json").as_posix()),
            json.dumps(package_manifest, indent=2, ensure_ascii=False),
        )

    print(
        json.dumps(
            {
                "output": str(output),
                "row_count": len(rows),
                "completed_packaged_count": completed_count,
                "failed_or_missing_count": failed_or_missing_count,
                "heavy_files": [],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
