#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Generate only three SVG primitives for LCE plate figures:
  - plate_curved_grid.svg
  - material_layer0_square.svg
  - material_layer1_square.svg
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.patches import Polygon, Rectangle


CFG: Dict[str, object] = {
    "n_cells": 15,
    "output_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig\primitives_svg_editorial",
    "theme": "editorial_sage_plum",
    "bg_transparent": True,
}

THEMES: Dict[str, Dict[str, str]] = {
    "two_material_purple_gray": {
        "active_base": "#6F3E8C",
        "active_high": "#9A79B4",
        "passive_base": "#D7DCE2",
        "passive_high": "#E8EBEF",
        "grid_line": "#F7F7F5",
        "border": "#2A3038",
        "text": "#1E232B",
    },
    "nature_mineral": {
        "active_base": "#B76436",
        "active_high": "#D08A5A",
        "passive_base": "#2D8D91",
        "passive_high": "#58AEB0",
        "grid_line": "#F3EFE8",
        "border": "#2B3442",
        "text": "#1F2937",
    },
    "nature_moss": {
        "active_base": "#A85D2F",
        "active_high": "#C98556",
        "passive_base": "#4B8F74",
        "passive_high": "#74AF93",
        "grid_line": "#F4F1EA",
        "border": "#2E3A33",
        "text": "#1E2A24",
    },
    "editorial_sage_plum": {
        "active_base": "#6F3D5A",
        "active_high": "#8F607A",
        "passive_base": "#89B396",
        "passive_high": "#A8CCAF",
        "grid_line": "#E7E2D9",
        "border": "#2A3038",
        "text": "#1E232B",
    },
    "ink_graphite": {
        "active_base": "#4A4A4A",
        "active_high": "#7A7A7A",
        "passive_base": "#9AA0A6",
        "passive_high": "#C4C8CC",
        "grid_line": "#F4F4F3",
        "border": "#1F2327",
        "text": "#1F2327",
    },
}


def _blend_hex(c0: str, c1: str, t: float) -> Tuple[float, float, float]:
    t = float(np.clip(t, 0.0, 1.0))
    a = np.array(to_rgb(c0), dtype=np.float32)
    b = np.array(to_rgb(c1), dtype=np.float32)
    c = (1.0 - t) * a + t * b
    return float(c[0]), float(c[1]), float(c[2])


def _setup_rcparams() -> None:
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
    )


def _save_svg(fig: plt.Figure, out_path: Path, transparent: bool = True) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        str(out_path),
        format="svg",
        bbox_inches="tight",
        pad_inches=0.01,
        transparent=transparent,
    )
    plt.close(fig)


def _ensure_binary_mask(mask: np.ndarray) -> np.ndarray:
    return (np.asarray(mask) > 0).astype(np.int32)


def _binary_pattern(n: int, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    gy, gx = np.mgrid[0:n, 0:n]
    x = gx / max(1, n - 1)
    y = gy / max(1, n - 1)
    f = (
        0.70 * np.sin(2.4 * np.pi * x + 0.7)
        + 0.56 * np.cos(2.0 * np.pi * y - 0.3)
        + 0.48 * np.sin(1.35 * np.pi * (x + y))
    )
    f += 0.18 * rng.normal(size=(n, n))
    thr = np.quantile(f, 0.52)
    return (f > thr).astype(np.int32)


def _derive_layer1(mask_l0: np.ndarray) -> np.ndarray:
    n = int(mask_l0.shape[0])
    yy, xx = np.mgrid[0:n, 0:n]
    mask_l1 = np.roll(np.flipud(mask_l0), shift=2, axis=0).astype(np.int32)
    toggle = ((xx + 2 * yy) % 5 == 0).astype(np.int32)
    mask_l1 = np.bitwise_xor(mask_l1, toggle).astype(np.int32)
    return mask_l1


def _load_layers_from_npz(
    npz_path: Path,
    key: str,
    sample_index: int,
    n_expected: int,
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    with np.load(str(npz_path), allow_pickle=False) as data:
        if key not in data.files:
            raise KeyError(f"Key '{key}' not found in {npz_path}. Available keys: {list(data.files)}")
        arr = np.asarray(data[key])

    layer0: np.ndarray
    layer1: Optional[np.ndarray] = None

    if arr.ndim == 4:
        # (H, W, C, N)
        if arr.shape[0] == n_expected and arr.shape[1] == n_expected:
            s = int(np.clip(sample_index, 0, arr.shape[3] - 1))
            layer0 = arr[:, :, 0, s]
            if arr.shape[2] >= 2:
                layer1 = arr[:, :, 1, s]
        # (N, C, H, W)
        elif arr.shape[2] == n_expected and arr.shape[3] == n_expected:
            s = int(np.clip(sample_index, 0, arr.shape[0] - 1))
            layer0 = arr[s, 0, :, :]
            if arr.shape[1] >= 2:
                layer1 = arr[s, 1, :, :]
        # (N, H, W, C)
        elif arr.shape[1] == n_expected and arr.shape[2] == n_expected:
            s = int(np.clip(sample_index, 0, arr.shape[0] - 1))
            layer0 = arr[s, :, :, 0]
            if arr.shape[3] >= 2:
                layer1 = arr[s, :, :, 1]
        else:
            raise ValueError(f"Unsupported 4D shape for key '{key}': {arr.shape}")
    elif arr.ndim == 3:
        # (H, W, N)
        if arr.shape[0] == n_expected and arr.shape[1] == n_expected:
            s = int(np.clip(sample_index, 0, arr.shape[2] - 1))
            layer0 = arr[:, :, s]
        # (N, H, W)
        elif arr.shape[1] == n_expected and arr.shape[2] == n_expected:
            s = int(np.clip(sample_index, 0, arr.shape[0] - 1))
            layer0 = arr[s, :, :]
        else:
            raise ValueError(f"Unsupported 3D shape for key '{key}': {arr.shape}")
    elif arr.ndim == 2:
        if arr.shape != (n_expected, n_expected):
            raise ValueError(f"2D shape {arr.shape} mismatches n_cells={n_expected}")
        layer0 = arr
    else:
        raise ValueError(f"Unsupported ndim={arr.ndim} for key '{key}'")

    layer0 = _ensure_binary_mask(layer0)
    if layer0.shape != (n_expected, n_expected):
        raise ValueError(f"layer0 shape {layer0.shape} mismatches n_cells={n_expected}")
    if layer1 is not None:
        layer1 = _ensure_binary_mask(layer1)
        if layer1.shape != (n_expected, n_expected):
            raise ValueError(f"layer1 shape {layer1.shape} mismatches n_cells={n_expected}")
    return layer0, layer1


def _bilinear(c00: np.ndarray, c10: np.ndarray, c11: np.ndarray, c01: np.ndarray, u: float, v: float) -> np.ndarray:
    return (
        (1.0 - u) * (1.0 - v) * c00
        + u * (1.0 - v) * c10
        + u * v * c11
        + (1.0 - u) * v * c01
    )


def _draw_grid_cells(
    ax: plt.Axes,
    n: int,
    value_map: np.ndarray,
    map_fn: Callable[[float, float], np.ndarray],
    *,
    active_base: str,
    active_high: str,
    passive_base: str,
    passive_high: str,
    grid_line_color: str,
    border_color: str,
    border_lw: float = 1.2,
    grid_lw: float = 0.45,
    draw_border: bool = False,
) -> None:
    c00 = map_fn(0.0, 0.0)
    c10 = map_fn(1.0, 0.0)
    c11 = map_fn(1.0, 1.0)
    c01 = map_fn(0.0, 1.0)
    border_poly = np.vstack([c00, c10, c11, c01])

    for j in range(n):
        for i in range(n):
            u0 = i / n
            u1 = (i + 1) / n
            v0 = j / n
            v1 = (j + 1) / n
            p00 = map_fn(u0, v0)
            p10 = map_fn(u1, v0)
            p11 = map_fn(u1, v1)
            p01 = map_fn(u0, v1)
            phase = 0.5 + 0.5 * np.sin((i + 1) * 0.77 + (j + 1) * 1.13)
            if int(value_map[j, i]) == 1:
                tint = 0.10 + 0.34 * phase
                color = _blend_hex(active_base, active_high, tint)
            else:
                tint = 0.46 + 0.44 * phase
                color = _blend_hex(passive_base, passive_high, tint)

            ax.add_patch(
                Polygon(
                    np.vstack([p00, p10, p11, p01]),
                    closed=True,
                    facecolor=color,
                    edgecolor=grid_line_color,
                    linewidth=grid_lw,
                    joinstyle="miter",
                    zorder=2,
                )
            )

    if draw_border:
        ax.add_patch(
            Polygon(
                border_poly,
                closed=True,
                facecolor="none",
                edgecolor=border_color,
                linewidth=border_lw,
                zorder=3,
            )
        )


def _make_curved_grid(out_dir: Path, n: int, patt: np.ndarray, theme: Dict[str, str]) -> Path:
    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    ax.set_aspect("equal")
    ax.axis("off")

    c00 = np.array([0.02, 0.24], dtype=np.float32)
    c10 = np.array([1.24, 0.40], dtype=np.float32)
    c11 = np.array([1.02, 1.06], dtype=np.float32)
    c01 = np.array([-0.18, 0.88], dtype=np.float32)

    def map_fn(u: float, v: float) -> np.ndarray:
        p = _bilinear(c00, c10, c11, c01, u, v)
        sag = 0.16 * np.sin(np.pi * u) * (0.35 + 0.65 * v)
        twist = 0.07 * np.sin(np.pi * v) * (u - 0.5)
        px = float(p[0] + twist)
        py = float(p[1] - sag)
        return np.array([px, py], dtype=np.float32)

    _draw_grid_cells(
        ax,
        n=n,
        value_map=patt,
        map_fn=map_fn,
        active_base=theme["active_base"],
        active_high=theme["active_high"],
        passive_base=theme["passive_base"],
        passive_high=theme["passive_high"],
        grid_line_color=theme["grid_line"],
        border_color=theme["border"],
        border_lw=1.25,
        grid_lw=0.42,
        draw_border=False,
    )

    ax.set_xlim(-0.35, 1.40)
    ax.set_ylim(-0.05, 1.16)
    out = out_dir / "plate_curved_grid.svg"
    _save_svg(fig, out, transparent=bool(CFG["bg_transparent"]))
    return out


def _make_material_layer_square(
    out_path: Path,
    n: int,
    mask: np.ndarray,
    theme: Dict[str, str],
) -> Path:
    fig, ax = plt.subplots(figsize=(4.2, 4.2))
    ax.set_aspect("equal")
    ax.axis("off")

    for j in range(n):
        for i in range(n):
            is_active = bool(mask[j, i] > 0)
            t = 0.30 + 0.45 * (0.5 + 0.5 * np.sin((i + 1) * 0.61 + (j + 1) * 0.73))
            if is_active:
                face = _blend_hex(theme["active_base"], theme["active_high"], t)
            else:
                face = _blend_hex(theme["passive_base"], theme["passive_high"], 0.42 + 0.38 * t)

            ax.add_patch(
                Rectangle(
                    (i / n, (n - 1 - j) / n),
                    1.0 / n,
                    1.0 / n,
                    facecolor=face,
                    edgecolor=theme["grid_line"],
                    linewidth=0.8,
                    zorder=1.0,
                )
            )

    ax.add_patch(
        Rectangle(
            (0.0, 0.0),
            1.0,
            1.0,
            facecolor="none",
            edgecolor=theme["border"],
            linewidth=1.0,
            zorder=2.0,
        )
    )

    ax.set_xlim(-0.03, 1.03)
    ax.set_ylim(-0.03, 1.03)
    _save_svg(fig, out_path, transparent=bool(CFG["bg_transparent"]))
    return out_path


def _build_three(
    out_dir: Path,
    n_cells: int,
    theme: Dict[str, str],
    mask_l0: np.ndarray,
    mask_l1: np.ndarray,
    curved_layer_index: int,
) -> Dict[str, Path]:
    outputs: Dict[str, Path] = {}
    curved_mask = mask_l0 if int(curved_layer_index) == 0 else mask_l1
    outputs["curved"] = _make_curved_grid(out_dir, n=n_cells, patt=curved_mask, theme=theme)
    outputs["layer0_square"] = _make_material_layer_square(
        out_path=out_dir / "material_layer0_square.svg",
        n=n_cells,
        mask=mask_l0,
        theme=theme,
    )
    outputs["layer1_square"] = _make_material_layer_square(
        out_path=out_dir / "material_layer1_square.svg",
        n=n_cells,
        mask=mask_l1,
        theme=theme,
    )
    return outputs


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate only three SVG primitives.")
    parser.add_argument("--out-dir", type=str, default=str(CFG["output_dir"]))
    parser.add_argument("--n-cells", type=int, default=int(CFG["n_cells"]))
    parser.add_argument("--theme", type=str, default=str(CFG["theme"]), choices=sorted(THEMES.keys()))
    parser.add_argument("--seed", type=int, default=7, help="Seed for synthetic fallback pattern.")
    parser.add_argument("--pattern-npz", type=str, default="", help="Optional NPZ path to load material masks.")
    parser.add_argument("--pattern-key", type=str, default="inBinary", help="Array key in NPZ for the mask.")
    parser.add_argument("--sample-index", type=int, default=0, help="Sample index in NPZ array.")
    parser.add_argument(
        "--curved-layer-index",
        type=int,
        default=0,
        choices=[0, 1],
        help="Which layer to use for plate_curved_grid.svg (0 or 1).",
    )
    args = parser.parse_args()

    _setup_rcparams()
    out_dir = Path(args.out_dir)
    n_cells = int(args.n_cells)
    theme_name = str(args.theme).strip()
    theme = dict(THEMES[theme_name])

    if str(args.pattern_npz).strip():
        mask_l0, mask_l1 = _load_layers_from_npz(
            npz_path=Path(str(args.pattern_npz).strip()),
            key=str(args.pattern_key).strip(),
            sample_index=int(args.sample_index),
            n_expected=n_cells,
        )
        if mask_l1 is None:
            mask_l1 = _derive_layer1(mask_l0)
        src_text = f"real data: npz={args.pattern_npz}, key={args.pattern_key}, sample={int(args.sample_index)}"
    else:
        mask_l0 = _binary_pattern(n=n_cells, seed=int(args.seed))
        mask_l1 = _derive_layer1(mask_l0)
        src_text = f"synthetic fallback: seed={int(args.seed)}"

    out_map = _build_three(
        out_dir=out_dir,
        n_cells=n_cells,
        theme=theme,
        mask_l0=mask_l0,
        mask_l1=mask_l1,
        curved_layer_index=int(args.curved_layer_index),
    )

    print("=" * 68)
    print(f"SVG generated (theme={theme_name})")
    print(f"Pattern source: {src_text}")
    print(f"Curved grid layer: {int(args.curved_layer_index)}")
    for k, p in out_map.items():
        print(f"  - {k:11s}: {p}")
    print("=" * 68)


if __name__ == "__main__":
    main()
