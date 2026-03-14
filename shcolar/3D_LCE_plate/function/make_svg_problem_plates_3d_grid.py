#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Publication-quality 3D plate with grid-like material distribution.
Creates a fully enclosed box with visible grid lines on top surface.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Callable, Dict, Optional

import numpy as np
import plotly.graph_objects as go


CFG = {
    "n_cells": 8,  # Number of grid cells (8x8 grid)
    "output_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig\primitives_svg_editorial",
    "theme": "editorial_sage_plum",
    "thickness_flat": 0.08,
    "thickness_deformed": 0.08,
    "width": 900,
    "height": 650,
}

THEMES = {
    "editorial_sage_plum": {
        "top_surface": "rgb(137,179,150)",      # Passive green as base
        "grid_lines": "rgb(111,61,90)",         # Active purple as grid
        "side_dark": "rgb(70,70,80)",           # Dark gray for sides
        "side_mid": "rgb(90,90,100)",
        "side_light": "rgb(110,110,120)",
        "bottom": "rgb(60,60,70)",
    },
    "nature_mineral": {
        "top_surface": "rgb(45,141,145)",
        "grid_lines": "rgb(183,100,54)",
        "side_dark": "rgb(60,68,82)",
        "side_mid": "rgb(80,88,102)",
        "side_light": "rgb(100,108,122)",
        "bottom": "rgb(50,58,72)",
    },
}


def _create_grid_surface(
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    n_cells: int,
    theme: Dict[str, str],
) -> list:
    """Create top surface with grid lines as separate traces.

    Args:
        X, Y, Z: Mesh grid arrays (Z must be array, not function)
    """
    traces = []

    # Main surface (base color)
    traces.append(go.Surface(
        x=X, y=Y, z=Z,
        surfacecolor=np.ones_like(X),
        colorscale=[[0, theme["top_surface"]], [1, theme["top_surface"]]],
        showscale=False,
        lighting=dict(
            ambient=0.5,
            diffuse=0.7,
            specular=0.3,
            roughness=0.5,
        ),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    # Grid lines (as 3D lines on top of surface)
    grid_width = 1.0 / n_cells

    # Vertical grid lines (along x direction)
    for i in range(n_cells + 1):
        y_idx = int(i * (Y.shape[0] - 1) / n_cells)
        x_line = X[:, y_idx]
        y_line = Y[:, y_idx]
        z_line = Z[:, y_idx]

        traces.append(go.Scatter3d(
            x=x_line, y=y_line, z=z_line + 0.001,  # Slightly above surface
            mode='lines',
            line=dict(color=theme["grid_lines"], width=4),
            showlegend=False,
            hoverinfo='skip',
        ))

    # Horizontal grid lines (along y direction)
    for i in range(n_cells + 1):
        x_idx = int(i * (X.shape[1] - 1) / n_cells)
        x_line = X[x_idx, :]
        y_line = Y[x_idx, :]
        z_line = Z[x_idx, :]

        traces.append(go.Scatter3d(
            x=x_line, y=y_line, z=z_line + 0.001,
            mode='lines',
            line=dict(color=theme["grid_lines"], width=4),
            showlegend=False,
            hoverinfo='skip',
        ))

    return traces


def _create_box_walls(
    X: np.ndarray,
    Y: np.ndarray,
    Z_top: np.ndarray,
    thickness: float,
    theme: Dict[str, str],
) -> list:
    """Create all 6 faces of the box (top already created separately)."""
    traces = []
    Z_bottom = Z_top - thickness

    # Bottom face
    traces.append(go.Surface(
        x=X, y=Y, z=Z_bottom,
        surfacecolor=np.zeros_like(X),
        colorscale=[[0, theme["bottom"]], [1, theme["bottom"]]],
        showscale=False,
        lighting=dict(ambient=0.7, diffuse=0.5, specular=0.05),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    # Front wall (y = 0)
    n = X.shape[0]
    x_front = X[0, :]
    z_top_front = Z_top[0, :]
    z_bot_front = Z_bottom[0, :]

    X_front = np.vstack([x_front, x_front])
    Y_front = np.vstack([np.zeros_like(x_front), np.zeros_like(x_front)])
    Z_front = np.vstack([z_top_front, z_bot_front])

    traces.append(go.Surface(
        x=X_front, y=Y_front, z=Z_front,
        surfacecolor=np.zeros_like(X_front),
        colorscale=[[0, theme["side_dark"]], [1, theme["side_dark"]]],
        showscale=False,
        lighting=dict(ambient=0.6, diffuse=0.6, specular=0.1),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    # Back wall (y = 1)
    x_back = X[-1, :]
    z_top_back = Z_top[-1, :]
    z_bot_back = Z_bottom[-1, :]

    X_back = np.vstack([x_back, x_back])
    Y_back = np.vstack([np.ones_like(x_back), np.ones_like(x_back)])
    Z_back = np.vstack([z_top_back, z_bot_back])

    traces.append(go.Surface(
        x=X_back, y=Y_back, z=Z_back,
        surfacecolor=np.zeros_like(X_back),
        colorscale=[[0, theme["side_mid"]], [1, theme["side_mid"]]],
        showscale=False,
        lighting=dict(ambient=0.6, diffuse=0.6, specular=0.1),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    # Left wall (x = 0)
    y_left = Y[:, 0]
    z_top_left = Z_top[:, 0]
    z_bot_left = Z_bottom[:, 0]

    X_left = np.vstack([np.zeros_like(y_left), np.zeros_like(y_left)])
    Y_left = np.vstack([y_left, y_left])
    Z_left = np.vstack([z_top_left, z_bot_left])

    traces.append(go.Surface(
        x=X_left, y=Y_left, z=Z_left,
        surfacecolor=np.zeros_like(X_left),
        colorscale=[[0, theme["side_mid"]], [1, theme["side_mid"]]],
        showscale=False,
        lighting=dict(ambient=0.6, diffuse=0.6, specular=0.1),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    # Right wall (x = 1)
    y_right = Y[:, -1]
    z_top_right = Z_top[:, -1]
    z_bot_right = Z_bottom[:, -1]

    X_right = np.vstack([np.ones_like(y_right), np.ones_like(y_right)])
    Y_right = np.vstack([y_right, y_right])
    Z_right = np.vstack([z_top_right, z_bot_right])

    traces.append(go.Surface(
        x=X_right, y=Y_right, z=Z_right,
        surfacecolor=np.zeros_like(X_right),
        colorscale=[[0, theme["side_light"]], [1, theme["side_light"]]],
        showscale=False,
        lighting=dict(ambient=0.6, diffuse=0.6, specular=0.1),
        lightposition=dict(x=1000, y=800, z=2000),
        hoverinfo='skip',
    ))

    return traces


def _render_plate_grid(
    out_path: Path,
    n_cells: int,
    deformation_fn: Optional[Callable[[float, float], float]],
    theme: Dict[str, str],
    thickness: float,
    camera_eye: dict,
    width: int,
    height: int,
) -> Path:
    """Render plate with grid pattern."""

    # Generate mesh (finer than grid for smooth surface)
    n_mesh = 50
    x = np.linspace(0, 1, n_mesh)
    y = np.linspace(0, 1, n_mesh)
    X, Y = np.meshgrid(x, y)

    if deformation_fn is not None:
        Z = np.vectorize(deformation_fn)(X, Y)
    else:
        Z = np.zeros_like(X)

    fig = go.Figure()

    # Add top surface with grid
    grid_traces = _create_grid_surface(X, Y, Z, n_cells, theme)
    for trace in grid_traces:
        fig.add_trace(trace)

    # Add box walls
    wall_traces = _create_box_walls(X, Y, Z, thickness, theme)
    for trace in wall_traces:
        fig.add_trace(trace)

    fig.update_layout(
        scene=dict(
            xaxis=dict(visible=False),
            yaxis=dict(visible=False),
            zaxis=dict(visible=False),
            aspectmode='manual',
            aspectratio=dict(x=1, y=1, z=0.4),
            camera=dict(
                eye=camera_eye,
                center=dict(x=0, y=0, z=-0.05),
                up=dict(x=0, y=0, z=1),
            ),
        ),
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=0, r=0, t=0, b=0),
        width=width,
        height=height,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_image(str(out_path), format="svg")
    png_path = out_path.with_suffix(".png")
    fig.write_image(str(png_path), format="png", scale=2)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 3D plate with grid material distribution."
    )
    parser.add_argument("--out-dir", type=str, default=str(CFG["output_dir"]))
    parser.add_argument("--n-cells", type=int, default=int(CFG["n_cells"]))
    parser.add_argument(
        "--theme", type=str, default=str(CFG["theme"]),
        choices=sorted(THEMES.keys()),
    )
    parser.add_argument("--thickness-flat", type=float, default=float(CFG["thickness_flat"]))
    parser.add_argument("--thickness-deformed", type=float, default=float(CFG["thickness_deformed"]))
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    theme = THEMES[args.theme]

    # Camera: elevated view from front-right
    camera_eye = dict(x=1.5, y=1.3, z=1.1)

    # --- Material distribution (flat) ---
    print("Generating material distribution plate (grid pattern)...")
    mat_path = _render_plate_grid(
        out_dir / "plate_material_distribution_3d.svg",
        args.n_cells,
        deformation_fn=None,
        theme=theme,
        thickness=args.thickness_flat,
        camera_eye=camera_eye,
        width=CFG["width"],
        height=CFG["height"],
    )

    # --- Deformed shape ---
    def deformation_fn(u: float, v: float) -> float:
        z = 0.18 * np.sin(np.pi * u) * (0.35 + 0.65 * v)
        z += 0.07 * np.sin(np.pi * v) * (u - 0.5)
        z += 0.025 * np.sin(2.8 * np.pi * u) * (1.0 - v * 0.6)
        return float(z)

    print("Generating deformed shape plate (grid pattern)...")
    def_path = _render_plate_grid(
        out_dir / "plate_deformed_shape_3d.svg",
        args.n_cells,
        deformation_fn=deformation_fn,
        theme=theme,
        thickness=args.thickness_deformed,
        camera_eye=camera_eye,
        width=CFG["width"],
        height=CFG["height"],
    )

    print("=" * 70)
    print(f"Done (theme={args.theme}, grid={args.n_cells}x{args.n_cells})")
    print(f"  material : {mat_path}")
    print(f"  deformed : {def_path}")
    print(f"  (PNG previews saved)")
    print("=" * 70)


if __name__ == "__main__":
    main()
