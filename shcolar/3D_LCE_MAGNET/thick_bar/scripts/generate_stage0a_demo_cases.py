# -*- coding: utf-8 -*-
"""Generate the Stage 0a thick-bar demo design set.

The script freezes a 30-case Go/No-Go design set for pose controllability:
10 historical pilot cases plus 20 additional canonical cases. It only writes
design arrays and a manifest; Abaqus execution is handled separately so design
definition stays auditable.

Material codes:
    0 = void
    1 = passive
    2 = LCE 0 deg
    3 = LCE 45 deg
    4 = LCE 90 deg
    5 = LCE 135 deg
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = DATA_DIR / "stage0a_demo_cases"
SHAPE = (30, 3, 3)


def blank(fill: int = 0) -> np.ndarray:
    """Return one initialized 30x3x3 design array."""
    return np.full(SHAPE, fill, dtype=np.int32)


def add_case(cases, name, category, design, purpose, source="new"):
    """Append a case with metadata after validating shape and material codes."""
    if design.shape != SHAPE:
        raise ValueError(f"{name}: expected shape {SHAPE}, got {design.shape}")
    unique = sorted(int(x) for x in np.unique(design))
    invalid = [x for x in unique if x not in (0, 1, 2, 3, 4, 5)]
    if invalid:
        raise ValueError(f"{name}: invalid material codes {invalid}")
    cases.append(
        {
            "case_name": name,
            "category": category,
            "source": source,
            "purpose": purpose,
            "design": design,
            "materials": unique,
            "void_fraction": float(np.mean(design == 0)),
            "passive_fraction": float(np.mean(design == 1)),
            "lce_fraction": float(np.mean(np.isin(design, [2, 3, 4, 5]))),
        }
    )


def load_pilot_cases():
    """Load the already validated 10 pilot cases from thick_bar/data."""
    pilot_names = [
        "pilot_case01_uniform_0deg",
        "pilot_case02_bend_top0_bot90",
        "pilot_case03_bend_passive_core",
        "pilot_case04_twist_45_135",
        "pilot_case05_bend_twist_coupled",
        "pilot_case06_s_shape",
        "pilot_case07_void_local_bend",
        "pilot_case08_graded_orientation",
        "pilot_case09_width_antisymmetric",
        "pilot_case10_void_twist",
    ]
    out = []
    for name in pilot_names:
        out.append((name, np.load(DATA_DIR / f"{name}.npy")))
    return out


def build_cases():
    cases = []

    pilot_category = {
        "pilot_case01_uniform_0deg": ("baseline", "uniform axial contraction baseline"),
        "pilot_case02_bend_top0_bot90": ("bending", "strong bending reference"),
        "pilot_case03_bend_passive_core": ("passive", "passive-core bending reference"),
        "pilot_case04_twist_45_135": ("twist", "strong twist reference"),
        "pilot_case05_bend_twist_coupled": ("bend_twist", "coupled bending and twisting reference"),
        "pilot_case06_s_shape": ("bending", "lengthwise S-shape bending reference"),
        "pilot_case07_void_local_bend": ("void", "local void perturbation reference"),
        "pilot_case08_graded_orientation": ("twist", "graded orientation twist reference"),
        "pilot_case09_width_antisymmetric": ("low_response", "low-response counterexample"),
        "pilot_case10_void_twist": ("void_twist", "void-assisted twist reference"),
    }
    for name, design in load_pilot_cases():
        category, purpose = pilot_category[name]
        add_case(cases, name, category, design, purpose, source="historical_pilot")

    # 11: uniform 90 deg. Complements uniform 0 deg.
    d = blank(4)
    add_case(cases, "stage0a_case11_uniform_90deg", "baseline", d, "uniform transverse director baseline")

    # 12: uniform 45 deg. Most sensitive off-axis thermal response.
    d = blank(3)
    add_case(cases, "stage0a_case12_uniform_45deg", "baseline", d, "uniform 45-degree off-axis sensitivity case")

    # 13: uniform 135 deg. Complements 45 deg.
    d = blank(5)
    add_case(cases, "stage0a_case13_uniform_135deg", "baseline", d, "uniform 135-degree off-axis sensitivity case")

    # 14: top 90 / bottom 0, opposite of pilot case02.
    d = blank(1)
    d[:, :, 2] = 4
    d[:, :, 1] = 1
    d[:, :, 0] = 2
    add_case(cases, "stage0a_case14_bend_top90_bot0", "bending", d, "reverse bending sign relative to top0/bottom90")

    # 15: side-to-side 0/90 split for lateral bending.
    d = blank(1)
    d[:, 0, :] = 2
    d[:, 1, :] = 1
    d[:, 2, :] = 4
    add_case(cases, "stage0a_case15_lateral_bend_0_90", "bending", d, "width-direction lateral bending")

    # 16: side-to-side 90/0 split.
    d = blank(1)
    d[:, 0, :] = 4
    d[:, 1, :] = 1
    d[:, 2, :] = 2
    add_case(cases, "stage0a_case16_lateral_bend_90_0", "bending", d, "reverse width-direction lateral bending")

    # 17: lengthwise alternating bending blocks.
    d = blank(1)
    d[:10, :, 2] = 2
    d[:10, :, 0] = 4
    d[10:20, :, 2] = 4
    d[10:20, :, 0] = 2
    d[20:, :, 2] = 2
    d[20:, :, 0] = 4
    add_case(cases, "stage0a_case17_three_block_s_bend", "bending", d, "three-block sign-changing bending")

    # 18: passive skin, active core.
    d = blank(2)
    d[:, 0, :] = 1
    d[:, 2, :] = 1
    d[:, 1, 1] = 3
    add_case(cases, "stage0a_case18_passive_side_skin", "passive", d, "passive side skin constraint with active core")

    # 19: passive top and bottom, active middle.
    d = blank(1)
    d[:, :, 1] = 3
    add_case(cases, "stage0a_case19_passive_shell_active_mid", "passive", d, "passive shell with off-axis active middle layer")

    # 20: passive diagonal rib.
    d = blank(2)
    for ix in range(SHAPE[0]):
        d[ix, ix % 3, ix % 3] = 1
    add_case(cases, "stage0a_case20_passive_helical_rib", "passive_twist", d, "passive helical rib perturbation")

    # 21: helical director pattern along length.
    d = blank(1)
    pattern = [2, 3, 4, 5]
    for ix in range(SHAPE[0]):
        d[ix, :, :] = pattern[ix % len(pattern)]
    add_case(cases, "stage0a_case21_helical_director_period4", "twist", d, "lengthwise periodic director rotation")

    # 22: two-start helix over cross-section.
    d = blank(1)
    for ix in range(SHAPE[0]):
        d[ix, :, 2] = 3 if ix % 2 == 0 else 5
        d[ix, :, 1] = 1
        d[ix, :, 0] = 5 if ix % 2 == 0 else 3
    add_case(cases, "stage0a_case22_alternating_twist_layers", "twist", d, "alternating 45/135 twist layers")

    # 23: twist without passive middle layer.
    d = blank(1)
    d[:, :, 2] = 3
    d[:, :, 1] = 2
    d[:, :, 0] = 5
    add_case(cases, "stage0a_case23_twist_no_passive_core", "twist", d, "test whether passive core is required for twist")

    # 24: bend and twist with passive quarter.
    d = blank(2)
    d[:, :, 2] = 3
    d[:, :, 0] = 4
    d[:, 0, 1] = 1
    add_case(cases, "stage0a_case24_bend_twist_passive_edge", "bend_twist", d, "coupled bend/twist with passive edge constraint")

    # 25: front half twist, back half bending.
    d = blank(1)
    d[:15, :, 2] = 3
    d[:15, :, 0] = 5
    d[15:, :, 2] = 2
    d[15:, :, 0] = 4
    add_case(cases, "stage0a_case25_twist_then_bend", "bend_twist", d, "serial combination: twist segment then bending segment")

    # 26: front half bending, back half twist.
    d = blank(1)
    d[:15, :, 2] = 2
    d[:15, :, 0] = 4
    d[15:, :, 2] = 3
    d[15:, :, 0] = 5
    add_case(cases, "stage0a_case26_bend_then_twist", "bend_twist", d, "serial combination: bending segment then twist segment")

    # 27: distributed central voids.
    d = blank(2)
    d[:, :, 2] = 2
    d[:, :, 0] = 4
    for ix in range(3, SHAPE[0], 6):
        d[ix : ix + 2, 1, 1] = 0
    add_case(cases, "stage0a_case27_distributed_core_voids", "void", d, "distributed center void perturbation")

    # 28: one-sided notch voids.
    d = blank(2)
    d[:, :, 2] = 3
    d[:, :, 0] = 5
    d[8:14, 0, :] = 0
    d[18:24, 2, :] = 0
    add_case(cases, "stage0a_case28_alternating_side_notches", "void_twist", d, "alternating side notches to test asymmetry")

    # 29: checkerboard extreme.
    d = blank(1)
    for ix in range(SHAPE[0]):
        for iy in range(SHAPE[1]):
            for iz in range(SHAPE[2]):
                d[ix, iy, iz] = [2, 3, 4, 5][(ix + iy + iz) % 4]
    add_case(cases, "stage0a_case29_checkerboard_extreme", "extreme", d, "extreme heterogeneous director pattern for stability test")

    # 30: passive-rich with active diagonal path.
    d = blank(1)
    for ix in range(SHAPE[0]):
        d[ix, ix % 3, (ix // 2) % 3] = 3 if ix % 2 == 0 else 5
    add_case(cases, "stage0a_case30_passive_rich_active_path", "extreme", d, "passive-rich design with sparse active diagonal path")

    return cases


def save_cases(cases):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest_rows = []
    for idx, case in enumerate(cases, start=1):
        npy_name = f"{idx:02d}_{case['case_name']}.npy"
        np.save(OUTPUT_DIR / npy_name, case["design"])
        row = {k: v for k, v in case.items() if k != "design"}
        row["index"] = idx
        row["npy_file"] = npy_name
        row["materials"] = " ".join(str(x) for x in row["materials"])
        manifest_rows.append(row)

    csv_path = OUTPUT_DIR / "stage0a_demo_manifest.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        fieldnames = [
            "index",
            "case_name",
            "category",
            "source",
            "purpose",
            "npy_file",
            "materials",
            "void_fraction",
            "passive_fraction",
            "lce_fraction",
        ]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(manifest_rows)

    json_path = OUTPUT_DIR / "stage0a_demo_manifest.json"
    json_path.write_text(json.dumps(manifest_rows, indent=2), encoding="utf-8")
    return csv_path, json_path


def main():
    cases = build_cases()
    if len(cases) != 30:
        raise RuntimeError(f"Expected 30 cases, got {len(cases)}")
    csv_path, json_path = save_cases(cases)
    print(f"Saved {len(cases)} Stage 0a demo cases to {OUTPUT_DIR}")
    print(f"Manifest CSV: {csv_path}")
    print(f"Manifest JSON: {json_path}")


if __name__ == "__main__":
    main()
