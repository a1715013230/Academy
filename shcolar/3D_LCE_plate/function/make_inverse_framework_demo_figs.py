#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Generate inverse-framework demo figures from a real NPZ sample.

Rules used in this script:
1) all outputs are standalone SVG files
2) displacement figures are always rendered as minimal 3D surfaces
3) material designs are rendered as separate layer files
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, ListedColormap
from matplotlib.patches import Rectangle


CFG: Dict[str, object] = {
    "dataset_npz": r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp2_materials_corot&abs.npz",
    "sample_index": 12,
    "material_key": "inBinary",
    "disp_key": "disp_corot_z",
    "target_h": 16,
    "target_w": 16,
    "num_disp_starts": 5,
    "num_material_candidates": 5,
    "seed": 42,
    "weird_scan_limit": 0,
    "output_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig\inverse_framework_demo",
    # full framework outputs for multiple samples (each sample -> one folder)
    "framework_num_samples": 2,
    "framework_sample_indices": [],
    "framework_out_subdir": "framework_samples",
    # xyz-decomposition cloud maps
    "enable_xyz_decomp": True,
    "xyz_num_samples": 1,
    "xyz_sample_indices": [],
    "xyz_out_subdir": "xyz_decomp_samples",
    "disp_x_keys": ["disp_abs_x", "disp_corot_x"],
    "disp_y_keys": ["disp_abs_y", "disp_corot_y"],
    "disp_z_keys": ["disp_abs_z", "disp_corot_z"],
    # Blue-white-red diverging palette (editorial style).
    "xyz_cmap_colors": ["#2D6EA3", "#F1F1EE", "#B83B52"],
    # Use smooth diverging map for xyz decomposition.
    "xyz_non_gradient": False,
    "xyz_discrete_colors": ["#3D79B8", "#C74E6E"],
    "xyz_show_grid": False,
    "xyz_grid_color": "#e8e4de",
    "xyz_grid_lw": 0.40,
    "xyz_figsize": (2.55, 2.25),
    "save_svg": True,
}


THEME: Dict[str, str] = {
    # Keep one coherent purple-green family across material and displacement plots.
    "active": "#744865",
    "passive": "#8FB79E",
    "grid": "#DDD8CF",
    "text": "#1E232B",
}


def _setup_rcparams() -> None:
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "axes.unicode_minus": False,
        }
    )


def _save_fig(fig: plt.Figure, out_base: Path, save_svg: bool) -> Path:
    out_base.parent.mkdir(parents=True, exist_ok=True)
    out_svg = out_base.with_suffix(".svg")
    if save_svg:
        fig.savefig(out_svg, format="svg", bbox_inches="tight", pad_inches=0.02, transparent=True)
    plt.close(fig)
    return out_svg


def _cleanup_legacy_outputs(out_dir: Path, xyz_out_subdir: str = "xyz_decomp_samples") -> None:
    legacy_names = [
        "inverse_target_displacement.png",
        "inverse_target_displacement.svg",
        "inverse_displacement_starts.png",
        "inverse_displacement_starts.svg",
        "inverse_material_candidates.png",
        "inverse_material_candidates.svg",
        "inverse_material_optimization_story.png",
        "inverse_material_optimization_story.svg",
        "inverse_disp_start_00_3d.svg",
    ]
    for name in legacy_names:
        p = out_dir / name
        if p.exists() and p.is_file():
            p.unlink()
    # Old material files without per-layer suffix.
    for p in out_dir.glob("inverse_material_candidate_[0-9][0-9].svg"):
        p.unlink()
    for p in out_dir.glob("inverse_material_stage_*.svg"):
        if "_layer" not in p.name:
            p.unlink()
    # Remove all prior displacement-start renders to avoid stale style leftovers.
    for p in out_dir.glob("inverse_disp_start_[0-9][0-9]_3d.svg"):
        p.unlink()
    # Remove optional per-start material files from previous runs.
    for p in out_dir.glob("inverse_start_material_[0-9][0-9]_layer[12].svg"):
        p.unlink()
    xyz_dir = out_dir / str(xyz_out_subdir)
    if xyz_dir.exists() and xyz_dir.is_dir():
        shutil.rmtree(xyz_dir, ignore_errors=True)


def _read_npz_array(npz_path: Path, key: str) -> np.ndarray:
    with np.load(str(npz_path), allow_pickle=False) as data:
        if key not in data.files:
            raise KeyError(f"Key '{key}' not found in {npz_path}. Available keys: {list(data.files)}")
        return np.asarray(data[key])


def _read_npz_first(npz_path: Path, key_candidates: List[str]) -> Tuple[np.ndarray, str]:
    with np.load(str(npz_path), allow_pickle=False) as data:
        for key in key_candidates:
            if key in data.files:
                return np.asarray(data[key]), str(key)
        raise KeyError(
            f"None of keys {key_candidates} found in {npz_path}. Available keys: {list(data.files)}"
        )


def _parse_index_list(text: str) -> List[int]:
    t = str(text).strip()
    if not t:
        return []
    toks = t.replace(";", ",").replace(" ", ",").split(",")
    out: List[int] = []
    for tok in toks:
        tok = tok.strip()
        if not tok:
            continue
        try:
            out.append(int(tok))
        except Exception:
            continue
    return out


def _to_binary_layer(layer: np.ndarray) -> np.ndarray:
    arr = np.asarray(layer, dtype=np.float32)
    mx = float(np.max(arr))
    if mx > 1.5:
        return (arr > 1.0).astype(np.uint8)
    return (arr > 0.5).astype(np.uint8)


def _extract_material_layers(arr: np.ndarray, sample_index: int, expected_hw: int = 15) -> np.ndarray:
    a = np.asarray(arr)
    n = int(expected_hw)
    s = int(max(0, sample_index))

    out: np.ndarray
    if a.ndim == 4:
        # (H, W, C, N)
        if a.shape[0] == n and a.shape[1] == n:
            s = min(s, a.shape[3] - 1)
            c = min(2, a.shape[2])
            out = np.transpose(a[:, :, :c, s], (2, 0, 1))
        # (N, C, H, W)
        elif a.shape[2] == n and a.shape[3] == n:
            s = min(s, a.shape[0] - 1)
            c = min(2, a.shape[1])
            out = a[s, :c, :, :]
        # (N, H, W, C)
        elif a.shape[1] == n and a.shape[2] == n:
            s = min(s, a.shape[0] - 1)
            c = min(2, a.shape[3])
            out = np.transpose(a[s, :, :, :c], (2, 0, 1))
        else:
            raise ValueError(f"Unsupported material shape: {a.shape}")
    elif a.ndim == 3:
        # (2, H, W) or (H, W, 2)
        if a.shape[0] in (1, 2) and a.shape[1] == n and a.shape[2] == n:
            out = a[:2, :, :]
        elif a.shape[0] == n and a.shape[1] == n and a.shape[2] in (1, 2):
            out = np.transpose(a[:, :, :2], (2, 0, 1))
        else:
            raise ValueError(f"Unsupported material shape: {a.shape}")
    elif a.ndim == 2:
        if a.shape != (n, n):
            raise ValueError(f"Expected ({n},{n}) material, got {a.shape}")
        out = np.stack([a, a], axis=0)
    else:
        raise ValueError(f"Unsupported material ndim={a.ndim}")

    if out.shape[0] == 1:
        out = np.concatenate([out, out], axis=0)

    l0 = _to_binary_layer(out[0])
    l1 = _to_binary_layer(out[1])
    return np.stack([l0, l1], axis=0).astype(np.uint8)


def _extract_disp_field(arr: np.ndarray, sample_index: int) -> np.ndarray:
    a = np.asarray(arr, dtype=np.float32)
    s = int(max(0, sample_index))

    if a.ndim == 4:
        # (H, W, C, N)
        if a.shape[2] in (1, 2, 3):
            s = min(s, a.shape[3] - 1)
            return np.asarray(a[:, :, 0, s], dtype=np.float32)
        # (N, C, H, W)
        if a.shape[1] in (1, 2, 3):
            s = min(s, a.shape[0] - 1)
            return np.asarray(a[s, 0, :, :], dtype=np.float32)
        # (N, H, W, C)
        s = min(s, a.shape[0] - 1)
        return np.asarray(a[s, :, :, 0], dtype=np.float32)

    if a.ndim == 3:
        # (H, W, N)
        if a.shape[0] > 4 and a.shape[1] > 4:
            s = min(s, a.shape[2] - 1)
            return np.asarray(a[:, :, s], dtype=np.float32)
        # (N, H, W)
        s = min(s, a.shape[0] - 1)
        return np.asarray(a[s, :, :], dtype=np.float32)

    if a.ndim == 2:
        return np.asarray(a, dtype=np.float32)

    raise ValueError(f"Unsupported displacement shape: {a.shape}")


def _estimate_disp_sample_count(arr: np.ndarray) -> int:
    a = np.asarray(arr)
    if a.ndim == 4:
        if a.shape[2] in (1, 2, 3):
            return int(a.shape[3])
        if a.shape[1] in (1, 2, 3):
            return int(a.shape[0])
        return int(a.shape[0])
    if a.ndim == 3:
        if a.shape[0] > 4 and a.shape[1] > 4:
            return int(a.shape[2])
        return int(a.shape[0])
    if a.ndim == 2:
        return 1
    raise ValueError(f"Unsupported displacement shape: {a.shape}")


def _downsample_to_hw(field: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    src = np.asarray(field, dtype=np.float32)
    if src.shape == (out_h, out_w):
        return src
    ys = np.linspace(0, src.shape[0] - 1, out_h).round().astype(np.int64)
    xs = np.linspace(0, src.shape[1] - 1, out_w).round().astype(np.int64)
    return src[np.ix_(ys, xs)].astype(np.float32)


def _laplacian_energy(z: np.ndarray) -> float:
    zz = np.asarray(z, dtype=np.float32)
    p = np.pad(zz, ((1, 1), (1, 1)), mode="edge")
    lap = (
        p[1:-1, 2:]
        + p[1:-1, :-2]
        + p[2:, 1:-1]
        + p[:-2, 1:-1]
        - 4.0 * p[1:-1, 1:-1]
    )
    return float(np.mean(np.abs(lap)))


def _weirdness_score(z: np.ndarray) -> float:
    zz = np.asarray(z, dtype=np.float32)
    amp = float(np.std(zz))
    rough = _laplacian_energy(zz)
    zmin = float(np.min(zz))
    zmax = float(np.max(zz))
    spread = zmax - zmin
    centered = zz - float(np.mean(zz))
    skew_like = float(np.mean(np.abs(centered) ** 3)) ** (1.0 / 3.0)
    return 1.45 * rough + 0.55 * amp + 0.25 * spread + 0.20 * skew_like


def _select_weird_disp_indices(
    disp_raw: np.ndarray,
    num_pick: int,
    out_h: int,
    out_w: int,
    seed: int,
    scan_limit: int,
    fallback_index: int,
) -> List[int]:
    n_all = _estimate_disp_sample_count(disp_raw)
    if n_all <= 1:
        return [0]

    k = max(1, int(num_pick))
    rng = np.random.default_rng(int(seed))
    n_scan = min(int(n_all), max(k, int(scan_limit)))
    if n_scan >= n_all:
        scan_indices = np.arange(n_all, dtype=np.int64)
    else:
        scan_indices = np.sort(rng.choice(n_all, size=n_scan, replace=False))

    scored: List[Tuple[float, int]] = []
    for idx in scan_indices:
        zz = _extract_disp_field(disp_raw, sample_index=int(idx))
        zz = _downsample_to_hw(zz, out_h=out_h, out_w=out_w)
        scored.append((_weirdness_score(zz), int(idx)))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked = [idx for _, idx in scored[:k]]
    if not picked:
        picked = [int(np.clip(fallback_index, 0, n_all - 1))]

    # Fill if scan_limit < requested amount.
    if len(picked) < k:
        for idx in range(n_all):
            if idx not in picked:
                picked.append(int(idx))
            if len(picked) >= k:
                break
    return picked[:k]


def _neighbor_sum(mask: np.ndarray) -> np.ndarray:
    m = np.asarray(mask, dtype=np.uint8)
    p = np.pad(m, ((1, 1), (1, 1)), mode="edge")
    s = np.zeros_like(m, dtype=np.int32)
    for dy in range(3):
        for dx in range(3):
            s += p[dy : dy + m.shape[0], dx : dx + m.shape[1]]
    return s


def _majority_filter(mask: np.ndarray, iters: int = 1) -> np.ndarray:
    out = np.asarray(mask, dtype=np.uint8).copy()
    for _ in range(max(1, int(iters))):
        s = _neighbor_sum(out)
        out = (s >= 5).astype(np.uint8)
    return out


def _make_material_candidates(base_layers: np.ndarray, count: int, seed: int) -> List[np.ndarray]:
    rng = np.random.default_rng(int(seed))
    base = np.asarray(base_layers, dtype=np.uint8)
    out: List[np.ndarray] = [base.copy()]
    h, w = int(base.shape[1]), int(base.shape[2])

    for k in range(1, max(1, int(count))):
        cand = base.copy()
        for li in range(2):
            # global sparse flips
            p_flip = 0.010 + 0.006 * k
            flips = rng.random((h, w)) < p_flip
            cand[li][flips] = 1 - cand[li][flips]

            # one local patch perturbation
            ph = int(rng.integers(2, 5))
            pw = int(rng.integers(2, 5))
            y0 = int(rng.integers(0, h - ph + 1))
            x0 = int(rng.integers(0, w - pw + 1))
            cand[li, y0 : y0 + ph, x0 : x0 + pw] = 1 - cand[li, y0 : y0 + ph, x0 : x0 + pw]

        out.append(cand)
    return out


def _make_disp_starts(target_disp: np.ndarray, count: int, seed: int) -> List[np.ndarray]:
    rng = np.random.default_rng(int(seed))
    z = np.asarray(target_disp, dtype=np.float32)
    out: List[np.ndarray] = [z.copy()]
    std = float(np.std(z) + 1e-8)
    h, w = int(z.shape[0]), int(z.shape[1])
    zmin = float(np.min(z))
    zmax = float(np.max(z))
    zspan = float(zmax - zmin + 1e-8)

    for k in range(1, max(1, int(count))):
        zz = z.copy()
        if k == 1:
            gx = np.linspace(0.0, 2.5 * np.pi, w, dtype=np.float32)[None, :]
            gy = np.linspace(0.0, 2.0 * np.pi, h, dtype=np.float32)[:, None]
            zz = 0.88 * zz + 0.28 * std * (0.7 * np.sin(gx) + 0.9 * np.cos(gy))
        elif k == 2:
            gx = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
            gy = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
            saddle = gx * gx - 1.2 * gy * gy
            zz = 0.85 * zz + 0.30 * std * saddle
        elif k == 3:
            yy, xx = np.mgrid[0:h, 0:w]
            c1y = float(rng.uniform(0.20 * h, 0.40 * h))
            c1x = float(rng.uniform(0.15 * w, 0.40 * w))
            c2y = float(rng.uniform(0.55 * h, 0.80 * h))
            c2x = float(rng.uniform(0.60 * w, 0.85 * w))
            r1 = float(rng.uniform(0.10 * min(h, w), 0.16 * min(h, w)))
            r2 = float(rng.uniform(0.12 * min(h, w), 0.18 * min(h, w)))
            bump1 = np.exp(-((yy - c1y) ** 2 + (xx - c1x) ** 2) / (2.0 * r1 * r1)).astype(np.float32)
            bump2 = np.exp(-((yy - c2y) ** 2 + (xx - c2x) ** 2) / (2.0 * r2 * r2)).astype(np.float32)
            zz = 0.86 * zz + 0.32 * std * (1.2 * bump1 - 0.9 * bump2)
        else:
            noise = rng.normal(size=z.shape).astype(np.float32)
            p = np.pad(noise, ((1, 1), (1, 1)), mode="edge")
            smooth = (
                p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:]
                + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:]
                + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
            ) / 9.0
            zz = 0.88 * zz + (0.20 + 0.02 * k) * std * smooth.astype(np.float32)

        # Normalize disturbance so shape differs but amplitude stays moderate.
        delta = zz - z
        target_delta_std = (0.18 + 0.025 * float(min(k, 4))) * std
        delta_std = float(np.std(delta) + 1e-8)
        zz = z + delta * (target_delta_std / delta_std)
        zz = np.clip(zz, zmin - 0.22 * zspan, zmax + 0.22 * zspan)
        out.append(zz.astype(np.float32))
    return out


def _hamming(a: np.ndarray, b: np.ndarray) -> float:
    aa = np.asarray(a, dtype=np.uint8).ravel()
    bb = np.asarray(b, dtype=np.uint8).ravel()
    return float(np.mean(aa != bb))


def _make_optimization_story(candidates: List[np.ndarray], anchor: np.ndarray) -> List[np.ndarray]:
    # Pick a non-trivial initial candidate (farthest from anchor).
    dists = [_hamming(c, anchor) for c in candidates]
    init = candidates[int(np.argmax(dists))].copy()

    grad_like = init.copy()
    for li in range(2):
        # Pull toward anchor in local consensus regions.
        s_anchor = _neighbor_sum(anchor[li])
        pull = (s_anchor >= 6) & (grad_like[li] != anchor[li])
        grad_like[li][pull] = anchor[li][pull]

    disc_like = grad_like.copy()
    for li in range(2):
        disc_like[li] = _majority_filter(disc_like[li], iters=1)

    final = disc_like.copy()
    for li in range(2):
        # Final smoothing while preserving anchor core.
        smooth = _majority_filter(final[li], iters=1)
        core = _neighbor_sum(anchor[li]) >= 7
        final[li] = np.where(core, anchor[li], smooth).astype(np.uint8)

    return [init, grad_like, disc_like, final]


def _material_cmap() -> ListedColormap:
    return ListedColormap([THEME["passive"], THEME["active"]])


def _surface_cmap_muted() -> LinearSegmentedColormap:
    # Unified purple-green map for main displacement 3D figures.
    return LinearSegmentedColormap.from_list(
        "muted_surface",
        ["#8FB79E", "#D3DBD3", "#744865"],
        N=256,
    )


def _plot_disp_surface(
    disp: np.ndarray,
    out_base: Path,
    vmax_abs: float,
    save_svg: bool,
) -> Path:
    z = np.asarray(disp, dtype=np.float32)
    h, w = z.shape
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)
    xx = np.linspace(0.0, 1.0, w, dtype=np.float32)
    X, Y = np.meshgrid(xx, yy)

    fig = plt.figure(figsize=(3.8, 3.0))
    ax = fig.add_subplot(111, projection="3d")
    ax.plot_surface(
        X,
        Y,
        z,
        cmap=_surface_cmap_muted(),
        vmin=-float(vmax_abs),
        vmax=float(vmax_abs),
        linewidth=0.0,
        antialiased=True,
        shade=True,
        edgecolor="none",
    )
    ax.view_init(elev=32, azim=-128)
    ax.set_box_aspect((1.0, 1.0, 0.42))
    ax.set_axis_off()
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    return _save_fig(fig, out_base=out_base, save_svg=save_svg)


def _plot_material_layer(mat_layer: np.ndarray, out_base: Path, save_svg: bool) -> Path:
    fig, ax = plt.subplots(figsize=(2.2, 2.2))
    cmap = _material_cmap()
    m = np.asarray(mat_layer, dtype=np.float32)
    h, w = m.shape
    xe = np.arange(w + 1, dtype=np.float32)
    ye = np.arange(h + 1, dtype=np.float32)
    X, Y = np.meshgrid(xe, ye)
    ax.pcolormesh(
        X,
        Y,
        m,
        cmap=cmap,
        vmin=0,
        vmax=1,
        shading="flat",
        edgecolors=THEME["grid"],
        linewidth=0.55,
        antialiased=False,
    )
    # Only keep a thin black outer border.
    ax.add_patch(
        Rectangle(
            (0.0, 0.0),
            float(w),
            float(h),
            fill=False,
            edgecolor="#222222",
            linewidth=0.85,
            joinstyle="miter",
            zorder=5,
        )
    )
    ax.set_xlim(0.0, float(w))
    ax.set_ylim(float(h), 0.0)
    ax.set_aspect("equal")
    ax.set_axis_off()
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    return _save_fig(fig, out_base=out_base, save_svg=save_svg)


def _xyz_cloud_cmap(colors: List[str]) -> LinearSegmentedColormap:
    return LinearSegmentedColormap.from_list("xyz_cloud_muted", [str(c) for c in colors], N=256)


def _xyz_discrete_cmap(colors: List[str]) -> ListedColormap:
    if len(colors) >= 2:
        return ListedColormap([str(colors[0]), str(colors[1])], name="xyz_discrete_rb")
    return ListedColormap(["#1F66E5", "#E23A53"], name="xyz_discrete_rb")


def _plot_disp_cloud_map(
    field: np.ndarray,
    out_base: Path,
    vmax_abs: float,
    save_svg: bool,
    cmap: mpl.colors.Colormap,
    non_gradient: bool,
    show_grid: bool,
    grid_color: str,
    grid_lw: float,
    figsize: Tuple[float, float],
) -> Path:
    z = np.asarray(field, dtype=np.float32)
    h, w = int(z.shape[0]), int(z.shape[1])

    fig, ax = plt.subplots(figsize=figsize)
    if bool(non_gradient):
        sign_map = (z >= 0.0).astype(np.float32)
        ax.imshow(
            sign_map,
            cmap=cmap,
            vmin=0.0,
            vmax=1.0,
            origin="lower",
            interpolation="nearest",
        )
    else:
        ax.imshow(
            z,
            cmap=cmap,
            vmin=-float(vmax_abs),
            vmax=float(vmax_abs),
            origin="lower",
            interpolation="nearest",
        )

    if show_grid:
        ax.set_xticks(np.arange(-0.5, w, 1.0), minor=True)
        ax.set_yticks(np.arange(-0.5, h, 1.0), minor=True)
        ax.grid(which="minor", color=str(grid_color), linewidth=float(grid_lw), alpha=0.78)

    ax.set_axis_off()
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    return _save_fig(fig, out_base=out_base, save_svg=save_svg)


def _pick_xyz_sample_indices(
    total_count: int,
    anchor_index: int,
    num_samples: int,
    explicit_indices: List[int],
    seed: int,
) -> List[int]:
    n = max(1, int(total_count))
    want = max(1, int(num_samples))
    anchor = int(np.clip(int(anchor_index), 0, n - 1))

    chosen: List[int] = []
    for idx in explicit_indices:
        idx_clamped = int(np.clip(int(idx), 0, n - 1))
        if idx_clamped not in chosen:
            chosen.append(idx_clamped)
        if len(chosen) >= want:
            return chosen

    if anchor not in chosen:
        chosen.append(anchor)
    if len(chosen) >= want:
        return chosen[:want]

    # Deterministic fill: anchor+1, anchor+2, ... (with wrap-around).
    for step in range(1, n):
        idx = int((anchor + step) % n)
        if idx not in chosen:
            chosen.append(idx)
        if len(chosen) >= want:
            break
    return chosen[:want]


def _generate_case_outputs(
    *,
    npz_path: Path,
    case_out_dir: Path,
    case_sample_index: int,
    mat_raw: np.ndarray,
    disp_raw: np.ndarray,
    material_key: str,
    disp_key: str,
    target_h: int,
    target_w: int,
    num_disp_starts: int,
    num_material_candidates: int,
    seed: int,
    weird_scan_limit: int,
    save_svg: bool,
    xyz_enabled: bool,
    xyz_num_samples: int,
    xyz_sample_indices: List[int],
    xyz_out_subdir: str,
    xyz_cmap: mpl.colors.Colormap,
    xyz_non_gradient: bool,
    xyz_show_grid: bool,
    xyz_grid_color: str,
    xyz_grid_lw: float,
    xyz_figsize: Tuple[float, float],
    x_arr: np.ndarray | None,
    y_arr: np.ndarray | None,
    z_arr: np.ndarray | None,
    x_key: str,
    y_key: str,
    z_key: str,
) -> Tuple[List[Path], Dict[str, object]]:
    case_out_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_legacy_outputs(case_out_dir, xyz_out_subdir=xyz_out_subdir)

    use_dataset_weird = int(weird_scan_limit) > 0
    target_index = int(case_sample_index)
    start_indices: List[int] = []

    if use_dataset_weird:
        weird_indices = _select_weird_disp_indices(
            disp_raw=disp_raw,
            num_pick=int(num_disp_starts) + 1,
            out_h=int(target_h),
            out_w=int(target_w),
            seed=int(seed) + 77,
            scan_limit=int(weird_scan_limit),
            fallback_index=int(case_sample_index),
        )
        target_index = int(weird_indices[0])
        start_indices = [int(v) for v in weird_indices[1:]]

    base_layers = _extract_material_layers(mat_raw, sample_index=target_index, expected_hw=15)
    target_disp = _extract_disp_field(disp_raw, sample_index=target_index)
    target_disp = _downsample_to_hw(target_disp, out_h=int(target_h), out_w=int(target_w))

    if use_dataset_weird:
        disp_start_variants = [
            _downsample_to_hw(_extract_disp_field(disp_raw, sample_index=i), out_h=int(target_h), out_w=int(target_w))
            for i in start_indices
        ]
    else:
        disp_starts = _make_disp_starts(target_disp, count=int(num_disp_starts) + 1, seed=int(seed) + 101)
        disp_start_variants = disp_starts[1:]
        start_indices = []

    mat_candidates = _make_material_candidates(base_layers, count=int(num_material_candidates), seed=int(seed) + 202)
    opt_stages = _make_optimization_story(mat_candidates, anchor=base_layers)

    disp_vmax = float(max(np.max(np.abs(d)) for d in [target_disp] + disp_start_variants))
    saved_svg_paths: List[Path] = []

    saved_svg_paths.append(
        _plot_disp_surface(
            target_disp,
            out_base=case_out_dir / "inverse_target_displacement_3d",
            vmax_abs=disp_vmax,
            save_svg=bool(save_svg),
        )
    )
    for i, disp_i in enumerate(disp_start_variants, start=1):
        saved_svg_paths.append(
            _plot_disp_surface(
                disp_i,
                out_base=case_out_dir / f"inverse_disp_start_{i:02d}_3d",
                vmax_abs=disp_vmax,
                save_svg=bool(save_svg),
            )
        )

    saved_svg_paths.append(
        _plot_material_layer(
            base_layers[0],
            out_base=case_out_dir / "inverse_target_material_layer1",
            save_svg=bool(save_svg),
        )
    )
    saved_svg_paths.append(
        _plot_material_layer(
            base_layers[1],
            out_base=case_out_dir / "inverse_target_material_layer2",
            save_svg=bool(save_svg),
        )
    )

    for i, idx in enumerate(start_indices, start=1):
        start_layers = _extract_material_layers(mat_raw, sample_index=idx, expected_hw=15)
        saved_svg_paths.append(
            _plot_material_layer(
                start_layers[0],
                out_base=case_out_dir / f"inverse_start_material_{i:02d}_layer1",
                save_svg=bool(save_svg),
            )
        )
        saved_svg_paths.append(
            _plot_material_layer(
                start_layers[1],
                out_base=case_out_dir / f"inverse_start_material_{i:02d}_layer2",
                save_svg=bool(save_svg),
            )
        )

    for j, cand in enumerate(mat_candidates, start=1):
        saved_svg_paths.append(
            _plot_material_layer(
                cand[0],
                out_base=case_out_dir / f"inverse_material_candidate_{j:02d}_layer1",
                save_svg=bool(save_svg),
            )
        )
        saved_svg_paths.append(
            _plot_material_layer(
                cand[1],
                out_base=case_out_dir / f"inverse_material_candidate_{j:02d}_layer2",
                save_svg=bool(save_svg),
            )
        )

    stage_specs = ["init", "grad", "discrete", "final"]
    for stage_key, mat_stage in zip(stage_specs, opt_stages):
        saved_svg_paths.append(
            _plot_material_layer(
                mat_stage[0],
                out_base=case_out_dir / f"inverse_material_stage_{stage_key}_layer1",
                save_svg=bool(save_svg),
            )
        )
        saved_svg_paths.append(
            _plot_material_layer(
                mat_stage[1],
                out_base=case_out_dir / f"inverse_material_stage_{stage_key}_layer2",
                save_svg=bool(save_svg),
            )
        )

    xyz_manifest: Dict[str, object]
    if bool(xyz_enabled) and x_arr is not None and y_arr is not None and z_arr is not None:
        n_xyz = min(_estimate_disp_sample_count(x_arr), _estimate_disp_sample_count(y_arr), _estimate_disp_sample_count(z_arr))
        explicit = list(xyz_sample_indices) if len(xyz_sample_indices) > 0 else [int(target_index)]
        xyz_indices = _pick_xyz_sample_indices(
            total_count=n_xyz,
            anchor_index=int(target_index),
            num_samples=int(xyz_num_samples),
            explicit_indices=explicit,
            seed=int(seed) + 303,
        )

        xyz_root = case_out_dir / str(xyz_out_subdir)
        xyz_root.mkdir(parents=True, exist_ok=True)

        xyz_fields: Dict[str, List[np.ndarray]] = {"x": [], "y": [], "z": []}
        for idx in xyz_indices:
            fx = _downsample_to_hw(_extract_disp_field(x_arr, sample_index=idx), out_h=int(target_h), out_w=int(target_w))
            fy = _downsample_to_hw(_extract_disp_field(y_arr, sample_index=idx), out_h=int(target_h), out_w=int(target_w))
            fz = _downsample_to_hw(_extract_disp_field(z_arr, sample_index=idx), out_h=int(target_h), out_w=int(target_w))
            xyz_fields["x"].append(fx)
            xyz_fields["y"].append(fy)
            xyz_fields["z"].append(fz)

        xyz_vmax: Dict[str, float] = {}
        for comp in ("x", "y", "z"):
            vec = np.concatenate([np.asarray(v, dtype=np.float32).reshape(-1) for v in xyz_fields[comp]])
            xyz_vmax[comp] = max(float(np.percentile(np.abs(vec), 99.0)), 1e-6)

        xyz_outputs_rel: List[str] = []
        for idx, fx, fy, fz in zip(xyz_indices, xyz_fields["x"], xyz_fields["y"], xyz_fields["z"]):
            sample_dir = xyz_root / f"sample_{int(idx):05d}"
            sample_dir.mkdir(parents=True, exist_ok=True)
            px = _plot_disp_cloud_map(
                fx,
                out_base=sample_dir / "disp_x_cloud",
                vmax_abs=xyz_vmax["x"],
                save_svg=bool(save_svg),
                cmap=xyz_cmap,
                non_gradient=bool(xyz_non_gradient),
                show_grid=bool(xyz_show_grid),
                grid_color=str(xyz_grid_color),
                grid_lw=float(xyz_grid_lw),
                figsize=xyz_figsize,
            )
            py = _plot_disp_cloud_map(
                fy,
                out_base=sample_dir / "disp_y_cloud",
                vmax_abs=xyz_vmax["y"],
                save_svg=bool(save_svg),
                cmap=xyz_cmap,
                non_gradient=bool(xyz_non_gradient),
                show_grid=bool(xyz_show_grid),
                grid_color=str(xyz_grid_color),
                grid_lw=float(xyz_grid_lw),
                figsize=xyz_figsize,
            )
            pz = _plot_disp_cloud_map(
                fz,
                out_base=sample_dir / "disp_z_cloud",
                vmax_abs=xyz_vmax["z"],
                save_svg=bool(save_svg),
                cmap=xyz_cmap,
                non_gradient=bool(xyz_non_gradient),
                show_grid=bool(xyz_show_grid),
                grid_color=str(xyz_grid_color),
                grid_lw=float(xyz_grid_lw),
                figsize=xyz_figsize,
            )
            for p in (px, py, pz):
                saved_svg_paths.append(p)
                xyz_outputs_rel.append(str(p.relative_to(case_out_dir)).replace("\\", "/"))

        xyz_manifest = {
            "enabled": True,
            "sample_indices": [int(v) for v in xyz_indices],
            "num_samples": int(len(xyz_indices)),
            "keys": {"x": x_key, "y": y_key, "z": z_key},
            "vmax_abs": {k: float(v) for k, v in xyz_vmax.items()},
            "output_subdir": str(xyz_out_subdir),
            "outputs_svg_rel": xyz_outputs_rel,
            "note": "XYZ displacement cloud maps are generated as standalone SVG files in per-sample folders.",
        }
    else:
        xyz_manifest = {"enabled": False}

    manifest = {
        "dataset_npz": str(npz_path),
        "sample_index": int(case_sample_index),
        "target_sample_index": int(target_index),
        "target_sample_strategy": "weird_scan" if use_dataset_weird else "fixed_sample_index",
        "weird_start_indices": [int(v) for v in start_indices],
        "weird_source_mode": "dataset_scan" if use_dataset_weird else "synthetic_from_target",
        "material_key": str(material_key),
        "disp_key": str(disp_key),
        "target_hw": [int(target_h), int(target_w)],
        "num_disp_starts": int(len(disp_start_variants)),
        "num_material_candidates": int(len(mat_candidates)),
        "seed": int(seed),
        "weird_scan_limit": int(weird_scan_limit),
        "xyz_decomp": xyz_manifest,
        "output_format": "svg_only",
        "outputs_svg": [str(p.relative_to(case_out_dir)).replace("\\", "/") for p in saved_svg_paths if bool(save_svg)],
        "note": (
            (
                "Weird/distorted displacement surfaces are selected from real dataset samples. "
                if use_dataset_weird
                else "Target displacement uses fixed sample_index from config/CLI; additional starts are synthesized from that target. "
            )
            +
            "All displacement figures are minimal 3D surfaces (no title, no colorbar, no frame). "
            "All material outputs are split by layer into separate files. "
            "XYZ decomposition cloud maps are generated per sample in separate folders."
        ),
    }
    (case_out_dir / "inverse_demo_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return saved_svg_paths, manifest


def main() -> None:
    xyz_idx_default = ",".join(str(v) for v in list(CFG.get("xyz_sample_indices", [])))
    framework_idx_default = ",".join(str(v) for v in list(CFG.get("framework_sample_indices", [])))
    parser = argparse.ArgumentParser(description="Generate inverse-framework demo figures from NPZ.")
    parser.add_argument("--dataset-npz", type=str, default=str(CFG["dataset_npz"]))
    parser.add_argument("--sample-index", type=int, default=int(CFG["sample_index"]))
    parser.add_argument("--material-key", type=str, default=str(CFG["material_key"]))
    parser.add_argument("--disp-key", type=str, default=str(CFG["disp_key"]))
    parser.add_argument("--target-h", type=int, default=int(CFG["target_h"]))
    parser.add_argument("--target-w", type=int, default=int(CFG["target_w"]))
    parser.add_argument("--num-disp-starts", type=int, default=int(CFG["num_disp_starts"]))
    parser.add_argument("--num-material-candidates", type=int, default=int(CFG["num_material_candidates"]))
    parser.add_argument("--weird-scan-limit", type=int, default=int(CFG["weird_scan_limit"]))
    parser.add_argument("--seed", type=int, default=int(CFG["seed"]))
    parser.add_argument("--out-dir", type=str, default=str(CFG["output_dir"]))
    parser.add_argument("--framework-num-samples", type=int, default=int(CFG.get("framework_num_samples", 2)))
    parser.add_argument("--framework-sample-indices", type=str, default=framework_idx_default)
    parser.add_argument("--framework-out-subdir", type=str, default=str(CFG.get("framework_out_subdir", "framework_samples")))
    parser.add_argument("--xyz-decomp", action="store_true", default=bool(CFG.get("enable_xyz_decomp", True)))
    parser.add_argument("--no-xyz-decomp", dest="xyz_decomp", action="store_false")
    parser.add_argument("--xyz-num-samples", type=int, default=int(CFG.get("xyz_num_samples", 1)))
    parser.add_argument("--xyz-sample-indices", type=str, default=xyz_idx_default)
    parser.add_argument("--xyz-out-subdir", type=str, default=str(CFG.get("xyz_out_subdir", "xyz_decomp_samples")))
    parser.add_argument("--save-svg", action="store_true", default=bool(CFG["save_svg"]))
    parser.add_argument("--no-save-svg", dest="save_svg", action="store_false")
    args = parser.parse_args()

    _setup_rcparams()

    npz_path = Path(args.dataset_npz)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    _cleanup_legacy_outputs(out_dir, xyz_out_subdir=str(args.xyz_out_subdir))

    framework_root = out_dir / str(args.framework_out_subdir)
    if framework_root.exists() and framework_root.is_dir():
        shutil.rmtree(framework_root, ignore_errors=True)
    framework_root.mkdir(parents=True, exist_ok=True)

    mat_raw = _read_npz_array(npz_path, args.material_key)
    disp_raw = _read_npz_array(npz_path, args.disp_key)

    n_total = _estimate_disp_sample_count(disp_raw)
    framework_indices = _pick_xyz_sample_indices(
        total_count=n_total,
        anchor_index=int(args.sample_index),
        num_samples=int(args.framework_num_samples),
        explicit_indices=_parse_index_list(str(args.framework_sample_indices)),
        seed=int(args.seed) + 505,
    )

    x_arr: np.ndarray | None = None
    y_arr: np.ndarray | None = None
    z_arr: np.ndarray | None = None
    x_key = ""
    y_key = ""
    z_key = ""
    if bool(args.xyz_decomp):
        x_arr, x_key = _read_npz_first(npz_path, key_candidates=[str(k) for k in list(CFG.get("disp_x_keys", []))])
        y_arr, y_key = _read_npz_first(npz_path, key_candidates=[str(k) for k in list(CFG.get("disp_y_keys", []))])
        z_arr, z_key = _read_npz_first(npz_path, key_candidates=[str(k) for k in list(CFG.get("disp_z_keys", []))])

    xyz_non_gradient = bool(CFG.get("xyz_non_gradient", True))
    if xyz_non_gradient:
        xyz_cmap = _xyz_discrete_cmap(colors=[str(c) for c in list(CFG.get("xyz_discrete_colors", []))])
    else:
        xyz_cmap = _xyz_cloud_cmap(colors=[str(c) for c in list(CFG.get("xyz_cmap_colors", []))])
    xyz_show_grid = bool(CFG.get("xyz_show_grid", False))
    xyz_grid_color = str(CFG.get("xyz_grid_color", "#e8e4de"))
    xyz_grid_lw = float(CFG.get("xyz_grid_lw", 0.40))
    xyz_figsize_cfg = tuple(CFG.get("xyz_figsize", (2.55, 2.25)))
    xyz_figsize = (float(xyz_figsize_cfg[0]), float(xyz_figsize_cfg[1]))

    all_saved_svg_paths: List[Path] = []
    case_manifests: List[Dict[str, object]] = []

    for order, idx in enumerate(framework_indices, start=1):
        case_dir = framework_root / f"sample_{int(idx):05d}"
        case_saved, case_manifest = _generate_case_outputs(
            npz_path=npz_path,
            case_out_dir=case_dir,
            case_sample_index=int(idx),
            mat_raw=mat_raw,
            disp_raw=disp_raw,
            material_key=str(args.material_key),
            disp_key=str(args.disp_key),
            target_h=int(args.target_h),
            target_w=int(args.target_w),
            num_disp_starts=int(args.num_disp_starts),
            num_material_candidates=int(args.num_material_candidates),
            seed=int(args.seed) + 1000 * order,
            weird_scan_limit=int(args.weird_scan_limit),
            save_svg=bool(args.save_svg),
            xyz_enabled=bool(args.xyz_decomp),
            xyz_num_samples=int(args.xyz_num_samples),
            xyz_sample_indices=_parse_index_list(str(args.xyz_sample_indices)),
            xyz_out_subdir=str(args.xyz_out_subdir),
            xyz_cmap=xyz_cmap,
            xyz_non_gradient=xyz_non_gradient,
            xyz_show_grid=xyz_show_grid,
            xyz_grid_color=xyz_grid_color,
            xyz_grid_lw=xyz_grid_lw,
            xyz_figsize=xyz_figsize,
            x_arr=x_arr,
            y_arr=y_arr,
            z_arr=z_arr,
            x_key=x_key,
            y_key=y_key,
            z_key=z_key,
        )
        all_saved_svg_paths.extend(case_saved)
        case_manifest["case_order"] = int(order)
        case_manifest["case_output_dir"] = str(case_dir.relative_to(out_dir)).replace("\\", "/")
        case_manifests.append(case_manifest)

    summary_manifest = {
        "dataset_npz": str(npz_path),
        "framework_num_samples": int(len(framework_indices)),
        "framework_sample_indices": [int(v) for v in framework_indices],
        "framework_out_subdir": str(args.framework_out_subdir),
        "output_format": "svg_only",
        "outputs_svg": [str(p.relative_to(out_dir)).replace("\\", "/") for p in all_saved_svg_paths if bool(args.save_svg)],
        "cases": case_manifests,
        "note": "All framework figures are generated in two (or more) per-sample folders; main 3D displacement uses purple-green while XYZ decomposition uses blue-white-red diverging colors.",
    }
    (out_dir / "inverse_demo_manifest.json").write_text(json.dumps(summary_manifest, indent=2), encoding="utf-8")

    print("=" * 72)
    print("Inverse-framework demo figures generated:")
    if args.save_svg:
        for p in all_saved_svg_paths:
            print(f"  - {p}")
    else:
        print("  - No figures saved (--no-save-svg)")
    print(f"  - {out_dir / 'inverse_demo_manifest.json'}")
    print("=" * 72)


if __name__ == "__main__":
    main()
