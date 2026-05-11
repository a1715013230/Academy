# -*- coding: utf-8 -*-
"""Package all completed Stage 0b production labels for D0 dataset packing.

Run this on the remote Abaqus machine after Stage 0b production finishes. It
uses `stage0b_case_metrics.csv` to find completed production cases and packages
only small label/summary files. Heavy Abaqus files are intentionally excluded.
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
THICK_BAR = PROJECT_ROOT / "thick_bar"
RESULT_ROOT = THICK_BAR / "result" / "stage0b_demo_cases"
SUMMARY_DIR = RESULT_ROOT / "summary"
METRICS_CSV = SUMMARY_DIR / "stage0b_case_metrics.csv"
DEFAULT_OUTPUT = THICK_BAR / "result" / "remote_sync_small" / "stage0b_completed_production_labels.zip"


HEAVY_SUFFIXES = {".odb", ".cae", ".inp", ".sim", ".prt", ".mdl", ".stt", ".res", ".dat"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def completed_rows() -> list[dict[str, str]]:
    rows = read_csv(METRICS_CSV)
    return [row for row in rows if row.get("completed") == "True" and row.get("run_status") == "completed"]


def resolve_case_dir(row: dict[str, str]) -> Path | None:
    path = Path(row.get("production_output_dir", ""))
    if path.exists():
        return path
    fallback = RESULT_ROOT / path.name
    if fallback.exists():
        return fallback
    matches = sorted(RESULT_ROOT.glob(f"{row['case_id']}_*_6x4x4"))
    return matches[0] if matches else None


def package_files(folder: Path) -> Iterable[Path]:
    labels = folder / "labels"
    if labels.exists():
        yield from labels.glob("*")
    for name in ("anisotropic_mesh_run_summary.json",):
        path = folder / name
        if path.exists():
            yield path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--limit", type=int, default=None, help="Optional debug limit.")
    args = parser.parse_args()

    if not METRICS_CSV.exists():
        raise FileNotFoundError(METRICS_CSV)

    rows = completed_rows()
    if args.limit is not None:
        rows = rows[: args.limit]

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, object]] = []

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(METRICS_CSV, arcname=str(METRICS_CSV.relative_to(PROJECT_ROOT)))
        for extra in ("stage0b_summary.json", "stage0b_review_comparisons.csv"):
            path = SUMMARY_DIR / extra
            if path.exists():
                zf.write(path, arcname=str(path.relative_to(PROJECT_ROOT)))

        for row in rows:
            folder = resolve_case_dir(row)
            if folder is None:
                records.append({"case_id": row["case_id"], "status": "missing_case_dir", "files": 0})
                continue
            count = 0
            heavy = []
            for path in package_files(folder):
                if not path.is_file():
                    continue
                if path.suffix.lower() in HEAVY_SUFFIXES:
                    heavy.append(str(path))
                    continue
                zf.write(path, arcname=str(path.relative_to(PROJECT_ROOT)))
                count += 1
            status = "ok" if count >= 3 else "missing_label_files"
            records.append({"case_id": row["case_id"], "case_name": row["case_name"], "status": status, "files": count, "case_dir": str(folder), "heavy_skipped": heavy})

        manifest = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "project_root": str(PROJECT_ROOT),
            "source_metrics": str(METRICS_CSV),
            "completed_case_count": len(rows),
            "records": records,
            "note": "D0 lightweight label package. Excludes heavy Abaqus artifacts.",
        }
        zf.writestr(
            "thick_bar/result/remote_sync_small/stage0b_completed_production_labels_manifest.json",
            json.dumps(manifest, indent=2, ensure_ascii=False),
        )

    print(json.dumps({"output": str(output), "completed_case_count": len(rows), "records": records[:5], "record_count": len(records)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
