# -*- coding: utf-8 -*-
"""Validate the D0 packed dataset before any model training.

This catches schema mistakes early: shape drift, NaN/Inf labels, non-unit
tangents, invalid material codes, and inconsistent manifest length.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = PROJECT_ROOT / "thick_bar_ml" / "data" / "d0_stage0b_debug"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", default=str(DEFAULT_DATASET))
    parser.add_argument("--report", default=None)
    args = parser.parse_args()

    root = Path(args.dataset_dir)
    arrays = {
        "designs": np.load(root / "designs.npy"),
        "centerlines": np.load(root / "centerlines.npy"),
        "tangents": np.load(root / "tangents.npy"),
        "twist": np.load(root / "twist.npy"),
    }
    manifest = read_csv(root / "manifest.csv")
    metadata = json.loads((root / "metadata.json").read_text(encoding="utf-8"))

    n = arrays["designs"].shape[0]
    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, value: Any) -> None:
        checks.append({"check": name, "passed": bool(passed), "value": value})

    add("sample_count_matches_manifest", n == len(manifest), {"n_arrays": n, "n_manifest": len(manifest)})
    add("design_shape", arrays["designs"].shape[1:] == (30, 3, 3), list(arrays["designs"].shape))
    add("centerline_shape", arrays["centerlines"].shape[1:] == (30, 3), list(arrays["centerlines"].shape))
    add("tangent_shape", arrays["tangents"].shape[1:] == (30, 3), list(arrays["tangents"].shape))
    add("twist_shape", arrays["twist"].shape[1:] == (30,), list(arrays["twist"].shape))
    add("finite_centerlines", np.isfinite(arrays["centerlines"]).all(), None)
    add("finite_tangents", np.isfinite(arrays["tangents"]).all(), None)
    add("finite_twist", np.isfinite(arrays["twist"]).all(), None)
    unique_codes = sorted(int(x) for x in np.unique(arrays["designs"]))
    add("material_codes_valid", set(unique_codes).issubset({0, 1, 2, 3, 4, 5}), unique_codes)

    norms = np.linalg.norm(arrays["tangents"], axis=2)
    max_norm_error = float(np.max(np.abs(norms - 1.0)))
    add("tangent_norm_close_to_one", max_norm_error < 1e-3, max_norm_error)

    report = {
        "dataset_dir": str(root),
        "sample_count": int(n),
        "metadata_sample_count": metadata.get("sample_count"),
        "checks": checks,
        "passed": all(item["passed"] for item in checks),
    }
    report_path = Path(args.report) if args.report else root / "validation_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
