# -*- coding: utf-8 -*-
"""Generate the Stage 0b thick-bar demo design set.

Stage 0b is a controllability-envelope study, not a training dataset yet. This
script freezes 100 reproducible 30x3x3 designs with explicit sampling-source
labels and risk tags so later Abaqus failures can be traced back to design
families instead of being treated as random noise.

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
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
STAGE0A_DIR = DATA_DIR / "stage0a_demo_cases"
OUTPUT_DIR = DATA_DIR / "stage0b_demo_cases"
SHAPE = (30, 3, 3)
MATERIAL_CODES = (0, 1, 2, 3, 4, 5)
LCE_CODES = (2, 3, 4, 5)
SEED = 20260509


@dataclass
class Case:
    case_id: str
    case_name: str
    source_type: str
    design_family: str
    design: np.ndarray
    expected_behavior: str
    notes: str
    risk_tags: set[str] = field(default_factory=set)
    review_priority: str = "routine"
    run_8x4x4: bool = False
    smoke_test: bool = False


def blank(fill: int = 2) -> np.ndarray:
    return np.full(SHAPE, fill, dtype=np.int32)


def material_stats(design: np.ndarray) -> dict[str, float | str]:
    materials = sorted(int(x) for x in np.unique(design))
    return {
        "materials": " ".join(str(x) for x in materials),
        "void_fraction": float(np.mean(design == 0)),
        "passive_fraction": float(np.mean(design == 1)),
        "lce_fraction": float(np.mean(np.isin(design, LCE_CODES))),
    }


def design_hash(design: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(design).tobytes()).hexdigest()[:16]


def set_top_bottom(design: np.ndarray, top: int, bottom: int, middle: int = 1) -> np.ndarray:
    design[:, :, 2] = top
    design[:, :, 1] = middle
    design[:, :, 0] = bottom
    return design


def set_left_right(design: np.ndarray, left: int, right: int, middle: int = 1) -> np.ndarray:
    design[:, 0, :] = left
    design[:, 1, :] = middle
    design[:, 2, :] = right
    return design


def make_twist(top: int = 3, bottom: int = 5, middle: int = 1) -> np.ndarray:
    d = blank(middle)
    d[:, :, 2] = top
    d[:, :, 1] = middle
    d[:, :, 0] = bottom
    return d


def make_helical(period: int, include_passive_mid: bool = False) -> np.ndarray:
    d = blank(2)
    pattern = [2, 3, 4, 5]
    for ix in range(SHAPE[0]):
        mat = pattern[(ix // max(1, period)) % len(pattern)]
        d[ix, :, :] = mat
        if include_passive_mid:
            d[ix, :, 1] = 1
    return d


def add_void_slots(design: np.ndarray, starts: Iterable[int], side: int, width: int = 2) -> np.ndarray:
    for start in starts:
        stop = min(SHAPE[0], start + width)
        design[start:stop, side, :] = 0
    return design


def add_core_voids(design: np.ndarray, starts: Iterable[int], width: int = 1) -> np.ndarray:
    for start in starts:
        stop = min(SHAPE[0], start + width)
        design[start:stop, 1, 1] = 0
    return design


def add_passive_edge(design: np.ndarray, y: int = 0, z: int = 1) -> np.ndarray:
    design[:, y, z] = 1
    return design


def add_case(
    cases: list[Case],
    name: str,
    source_type: str,
    design_family: str,
    design: np.ndarray,
    expected_behavior: str,
    notes: str,
    risk_tags: Iterable[str] = (),
    review_priority: str = "routine",
    run_8x4x4: bool = False,
    smoke_test: bool = False,
) -> None:
    """Validate and append one case.

    The checks are intentionally strict because this manifest will control many
    Abaqus jobs. Invalid material codes or shape drift should fail before any
    expensive simulation starts.
    """
    if design.shape != SHAPE:
        raise ValueError(f"{name}: expected shape {SHAPE}, got {design.shape}")
    unique = sorted(int(x) for x in np.unique(design))
    invalid = [x for x in unique if x not in MATERIAL_CODES]
    if invalid:
        raise ValueError(f"{name}: invalid material codes {invalid}")
    if np.any(np.sum(design != 0, axis=(1, 2)) < 3):
        raise ValueError(f"{name}: a section has fewer than 3 non-void voxels")

    case_id = f"S0B-{len(cases) + 1:03d}"
    cases.append(
        Case(
            case_id=case_id,
            case_name=name,
            source_type=source_type,
            design_family=design_family,
            design=design.astype(np.int32, copy=True),
            expected_behavior=expected_behavior,
            notes=notes,
            risk_tags=set(risk_tags),
            review_priority=review_priority,
            run_8x4x4=run_8x4x4,
            smoke_test=smoke_test,
        )
    )


def build_rule_scan(cases: list[Case]) -> None:
    rule_defs = [
        ("rule_uniform_0deg_reference", "baseline", blank(2), "uniform axial contraction reference", "low-risk reference for Stage 0b normalization", set(), "routine", False),
        ("rule_bend_top0_bottom90_no_mid", "bending", set_top_bottom(blank(2), 2, 4, 2), "strong bending", "no passive middle layer", {"strong_bending"}, "high", True),
        ("rule_bend_top90_bottom0_no_mid", "bending", set_top_bottom(blank(4), 4, 2, 4), "reverse strong bending", "no passive middle layer", {"strong_bending"}, "high", True),
        ("rule_bend_top0_bottom90_passive_mid", "bending", set_top_bottom(blank(1), 2, 4, 1), "strong bending", "passive middle layer", {"strong_bending"}, "medium", False),
        ("rule_bend_lateral_0_90", "bending", set_left_right(blank(1), 2, 4, 1), "lateral bending", "width-direction split", {"strong_bending"}, "medium", False),
        ("rule_bend_lateral_90_0", "bending", set_left_right(blank(1), 4, 2, 1), "reverse lateral bending", "width-direction split", {"strong_bending"}, "medium", False),
        ("rule_bend_three_block_z", "bending", three_block_bend(z_axis=True), "S-like bending", "lengthwise sign-changing bending", {"strong_bending"}, "medium", False),
        ("rule_twist_45_135_passive_mid", "twist", make_twist(3, 5, 1), "strong twist", "45/135 with passive middle", {"strong_twist"}, "high", True),
        ("rule_twist_135_45_passive_mid", "twist", make_twist(5, 3, 1), "reverse strong twist", "135/45 with passive middle", {"strong_twist"}, "high", False),
        ("rule_twist_45_135_active_mid", "twist", make_twist(3, 5, 2), "strong twist", "active middle layer", {"strong_twist"}, "medium", False),
        ("rule_twist_helical_period2", "twist", make_helical(2, include_passive_mid=False), "distributed twist", "helical director period 2", {"strong_twist"}, "medium", False),
        ("rule_twist_helical_period4_passive_mid", "twist", make_helical(4, include_passive_mid=True), "distributed twist", "helical director period 4 with passive mid", {"strong_twist"}, "medium", False),
        ("rule_twist_checkerboard_xy", "twist", checkerboard(offset=0), "moderate twist", "checkerboard orientation", {"high_contrast"}, "medium", False),
        ("rule_coupled_twist_then_bend", "bend_twist", serial_twist_bend(split=12, twist_first=True), "bend-twist coupled", "twist segment then bend segment", {"strong_bending", "strong_twist"}, "high", True),
        ("rule_coupled_bend_then_twist", "bend_twist", serial_twist_bend(split=18, twist_first=False), "bend-twist coupled", "bend segment then twist segment", {"strong_bending", "strong_twist"}, "high", False),
        ("rule_coupled_overlap_45_top_90_bottom", "bend_twist", set_top_bottom(blank(2), 3, 4, 2), "bend-twist coupled", "off-axis top with transverse bottom", {"strong_bending", "strong_twist"}, "medium", False),
        ("rule_coupled_overlap_0_top_135_bottom", "bend_twist", set_top_bottom(blank(3), 2, 5, 3), "bend-twist coupled", "axial top with 135 bottom", {"strong_bending", "strong_twist"}, "medium", False),
        ("rule_coupled_periodic_blocks", "bend_twist", periodic_blocks([make_twist(3, 5, 2), set_top_bottom(blank(1), 2, 4, 1)], block=5), "bend-twist coupled", "alternating twist and bend blocks", {"strong_bending", "strong_twist"}, "high", False),
        ("rule_coupled_diagonal_orientation", "bend_twist", diagonal_orientation(), "bend-twist coupled", "diagonal cross-section orientation gradient", {"strong_twist"}, "medium", False),
        ("rule_passive_side_skin", "passive", passive_skin(active=3, side_skin=True), "passive constrained bend", "side passive skin", {"passive_rich"}, "medium", False),
        ("rule_passive_shell_active_core", "passive", passive_shell(active=3), "passive constrained off-axis response", "passive shell active core", {"passive_rich"}, "medium", False),
        ("rule_passive_top_bottom_active_mid", "passive", passive_top_bottom(active=2), "passive constrained axial response", "top/bottom passive", {"passive_rich"}, "routine", False),
        ("rule_passive_helical_rib", "passive_twist", passive_helical_rib(base=2), "low-amplitude passive twist", "single passive helical rib", set(), "routine", False),
        ("rule_void_core_sparse", "void", add_core_voids(set_top_bottom(blank(2), 2, 4, 2), [4, 10, 16, 22], width=1), "void-perturbed bending", "sparse core voids", {"void"}, "medium", False),
        ("rule_void_side_notch_twist", "void_twist", add_void_slots(make_twist(3, 5, 2), [7, 18], side=0, width=3), "void-assisted twist", "two side notches", {"void", "strong_twist"}, "high", True),
        ("rule_void_alternating_notches", "void_twist", alternating_notches(make_twist(3, 5, 2)), "void-assisted twist", "alternating side notches", {"void", "strong_twist"}, "high", False),
        ("rule_void_center_slot_bend", "void", add_core_voids(set_top_bottom(blank(2), 2, 4, 2), [12, 13, 14, 15], width=1), "void-perturbed strong bend", "center slot", {"void", "strong_bending"}, "medium", False),
        ("rule_extreme_checkerboard", "extreme", checkerboard(offset=1), "heterogeneous response", "orientation checkerboard", {"high_contrast"}, "medium", False),
        ("rule_extreme_passive_rich_path", "extreme", passive_rich_path(strong_twist=False), "low-response passive-rich path", "passive-rich active path", {"passive_rich"}, "high", True),
        ("rule_extreme_gradient_0_45_90", "extreme", gradient_sections([2, 3, 4]), "graded bending/twist response", "three-material length gradient", {"high_contrast"}, "medium", False),
    ]
    for item in rule_defs:
        name, family, design, behavior, notes, tags, priority, review = item
        add_case(cases, name, "rule_scan", family, design, behavior, notes, tags, priority, review)


def three_block_bend(z_axis: bool = True) -> np.ndarray:
    d = blank(1)
    blocks = [(0, 10, 2, 4), (10, 20, 4, 2), (20, 30, 2, 4)]
    for start, stop, a, b in blocks:
        if z_axis:
            d[start:stop, :, 2] = a
            d[start:stop, :, 0] = b
        else:
            d[start:stop, 0, :] = a
            d[start:stop, 2, :] = b
    return d


def serial_twist_bend(split: int, twist_first: bool) -> np.ndarray:
    twist = make_twist(3, 5, 2)
    bend = set_top_bottom(blank(1), 2, 4, 1)
    d = blank(1)
    if twist_first:
        d[:split] = twist[:split]
        d[split:] = bend[split:]
    else:
        d[:split] = bend[:split]
        d[split:] = twist[split:]
    return d


def periodic_blocks(patterns: list[np.ndarray], block: int) -> np.ndarray:
    d = blank(2)
    for ix in range(SHAPE[0]):
        src = patterns[(ix // block) % len(patterns)]
        d[ix] = src[ix]
    return d


def diagonal_orientation() -> np.ndarray:
    d = blank(2)
    for ix in range(SHAPE[0]):
        for iy in range(SHAPE[1]):
            for iz in range(SHAPE[2]):
                d[ix, iy, iz] = [2, 3, 4, 5][(iy + 2 * iz + ix // 5) % 4]
    return d


def checkerboard(offset: int) -> np.ndarray:
    d = blank(2)
    for ix in range(SHAPE[0]):
        for iy in range(SHAPE[1]):
            for iz in range(SHAPE[2]):
                d[ix, iy, iz] = [2, 3, 4, 5][(ix + iy + iz + offset) % 4]
    return d


def passive_skin(active: int, side_skin: bool) -> np.ndarray:
    d = blank(active)
    if side_skin:
        d[:, 0, :] = 1
        d[:, 2, :] = 1
    else:
        d[:, :, 0] = 1
        d[:, :, 2] = 1
    return d


def passive_shell(active: int) -> np.ndarray:
    d = blank(1)
    d[:, 1, 1] = active
    return d


def passive_top_bottom(active: int) -> np.ndarray:
    d = blank(active)
    d[:, :, 0] = 1
    d[:, :, 2] = 1
    return d


def passive_helical_rib(base: int) -> np.ndarray:
    d = blank(base)
    for ix in range(SHAPE[0]):
        d[ix, ix % 3, (ix // 2) % 3] = 1
    return d


def alternating_notches(design: np.ndarray) -> np.ndarray:
    d = design.copy()
    d[5:9, 0, :] = 0
    d[14:18, 2, :] = 0
    d[23:26, 0, :] = 0
    return d


def passive_rich_path(strong_twist: bool) -> np.ndarray:
    d = blank(1)
    for ix in range(SHAPE[0]):
        mat = 3 if (strong_twist and ix % 2 == 0) else 2
        d[ix, ix % 3, (ix // 3) % 3] = mat
        if strong_twist:
            d[ix, (ix + 1) % 3, (ix // 2) % 3] = 5
    return d


def gradient_sections(materials: list[int]) -> np.ndarray:
    d = blank(materials[0])
    block = SHAPE[0] // len(materials)
    for i, mat in enumerate(materials):
        start = i * block
        stop = SHAPE[0] if i == len(materials) - 1 else (i + 1) * block
        d[start:stop, :, :] = mat
    return d


def lhs_matrix(n: int, d: int, rng: np.random.Generator) -> np.ndarray:
    out = np.empty((n, d), dtype=float)
    for j in range(d):
        perm = rng.permutation(n)
        out[:, j] = (perm + rng.random(n)) / n
    return out


def sprinkle_materials(
    design: np.ndarray,
    rng: np.random.Generator,
    passive_prob: float,
    void_prob: float,
    lce_choices: list[int],
    allow_void: bool = True,
) -> np.ndarray:
    d = design.copy()
    for ix in range(SHAPE[0]):
        for iy in range(SHAPE[1]):
            for iz in range(SHAPE[2]):
                r = rng.random()
                if allow_void and r < void_prob:
                    d[ix, iy, iz] = 0
                elif r < void_prob + passive_prob:
                    d[ix, iy, iz] = 1
                elif rng.random() < 0.35:
                    d[ix, iy, iz] = int(rng.choice(lce_choices))

    # Keep every cross-section mechanically meaningful after stochastic edits.
    for ix in range(SHAPE[0]):
        if np.sum(d[ix] != 0) < 3:
            d[ix, :, :] = int(rng.choice(lce_choices))
    return d


def build_lhs(cases: list[Case], rng: np.random.Generator) -> None:
    lhs = lhs_matrix(30, 5, rng)
    families = ["bending", "twist", "bend_twist", "passive", "void"]
    for i, row in enumerate(lhs, start=1):
        family = families[min(int(row[0] * len(families)), len(families) - 1)]
        passive_prob = 0.02 + 0.28 * row[1]
        void_prob = min(0.12, 0.14 * row[2])
        block = 3 + int(row[3] * 6)
        choices = [2, 3, 4, 5]
        rng.shuffle(choices)

        if family == "bending":
            base = set_top_bottom(blank(1), choices[0], choices[2], 1)
            behavior = "stratified bending"
            tags = {"strong_bending"}
        elif family == "twist":
            base = make_twist(choices[1], choices[3], 1 if row[4] < 0.5 else 2)
            behavior = "stratified twist"
            tags = {"strong_twist"}
        elif family == "bend_twist":
            base = periodic_blocks(
                [make_twist(choices[1], choices[3], 2), set_top_bottom(blank(1), choices[0], choices[2], 1)],
                block=block,
            )
            behavior = "stratified bend-twist"
            tags = {"strong_bending", "strong_twist"}
        elif family == "passive":
            base = passive_skin(active=choices[0], side_skin=row[4] < 0.5)
            behavior = "passive-constrained response"
            tags = {"passive_rich"} if np.mean(base == 1) > 0.5 else set()
            void_prob *= 0.5
        else:
            base = set_top_bottom(blank(2), choices[0], choices[2], choices[1])
            base = add_core_voids(base, range(3 + i % 4, SHAPE[0], 7), width=1)
            behavior = "void-perturbed response"
            tags = {"void"}

        d = sprinkle_materials(base, rng, passive_prob, void_prob, choices, allow_void=True)
        stats = material_stats(d)
        if stats["void_fraction"] > 0.15:
            d[d == 0] = int(choices[0])
        add_case(
            cases,
            f"lhs_{i:02d}_{family}",
            "lhs_stratified",
            family,
            d,
            behavior,
            f"lhs row {i}; passive_prob={passive_prob:.3f}; void_prob={void_prob:.3f}; block={block}",
            tags,
            "medium" if family in {"bend_twist", "twist"} else "routine",
            run_8x4x4=(i % 10 == 0 or family == "bend_twist" and i % 3 == 0),
        )


def load_stage0a_design(index: int) -> np.ndarray:
    matches = sorted(STAGE0A_DIR.glob(f"{index:02d}_*.npy"))
    if not matches:
        raise FileNotFoundError(f"Stage 0a case {index:02d} not found")
    return np.load(matches[0])


def perturb_design(design: np.ndarray, rng: np.random.Generator, rate: float, allow_void: bool) -> np.ndarray:
    d = design.copy()
    n_voxels = int(np.prod(SHAPE))
    n_change = max(1, int(round(rate * n_voxels)))
    flat_indices = rng.choice(n_voxels, size=n_change, replace=False)
    choices = np.array([1, 2, 3, 4, 5] if not allow_void else [0, 1, 2, 3, 4, 5], dtype=np.int32)
    flat = d.reshape(-1)
    for idx in flat_indices:
        current = flat[idx]
        new_choices = choices[choices != current]
        flat[idx] = int(rng.choice(new_choices))
    d = flat.reshape(SHAPE)
    if np.mean(d == 0) > 0.15:
        void_idx = np.argwhere(d == 0)
        rng.shuffle(void_idx)
        for ix, iy, iz in void_idx[int(0.15 * n_voxels) :]:
            d[ix, iy, iz] = int(rng.choice([2, 3, 4, 5]))
    for ix in range(SHAPE[0]):
        if np.sum(d[ix] != 0) < 3:
            d[ix, :, :] = int(rng.choice([2, 3, 4, 5]))
    return d


def build_local_perturbations(cases: list[Case], rng: np.random.Generator) -> None:
    seeds = [2, 4, 5, 8, 10, 12, 14, 17, 20, 23, 25, 26, 28, 29, 30]
    for i, idx in enumerate(seeds, start=1):
        base = load_stage0a_design(idx)
        allow_void = idx in {7, 10, 28}
        rate = 0.04 + 0.005 * (i % 5)
        d = perturb_design(base, rng, rate=rate, allow_void=allow_void)
        if idx in {2, 14, 17}:
            family, behavior, tags = "bending", "local perturbation around strong bending", {"strong_bending"}
        elif idx in {4, 8, 10, 23, 28}:
            family, behavior, tags = "twist", "local perturbation around strong twist", {"strong_twist"}
        elif idx in {5, 25, 26}:
            family, behavior, tags = "bend_twist", "local perturbation around coupled response", {"strong_bending", "strong_twist"}
        else:
            family, behavior, tags = "extreme", "local perturbation around boundary sample", {"high_contrast"}
        if np.mean(d == 0) > 0:
            tags.add("void")
        add_case(
            cases,
            f"local_{i:02d}_from_stage0a_{idx:02d}",
            "local_perturbation",
            family,
            d,
            behavior,
            f"perturbed Stage 0a case {idx:02d}; rate={rate:.3f}",
            tags,
            "high" if i in {1, 2, 3, 5, 10} else "medium",
            run_8x4x4=i in {1, 2, 3, 5, 10},
            smoke_test=i == 1,
        )


def build_boundary_extremes(cases: list[Case]) -> None:
    twist_flip = make_twist(3, 5, 2)
    twist_flip[10:20, :, 2] = 5
    twist_flip[10:20, :, 0] = 3
    twist_passive_flip = make_twist(3, 5, 1)
    twist_passive_flip[12:22, :, 2] = 5
    twist_passive_flip[12:22, :, 0] = 3
    passive_rich_two_paths = passive_rich_path(strong_twist=False)
    for ix in range(SHAPE[0]):
        passive_rich_two_paths[ix, (ix + 1) % 3, (ix // 4) % 3] = 4
    void_twist_boundary = make_twist(3, 5, 2)
    void_twist_boundary[4:7, 2, :] = 0
    void_twist_boundary[16:20, 0, :] = 0
    void_twist_boundary[25:28, 1, 1] = 0
    defs = [
        ("boundary_max_bend_top0_bottom90", "bending", set_top_bottom(blank(3), 2, 4, 3), "max bending probe", {"strong_bending"}, "high", True),
        ("boundary_max_lateral_bend", "bending", set_left_right(blank(2), 2, 4, 2), "max lateral bending probe", {"strong_bending"}, "high", False),
        ("boundary_max_twist_no_passive", "twist", twist_flip, "max twist without passive", {"strong_twist"}, "high", True),
        ("boundary_max_twist_with_passive", "twist", twist_passive_flip, "max twist with passive mid", {"strong_twist"}, "high", False),
        ("boundary_high_contrast_checker", "extreme", checkerboard(offset=2), "high contrast director", {"high_contrast"}, "medium", False),
        ("boundary_passive_rich_low_twist", "passive", passive_rich_two_paths, "passive-rich low twist", {"passive_rich"}, "high", True),
        ("boundary_passive_shell_135", "passive", passive_shell(active=5), "passive shell off-axis", {"passive_rich"}, "medium", False),
        ("boundary_void_long_side_slot", "void", add_void_slots(set_top_bottom(blank(2), 2, 4, 2), [10], side=0, width=6), "long side void bend", {"void", "strong_bending"}, "medium", False),
        ("boundary_void_twist_notches", "void_twist", void_twist_boundary, "void twist boundary", {"void", "strong_twist"}, "high", True),
        ("boundary_serial_twist_bend_10", "bend_twist", serial_twist_bend(split=10, twist_first=True), "serial coupled boundary", {"strong_bending", "strong_twist"}, "high", False),
        ("boundary_serial_bend_twist_20", "bend_twist", serial_twist_bend(split=20, twist_first=False), "serial coupled boundary", {"strong_bending", "strong_twist"}, "high", False),
        ("boundary_gradient_0_45_90_135", "extreme", gradient_sections([2, 3, 4, 5]), "four-block gradient", {"high_contrast"}, "medium", False),
        ("boundary_passive_top_bottom_45", "passive", passive_top_bottom(active=3), "passive top-bottom active 45", {"passive_rich"}, "medium", False),
        ("boundary_void_core_twist", "void_twist", add_core_voids(make_twist(3, 5, 2), [5, 11, 17, 23], width=1), "void core twist", {"void", "strong_twist"}, "high", False),
        ("boundary_antiphase_twist_blocks", "twist", periodic_blocks([make_twist(3, 5, 2), make_twist(5, 3, 2)], block=6), "anti-phase twist blocks", {"strong_twist"}, "medium", False),
    ]
    for name, family, design, behavior, tags, priority, review in defs:
        add_case(cases, name, "boundary_extreme", family, design, behavior, "boundary/extreme controlled probe", tags, priority, review)


def build_risk_probes(cases: list[Case]) -> None:
    for i in range(1, 7):
        d = serial_twist_bend(split=8 + i * 2, twist_first=i % 2 == 0)
        add_passive_edge(d, y=i % 3, z=1)
        add_case(
            cases,
            f"risk_{i:02d}_passive_edge_coupled",
            "risk_probe",
            "bend_twist",
            d,
            "high-risk passive-edge bend-twist",
            "controlled probe of case24-like family",
            {"passive_edge_bend_twist", "strong_bending", "strong_twist"},
            "high",
            run_8x4x4=i in {1, 4},
            smoke_test=i == 1,
        )

    add_case(
        cases,
        "risk_07_void_twist_asymmetric",
        "risk_probe",
        "void_twist",
        add_void_slots(make_twist(3, 5, 2), [4, 14, 23], side=2, width=2),
        "void-assisted twist risk",
        "asymmetric void slots",
        {"void", "strong_twist"},
        "high",
        True,
    )
    add_case(
        cases,
        "risk_08_void_bend_core",
        "risk_probe",
        "void",
        add_core_voids(set_top_bottom(blank(2), 2, 4, 2), [6, 12, 18, 24], width=2),
        "void-assisted bending risk",
        "wide core voids but section remains connected",
        {"void", "strong_bending"},
        "medium",
        False,
    )
    add_case(
        cases,
        "risk_09_high_contrast_short_blocks",
        "risk_probe",
        "extreme",
        periodic_blocks([checkerboard(0), checkerboard(1)], block=2),
        "high contrast short blocks",
        "tests abrupt orientation transitions",
        {"high_contrast"},
        "medium",
        False,
    )
    add_case(
        cases,
        "risk_10_passive_rich_strong_twist",
        "risk_probe",
        "passive",
        passive_rich_path(strong_twist=True),
        "passive-rich strong twist risk",
        "capped high-passive strong-twist probe",
        {"passive_rich", "strong_twist"},
        "high",
        True,
    )


def assign_smoke_tests(cases: list[Case]) -> None:
    wanted = {
        "rule_scan": "rule_bend_top0_bottom90_no_mid",
        "lhs_stratified": None,
        "local_perturbation": None,
        "boundary_extreme": "boundary_max_twist_no_passive",
        "risk_probe": "risk_01_passive_edge_coupled",
    }
    used: set[str] = {case.case_name for case in cases if case.smoke_test}
    for source, name in wanted.items():
        selected = None
        for case in cases:
            if case.case_name == name or (name is None and case.source_type == source):
                selected = case
                break
        if selected and selected.case_name not in used:
            selected.smoke_test = True
            selected.run_8x4x4 = True
            selected.review_priority = "high"
            used.add(selected.case_name)


def enforce_review_sampling(cases: list[Case]) -> None:
    # Every tenth case gets a review run unless already covered by high-risk rules.
    for i, case in enumerate(cases, start=1):
        if i % 10 == 0:
            case.run_8x4x4 = True
            if case.review_priority == "routine":
                case.review_priority = "medium"


def validate_cases(cases: list[Case]) -> None:
    if len(cases) != 100:
        raise RuntimeError(f"Expected 100 cases, got {len(cases)}")
    source_counts: dict[str, int] = {}
    hashes: set[str] = set()
    for case in cases:
        source_counts[case.source_type] = source_counts.get(case.source_type, 0) + 1
        h = design_hash(case.design)
        if h in hashes:
            raise RuntimeError(f"Duplicate design detected at {case.case_id} {case.case_name}")
        hashes.add(h)
    expected = {
        "rule_scan": 30,
        "lhs_stratified": 30,
        "local_perturbation": 15,
        "boundary_extreme": 15,
        "risk_probe": 10,
    }
    if source_counts != expected:
        raise RuntimeError(f"Unexpected source counts: {source_counts}")

    passive_edge_coupled = sum("passive_edge_bend_twist" in case.risk_tags for case in cases)
    if passive_edge_coupled > 10:
        raise RuntimeError(f"passive_edge_bend_twist count {passive_edge_coupled} exceeds 10")

    passive_strong_twist = 0
    for case in cases:
        stats = material_stats(case.design)
        if float(stats["passive_fraction"]) > 0.6 and "strong_twist" in case.risk_tags:
            passive_strong_twist += 1
    if passive_strong_twist > 5:
        raise RuntimeError(f"passive>0.6 + strong_twist count {passive_strong_twist} exceeds 5")

    smoke = sum(case.smoke_test for case in cases)
    if smoke != 5:
        raise RuntimeError(f"Expected 5 smoke tests, got {smoke}")


def build_cases() -> list[Case]:
    rng = np.random.default_rng(SEED)
    cases: list[Case] = []
    build_rule_scan(cases)
    build_lhs(cases, rng)
    build_local_perturbations(cases, rng)
    build_boundary_extremes(cases)
    build_risk_probes(cases)
    assign_smoke_tests(cases)
    enforce_review_sampling(cases)
    validate_cases(cases)
    return cases


def manifest_row(case: Case, npy_file: str) -> dict[str, object]:
    stats = material_stats(case.design)
    tags = sorted(case.risk_tags)
    return {
        "case_id": case.case_id,
        "case_name": case.case_name,
        "source_type": case.source_type,
        "design_family": case.design_family,
        "npy_file": npy_file,
        "materials": stats["materials"],
        "void_fraction": stats["void_fraction"],
        "passive_fraction": stats["passive_fraction"],
        "lce_fraction": stats["lce_fraction"],
        "risk_tags": ";".join(tags) if tags else "none",
        "expected_behavior": case.expected_behavior,
        "review_priority": case.review_priority,
        "run_8x4x4": int(case.run_8x4x4),
        "smoke_test": int(case.smoke_test),
        "design_hash": design_hash(case.design),
        "notes": case.notes,
    }


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError("No rows to write")
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_readme(rows: list[dict[str, object]], summary: dict[str, object]) -> None:
    readme = OUTPUT_DIR / "README.md"
    text = f"""# Stage 0b Demo Cases

This directory stores the reproducible input designs for Stage 0b. Abaqus raw
outputs belong under `thick_bar/result/stage0b_demo_cases/`, not here.

## Fixed generation settings

- Shape: `30×3×3`
- Material codes: `0=void`, `1=passive`, `2=LCE 0deg`, `3=LCE 45deg`, `4=LCE 90deg`, `5=LCE 135deg`
- Random seed: `{SEED}`
- Total cases: `{summary['case_count']}`
- Smoke tests: `{summary['smoke_test_count']}`
- 8×4×4 review-marked cases: `{summary['review_count']}`

## Sampling distribution

| source_type | count |
|---|---:|
{chr(10).join(f"| {k} | {v} |" for k, v in summary['source_counts'].items())}

## Risk constraints

| constraint | value |
|---|---:|
| passive-edge + strong bend-twist coupled | {summary['risk_counts']['passive_edge_bend_twist']} / 100 |
| passive fraction > 0.6 and strong twist | {summary['risk_counts']['passive_gt_0p6_strong_twist']} / 100 |
| max void fraction | {summary['max_void_fraction']:.4f} |

## Files

- `stage0b_demo_manifest.csv`: main manifest for batch scripts.
- `stage0b_demo_manifest.json`: same metadata in JSON.
- `stage0b_generation_summary.json`: generation checks and counts.
- `S0B-xxx_<case_name>.npy`: design arrays.
"""
    readme.write_text(text, encoding="utf-8")


def save_cases(cases: list[Case]) -> dict[str, object]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for case in cases:
        npy_file = f"{case.case_id}_{case.case_name}.npy"
        np.save(OUTPUT_DIR / npy_file, case.design)
        rows.append(manifest_row(case, npy_file))

    write_csv(OUTPUT_DIR / "stage0b_demo_manifest.csv", rows)
    (OUTPUT_DIR / "stage0b_demo_manifest.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    source_counts: dict[str, int] = {}
    family_counts: dict[str, int] = {}
    risk_counts: dict[str, int] = {
        "passive_edge_bend_twist": 0,
        "passive_gt_0p6_strong_twist": 0,
        "void": 0,
        "strong_twist": 0,
        "strong_bending": 0,
    }
    for case in cases:
        source_counts[case.source_type] = source_counts.get(case.source_type, 0) + 1
        family_counts[case.design_family] = family_counts.get(case.design_family, 0) + 1
        stats = material_stats(case.design)
        if "passive_edge_bend_twist" in case.risk_tags:
            risk_counts["passive_edge_bend_twist"] += 1
        if float(stats["passive_fraction"]) > 0.6 and "strong_twist" in case.risk_tags:
            risk_counts["passive_gt_0p6_strong_twist"] += 1
        for tag in ["void", "strong_twist", "strong_bending"]:
            if tag in case.risk_tags:
                risk_counts[tag] += 1

    summary = {
        "case_count": len(cases),
        "seed": SEED,
        "shape": list(SHAPE),
        "source_counts": source_counts,
        "family_counts": family_counts,
        "risk_counts": risk_counts,
        "review_count": int(sum(case.run_8x4x4 for case in cases)),
        "smoke_test_count": int(sum(case.smoke_test for case in cases)),
        "max_void_fraction": float(max(material_stats(case.design)["void_fraction"] for case in cases)),
        "max_passive_fraction": float(max(material_stats(case.design)["passive_fraction"] for case in cases)),
        "manifest_csv": str(OUTPUT_DIR / "stage0b_demo_manifest.csv"),
        "manifest_json": str(OUTPUT_DIR / "stage0b_demo_manifest.json"),
    }
    (OUTPUT_DIR / "stage0b_generation_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    write_readme(rows, summary)
    return summary


def main() -> int:
    cases = build_cases()
    summary = save_cases(cases)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
