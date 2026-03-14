"""
Figure 1: Forward Network Architecture (3D LCE Plate Prediction)

This script generates a clean, paper-style multi-panel schematic (vector PDF/SVG)
for the forward predictor used in the LCE inverse-design pipeline.

Design goals:
- crisp vector infographic; aligned layout; short labels only
- pastel scientific palette (encoding/yellow, encoder/blue, decoder/orange, etc.)
- schematic tensors: 15x15x2 material grid -> 16x16x3 features -> U-Net -> 16x16x3 displacements

Output:
- shcolar/3D_LCE_plate/results/fig/fig1_forward_architecture.{pdf,svg,png}
Optionally copies the PDF into the local Overleaf project if present.
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle
from matplotlib.path import Path as MplPath


# ----------------------------- Styling -----------------------------

PALETTE = {
    "bg": "#ffffff",
    "ink": "#1f2937",  # slate-800
    "muted": "#6b7280",  # gray-500
    "panel_border": "#94a3b8",  # slate-400
    "panel_a": "#fff7dc",  # pale yellow
    "panel_b": "#eef6ff",  # very light blue
    "panel_c": "#fff1f2",  # very light red
    "encoder": "#9cc7eb",  # pastel blue
    "decoder": "#f5b67f",  # pastel orange
    "latent": "#2b1b47",  # deep purple
    "passive": "#e5e7eb",  # gray-200
    "layer0_arrow": "#2563eb",  # blue-600
    "layer1_arrow": "#dc2626",  # red-600
    "shadow": "#000000",
}


def _round_box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fc: str,
    ec: str,
    lw: float = 1.0,
    r: float = 0.015,
    shadow: bool = True,
    shadow_dx: float = 0.006,
    shadow_dy: float = -0.006,
    shadow_alpha: float = 0.12,
    z: float = 1.0,
):
    if shadow:
        ax.add_patch(
            FancyBboxPatch(
                (x + shadow_dx, y + shadow_dy),
                w,
                h,
                boxstyle=f"round,pad=0.004,rounding_size={r}",
                linewidth=0,
                facecolor=PALETTE["shadow"],
                alpha=shadow_alpha,
                zorder=z - 0.1,
            )
        )
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle=f"round,pad=0.004,rounding_size={r}",
            linewidth=lw,
            edgecolor=ec,
            facecolor=fc,
            zorder=z,
        )
    )


def _arrow(ax, x0, y0, x1, y1, *, text: str | None = None, color=None, lw=1.0, ms=12, z=5, style="-|>"):
    color = PALETTE["ink"] if color is None else color
    ax.add_patch(
        FancyArrowPatch(
            (x0, y0),
            (x1, y1),
            arrowstyle=style,
            mutation_scale=ms,
            linewidth=lw,
            color=color,
            zorder=z,
        )
    )
    if text:
        ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 0.012, text, ha="center", va="bottom", fontsize=8, color=PALETTE["muted"])


def _arc_arrow(ax, x0, y0, x1, y1, rad: float, *, text: str | None = None, color=None, lw=1.0, ms=10, z=4, dashed=True):
    color = PALETTE["ink"] if color is None else color
    ls = (0, (3, 3)) if dashed else "-"
    ax.add_patch(
        FancyArrowPatch(
            (x0, y0),
            (x1, y1),
            arrowstyle="-|>",
            mutation_scale=ms,
            linewidth=lw,
            linestyle=ls,
            color=color,
            connectionstyle=f"arc3,rad={rad}",
            zorder=z,
        )
    )
    if text:
        ax.text((x0 + x1) / 2, max(y0, y1) + 0.02, text, ha="center", va="bottom", fontsize=8, color=PALETTE["muted"])


def _panel(ax, x, y, w, h, *, tag: str, title: str, fc: str):
    _round_box(ax, x, y, w, h, fc=fc, ec=PALETTE["panel_border"], lw=1.0, r=0.02, shadow=False, z=0.5)
    ax.text(x + 0.012, y + h - 0.035, f"({tag})", ha="left", va="center", fontsize=10, color=PALETTE["ink"], weight="bold")
    ax.text(x + w / 2, y + h - 0.035, title, ha="center", va="center", fontsize=10, color=PALETTE["ink"])


def _draw_grid_layer(
    ax,
    x: float,
    y: float,
    size: float,
    *,
    n: int = 15,
    active_mask=None,
    arrow_dir: str = "h",
    arrow_color: str = "#000000",
):
    """Draw an n×n cell grid with optional arrows in active cells."""
    cell = size / n
    for i in range(n):
        for j in range(n):
            is_active = True if active_mask is None else bool(active_mask[j][i])
            fc = "#ffffff" if is_active else PALETTE["passive"]
            ax.add_patch(
                Rectangle(
                    (x + i * cell, y + j * cell),
                    cell,
                    cell,
                    linewidth=0.35,
                    edgecolor="#cbd5e1",
                    facecolor=fc,
                    zorder=1.5,
                )
            )
            if is_active:
                # draw a tiny arrow; keep it simple and sparse (every other cell)
                if (i + j) % 2 == 0:
                    cx = x + (i + 0.5) * cell
                    cy = y + (j + 0.5) * cell
                    if arrow_dir == "h":
                        _arrow(ax, cx - 0.25 * cell, cy, cx + 0.25 * cell, cy, color=arrow_color, lw=0.8, ms=8, z=2, style="-|>")
                    else:
                        _arrow(ax, cx, cy - 0.25 * cell, cx, cy + 0.25 * cell, color=arrow_color, lw=0.8, ms=8, z=2, style="-|>")


def _heatmap_tile(ax, x: float, y: float, size: float, data, *, cmap: str, label: str):
    """Draw a small vector heatmap tile (data is 2D array)."""
    n = len(data)
    cell = size / n
    norm = mpl.colors.Normalize(vmin=min(min(r) for r in data), vmax=max(max(r) for r in data))
    cm = mpl.cm.get_cmap(cmap)
    for j in range(n):
        for i in range(n):
            v = data[j][i]
            ax.add_patch(
                Rectangle(
                    (x + i * cell, y + j * cell),
                    cell,
                    cell,
                    linewidth=0.0,
                    facecolor=cm(norm(v)),
                    zorder=2.0,
                )
            )
    ax.add_patch(Rectangle((x, y), size, size, linewidth=0.8, edgecolor="#94a3b8", facecolor="none", zorder=2.2))
    ax.text(x + size / 2, y - 0.018, label, ha="center", va="top", fontsize=8, color=PALETTE["ink"])
    ax.text(x + size / 2, y - 0.038, "16×16×1", ha="center", va="top", fontsize=7, color=PALETTE["muted"])


def _make_synthetic_features(n: int = 16):
    """Schematic feature maps: is_LCE, orient_cos, orient_sin."""
    # simple deterministic patterns (avoid implying real data)
    is_lce = [[0.0 for _ in range(n)] for _ in range(n)]
    oc = [[0.0 for _ in range(n)] for _ in range(n)]
    os = [[0.0 for _ in range(n)] for _ in range(n)]

    for j in range(n):
        for i in range(n):
            # active region: a central band + a corner patch
            active = (3 <= i <= 12 and 6 <= j <= 9) or (2 <= i <= 5 and 2 <= j <= 5)
            is_lce[j][i] = 1.0 if active else 0.0
            if active:
                # encode a schematic "orientation" change across space
                if j >= 8:
                    oc[j][i] = 1.0
                    os[j][i] = 0.0
                else:
                    oc[j][i] = 0.0
                    os[j][i] = 1.0
            else:
                oc[j][i] = 0.0
                os[j][i] = 0.0
    return is_lce, oc, os


def _draw_unet(ax, px, py, pw, ph):
    """Panel (b): U-Net schematic."""
    # block geometry
    bw = 0.26 * pw
    bh = 0.12 * ph
    left_x = px + 0.08 * pw
    right_x = px + 0.66 * pw

    y1 = py + 0.72 * ph
    y2 = py + 0.52 * ph
    y3 = py + 0.32 * ph
    y4 = py + 0.12 * ph

    # encoder blocks
    enc = [
        (left_x, y1, "Enc1\n16×16×32"),
        (left_x + 0.04 * pw, y2, "Enc2\n8×8×64"),
        (left_x + 0.08 * pw, y3, "Enc3\n4×4×128"),
        (left_x + 0.12 * pw, y4, "Enc4\n2×2×256"),
    ]
    enc_centers = []
    for x, y, t in enc:
        _round_box(ax, x, y, bw, bh, fc=PALETTE["encoder"], ec="#6095c5", lw=1.0, r=0.02, shadow=True, z=2.0)
        ax.text(x + bw / 2, y + bh / 2, t, ha="center", va="center", fontsize=8.5, color=PALETTE["ink"])
        enc_centers.append((x + bw, y + bh / 2))

    # down arrows (MaxPool)
    for (x0, y0, _), (x1, y1n, _) in zip(enc[:-1], enc[1:]):
        _arrow(ax, x0 + bw / 2, y0 - 0.01, x1 + bw / 2, y1n + bh + 0.01, text="MaxPool\n2×2", color=PALETTE["ink"], lw=0.9, ms=10, z=3)

    # latent block (compact)
    lx = px + 0.44 * pw
    ly = py + 0.10 * ph
    lw = 0.14 * pw
    lh = 0.16 * ph
    _round_box(ax, lx, ly, lw, lh, fc=PALETTE["latent"], ec="#1f1140", lw=1.0, r=0.02, shadow=True, z=2.5)
    ax.text(lx + lw / 2, ly + lh / 2, "latent\n2×2×256", ha="center", va="center", fontsize=8.5, color="#ffffff")

    # connect last encoder to latent
    ex4, ey4, _ = enc[-1]
    _arrow(ax, ex4 + bw, ey4 + bh / 2, lx, ly + lh / 2, color=PALETTE["ink"], lw=0.9, ms=10, z=3)

    # decoder blocks
    dec = [
        (right_x - 0.08 * pw, y3, "Dec1\n4×4×128"),
        (right_x - 0.04 * pw, y2, "Dec2\n8×8×64"),
        (right_x, y1, "Dec3\n16×16×32"),
    ]
    dec_left_edges = []
    for x, y, t in dec:
        _round_box(ax, x, y, bw, bh, fc=PALETTE["decoder"], ec="#c5864f", lw=1.0, r=0.02, shadow=True, z=2.0)
        ax.text(x + bw / 2, y + bh / 2, t, ha="center", va="center", fontsize=8.5, color=PALETTE["ink"])
        dec_left_edges.append((x, y + bh / 2))

    # up arrows (ConvTranspose)
    # latent -> dec1 -> dec2 -> dec3
    _arrow(ax, lx + lw, ly + lh / 2, dec[0][0], dec[0][1] + bh / 2, text="UpConv\n2×2", color=PALETTE["ink"], lw=0.9, ms=10, z=3)
    _arrow(ax, dec[0][0] + bw / 2, dec[0][1] + bh + 0.01, dec[1][0] + bw / 2, dec[1][1] - 0.01, text="ConvTranspose\n2×2", color=PALETTE["ink"], lw=0.9, ms=10, z=3)
    _arrow(ax, dec[1][0] + bw / 2, dec[1][1] + bh + 0.01, dec[2][0] + bw / 2, dec[2][1] - 0.01, text="ConvTranspose\n2×2", color=PALETTE["ink"], lw=0.9, ms=10, z=3)

    # skip connections (dashed arcs) with "concat"
    # Enc1->Dec3, Enc2->Dec2, Enc3->Dec1
    # route arcs above to avoid overlap
    e1 = (enc[0][0] + bw, enc[0][1] + bh / 2)
    d3 = (dec[2][0], dec[2][1] + bh / 2)
    _arc_arrow(ax, e1[0], e1[1], d3[0], d3[1], rad=0.25, text="concat", color="#3b82f6", lw=0.9, ms=9, z=2.8, dashed=True)

    e2 = (enc[1][0] + bw, enc[1][1] + bh / 2)
    d2 = (dec[1][0], dec[1][1] + bh / 2)
    _arc_arrow(ax, e2[0], e2[1], d2[0], d2[1], rad=0.18, text="concat", color="#3b82f6", lw=0.9, ms=9, z=2.8, dashed=True)

    e3 = (enc[2][0] + bw, enc[2][1] + bh / 2)
    d1 = (dec[0][0], dec[0][1] + bh / 2)
    _arc_arrow(ax, e3[0], e3[1], d1[0], d1[1], rad=0.12, text="concat", color="#3b82f6", lw=0.9, ms=9, z=2.8, dashed=True)

    # output conv (right)
    out_x = px + pw - 0.06 * pw
    out_y = py + 0.52 * ph
    _arrow(ax, dec[2][0] + bw, dec[2][1] + bh / 2, out_x, out_y, text="Conv", color=PALETTE["ink"], lw=0.9, ms=10, z=3)


def _draw_surface_inset(ax, x: float, y: float, w: float, h: float):
    """A small pseudo-3D deformed surface mesh (vector polygons)."""
    # make a local coordinate system in [0,1]x[0,1]
    nu = 10
    nv = 10
    # projection parameters
    sx = w
    sy = h

    def proj(u, v, z):
        # simple oblique projection
        xx = u + 0.55 * v
        yy = 0.25 * v + 0.9 * z
        return x + 0.08 * sx + xx * 0.78 * sx, y + 0.10 * sy + yy * 0.78 * sy

    # generate vertices and faces
    us = [i / (nu - 1) for i in range(nu)]
    vs = [j / (nv - 1) for j in range(nv)]
    Z = [[0.18 * math.sin(math.pi * u) * math.cos(math.pi * v) for u in us] for v in vs]

    polys = []
    colors = []
    cmap = mpl.cm.get_cmap("RdBu_r")
    norm = mpl.colors.Normalize(vmin=-0.18, vmax=0.18)
    for j in range(nv - 1):
        for i in range(nu - 1):
            u00, v00 = us[i], vs[j]
            u10, v10 = us[i + 1], vs[j]
            u11, v11 = us[i + 1], vs[j + 1]
            u01, v01 = us[i], vs[j + 1]
            z00 = Z[j][i]
            z10 = Z[j][i + 1]
            z11 = Z[j + 1][i + 1]
            z01 = Z[j + 1][i]
            p00 = proj(u00, v00, z00)
            p10 = proj(u10, v10, z10)
            p11 = proj(u11, v11, z11)
            p01 = proj(u01, v01, z01)
            polys.append([p00, p10, p11, p01])
            colors.append(cmap(norm((z00 + z10 + z11 + z01) / 4)))

    pc = PolyCollection(polys, facecolors=colors, edgecolors="none", zorder=2.0)
    ax.add_collection(pc)

    # overlay a light wireframe
    for j in range(nv):
        pts = [proj(us[i], vs[j], Z[j][i]) for i in range(nu)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#334155", lw=0.4, alpha=0.55, zorder=2.2)
    for i in range(nu):
        pts = [proj(us[i], vs[j], Z[j][i]) for j in range(nv)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color="#334155", lw=0.4, alpha=0.55, zorder=2.2)

    # inset border
    ax.add_patch(
        FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.004,rounding_size=0.015",
            linewidth=0.9,
            edgecolor="#94a3b8",
            facecolor="#ffffff",
            zorder=1.0,
        )
    )

    # labels + boundary markers
    ax.text(x + 0.05 * w, y + h - 0.08 * h, "Deformed surface", ha="left", va="center", fontsize=8, color=PALETTE["ink"])
    ax.text(x + 0.05 * w, y + h - 0.16 * h, "color: $u_z$", ha="left", va="center", fontsize=7, color=PALETTE["muted"])

    # fixed boundary marker (left edge clamp)
    fx = x + 0.10 * w
    fy = y + 0.18 * h
    ax.add_patch(Rectangle((fx - 0.018 * w, fy), 0.015 * w, 0.20 * h, facecolor="#111827", edgecolor="none", zorder=3))
    for k in range(5):
        ax.plot(
            [fx - 0.010 * w, fx + 0.020 * w],
            [fy + (0.02 + k * 0.03) * h, fy + (0.02 + k * 0.03) * h],
            color="#111827",
            lw=0.8,
            zorder=3,
        )
    ax.text(fx + 0.03 * w, fy + 0.12 * h, "fixed", ha="left", va="center", fontsize=7, color=PALETTE["muted"])

    # free boundary label (right edge)
    ax.text(x + 0.78 * w, y + 0.18 * h, "free", ha="left", va="center", fontsize=7, color=PALETTE["muted"])


def main():
    # vector-friendly settings
    mpl.rcParams.update(
        {
            "figure.facecolor": PALETTE["bg"],
            "savefig.facecolor": PALETTE["bg"],
            "font.family": "DejaVu Sans",
            "pdf.fonttype": 42,  # embed TrueType
            "ps.fonttype": 42,
        }
    )

    fig = plt.figure(figsize=(12.0, 3.9))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # panels
    pa = (0.02, 0.08, 0.31, 0.86)
    pb = (0.35, 0.08, 0.38, 0.86)
    pc = (0.75, 0.08, 0.23, 0.86)
    _panel(ax, *pa, tag="a", title="Material encoding", fc=PALETTE["panel_a"])
    _panel(ax, *pb, tag="b", title="Encoder–decoder U-Net", fc=PALETTE["panel_b"])
    _panel(ax, *pc, tag="c", title="Output prediction", fc=PALETTE["panel_c"])

    # ---------- Panel (a): dual-layer grid + features ----------
    ax.text(pa[0] + 0.02, pa[1] + pa[3] - 0.10, "Input grid: 15×15×2", ha="left", va="center", fontsize=8, color=PALETTE["muted"])
    gx = pa[0] + 0.04
    gsize = 0.17
    gy0 = pa[1] + 0.52
    gy1 = pa[1] + 0.28

    # active masks (schematic)
    def mask_layer0(n=15):
        m = [[True for _ in range(n)] for _ in range(n)]
        for j in range(n):
            for i in range(n):
                # passive corners
                if (i < 4 and j < 6) or (i > 10 and j < 4):
                    m[j][i] = False
        return m

    def mask_layer1(n=15):
        m = [[True for _ in range(n)] for _ in range(n)]
        for j in range(n):
            for i in range(n):
                # passive band
                if j < 3 or (i < 3 and j > 10):
                    m[j][i] = False
        return m

    _draw_grid_layer(ax, gx, gy0, gsize, n=15, active_mask=mask_layer0(), arrow_dir="h", arrow_color=PALETTE["layer0_arrow"])
    ax.text(gx - 0.015, gy0 + gsize / 2, "Layer 0\n0°", ha="right", va="center", fontsize=8, color=PALETTE["ink"])

    _draw_grid_layer(ax, gx, gy1, gsize, n=15, active_mask=mask_layer1(), arrow_dir="v", arrow_color=PALETTE["layer1_arrow"])
    ax.text(gx - 0.015, gy1 + gsize / 2, "Layer 1\n90°", ha="right", va="center", fontsize=8, color=PALETTE["ink"])

    # zoomed inset (3x3)
    inz_x = gx + gsize + 0.04
    inz_y = gy0 + 0.03
    inz_s = 0.10
    _round_box(ax, inz_x, inz_y, inz_s, inz_s, fc="#ffffff", ec="#94a3b8", lw=0.9, r=0.02, shadow=True, z=2.5)
    # draw 3x3 patch
    cell = inz_s / 3
    for j in range(3):
        for i in range(3):
            ax.add_patch(Rectangle((inz_x + i * cell, inz_y + j * cell), cell, cell, facecolor="#ffffff", edgecolor="#cbd5e1", lw=0.6, zorder=2.6))
            if (i + j) % 2 == 0:
                _arrow(ax, inz_x + (i + 0.2) * cell, inz_y + (j + 0.5) * cell, inz_x + (i + 0.8) * cell, inz_y + (j + 0.5) * cell, color=PALETTE["layer0_arrow"], lw=0.8, ms=7, z=2.8)
    ax.text(inz_x + inz_s / 2, inz_y - 0.018, "zoom: 3×3", ha="center", va="top", fontsize=7, color=PALETTE["muted"])

    # arrow from grid to features
    _arrow(ax, gx + gsize + 0.02, gy0 + gsize / 2, inz_x, inz_y + inz_s / 2, color=PALETTE["ink"], lw=0.9, ms=10, z=3)

    # feature maps (16x16x3)
    is_lce, oc, os = _make_synthetic_features(16)
    fx = pa[0] + 0.13
    fy = pa[1] + 0.10
    ts = 0.13
    _heatmap_tile(ax, fx, fy, ts, is_lce, cmap="Greys", label="is_LCE")
    _heatmap_tile(ax, fx + 0.15, fy, ts, oc, cmap="viridis", label="orient_cos")
    _heatmap_tile(ax, fx + 0.30, fy, ts, os, cmap="magma", label="orient_sin")
    ax.text(fx, fy + ts + 0.02, "Encoded maps: 16×16×3", ha="left", va="bottom", fontsize=8, color=PALETTE["muted"])

    # connect inset to feature maps
    _arrow(ax, inz_x + inz_s / 2, inz_y, fx + ts / 2, fy + ts + 0.05, color=PALETTE["ink"], lw=0.9, ms=10, z=3)

    # ---------- Panel (b): U-Net ----------
    _draw_unet(ax, *pb)

    # arrow between panels a -> b
    _arrow(ax, pa[0] + pa[2] + 0.01, pa[1] + 0.43, pb[0] - 0.01, pb[1] + 0.43, color=PALETTE["ink"], lw=1.0, ms=12, z=6)

    # ---------- Panel (c): outputs ----------
    ax.text(pc[0] + 0.02, pc[1] + pc[3] - 0.10, "Disp. field: 16×16×3", ha="left", va="center", fontsize=8, color=PALETTE["muted"])

    # output heatmaps
    hx = pc[0] + 0.06
    hy = pc[1] + 0.55
    hs = 0.13
    # synthetic displacement channels
    n = 16
    ux = [[math.sin(2 * math.pi * (i / (n - 1))) * 0.5 + 0.1 * math.cos(2 * math.pi * (j / (n - 1))) for i in range(n)] for j in range(n)]
    uy = [[math.cos(2 * math.pi * (j / (n - 1))) * 0.5 + 0.1 * math.sin(2 * math.pi * (i / (n - 1))) for i in range(n)] for j in range(n)]
    uz = [[math.sin(math.pi * (i / (n - 1))) * math.sin(math.pi * (j / (n - 1))) for i in range(n)] for j in range(n)]
    _heatmap_tile(ax, hx, hy, hs, ux, cmap="viridis", label="$u_x$")
    _heatmap_tile(ax, hx + 0.15, hy, hs, uy, cmap="cividis", label="$u_y$")
    _heatmap_tile(ax, hx + 0.30, hy, hs, uz, cmap="RdBu_r", label="$u_z$")

    # surface inset
    sx = pc[0] + 0.05
    sy = pc[1] + 0.14
    sw = pc[2] - 0.10
    sh = 0.32
    _draw_surface_inset(ax, sx, sy, sw, sh)

    # arrow b -> c
    _arrow(ax, pb[0] + pb[2] + 0.01, pb[1] + 0.43, pc[0] - 0.01, pc[1] + 0.43, color=PALETTE["ink"], lw=1.0, ms=12, z=6)

    # subtle title (optional, short)
    ax.text(0.5, 0.975, "Forward Network Architecture", ha="center", va="center", fontsize=12, color=PALETTE["ink"], weight="bold")
    ax.text(0.5, 0.945, "3D LCE plate prediction (schematic)", ha="center", va="center", fontsize=9, color=PALETTE["muted"])

    # outputs
    out_dir = Path("shcolar/3D_LCE_plate/results/fig")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = out_dir / "fig1_forward_architecture"
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".svg"), bbox_inches="tight")
    fig.savefig(stem.with_suffix(".png"), bbox_inches="tight", dpi=300)

    # optional: copy into local Overleaf toolkit if it exists
    overleaf_pdf = Path(r"\\wsl.localhost\Ubuntu\home\asou\my_overleaf\overleaf-toolkit\article\main\figures") / "fig1_forward_architecture.pdf"
    try:
        overleaf_pdf.parent.mkdir(parents=True, exist_ok=True)
        overleaf_pdf.write_bytes(stem.with_suffix(".pdf").read_bytes())
    except Exception:
        # do not fail the main export if Overleaf path is unavailable
        pass

    plt.close(fig)
    print(f"Wrote: {stem.with_suffix('.pdf')}")
    print(f"Wrote: {stem.with_suffix('.svg')}")
    print(f"Wrote: {stem.with_suffix('.png')}")
    if overleaf_pdf.exists():
        print(f"Copied to: {overleaf_pdf}")


if __name__ == "__main__":
    main()

