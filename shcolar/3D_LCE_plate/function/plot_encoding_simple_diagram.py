#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Simple encoding schematic for PPT/paper:
Left: 2-layer material grids
Middle: local encoding rule
Right: encoded tensor (is_LCE, orient_cos, orient_sin)
"""

from __future__ import annotations

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


CFG = {
    "out_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig",
    "out_name": "encoding_schematic_simple",
    "n": 15,
    "active": "#6F3D5A",
    "passive": "#89B396",
    "ink": "#1E232B",
    "grid": "#E6E2D8",
}


def _mask_a(n: int) -> np.ndarray:
    y, x = np.mgrid[0:n, 0:n]
    cx, cy = 0.54 * (n - 1), 0.48 * (n - 1)
    rx, ry = 0.33 * n, 0.40 * n
    d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
    m = (d < 1.0).astype(np.int32)
    m ^= (((x + 2 * y) % 11) == 0).astype(np.int32)
    return m


def _mask_b(n: int) -> np.ndarray:
    y, x = np.mgrid[0:n, 0:n]
    m = (((x - 0.25 * n) ** 2 + (y - 0.60 * n) ** 2) < (0.33 * n) ** 2).astype(np.int32)
    m ^= (((2 * x + y) % 7) == 0).astype(np.int32)
    return m


def _draw_grid(ax, x0: float, y0: float, w: float, h: float, mask: np.ndarray, c_active: str, c_passive: str, c_grid: str, c_border: str) -> None:
    n = int(mask.shape[0])
    cw = w / n
    ch = h / n
    for j in range(n):
        for i in range(n):
            fc = c_active if int(mask[j, i]) == 1 else c_passive
            ax.add_patch(
                Rectangle(
                    (x0 + i * cw, y0 + (n - 1 - j) * ch),
                    cw,
                    ch,
                    facecolor=fc,
                    edgecolor=c_grid,
                    linewidth=0.6,
                )
            )
    ax.add_patch(Rectangle((x0, y0), w, h, facecolor="none", edgecolor=c_border, linewidth=1.1))


def _draw_3x3_with_arrows(ax, x0: float, y0: float, s: float, mode: str, c_active: str, c_passive: str, c_grid: str, c_border: str, c_ink: str) -> None:
    m = np.zeros((3, 3), dtype=np.int32)
    m[1, 1] = 1
    m[1, 2] = 1 if mode == "0deg" else 0
    m[0, 1] = 1 if mode == "90deg" else 0
    _draw_grid(ax, x0, y0, s, s, m, c_active, c_passive, c_grid, c_border)
    cw = s / 3
    ch = s / 3
    for j in range(3):
        for i in range(3):
            if m[j, i] != 1:
                continue
            cx = x0 + (i + 0.5) * cw
            cy = y0 + (3 - 1 - j + 0.5) * ch
            if mode == "0deg":
                p0 = (cx - 0.22 * cw, cy)
                p1 = (cx + 0.22 * cw, cy)
            else:
                p0 = (cx, cy - 0.22 * ch)
                p1 = (cx, cy + 0.22 * ch)
            ax.add_patch(
                FancyArrowPatch(
                    p0,
                    p1,
                    arrowstyle="-|>",
                    mutation_scale=9.5,
                    linewidth=1.0,
                    color=c_ink,
                )
            )


def _channel_map(mask: np.ndarray, out_n: int = 16) -> np.ndarray:
    n = int(mask.shape[0])
    iy = np.clip((np.linspace(0, n - 1, out_n)).round().astype(np.int64), 0, n - 1)
    ix = np.clip((np.linspace(0, n - 1, out_n)).round().astype(np.int64), 0, n - 1)
    return mask[np.ix_(iy, ix)].astype(np.float32)


def main() -> None:
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "svg.fonttype": "none",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )

    out_dir = Path(str(CFG["out_dir"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / str(CFG["out_name"])

    n = int(CFG["n"])
    m1 = _mask_a(n)
    m2 = _mask_b(n)

    fig, ax = plt.subplots(figsize=(12.0, 5.2))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # panels
    def panel(x, y, w, h, title):
        ax.add_patch(
            FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.008,rounding_size=0.02",
                facecolor=(1, 1, 1, 0.04),
                edgecolor=(0, 0, 0, 0.18),
                linewidth=1.0,
            )
        )
        ax.text(x + 0.015, y + h - 0.04, title, fontsize=13, weight="bold", color=CFG["ink"])

    panel(0.02, 0.06, 0.30, 0.88, "1) Material layout")
    panel(0.35, 0.06, 0.30, 0.88, "2) Encoding rule")
    panel(0.68, 0.06, 0.30, 0.88, "3) Encoded tensor")

    # left
    _draw_grid(ax, 0.08, 0.52, 0.20, 0.34, m1, CFG["active"], CFG["passive"], CFG["grid"], CFG["ink"])
    _draw_grid(ax, 0.08, 0.12, 0.20, 0.34, m2, CFG["active"], CFG["passive"], CFG["grid"], CFG["ink"])
    ax.text(0.05, 0.69, "Layer 1", rotation=90, va="center", ha="center", fontsize=12, color=CFG["ink"])
    ax.text(0.05, 0.29, "Layer 2", rotation=90, va="center", ha="center", fontsize=12, color=CFG["ink"])

    ax.add_patch(Rectangle((0.09, 0.90), 0.03, 0.018, facecolor=CFG["active"], edgecolor=CFG["ink"], linewidth=0.6))
    ax.text(0.125, 0.909, "Active", va="center", fontsize=11, color=CFG["ink"])
    ax.add_patch(Rectangle((0.19, 0.90), 0.03, 0.018, facecolor=CFG["passive"], edgecolor=CFG["ink"], linewidth=0.6))
    ax.text(0.225, 0.909, "Passive", va="center", fontsize=11, color=CFG["ink"])

    # middle
    _draw_3x3_with_arrows(ax, 0.40, 0.58, 0.12, "0deg", CFG["active"], CFG["passive"], CFG["grid"], CFG["ink"], CFG["ink"])
    _draw_3x3_with_arrows(ax, 0.40, 0.34, 0.12, "90deg", CFG["active"], CFG["passive"], CFG["grid"], CFG["ink"], CFG["ink"])
    ax.text(0.54, 0.66, "Active 0°  ->  (is_LCE, cos, sin) = (1, 1, 0)", fontsize=11, color=CFG["ink"])
    ax.text(0.54, 0.42, "Active 90° ->  (is_LCE, cos, sin) = (1, 0, 1)", fontsize=11, color=CFG["ink"])
    ax.text(0.40, 0.22, "Passive -> (0, 0, 0)", fontsize=11, color=CFG["ink"])

    # right channels (simple tensor view)
    ch1 = _channel_map(m1, 16)  # is_LCE
    ch2 = _channel_map(m1, 16)  # orient_cos (toy)
    ch3 = _channel_map(m2, 16)  # orient_sin (toy)
    cm = LinearSegmentedColormap.from_list("enc", [str(CFG["passive"]), str(CFG["active"])])

    def show_channel(arr, x, y, label):
        ax.imshow(arr, extent=(x, x + 0.16, y, y + 0.16), cmap=cm, interpolation="nearest", vmin=0, vmax=1, zorder=2)
        ax.add_patch(Rectangle((x, y), 0.16, 0.16, facecolor="none", edgecolor=CFG["ink"], linewidth=1.0))
        ax.text(x + 0.18, y + 0.08, label, va="center", fontsize=11, color=CFG["ink"])

    show_channel(ch1, 0.72, 0.67, "is_LCE")
    show_channel(ch2, 0.72, 0.44, "orient_cos")
    show_channel(ch3, 0.72, 0.21, "orient_sin")
    ax.text(0.72, 0.12, "Input shape: 16×16×3", fontsize=11, color=CFG["ink"])

    # connectors
    ax.add_patch(FancyArrowPatch((0.30, 0.50), (0.35, 0.50), arrowstyle="-|>", mutation_scale=12, linewidth=1.2, color=CFG["ink"]))
    ax.add_patch(FancyArrowPatch((0.65, 0.50), (0.68, 0.50), arrowstyle="-|>", mutation_scale=12, linewidth=1.2, color=CFG["ink"]))

    fig.savefig(stem.with_suffix(".svg"), format="svg", bbox_inches="tight", pad_inches=0.01, transparent=True)
    fig.savefig(stem.with_suffix(".png"), dpi=240, bbox_inches="tight", pad_inches=0.01, transparent=False)
    plt.close(fig)

    print(f"[OK] {stem.with_suffix('.svg')}")
    print(f"[OK] {stem.with_suffix('.png')}")


if __name__ == "__main__":
    main()

