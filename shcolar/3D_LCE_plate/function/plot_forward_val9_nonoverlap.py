# -*- coding: utf-8 -*-
"""
Forward validation 9-sample non-overlap panel.

Goal
----
Select samples from the validation split, exclude bending_x / bending_y / saddle
by shape classification, and export a paper-ready GT-vs-Pred 3D overlay panel.

Reuse
-----
- Validation split + inference protocol:
  `function/evaluate_forward_scatter.py`
- Shape classification protocol:
  `function/analyze_reachable_shapes.py`
- 3D visualization style:
  lightweight overlay (GT wireframe + Pred colored surface), inspired by
  `inverse_design/framework/run_demo_xyz.py`.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
import numpy as np
try:
    import torch
except Exception:
    torch = None

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from matplotlib.patches import Rectangle

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


current_dir = Path(__file__).parent
project_root = current_dir.parent
sys.path.insert(0, str(project_root))

FULL_PIPELINE_AVAILABLE = True
FULL_PIPELINE_IMPORT_ERROR = ""
try:
    from function.evaluate_forward_scatter import (  # noqa: E402
        enforce_diagonal_2point_bc_xy,
        enforce_diagonal_2point_bc_z,
        inference_on_validation,
        load_model_and_config,
        load_validation_data,
    )
    from function.analyze_reachable_shapes import (  # noqa: E402
        SHAPE_ANALYSIS_CONFIG,
        _classify_shape,
        _fft_shape_features_16x16,
        _finite_diff_grad_energy_batch,
        _fit_quadratic_surface,
    )
except Exception as exc:
    FULL_PIPELINE_AVAILABLE = False
    FULL_PIPELINE_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"
    SHAPE_ANALYSIS_CONFIG = {}


PLOT_VAL9_CONFIG: Dict[str, object] = {
    # -------------------- Preview mode --------------------
    # True: use synthetic demo data for quick style tuning (no model/data dependency)
    # False: run full validation inference pipeline
    "quick_demo": False,
    "demo_seed": 12,

    # -------------------- Models --------------------
    "xy_model": {
        "checkpoint_path": r"E:\results\checkpoints\test_xy_new\1074.-3in-uxy-enc3c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308\best_model.pth",
        "config_path": r"E:\results\checkpoints\test_xy_new\1074.-3in-uxy-enc3c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308\config.json",
    },
    "z_model": {
        "checkpoint_path": r"E:\results\checkpoints\test_z_neww\1061.-3in-uz-enc3c-mse-unet16-1e3-wd1e3-bc0-bs128-s42-0310-corot_z\best_model.pth",
        "config_path": r"E:\results\checkpoints\test_z_neww\1061.-3in-uz-enc3c-mse-unet16-1e3-wd1e3-bc0-bs128-s42-0310-corot_z\config.json",
    },

    # -------------------- Data / split --------------------
    "data_paths": [
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk000.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk001.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk002.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk003.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk004.npz",
    ],
    "train_ratio": 0.9,
    "val_ratio": 0.1,
    "random_seed": 42,
    "val_indices_path": None,
    "prefer_config_split": True,
    "auto_val_indices_path": True,
    "enable_outlier_filter": True,
    "outlier_threshold": 3.0,

    # -------------------- Inference --------------------
    "device": "cuda",
    "batch_size": 256,
    "xy_enforce_bc": True,
    "xy_bc_type": "diagonal_2point",
    "z_abs_compare": True,
    "z_enforce_bc": True,
    "z_bc_type": "diagonal_2point",

    # -------------------- Extra target keys --------------------
    "abs_x_key": "disp_abs_x",
    "abs_y_key": "disp_abs_y",
    "abs_z_keys": ["disp_abs_z", "disp_abs_z_16x16"],
    "rigid_z_keys": ["disp_rigid_z", "disp_rigid_z_16x16"],
    "corot_z_keys": ["disp_corot_z", "disp_corot_z_16x16"],

    # -------------------- Shape filter --------------------
    "shape_space": "corot_z",  # locked by design
    "exclude_labels": ["bending_x", "bending_y", "saddle"],
    "classifier_overrides": {},

    # -------------------- Selection --------------------
    "num_samples": 12,
    "sample_seed": 0,
    "selection_policy": "auto_fill_non_excluded",
    "priority_labels": [
        "twist",
        "checker_ripple",
        "wavy",
        "complex",
        "bending_diag",
        "bowl",
        "dome",
        "low_curvature",
        "flat",
        "other",
    ],

    # -------------------- Plot --------------------
    "tile_metric": "max_abs_dz_mm",
    "title_style": "compact_mm",  # compact_mm | verbose
    "physical_size_xy": (45.0, 45.0),
    "view_elev": 30.0,
    "view_azim": -50.0,
    "panel_background": "#ececec",
    "title_color": "#111111",
    "title_fontsize": 12,
    "cmap": "viridis",
    # Purple-green editorial palette with slightly deeper mid tone.
    "custom_cmap": ["#86B097", "#C3CEC4", "#6E4A61"],
    "height_color_span_scale": 0.62,
    "show_wireframe_gt": False,
    "wire_color": "#2a2a2a",
    "wire_lw": 0.75,
    "wire_alpha": 0.88,
    "wire_ls_gt": "--",
    "wire_z_offset_gt": 0.0,
    "show_wireframe_pred": True,
    "wire_color_pred": "#E07A2D",
    "wire_lw_pred": 0.80,
    "wire_alpha_pred": 0.88,
    "wire_ls_pred": "--",
    "wire_z_offset_pred": 0.0,
    "show_surface_gt": True,
    "show_surface_pred": True,
    "gt_surface_color": "#d2bfdc",
    "gt_surface_alpha": 0.48,
    "overlay_pred_color_mode": "height",  # error_abs | height
    "error_map_gamma": 0.82,
    "texture_strength": 0.00,
    "surface_alpha_min": 0.74,
    "surface_alpha_max": 0.92,
    "surface_alpha": 0.86,
    "hide_axis_frame": True,
    "transparent_background": True,
    "show_surface_outline": True,
    "surface_outline_color": "#111111",
    "surface_outline_lw": 0.55,
    "surface_outline_alpha": 0.92,
    "surface_outline_z_offset": 0.02,
    "show_outer_border": False,
    "outer_border_color": "#111111",
    "outer_border_lw": 2.2,
    "show_metric_titles": False,
    "individual_compare_mode": "overlay",  # side_by_side | overlay
    "individual_render_mode": "overlay",  # pred_gradient | overlay
    "individual_show_pair_labels": False,
    "individual_gt_label": "GT",
    "individual_pred_label": "Pred",
    "figure_size": (10.6, 8.2),
    "panel_columns": 3,
    "dpi": 600,
    "save_svg": True,
    "save_png": False,
    "save_panel": True,
    "save_individual_samples": True,
    "individual_output_subdir": "individual_samples_12svg",
    "individual_name_template": "sample_{order:02d}_val{val_idx:04d}",
    "individual_figure_size": (3.6, 3.0),
    "metrics_csv_name": "forward_val12_error_metrics.csv",
    "demo_metrics_csv_name": "forward_val12_demo_error_metrics.csv",
    "save_error_summary_json": False,

    # -------------------- Output --------------------
    "output_dir": r"E:\results\chapter2_forward_val_9",
}


def _to_displacement_space(wrapper, pred_out: np.ndarray) -> np.ndarray:
    coords_np = None
    if bool(getattr(wrapper, "use_deformed_coords", False)) and hasattr(wrapper, "initial_coords"):
        coords_np = wrapper.initial_coords.astype(np.float32)[None, ...]  # (1,2,16,16)
    pred_disp = pred_out
    if coords_np is not None and pred_out.ndim == 4 and pred_out.shape[1] >= 2:
        pred_disp = pred_out.copy()
        pred_disp[:, :2] = pred_disp[:, :2] - coords_np
    return np.asarray(pred_disp, dtype=np.float32)


def _pick_extra(extras_val: Dict[str, np.ndarray], keys: Sequence[str]) -> Optional[np.ndarray]:
    for key in keys:
        if key in extras_val:
            return np.asarray(extras_val[key], dtype=np.float32)
    return None


def _dedup(seq: Sequence[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in seq:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def _r2_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    yt = np.asarray(y_true, dtype=np.float64).reshape(-1)
    yp = np.asarray(y_pred, dtype=np.float64).reshape(-1)
    sse = float(np.sum((yt - yp) ** 2))
    sst = float(np.sum((yt - float(np.mean(yt))) ** 2))
    return float(1.0 - sse / (sst + 1e-12))


def _predict_quadratic_16x16(fit) -> np.ndarray:
    xs = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    ys = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys, indexing="xy")
    z = fit.a * X * X + fit.b * Y * Y + fit.c * X * Y + fit.d * X + fit.e * Y + fit.f
    return np.asarray(z, dtype=np.float32)


def _resolve_val_indices_path(cfg: Dict[str, object]) -> Tuple[Optional[Path], str]:
    explicit = cfg.get("val_indices_path", None)
    if explicit:
        p = Path(str(explicit))
        if p.exists():
            return p, "explicit"
        print(f"[WARN] val_indices_path not found: {p}")

    if bool(cfg.get("auto_val_indices_path", True)):
        candidates: List[Path] = []
        for model_key in ("z_model", "xy_model"):
            model_info = dict(cfg.get(model_key, {}))
            ckpt = model_info.get("checkpoint_path", None)
            cfp = model_info.get("config_path", None)
            if ckpt:
                candidates.append(Path(str(ckpt)).parent / "val_indices.npz")
            if cfp:
                candidates.append(Path(str(cfp)).parent / "val_indices.npz")

        for cand in candidates:
            if cand.exists():
                return cand, "auto"

    return None, "none"


def _load_global_val_indices_if_available(cfg: Dict[str, object], n_val: int) -> Tuple[Optional[np.ndarray], Dict[str, object]]:
    val_idx_path, source = _resolve_val_indices_path(cfg)
    info: Dict[str, object] = {
        "val_indices_source": source,
        "val_indices_path": str(val_idx_path) if val_idx_path else None,
        "global_idx_available": False,
        "note": "",
    }

    if val_idx_path is None:
        info["note"] = "No val_indices file found; fallback split likely seed+ratio."
        return None, info

    try:
        loaded = np.load(str(val_idx_path), allow_pickle=True)
        if "val_indices" not in loaded:
            info["note"] = "val_indices.npz has no key 'val_indices'."
            return None, info
        val_idx = np.asarray(loaded["val_indices"], dtype=np.int64).reshape(-1)
        if int(val_idx.shape[0]) != int(n_val):
            info["note"] = f"val_indices length={val_idx.shape[0]} != n_val={n_val}; global index disabled."
            return None, info
        info["global_idx_available"] = True
        info["note"] = "Using val_indices array as global index mapping."
        return val_idx, info
    except Exception as exc:
        info["note"] = f"Failed loading val_indices file: {exc}"
        return None, info


def _classify_labels(shape_z_nhw: np.ndarray, classifier_cfg: Dict[str, object]) -> List[str]:
    z = np.asarray(shape_z_nhw, dtype=np.float32)
    n = int(z.shape[0])
    rough = _finite_diff_grad_energy_batch(z)
    amp_p95 = np.percentile(np.abs(z).reshape(n, -1), 95, axis=1).astype(np.float32)

    labels: List[str] = []
    for i in range(n):
        fit = _fit_quadratic_surface(z[i])
        zq = _predict_quadratic_16x16(fit)
        quad_r2 = _r2_score(z[i], zq)
        fft_f = _fft_shape_features_16x16(z[i])
        label, _ = _classify_shape(
            fit=fit,
            amp_p95=float(amp_p95[i]),
            rough=float(rough[i]),
            quad_r2=float(quad_r2),
            fft_top_kx=float(fft_f["top_kx"]),
            fft_top_ky=float(fft_f["top_ky"]),
            fft_axis_energy_ratio=float(fft_f["axis_energy_ratio"]),
            fft_high_energy_ratio=float(fft_f["high_energy_ratio"]),
            cfg=classifier_cfg,
        )
        labels.append(str(label))
    return labels


def _select_indices(
    labels: Sequence[str],
    *,
    exclude_labels: Sequence[str],
    k: int,
    seed: int,
    policy: str,
    priority_labels: Sequence[str],
) -> Tuple[List[int], Dict[str, object]]:
    rng = np.random.default_rng(int(seed))
    excluded = set(str(x) for x in exclude_labels)
    all_non_excluded = [i for i, lb in enumerate(labels) if str(lb) not in excluded]
    selection_note = ""

    if not all_non_excluded:
        return [], {"selection_note": "No non-excluded sample in validation set."}

    if str(policy).strip().lower() != "auto_fill_non_excluded":
        pick = min(int(k), len(all_non_excluded))
        chosen = rng.choice(np.asarray(all_non_excluded, dtype=np.int64), size=pick, replace=False).tolist()
        return [int(x) for x in chosen], {"selection_note": f"Policy={policy} -> random non-excluded."}

    by_label: Dict[str, List[int]] = defaultdict(list)
    for idx in all_non_excluded:
        by_label[str(labels[idx])].append(int(idx))

    selected: List[int] = []
    used = set()

    # Diversity first: pick at most one from each priority class.
    for label in priority_labels:
        if len(selected) >= int(k):
            break
        cand = [idx for idx in by_label.get(str(label), []) if idx not in used]
        if not cand:
            continue
        pick_idx = int(cand[int(rng.integers(0, len(cand)))])
        selected.append(pick_idx)
        used.add(pick_idx)

    # Fill from all remaining non-excluded.
    if len(selected) < int(k):
        remain = [idx for idx in all_non_excluded if idx not in used]
        if remain:
            order = rng.permutation(np.asarray(remain, dtype=np.int64))
            need = int(k) - len(selected)
            selected.extend([int(x) for x in order[:need]])

    selected = selected[: int(k)]
    if len(selected) < int(k):
        selection_note = f"Only {len(selected)} non-excluded samples available (target={k})."
    else:
        selection_note = "Diversity-first + auto-fill non-excluded."

    return selected, {"selection_note": selection_note}


def _build_abs_xyz(abs_x: np.ndarray, abs_y: np.ndarray, abs_z: np.ndarray, size_xy: Tuple[float, float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    h, w = int(abs_z.shape[0]), int(abs_z.shape[1])
    xs = np.linspace(0.0, float(size_xy[0]), w, dtype=np.float32)
    ys = np.linspace(0.0, float(size_xy[1]), h, dtype=np.float32)
    X0, Y0 = np.meshgrid(xs, ys, indexing="xy")
    X = X0 + np.asarray(abs_x, dtype=np.float32)
    Y = Y0 + np.asarray(abs_y, dtype=np.float32)
    Z = np.asarray(abs_z, dtype=np.float32)
    return X, Y, Z


def _build_custom_cmap(cfg: Dict[str, object]):
    colors = cfg.get("custom_cmap", None)
    if isinstance(colors, (list, tuple)) and len(colors) >= 2:
        try:
            return mcolors.LinearSegmentedColormap.from_list("overlay_demo_cmap", [str(c) for c in colors], N=256)
        except Exception:
            pass
    return plt.get_cmap(str(cfg.get("cmap", "viridis")))


def _height_to_normed(z: np.ndarray, c_abs: float, cfg: Dict[str, object]) -> np.ndarray:
    zf = np.asarray(z, dtype=np.float32)
    raw = np.clip((zf + float(c_abs)) / (2.0 * float(c_abs)), 0.0, 1.0)
    span_scale = float(cfg.get("height_color_span_scale", 1.0))
    span_scale = max(0.05, min(span_scale, 1.0))
    return np.clip(0.5 + (raw - 0.5) * span_scale, 0.0, 1.0)


def _get_artifact_tag(cfg: Dict[str, object]) -> str:
    n = max(1, int(cfg.get("num_samples", 9)))
    return f"forward_val{n}"


def _get_panel_grid(n_items: int, cfg: Dict[str, object]) -> Tuple[int, int]:
    cols = max(1, int(cfg.get("panel_columns", 3)))
    rows = max(1, int(np.ceil(float(max(1, n_items)) / float(cols))))
    return rows, cols


def _get_panel_figure_size(n_items: int, cfg: Dict[str, object]) -> Tuple[float, float]:
    base_w, base_h = tuple(cfg.get("figure_size", (10.6, 8.2)))
    rows, cols = _get_panel_grid(n_items, cfg)
    width = float(base_w) * (float(cols) / 3.0)
    height = float(base_h) * (float(rows) / 3.0)
    return width, height


def _add_outer_border(fig: plt.Figure, cfg: Dict[str, object]) -> None:
    if not bool(cfg.get("show_outer_border", False)):
        return
    border = Rectangle(
        (0.0, 0.0),
        1.0,
        1.0,
        transform=fig.transFigure,
        fill=False,
        edgecolor=str(cfg.get("outer_border_color", "#111111")),
        linewidth=float(cfg.get("outer_border_lw", 2.0)),
        joinstyle="miter",
        zorder=1000,
    )
    fig.add_artist(border)


def _make_demo_abs_fields(
    cfg: Dict[str, object],
    n_samples: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, Dict[int, str]]:
    rng = np.random.default_rng(int(cfg.get("demo_seed", 12)))
    h, w = 16, 16

    u = np.linspace(-1.0, 1.0, w, dtype=np.float32)
    v = np.linspace(-1.0, 1.0, h, dtype=np.float32)
    U, V = np.meshgrid(u, v, indexing="xy")

    abs_x_gt = np.zeros((n_samples, h, w), dtype=np.float32)
    abs_y_gt = np.zeros((n_samples, h, w), dtype=np.float32)
    abs_z_gt = np.zeros((n_samples, h, w), dtype=np.float32)
    abs_x_pred = np.zeros((n_samples, h, w), dtype=np.float32)
    abs_y_pred = np.zeros((n_samples, h, w), dtype=np.float32)
    abs_z_pred = np.zeros((n_samples, h, w), dtype=np.float32)
    metric_titles: Dict[int, str] = {}

    for i in range(n_samples):
        phx = float(rng.uniform(-np.pi, np.pi))
        phy = float(rng.uniform(-np.pi, np.pi))
        c1 = float(rng.uniform(2.2, 4.8))
        c2 = float(rng.uniform(-2.0, 2.0))
        c3 = float(rng.uniform(-1.8, 1.8))
        cx = float(rng.uniform(-0.45, 0.45))
        cy = float(rng.uniform(-0.45, 0.45))
        sig = float(rng.uniform(0.18, 0.40))
        bump = np.exp(-((U - cx) ** 2 + (V - cy) ** 2) / (sig * sig)).astype(np.float32)

        z_base = (
            c1 * np.sin(np.pi * (U + 0.08) + phx) * np.cos(np.pi * (V - 0.06) + phy)
            + c2 * (U * U - 0.8 * V * V)
            + c3 * (U * V)
            + float(rng.uniform(-2.0, 2.0)) * bump
        ).astype(np.float32)

        dx = (0.55 * np.sin(1.6 * np.pi * V + phx) + 0.22 * U * V).astype(np.float32)
        dy = (0.55 * np.cos(1.4 * np.pi * U + phy) - 0.20 * U * V).astype(np.float32)

        e0 = float(rng.uniform(0.25, 1.05))
        err = (
            e0 * 0.45 * np.sin(2.1 * np.pi * U + 0.7 * phx) * np.cos(1.8 * np.pi * V + 0.6 * phy)
            + e0 * 0.25 * bump
            + e0 * 0.18 * np.sin(4.2 * U + 3.1 * V + 0.9 * i)
        ).astype(np.float32)

        dx_p = dx + (0.10 * e0 * np.sin(3.0 * U + 1.2 * V + phx)).astype(np.float32)
        dy_p = dy + (0.10 * e0 * np.cos(2.6 * U - 1.0 * V + phy)).astype(np.float32)
        z_p = z_base + err

        abs_x_gt[i] = dx
        abs_y_gt[i] = dy
        abs_z_gt[i] = z_base
        abs_x_pred[i] = dx_p
        abs_y_pred[i] = dy_p
        abs_z_pred[i] = z_p

        max_abs = float(np.max(np.abs(err)))
        metric_titles[i] = f"{max_abs:.2f}mm"

    return abs_x_gt, abs_y_gt, abs_z_gt, abs_x_pred, abs_y_pred, abs_z_pred, metric_titles


def _write_error_summary_json(rows: Sequence[Dict[str, object]], out_path: Path) -> None:
    keys = ("max_abs_dz_mm", "rmse_z_mm", "r2_z")
    summary_stats: Dict[str, Dict[str, float]] = {}
    for k in keys:
        vals = []
        for r in rows:
            try:
                vals.append(float(r.get(k)))  # type: ignore[arg-type]
            except Exception:
                continue
        if vals:
            arr = np.asarray(vals, dtype=np.float64)
            summary_stats[k] = {
                "mean": float(np.mean(arr)),
                "std": float(np.std(arr)),
                "min": float(np.min(arr)),
                "max": float(np.max(arr)),
            }
        else:
            summary_stats[k] = {}

    out = {
        "num_samples": int(len(rows)),
        "summary": summary_stats,
        "per_sample": [dict(r) for r in rows],
    }
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")


def _draw_surface_outline(
    ax,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    cfg: Dict[str, object],
) -> None:
    if not bool(cfg.get("show_surface_outline", True)):
        return

    color = str(cfg.get("surface_outline_color", "#111111"))
    lw = float(cfg.get("surface_outline_lw", 0.55))
    alpha = float(cfg.get("surface_outline_alpha", 0.92))
    z_offset = float(cfg.get("surface_outline_z_offset", 0.02))

    edges = [
        (X[0, :], Y[0, :], Z[0, :]),
        (X[-1, :], Y[-1, :], Z[-1, :]),
        (X[:, 0], Y[:, 0], Z[:, 0]),
        (X[:, -1], Y[:, -1], Z[:, -1]),
    ]
    for xs, ys, zs in edges:
        ax.plot(
            np.asarray(xs, dtype=np.float32),
            np.asarray(ys, dtype=np.float32),
            np.asarray(zs, dtype=np.float32) + z_offset,
            color=color,
            linewidth=lw,
            alpha=alpha,
            solid_capstyle="round",
        )


def _plot_panel_grid(
    out_svg: Optional[Path],
    out_png: Optional[Path],
    *,
    selected_indices: Sequence[int],
    abs_x_gt: np.ndarray,
    abs_y_gt: np.ndarray,
    abs_z_gt: np.ndarray,
    abs_x_pred: np.ndarray,
    abs_y_pred: np.ndarray,
    abs_z_pred: np.ndarray,
    metric_titles: Dict[int, str],
    cfg: Dict[str, object],
) -> None:
    size_xy = tuple(cfg.get("physical_size_xy", (45.0, 45.0)))
    cmap = _build_custom_cmap(cfg)
    elev = float(cfg.get("view_elev", 30.0))
    azim = float(cfg.get("view_azim", -50.0))
    bg_color = str(cfg.get("panel_background", "#e6e6e6"))
    title_color = str(cfg.get("title_color", "#111111"))
    title_fontsize = float(cfg.get("title_fontsize", 12))
    transparent_bg = bool(cfg.get("transparent_background", True))
    show_metric_titles = bool(cfg.get("show_metric_titles", False))
    show_wire = bool(cfg.get("show_wireframe_gt", True))
    wire_color = str(cfg.get("wire_color", "#7a7a7a"))
    wire_lw = float(cfg.get("wire_lw", 0.45))
    wire_alpha = float(cfg.get("wire_alpha", 0.68))
    wire_ls_gt = str(cfg.get("wire_ls_gt", "--"))
    wire_z_offset_gt = float(cfg.get("wire_z_offset_gt", -0.18))
    show_wire_pred = bool(cfg.get("show_wireframe_pred", True))
    wire_color_pred = str(cfg.get("wire_color_pred", "#6c90a1"))
    wire_lw_pred = float(cfg.get("wire_lw_pred", 0.30))
    wire_alpha_pred = float(cfg.get("wire_alpha_pred", 0.32))
    wire_ls_pred = str(cfg.get("wire_ls_pred", "-"))
    wire_z_offset_pred = float(cfg.get("wire_z_offset_pred", 0.18))
    show_surface_gt = bool(cfg.get("show_surface_gt", True))
    show_surface_pred = bool(cfg.get("show_surface_pred", True))
    gt_surface_color = mcolors.to_rgba(str(cfg.get("gt_surface_color", "#e2d9ff")))
    gt_surface_alpha = float(cfg.get("gt_surface_alpha", 0.22))
    texture_strength = float(cfg.get("texture_strength", 0.16))
    surf_alpha_min = float(cfg.get("surface_alpha_min", 0.52))
    surf_alpha_max = float(cfg.get("surface_alpha_max", 0.93))
    hide_axis_frame = bool(cfg.get("hide_axis_frame", True))
    individual_mode = str(cfg.get("individual_compare_mode", "side_by_side")).strip().lower()
    individual_render_mode = str(cfg.get("individual_render_mode", "overlay")).strip().lower()
    individual_show_pair_labels = bool(cfg.get("individual_show_pair_labels", True))
    individual_gt_label = str(cfg.get("individual_gt_label", "GT"))
    individual_pred_label = str(cfg.get("individual_pred_label", "Pred"))
    surf_alpha = float(cfg.get("surface_alpha", 0.95))
    fig_size = _get_panel_figure_size(len(selected_indices), cfg)
    dpi = int(cfg.get("dpi", 300))
    error_map_gamma = float(cfg.get("error_map_gamma", 1.0))
    if error_map_gamma <= 0.0:
        error_map_gamma = 1.0
    framework_cmap_colors = cfg.get("individual_framework_cmap", ["#8FB79E", "#D3DBD3", "#744865"])
    if isinstance(framework_cmap_colors, (list, tuple)) and len(framework_cmap_colors) >= 2:
        framework_cmap = mcolors.LinearSegmentedColormap.from_list(
            "forward_framework_like_cmap",
            [str(c) for c in framework_cmap_colors],
            N=256,
        )
    else:
        framework_cmap = cmap

    if len(selected_indices) == 0:
        raise ValueError("No selected sample for panel plotting.")

    # Global ranges for consistent scale.
    x_all: List[np.ndarray] = []
    y_all: List[np.ndarray] = []
    z_all: List[np.ndarray] = []
    z_color_all: List[np.ndarray] = []

    for vi in selected_indices:
        Xg, Yg, Zg = _build_abs_xyz(abs_x_gt[vi], abs_y_gt[vi], abs_z_gt[vi], size_xy=size_xy)
        Xp, Yp, Zp = _build_abs_xyz(abs_x_pred[vi], abs_y_pred[vi], abs_z_pred[vi], size_xy=size_xy)
        x_all.extend([Xg.reshape(-1), Xp.reshape(-1)])
        y_all.extend([Yg.reshape(-1), Yp.reshape(-1)])
        z_all.extend([Zg.reshape(-1), Zp.reshape(-1)])
        z_color_all.extend([Zg.reshape(-1), Zp.reshape(-1)])

    xmin, xmax = float(np.min(np.concatenate(x_all))), float(np.max(np.concatenate(x_all)))
    ymin, ymax = float(np.min(np.concatenate(y_all))), float(np.max(np.concatenate(y_all)))
    zmin, zmax = float(np.min(np.concatenate(z_all))), float(np.max(np.concatenate(z_all)))
    zv = np.concatenate(z_color_all)
    c_abs = float(np.percentile(np.abs(zv), 99.0))
    c_abs = max(c_abs, 1e-6)

    xpad = 0.03 * (xmax - xmin + 1e-9)
    ypad = 0.03 * (ymax - ymin + 1e-9)
    zpad = 0.06 * (zmax - zmin + 1e-9)

    def _style_axis(ax, title_text: str = "", force_title: bool = False) -> None:
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlim(xmin - xpad, xmax + xpad)
        ax.set_ylim(ymin - ypad, ymax + ypad)
        ax.set_zlim(zmin - zpad, zmax + zpad)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_zticks([])
        ax.grid(False)
        if title_text and (show_metric_titles or force_title):
            ax.set_title(title_text, fontsize=title_fontsize, color=title_color, pad=2.0)
        if hide_axis_frame:
            ax.set_axis_off()
        for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
            try:
                axis.pane.fill = False
                axis.pane.set_edgecolor((1.0, 1.0, 1.0, 0.0))
            except Exception:
                pass
        try:
            ax.set_box_aspect((xmax - xmin + 1e-6, ymax - ymin + 1e-6, zmax - zmin + 1e-6))
        except Exception:
            pass

    def _draw_single_surface(ax, X: np.ndarray, Y: np.ndarray, Z: np.ndarray, tile_order: int, title_text: str = "") -> None:
        normed = _height_to_normed(Z, c_abs, cfg)
        facecolors = cmap(normed)
        yy, xx = np.indices(Z.shape)
        tex = 0.5 + 0.5 * np.sin(0.78 * xx + 0.53 * yy + 0.37 * (tile_order + 1)) * np.cos(
            0.47 * xx - 0.81 * yy + 0.23 * (tile_order + 1)
        )
        alpha_map = np.clip(
            surf_alpha - texture_strength * tex,
            surf_alpha_min,
            surf_alpha_max,
        )
        facecolors[..., 3] = alpha_map
        ax.plot_surface(
            X,
            Y,
            Z,
            facecolors=facecolors,
            rstride=1,
            cstride=1,
            linewidth=0.0,
            antialiased=True,
            shade=False,
            alpha=surf_alpha,
        )
        _draw_surface_outline(ax, X, Y, Z, cfg)
        _style_axis(ax, title_text=title_text, force_title=bool(title_text))

    def _draw_single_surface_framework_style(
        ax,
        X: np.ndarray,
        Y: np.ndarray,
        Z: np.ndarray,
        title_text: str = "",
    ) -> None:
        # Match inverse_framework_demo displacement rendering:
        # fixed framework cmap + symmetric vmin/vmax + shade=True.
        vmax_local = max(float(np.max(np.abs(Z))), 1e-6)
        ax.plot_surface(
            X,
            Y,
            Z,
            cmap=framework_cmap,
            vmin=-vmax_local,
            vmax=vmax_local,
            rstride=1,
            cstride=1,
            linewidth=0.0,
            antialiased=True,
            shade=True,
            edgecolor="none",
        )
        _draw_surface_outline(ax, X, Y, Z, cfg)
        _style_axis(ax, title_text=title_text, force_title=bool(title_text))

    def _draw_one(ax, vi: int, tile_order: int) -> None:
        Xg, Yg, Zg = _build_abs_xyz(abs_x_gt[vi], abs_y_gt[vi], abs_z_gt[vi], size_xy=size_xy)
        Xp, Yp, Zp = _build_abs_xyz(abs_x_pred[vi], abs_y_pred[vi], abs_z_pred[vi], size_xy=size_xy)

        err_map = np.abs(Zp - Zg)
        err_scale = float(np.percentile(err_map, 95.0))
        err_scale = max(err_scale, 1e-6)
        color_mode = str(cfg.get("overlay_pred_color_mode", "error_abs")).strip().lower()
        if color_mode == "height":
            normed = _height_to_normed(Zp, c_abs, cfg)
        else:
            normed = np.clip((err_map / err_scale) ** error_map_gamma, 0.0, 1.0)
        facecolors = cmap(normed)
        err_norm = np.clip(err_map / err_scale, 0.0, 1.0)
        yy, xx = np.indices(Zp.shape)
        tex = 0.5 + 0.5 * np.sin(0.78 * xx + 0.53 * yy + 0.37 * (tile_order + 1)) * np.cos(
            0.47 * xx - 0.81 * yy + 0.23 * (tile_order + 1)
        )
        alpha_map = np.clip(
            surf_alpha - texture_strength * tex + 0.16 * err_norm,
            surf_alpha_min,
            surf_alpha_max,
        )
        facecolors[..., 3] = alpha_map

        if show_surface_gt:
            gt_fc = np.zeros((*Zg.shape, 4), dtype=np.float32)
            gt_fc[..., 0] = gt_surface_color[0]
            gt_fc[..., 1] = gt_surface_color[1]
            gt_fc[..., 2] = gt_surface_color[2]
            gt_fc[..., 3] = gt_surface_alpha
            ax.plot_surface(
                Xg,
                Yg,
                Zg,
                facecolors=gt_fc,
                rstride=1,
                cstride=1,
                linewidth=0.0,
                antialiased=True,
                shade=False,
                alpha=gt_surface_alpha,
            )
        if show_surface_pred:
            ax.plot_surface(
                Xp,
                Yp,
                Zp,
                facecolors=facecolors,
                rstride=1,
                cstride=1,
                linewidth=0.0,
                antialiased=True,
                shade=False,
                alpha=surf_alpha,
            )
            _draw_surface_outline(ax, Xp, Yp, Zp, cfg)

        if show_wire:
            ax.plot_wireframe(
                Xg,
                Yg,
                Zg + wire_z_offset_gt,
                rstride=1,
                cstride=1,
                color=wire_color,
                linewidth=wire_lw,
                alpha=wire_alpha,
                linestyle=wire_ls_gt,
            )
        if show_wire_pred:
            ax.plot_wireframe(
                Xp,
                Yp,
                Zp + wire_z_offset_pred,
                rstride=1,
                cstride=1,
                color=wire_color_pred,
                linewidth=wire_lw_pred,
                alpha=wire_alpha_pred,
                linestyle=wire_ls_pred,
            )
        _style_axis(ax, title_text=metric_titles.get(vi, ""), force_title=False)

    rows, cols = _get_panel_grid(len(selected_indices), cfg)
    fig = plt.figure(figsize=fig_size, constrained_layout=True)
    if transparent_bg:
        fig.patch.set_alpha(0.0)
    else:
        fig.patch.set_facecolor(bg_color)
    for k in range(rows * cols):
        ax = fig.add_subplot(rows, cols, k + 1, projection="3d")
        if transparent_bg:
            ax.set_facecolor((1.0, 1.0, 1.0, 0.0))
        else:
            ax.set_facecolor(bg_color)
        if k >= len(selected_indices):
            ax.set_axis_off()
            continue
        vi = int(selected_indices[k])
        _draw_one(ax, vi=vi, tile_order=k)

    _add_outer_border(fig, cfg)
    if out_svg is not None:
        fig.savefig(str(out_svg), format="svg", bbox_inches="tight", pad_inches=0.02, transparent=transparent_bg)
    if out_png is not None:
        fig.savefig(str(out_png), dpi=dpi, bbox_inches="tight", pad_inches=0.02, transparent=transparent_bg)
    plt.close(fig)

    if bool(cfg.get("save_individual_samples", True)):
        out_root = Path(str(cfg.get("output_dir", ".")))
        subdir = str(cfg.get("individual_output_subdir", "individual_samples")).strip() or "individual_samples"
        indiv_dir = out_root / subdir
        indiv_dir.mkdir(parents=True, exist_ok=True)
        indiv_size = tuple(cfg.get("individual_figure_size", (3.6, 3.0)))
        name_tpl = str(cfg.get("individual_name_template", "sample_{order:02d}_val{val_idx:04d}"))

        for order, vi in enumerate(selected_indices, start=1):
            vi_int = int(vi)
            Xg, Yg, Zg = _build_abs_xyz(abs_x_gt[vi_int], abs_y_gt[vi_int], abs_z_gt[vi_int], size_xy=size_xy)
            Xp, Yp, Zp = _build_abs_xyz(abs_x_pred[vi_int], abs_y_pred[vi_int], abs_z_pred[vi_int], size_xy=size_xy)

            if individual_mode == "side_by_side":
                w = float(indiv_size[0]) if len(indiv_size) >= 1 else 3.6
                h = float(indiv_size[1]) if len(indiv_size) >= 2 else 3.0
                if w < 6.0:
                    w = w * 2.0
                fig_i = plt.figure(figsize=(w, h), constrained_layout=True)
                if transparent_bg:
                    fig_i.patch.set_alpha(0.0)
                else:
                    fig_i.patch.set_facecolor(bg_color)

                ax_gt = fig_i.add_subplot(1, 2, 1, projection="3d")
                ax_pr = fig_i.add_subplot(1, 2, 2, projection="3d")
                if transparent_bg:
                    ax_gt.set_facecolor((1.0, 1.0, 1.0, 0.0))
                    ax_pr.set_facecolor((1.0, 1.0, 1.0, 0.0))
                else:
                    ax_gt.set_facecolor(bg_color)
                    ax_pr.set_facecolor(bg_color)

                _draw_single_surface(
                    ax_gt,
                    Xg,
                    Yg,
                    Zg,
                    tile_order=order - 1,
                    title_text=(individual_gt_label if individual_show_pair_labels else ""),
                )
                _draw_single_surface(
                    ax_pr,
                    Xp,
                    Yp,
                    Zp,
                    tile_order=order - 1,
                    title_text=(individual_pred_label if individual_show_pair_labels else ""),
                )
            else:
                fig_i = plt.figure(figsize=indiv_size, constrained_layout=True)
                if transparent_bg:
                    fig_i.patch.set_alpha(0.0)
                else:
                    fig_i.patch.set_facecolor(bg_color)
                ax_i = fig_i.add_subplot(1, 1, 1, projection="3d")
                if transparent_bg:
                    ax_i.set_facecolor((1.0, 1.0, 1.0, 0.0))
                else:
                    ax_i.set_facecolor(bg_color)
                if individual_render_mode == "pred_gradient":
                    _draw_single_surface_framework_style(
                        ax_i,
                        Xp,
                        Yp,
                        Zp,
                        title_text=(individual_pred_label if individual_show_pair_labels else ""),
                    )
                    # For compare samples, keep GT as wireframe reference.
                    if show_wire:
                        ax_i.plot_wireframe(
                            Xg,
                            Yg,
                            Zg + wire_z_offset_gt,
                            rstride=1,
                            cstride=1,
                            color=wire_color,
                            linewidth=wire_lw,
                            alpha=wire_alpha,
                            linestyle=wire_ls_gt,
                        )
                else:
                    _draw_one(ax_i, vi=vi_int, tile_order=order - 1)

            _add_outer_border(fig_i, cfg)
            base = name_tpl.format(order=order, val_idx=int(vi))
            if bool(cfg.get("save_png", True)):
                fig_i.savefig(
                    str(indiv_dir / f"{base}.png"),
                    dpi=dpi,
                    bbox_inches="tight",
                    pad_inches=0.02,
                    transparent=transparent_bg,
                )
            if bool(cfg.get("save_svg", True)):
                fig_i.savefig(
                    str(indiv_dir / f"{base}.svg"),
                    format="svg",
                    bbox_inches="tight",
                    pad_inches=0.02,
                    transparent=transparent_bg,
                )
            plt.close(fig_i)


def run_quick_demo(cfg: Dict[str, object]) -> Path:
    output_dir = Path(str(cfg["output_dir"]))
    output_dir.mkdir(parents=True, exist_ok=True)
    tag = _get_artifact_tag(cfg)

    n = max(1, int(cfg.get("num_samples", 9)))

    abs_x_gt, abs_y_gt, abs_z_gt, abs_x_pred, abs_y_pred, abs_z_pred, metric_titles = _make_demo_abs_fields(cfg, n_samples=n)
    selected_indices = list(range(n))

    save_panel = bool(cfg.get("save_panel", True))
    out_svg = (
        output_dir / f"{tag}_nonoverlap_panel_demo.svg"
        if (save_panel and bool(cfg.get("save_svg", True)))
        else None
    )
    out_png = (
        output_dir / f"{tag}_nonoverlap_panel_demo.png"
        if (save_panel and bool(cfg.get("save_png", True)))
        else None
    )

    _plot_panel_grid(
        out_svg=out_svg,
        out_png=out_png,
        selected_indices=selected_indices,
        abs_x_gt=abs_x_gt,
        abs_y_gt=abs_y_gt,
        abs_z_gt=abs_z_gt,
        abs_x_pred=abs_x_pred,
        abs_y_pred=abs_y_pred,
        abs_z_pred=abs_z_pred,
        metric_titles=metric_titles,
        cfg=cfg,
    )

    csv_path = output_dir / str(cfg.get("demo_metrics_csv_name", f"{tag}_demo_error_metrics.csv"))
    demo_rows: List[Dict[str, object]] = []
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["plot_order", "sample_idx", "max_abs_dz_mm", "rmse_z_mm", "r2_z"],
        )
        writer.writeheader()
        for order, i in enumerate(selected_indices, start=1):
            gt = abs_z_gt[i]
            pred = abs_z_pred[i]
            dz = pred - gt
            row = {
                "plot_order": int(order),
                "sample_idx": int(i),
                "max_abs_dz_mm": float(np.max(np.abs(dz))),
                "rmse_z_mm": float(np.sqrt(np.mean(dz * dz))),
                "r2_z": float(_r2_score(gt, pred)),
            }
            demo_rows.append(dict(row))
            writer.writerow(row)

    err_summary_path: Optional[Path] = None
    if bool(cfg.get("save_error_summary_json", False)):
        err_summary_path = output_dir / f"{tag}_error_summary.json"
        _write_error_summary_json(demo_rows, err_summary_path)

    print("\n" + "=" * 72)
    print("[Quick Demo Done]")
    print("=" * 72)
    if out_svg is not None:
        print(f"[OK] {out_svg}")
    if out_png is not None:
        print(f"[OK] {out_png}")
    print(f"[OK] {csv_path}")
    if err_summary_path is not None:
        print(f"[OK] {err_summary_path}")
    if bool(cfg.get("save_individual_samples", True)):
        subdir = str(cfg.get("individual_output_subdir", "individual_samples")).strip() or "individual_samples"
        print(f"[OK] {output_dir / subdir}")
    return output_dir


def run(cfg: Dict[str, object]) -> Path:
    if not FULL_PIPELINE_AVAILABLE:
        raise ImportError(
            "Full validation pipeline dependencies are unavailable. "
            f"Import error: {FULL_PIPELINE_IMPORT_ERROR}"
        )
    if torch is None:
        raise ImportError("PyTorch is required for run(cfg), but torch is not installed.")

    output_dir = Path(str(cfg["output_dir"]))
    output_dir.mkdir(parents=True, exist_ok=True)
    tag = _get_artifact_tag(cfg)

    device = str(cfg.get("device", "cuda"))
    if device == "cuda" and not torch.cuda.is_available():
        print("[WARN] CUDA unavailable, fallback to CPU.")
        device = "cpu"

    xy_model = dict(cfg.get("xy_model", {}))
    z_model = dict(cfg.get("z_model", {}))
    if not xy_model or not z_model:
        raise ValueError("PLOT_VAL9_CONFIG requires both xy_model and z_model.")

    print("=" * 72)
    print("[1] Load models")
    print("=" * 72)
    xy_wrapper, _xy_config = load_model_and_config(
        str(xy_model["checkpoint_path"]),
        str(xy_model["config_path"]),
        device,
    )
    z_wrapper, z_config = load_model_and_config(
        str(z_model["checkpoint_path"]),
        str(z_model["config_path"]),
        device,
    )

    print("\n" + "=" * 72)
    print("[2] Load validation set (split source printed by load_validation_data)")
    print("=" * 72)
    abs_x_key = str(cfg.get("abs_x_key", "disp_abs_x"))
    abs_y_key = str(cfg.get("abs_y_key", "disp_abs_y"))
    abs_z_keys = [str(k) for k in list(cfg.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"]))]
    rigid_z_keys = [str(k) for k in list(cfg.get("rigid_z_keys", ["disp_rigid_z", "disp_rigid_z_16x16"]))]
    corot_z_keys = [str(k) for k in list(cfg.get("corot_z_keys", ["disp_corot_z", "disp_corot_z_16x16"]))]

    extra_required = _dedup([abs_x_key, abs_y_key] + abs_z_keys)
    extra_optional = _dedup(rigid_z_keys + corot_z_keys)

    X_val, Y_val, _disp_keys_z, extras_val = load_validation_data(
        z_config,
        cfg,
        extra_disp_keys=extra_required,
        optional_extra_disp_keys=extra_optional,
    )
    n_val = int(X_val.shape[0])
    print(f"[INFO] Validation samples loaded: {n_val}")

    abs_x_gt = _pick_extra(extras_val, [abs_x_key, f"{abs_x_key}_16x16"])
    abs_y_gt = _pick_extra(extras_val, [abs_y_key, f"{abs_y_key}_16x16"])
    abs_z_gt = _pick_extra(extras_val, abs_z_keys)
    if abs_x_gt is None or abs_y_gt is None or abs_z_gt is None:
        raise KeyError("Missing required abs_x/abs_y/abs_z targets in validation extras.")

    disp_keys_cfg = list(z_config.get("displacement_keys", []))
    is_z_corot_model = (len(disp_keys_cfg) == 1) and ("corot_z" in str(disp_keys_cfg[0]).lower())

    target_corot_z = None
    if is_z_corot_model:
        target_corot_z = np.asarray(Y_val, dtype=np.float32)
        if target_corot_z.ndim == 4:
            target_corot_z = target_corot_z[:, 0]
    else:
        target_corot_z = _pick_extra(extras_val, corot_z_keys)

    print("\n" + "=" * 72)
    print("[3] Inference")
    print("=" * 72)
    batch_size = int(cfg.get("batch_size", 256))

    pred_xy_raw = inference_on_validation(xy_wrapper, X_val, batch_size=batch_size, return_deformed=True)
    pred_xy_disp = _to_displacement_space(xy_wrapper, pred_xy_raw)
    if bool(cfg.get("xy_enforce_bc", True)) and pred_xy_disp.ndim == 4 and pred_xy_disp.shape[1] >= 2:
        if str(cfg.get("xy_bc_type", "diagonal_2point")).strip().lower() == "diagonal_2point":
            pred_xy_disp[:, :2] = enforce_diagonal_2point_bc_xy(pred_xy_disp[:, :2], copy=False)
    pred_abs_x = np.asarray(pred_xy_disp[:, 0], dtype=np.float32)
    pred_abs_y = np.asarray(pred_xy_disp[:, 1], dtype=np.float32)

    pred_z_raw = inference_on_validation(z_wrapper, X_val, batch_size=batch_size, return_deformed=True)
    pred_z_disp = _to_displacement_space(z_wrapper, pred_z_raw)
    if pred_z_disp.ndim == 4:
        pred_z_disp = pred_z_disp[:, 0]
    pred_z_disp = np.asarray(pred_z_disp, dtype=np.float32)

    pred_abs_z = pred_z_disp.copy()
    if bool(cfg.get("z_abs_compare", True)) and is_z_corot_model and (target_corot_z is not None):
        rigid_z_gt = _pick_extra(extras_val, rigid_z_keys)
        if rigid_z_gt is None:
            rigid_z_gt = abs_z_gt - target_corot_z
        pred_abs_z = pred_z_disp + np.asarray(rigid_z_gt, dtype=np.float32)
        if bool(cfg.get("z_enforce_bc", True)) and str(cfg.get("z_bc_type", "diagonal_2point")).strip().lower() == "diagonal_2point":
            pred_abs_z = enforce_diagonal_2point_bc_z(pred_abs_z, copy=False)

    print("\n" + "=" * 72)
    print("[4] Shape classification + exclusion")
    print("=" * 72)
    shape_space = str(cfg.get("shape_space", "corot_z")).strip().lower()
    if shape_space == "corot_z":
        if target_corot_z is None:
            print("[WARN] shape_space=corot_z but corot target missing; fallback to abs_z for classification.")
            shape_z = np.asarray(abs_z_gt, dtype=np.float32)
            used_shape_space = "abs_z_fallback"
        else:
            shape_z = np.asarray(target_corot_z, dtype=np.float32)
            used_shape_space = "corot_z"
    else:
        shape_z = np.asarray(abs_z_gt, dtype=np.float32)
        used_shape_space = "abs_z"

    classifier_cfg = dict(SHAPE_ANALYSIS_CONFIG)
    classifier_cfg.update(dict(cfg.get("classifier_overrides", {})))
    labels = _classify_labels(shape_z_nhw=shape_z, classifier_cfg=classifier_cfg)
    label_counts = dict(Counter(labels))
    print(f"[INFO] Label counts on validation set: {label_counts}")

    exclude_labels = [str(x) for x in list(cfg.get("exclude_labels", ["bending_x", "bending_y", "saddle"]))]
    selected_indices, sel_info = _select_indices(
        labels=labels,
        exclude_labels=exclude_labels,
        k=int(cfg.get("num_samples", 9)),
        seed=int(cfg.get("sample_seed", 0)),
        policy=str(cfg.get("selection_policy", "auto_fill_non_excluded")),
        priority_labels=[str(x) for x in list(cfg.get("priority_labels", []))],
    )
    print(f"[INFO] Selected validation indices: {selected_indices}")
    print(f"[INFO] {sel_info.get('selection_note', '')}")

    if not selected_indices:
        raise RuntimeError("No selected sample after exclusion; cannot plot panel.")

    val_global_indices, val_idx_meta = _load_global_val_indices_if_available(cfg, n_val=n_val)
    print(f"[INFO] global_idx_available={val_idx_meta.get('global_idx_available')} | {val_idx_meta.get('note')}")

    print("\n" + "=" * 72)
    print("[5] Metrics + plotting")
    print("=" * 72)
    metric_titles: Dict[int, str] = {}
    csv_rows: List[Dict[str, object]] = []
    tile_metric = str(cfg.get("tile_metric", "max_abs_dz_mm"))
    title_style = str(cfg.get("title_style", "compact_mm")).strip().lower()
    title_digits = 2

    for vi in selected_indices:
        gt = np.asarray(abs_z_gt[vi], dtype=np.float32)
        pred = np.asarray(pred_abs_z[vi], dtype=np.float32)
        dz = pred - gt
        max_abs = float(np.max(np.abs(dz)))
        rmse = float(np.sqrt(np.mean(dz * dz)))
        r2 = float(_r2_score(gt, pred))

        if tile_metric == "max_abs_dz_mm":
            title = f"{max_abs:.{title_digits}f}mm" if title_style == "compact_mm" else f"max|dz|={max_abs:.{title_digits}f} mm"
        elif tile_metric == "rmse_z_mm":
            title = f"{rmse:.{title_digits}f}mm" if title_style == "compact_mm" else f"RMSEz={rmse:.{title_digits}f} mm"
        else:
            title = f"R2={r2:.3f}"
        metric_titles[int(vi)] = title

        global_idx: Optional[int] = None
        if val_global_indices is not None:
            global_idx = int(val_global_indices[vi])

        csv_rows.append(
            {
                "val_local_idx": int(vi),
                "global_idx": "" if global_idx is None else int(global_idx),
                "label": str(labels[vi]),
                "max_abs_dz_mm": max_abs,
                "rmse_z_mm": rmse,
                "r2_z": r2,
            }
        )

    save_panel = bool(cfg.get("save_panel", True))
    out_svg = (
        output_dir / f"{tag}_nonoverlap_panel.svg"
        if (save_panel and bool(cfg.get("save_svg", True)))
        else None
    )
    out_png = (
        output_dir / f"{tag}_nonoverlap_panel.png"
        if (save_panel and bool(cfg.get("save_png", True)))
        else None
    )
    _plot_panel_grid(
        out_svg=out_svg,
        out_png=out_png,
        selected_indices=selected_indices,
        abs_x_gt=np.asarray(abs_x_gt, dtype=np.float32),
        abs_y_gt=np.asarray(abs_y_gt, dtype=np.float32),
        abs_z_gt=np.asarray(abs_z_gt, dtype=np.float32),
        abs_x_pred=np.asarray(pred_abs_x, dtype=np.float32),
        abs_y_pred=np.asarray(pred_abs_y, dtype=np.float32),
        abs_z_pred=np.asarray(pred_abs_z, dtype=np.float32),
        metric_titles=metric_titles,
        cfg=cfg,
    )

    csv_path = output_dir / str(cfg.get("metrics_csv_name", f"{tag}_error_metrics.csv"))
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["plot_order", "val_local_idx", "global_idx", "label", "max_abs_dz_mm", "rmse_z_mm", "r2_z"],
        )
        writer.writeheader()
        for order, row in enumerate(csv_rows, start=1):
            row = dict(row)
            row["plot_order"] = int(order)
            writer.writerow(row)

    err_summary_path: Optional[Path] = None
    if bool(cfg.get("save_error_summary_json", False)):
        err_summary_path = output_dir / f"{tag}_error_summary.json"
        _write_error_summary_json(csv_rows, err_summary_path)

    meta = {
        "used_shape_space": used_shape_space,
        "exclude_labels": exclude_labels,
        "selection_policy": str(cfg.get("selection_policy", "auto_fill_non_excluded")),
        "selection_note": sel_info.get("selection_note", ""),
        "sample_seed": int(cfg.get("sample_seed", 0)),
        "requested_num_samples": int(cfg.get("num_samples", 9)),
        "selected_num_samples": int(len(selected_indices)),
        "selected_val_local_indices": [int(x) for x in selected_indices],
        "label_counts_all_val": label_counts,
        "tile_metric": tile_metric,
        "val_index_metadata": val_idx_meta,
        "artifacts": {
            "panel_svg": str(out_svg) if out_svg is not None else None,
            "panel_png": str(out_png) if out_png is not None else None,
            "metrics_csv": str(csv_path),
            "error_summary_json": str(err_summary_path) if err_summary_path is not None else None,
            "individual_dir": str(output_dir / (str(cfg.get("individual_output_subdir", "individual_samples")).strip() or "individual_samples"))
            if bool(cfg.get("save_individual_samples", True))
            else None,
        },
    }
    meta_path = output_dir / f"{tag}_meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "=" * 72)
    print("[Done]")
    print("=" * 72)
    if out_svg is not None:
        print(f"[OK] {out_svg}")
    if out_png is not None:
        print(f"[OK] {out_png}")
    print(f"[OK] {csv_path}")
    if err_summary_path is not None:
        print(f"[OK] {err_summary_path}")
    if bool(cfg.get("save_individual_samples", True)):
        subdir = str(cfg.get("individual_output_subdir", "individual_samples")).strip() or "individual_samples"
        print(f"[OK] {output_dir / subdir}")
    print(f"[OK] {meta_path}")
    return output_dir


def main() -> None:
    cfg = dict(PLOT_VAL9_CONFIG)
    if bool(cfg.get("quick_demo", False)):
        run_quick_demo(cfg)
    else:
        run(cfg)


if __name__ == "__main__":
    main()
