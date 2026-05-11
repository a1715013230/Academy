# -*- coding: utf-8 -*-
"""Generate D1 500-case design set and queue-compatible manifest.

This is a pragmatic D1 pilot generator built from the existing structured
`generate_dataset_500.py` design logic. It writes one `.npy` per case plus a
manifest compatible with the generic parallel queue runner.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[2]
THICK_BAR = PROJECT_ROOT / "thick_bar"
LEGACY_SCRIPT_DIR = THICK_BAR / "scripts"
DEFAULT_OUT = THICK_BAR / "data" / "d1_500_cases"

sys.path.insert(0, str(LEGACY_SCRIPT_DIR))
from generate_dataset_500 import add_voids, build_layer_libraries, build_pattern, is_connected  # noqa: E402


def design_hash(design: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(design).tobytes()).hexdigest()[:16]


def material_stats(design: np.ndarray) -> dict[str, Any]:
    return {
        "void_fraction": float(np.mean(design == 0)),
        "passive_fraction": float(np.mean(design == 1)),
        "lce_fraction": float(np.mean(np.isin(design, [2, 3, 4, 5]))),
        "nonvoid_count": int(np.sum(design != 0)),
        "materials": " ".join(str(int(x)) for x in sorted(np.unique(design))),
    }


def family_from_library(name: str) -> str:
    if name.startswith("bend"):
        return "bending"
    if name.startswith("twist"):
        return "twist"
    if name.startswith("coupled"):
        return "bend_twist"
    return "mixed"


def risk_tags(design: np.ndarray, family: str, void_ratio: float) -> str:
    tags: list[str] = []
    passive_fraction = float(np.mean(design == 1))
    if family == "bending":
        tags.append("strong_bending")
    if family == "twist":
        tags.append("strong_twist")
    if family == "bend_twist":
        tags.extend(["strong_bending", "strong_twist"])
    if passive_fraction > 0.6:
        tags.append("passive_rich")
    if void_ratio > 0.18:
        tags.append("void")
    return ";".join(tags) if tags else "none"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--seed", type=int, default=20260511)
    parser.add_argument("--count", type=int, default=500)
    args = parser.parse_args()

    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)

    libraries = build_layer_libraries()
    rows: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    case_index = 1

    # The legacy generator naturally produces 45 libraries x 10 patterns = 450
    # structured designs. We keep those and add deterministic variants until the
    # requested count is reached.
    variant_round = 0
    while case_index <= args.count:
        made_progress = False
        for lib_idx, (library_name, layers) in enumerate(libraries):
            for pattern_id in range(10):
                if case_index > args.count:
                    break
                rng = np.random.RandomState(args.seed + 1000 * variant_round + 100 * lib_idx + pattern_id)
                base = build_pattern(pattern_id, layers, rng)
                void_ratio = float(rng.uniform(0.05, 0.25 if variant_round == 0 else 0.18))
                design = add_voids(base, rng, void_ratio)
                if not is_connected(design):
                    continue
                h = design_hash(design)
                if h in seen_hashes:
                    continue
                seen_hashes.add(h)
                family = family_from_library(library_name)
                case_id = f"D1-{case_index:04d}"
                case_name = f"{library_name}_pattern{pattern_id:02d}_v{variant_round:02d}"
                npy_name = f"{case_id}_{case_name}.npy"
                np.save(out / npy_name, design.astype(np.uint8))
                stats = material_stats(design)
                rows.append(
                    {
                        "case_id": case_id,
                        "case_name": case_name,
                        "npy_file": npy_name,
                        "source_type": "structured_parametric",
                        "design_family": family,
                        "risk_tags": risk_tags(design, family, void_ratio),
                        "review_priority": "routine",
                        "run_8x4x4": "0",
                        "smoke_test": "1" if case_index <= 5 else "0",
                        "void_ratio_requested": round(void_ratio, 6),
                        "pattern_id": pattern_id,
                        "library_name": library_name,
                        "variant_round": variant_round,
                        "design_hash": h,
                        **stats,
                    }
                )
                case_index += 1
                made_progress = True
            if case_index > args.count:
                break
        if not made_progress:
            raise RuntimeError("Could not generate enough unique connected designs.")
        variant_round += 1

    manifest_csv = out / "d1_500_manifest.csv"
    with manifest_csv.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "dataset": "d1_500_cases",
        "count": len(rows),
        "seed": args.seed,
        "output_dir": str(out),
        "manifest_csv": str(manifest_csv),
        "families": {name: sum(1 for r in rows if r["design_family"] == name) for name in sorted({r["design_family"] for r in rows})},
    }
    (out / "d1_500_generation_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
