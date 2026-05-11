# -*- coding: utf-8 -*-
"""Package lightweight Stage 0b label files for twist-pair verification.

This script is intended to run on the remote Abaqus machine after Stage 0b
production jobs finish. It deliberately packages only small label/summary files
needed for centerline-level validation; it excludes heavy Abaqus artifacts such
as ODB/CAE/INP files.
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
MANIFEST = THICK_BAR / "data" / "stage0b_demo_cases" / "stage0b_demo_manifest.csv"
PAIRS_CSV = RESULT_ROOT / "analysis" / "twist_encoding_pairs.csv"
DEFAULT_OUTPUT = THICK_BAR / "result" / "remote_sync_small" / "stage0b_twist_pair_labels.zip"


DEFAULT_CASE_IDS = [
    "S0B-008",
    "S0B-081",
    "S0B-009",
    "S0B-065",
    "S0B-075",
    "S0B-026",
    "S0B-069",
    "S0B-022",
    "S0B-089",
]


def read_manifest() -> dict[str, str]:
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(newline="", encoding="utf-8-sig") as handle:
        return {row["case_id"]: row["case_name"] for row in csv.DictReader(handle)}


def read_pair_case_ids(top_n: int) -> list[str]:
    if not PAIRS_CSV.exists():
        return []
    out: list[str] = []
    with PAIRS_CSV.open(newline="", encoding="utf-8-sig") as handle:
        for idx, row in enumerate(csv.DictReader(handle)):
            if idx >= top_n:
                break
            for key in ("case_a", "case_b"):
                case_id = row.get(key, "").strip()
                if case_id and case_id not in out:
                    out.append(case_id)
    return out


def case_dir(case_id: str, case_name: str | None, mesh: str) -> Path | None:
    if case_name:
        direct = RESULT_ROOT / f"{case_id}_{case_name}_{mesh}"
        if direct.exists():
            return direct
    matches = sorted(RESULT_ROOT.glob(f"{case_id}_*_{mesh}"))
    return matches[0] if matches else None


def small_files(folder: Path) -> Iterable[Path]:
    """Yield only files required for label verification and traceability."""
    labels = folder / "labels"
    if labels.exists():
        yield from labels.glob("*")
    for name in ("anisotropic_mesh_run_summary.json",):
        path = folder / name
        if path.exists():
            yield path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-ids", default=None, help="Comma-separated case ids. Defaults to top twist-pair cases.")
    parser.add_argument("--top-n-pairs", type=int, default=20, help="Read case ids from top N twist pairs when available.")
    parser.add_argument("--mesh", default="6x4x4")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()

    manifest = read_manifest()
    if args.case_ids:
        case_ids = [x.strip().upper() for x in args.case_ids.split(",") if x.strip()]
    else:
        case_ids = read_pair_case_ids(args.top_n_pairs) or DEFAULT_CASE_IDS

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    records: list[dict[str, object]] = []
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for case_id in case_ids:
            folder = case_dir(case_id, manifest.get(case_id), args.mesh)
            if folder is None:
                records.append({"case_id": case_id, "status": "missing_case_dir", "files": 0})
                continue
            count = 0
            for path in small_files(folder):
                if path.is_file():
                    # Store paths relative to project root so extraction at project
                    # root restores the original result directory layout.
                    zf.write(path, arcname=str(path.relative_to(PROJECT_ROOT)))
                    count += 1
            records.append({"case_id": case_id, "status": "ok" if count else "missing_label_files", "case_dir": str(folder), "files": count})

        if PAIRS_CSV.exists():
            zf.write(PAIRS_CSV, arcname=str(PAIRS_CSV.relative_to(PROJECT_ROOT)))

        manifest_payload = {
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "project_root": str(PROJECT_ROOT),
            "mesh": args.mesh,
            "case_ids": case_ids,
            "records": records,
            "note": "This package excludes heavy Abaqus ODB/CAE/INP artifacts.",
        }
        zf.writestr(
            "thick_bar/result/remote_sync_small/stage0b_twist_pair_labels_manifest.json",
            json.dumps(manifest_payload, indent=2, ensure_ascii=False),
        )

    print(json.dumps({"output": str(output), "case_count": len(case_ids), "records": records}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
