#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Reference-style plotting for selected W&B runs.

This script focuses on validation curves to match the provided style:
- gray background
- black frame
- inward ticks on all sides
- log-scale for validation loss

Supports:
1) dict config (MANUAL_CONFIG)
2) CLI overrides
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter, MaxNLocator
from matplotlib.transforms import Bbox
import numpy as np
import pandas as pd


GROUPS: Dict[str, List[Tuple[str, str]]] = {
    # Main figure: encoding comparison (fixed model and batch)
    "encoding_ablation_unet16_bs256": [
        ("1074.-3in-uxy-enc3c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308", "3channel"),
        ("1074.-2in-uxy-3channel_no_is-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308", "2channel_norm"),
        ("1074.-2in-uxy-enc2c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0307", "2channel"),
        ("1074.-1in-uxy-simple_shift-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0309", "simple_shift"),
    ],
    # Model comparison under fixed encoding=3channel
    "model_ablation_3channel_bs256": [
        ("1074.-3in-uxy-enc3c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308", "UNet16"),
        ("1074.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-0307", "UNet16-Larger"),
        ("1074.-3in-uxy-enc3c-mse-rn-1e5-wd3e3-bc0-bs256-s42-0307", "ResNet11"),
    ],
    # Additional model comparisons (not only encoding)
    "model_ablation_3channel_no_is_bs256": [
        ("1074.-2in-uxy-3channel_no_is-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0308", "UNet16"),
        ("1074.-2in-uxy-3channel_no_is-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-0308", "UNet16-Larger"),
        ("1074.-2in-uxy-3channel_no_is-mse-rn-1e5-wd3e3-bc0-bs256-s42-0308", "ResNet11"),
    ],
    "model_ablation_2channel_bs256": [
        ("1074.-2in-uxy-enc2c-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0307", "UNet16"),
        ("1074.-2in-uxy-enc2c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-0307", "UNet16-Larger"),
        ("1074.-2in-uxy-enc2c-mse-rn-1e5-wd3e3-bc0-bs256-s42-0306", "ResNet11"),
    ],
    "model_ablation_simple_shift_bs256": [
        ("1074.-1in-uxy-simple_shift-mse-unet16-1e5-wd3e3-bc0-bs256-s42-0309", "UNet16"),
        ("1074.-1in-uxy-simple_shift-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-0308", "UNet16-Larger"),
        ("1074.-1in-uxy-simple_shift-mse-rn-1e5-wd3e3-bc0-bs256-s42-0308", "ResNet11"),
    ],
    # Z-model comparisons under fixed encoding=3channel
    "z_model_ablation_corot_3channel_bs128": [
        ("1061.-3in-uz-enc3c-mse-unet16-1e3-wd1e3-bc0-bs128-s42-0310-corot_z", "UNet16"),
        ("1061.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0311-corot_z", "UNet16-Light"),
    ],
    "z_model_ablation_abs_3channel_bs128": [
        ("1068.-3in-uz-enc3c-mse-unet16-1e3-wd1e3-bc0-bs128-s42-0311-abs_z", "UNet16"),
        ("1068.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0311-abs_z", "UNet16-Light"),
    ],
}


MANUAL_CONFIG = {
    "val_loss_csv": r"D:\Academy\shcolar\3D_LCE_plate\results\plot_data\wandb_xy\val_loss.csv",
    "val_r2_csv": r"D:\Academy\shcolar\3D_LCE_plate\results\plot_data\wandb_xy\val_r2.csv",
    "runtime_csv": r"D:\Academy\shcolar\3D_LCE_plate\results\plot_data\wandb_xy\run_results.csv",
    "out_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig",
    "fmt": "svg",  # svg | png | pdf
    "dpi": 300,
    # options: all | paper_main | model_all | <single_group> | custom
    "group": "paper_main",
    # only used when group=custom
    "runs": [],
    "labels": [],
    # plots: comma-separated from {val_loss, val_r2, runtime, accuracy_cost}
    "plots": "val_loss,val_r2,accuracy_cost",
    "accuracy_cost_highlight_config": {
        "model_type": "unet16",
        "material_encoding_type": "3channel",
        "batch_size": 256,
    },
    # epoch window
    "epoch_min": 0.0,
    "epoch_max": 20.0,
    # legend style & placement (academic style + auto fallback)
    "legend_overlap_threshold": 0.035,
    "legend_candidates_loss": ["upper right", "upper left", "lower right", "lower left", "center right"],
    "legend_candidates_r2": ["upper right", "upper left", "lower right", "lower left", "center right"],
    "legend_auto_relocate": False,
    "legend_fontsize": 8.9,
    "legend_handlelength": 1.8,
    "legend_labelspacing": 0.18,
    "legend_borderpad": 0.18,
    "legend_borderaxespad_loss": 0.82,
    "legend_borderaxespad_r2": 0.82,
    # when R2 curves saturate near top, move legend down-right with anchor
    "legend_r2_top_inner_anchor_x": 0.98,
    "legend_r2_top_inner_anchor_y": 0.90,
    # optional group-specific anchor for R2 legend (used to avoid covering plateau curves)
    "legend_r2_top_inner_anchor_x_encoding": 0.98,
    "legend_r2_top_inner_anchor_y_encoding": 0.76,
    "legend_r2_force_inner_anchor": True,
    "legend_labelspacing_loss": 0.18,
    "legend_labelspacing_r2": 0.18,
    "legend_framealpha": 1.0,
    "legend_edgecolor": "#1f1f1f",
    "legend_linewidth": 1.1,
}


def _norm_key(name: str) -> str:
    return "".join(ch for ch in str(name).lower().strip() if ch.isalnum() or ch in ("/", "_"))


def _find_col(columns: Sequence[str], candidates: Sequence[str]) -> str | None:
    c_map: Dict[str, str] = {}
    # Keep first occurrence to avoid being overridden by duplicate normalized keys
    # such as "Name" and "name" in some W&B exports.
    for c in columns:
        k = _norm_key(c)
        if k not in c_map:
            c_map[k] = c
    for cand in candidates:
        k = _norm_key(cand)
        if k in c_map:
            return c_map[k]
    return None


def _apply_reference_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.labelsize": 11,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "legend.fontsize": 9,
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.edgecolor": "white",
            "axes.edgecolor": "black",
            "axes.linewidth": 1.2,
            "xtick.direction": "in",
            "ytick.direction": "in",
            "xtick.top": True,
            "ytick.right": True,
            "xtick.major.width": 1.0,
            "ytick.major.width": 1.0,
            "xtick.minor.width": 0.8,
            "ytick.minor.width": 0.8,
            "xtick.major.size": 4.0,
            "ytick.major.size": 4.0,
            "xtick.minor.size": 2.8,
            "ytick.minor.size": 2.8,
            "axes.grid": False,
        }
    )


def _legend_anchor_for_loc(loc: str, inset: float = 0.028) -> tuple[str, tuple[float, float] | None]:
    loc_norm = str(loc).strip().lower()
    mapping = {
        "upper right": (1.0 - inset, 1.0 - inset),
        "upper left": (inset, 1.0 - inset),
        "lower right": (1.0 - inset, inset),
        "lower left": (inset, inset),
        "center right": (1.0 - inset, 0.5),
        "center left": (inset, 0.5),
        "upper center": (0.5, 1.0 - inset),
        "lower center": (0.5, inset),
        "center": (0.5, 0.5),
    }
    return loc, mapping.get(loc_norm)


def _legend_bbox_within_axes(ax: plt.Axes, legend, renderer, pad_px: float = 10.0) -> bool:
    if legend is None:
        return True
    leg_bbox = legend.get_window_extent(renderer=renderer)
    ax_bbox = ax.get_window_extent(renderer=renderer)
    return (
        (leg_bbox.x0 >= ax_bbox.x0 + pad_px)
        and (leg_bbox.x1 <= ax_bbox.x1 - pad_px)
        and (leg_bbox.y0 >= ax_bbox.y0 + pad_px)
        and (leg_bbox.y1 <= ax_bbox.y1 - pad_px)
    )


def _add_inset_legend(
    ax: plt.Axes,
    *,
    loc: str,
    fontsize: float,
    handlelength: float,
    labelspacing: float,
    borderpad: float,
    borderaxespad: float,
    framealpha: float,
    edgecolor: str,
    linewidth: float,
    bbox_to_anchor: tuple[float, float] | None = None,
):
    if bbox_to_anchor is None:
        _, bbox_to_anchor = _legend_anchor_for_loc(loc)
    kwargs = dict(
        loc=loc,
        frameon=True,
        fancybox=False,
        framealpha=framealpha,
        edgecolor=edgecolor,
        facecolor="white",
        ncol=1,
        fontsize=fontsize,
        handlelength=handlelength,
        labelspacing=labelspacing,
        borderpad=borderpad,
        borderaxespad=borderaxespad,
        columnspacing=0.9,
    )
    if bbox_to_anchor is not None:
        kwargs["bbox_to_anchor"] = bbox_to_anchor
    leg = ax.legend(**kwargs)
    if leg is not None:
        leg.get_frame().set_linewidth(linewidth)
    return leg


def _read_csv(path: str) -> pd.DataFrame:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"CSV not found: {p}")
    return pd.read_csv(p)


def _extract_metric_map(df: pd.DataFrame, metric_name: str) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    if df.empty:
        return {}
    step_col = "Step" if "Step" in df.columns else df.columns[0]
    step = pd.to_numeric(df[step_col], errors="coerce")
    suffix = f" - {metric_name}"

    out: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    for c in df.columns:
        if c == step_col:
            continue
        if c == "epoch":
            continue
        if c.endswith("__MIN") or c.endswith("__MAX"):
            continue
        if c.endswith(" - _step"):
            continue
        if not c.endswith(suffix):
            continue
        run_name = c[: -len(suffix)]
        y = pd.to_numeric(df[c], errors="coerce")
        valid = step.notna() & y.notna()
        if int(valid.sum()) == 0:
            continue
        out[run_name] = (
            step.loc[valid].to_numpy(dtype=float),
            y.loc[valid].to_numpy(dtype=float),
        )
    return out


def _crop_epoch(
    x: np.ndarray,
    y: np.ndarray,
    xmin: float,
    xmax: float,
) -> Tuple[np.ndarray, np.ndarray]:
    m = (x >= xmin) & (x <= xmax)
    if not np.any(m):
        return x, y
    return x[m], y[m]


def _plot_reference_metric(
    group_name: str,
    run_items: Sequence[Tuple[str, str]],
    metric_map: Dict[str, Tuple[np.ndarray, np.ndarray]],
    y_label: str,
    out_path: Path,
    dpi: int,
    epoch_min: float,
    epoch_max: float,
    log_y: bool,
    metric_kind: str,
    legend_candidates_loss: Sequence[str],
    legend_candidates_r2: Sequence[str],
    legend_overlap_threshold: float,
    legend_auto_relocate: bool,
    legend_fontsize: float = 8.5,
    legend_handlelength: float = 2.2,
    legend_labelspacing: float = 0.22,
    legend_borderpad: float = 0.22,
    legend_borderaxespad: float = 0.20,
    legend_r2_top_inner_anchor_x: float = 0.98,
    legend_r2_top_inner_anchor_y: float = 0.90,
    legend_r2_top_inner_anchor_x_encoding: float = 0.98,
    legend_r2_top_inner_anchor_y_encoding: float = 0.76,
    legend_r2_force_inner_anchor: bool = True,
    legend_framealpha: float = 0.86,
    legend_edgecolor: str = "#b3b3b3",
    legend_linewidth: float = 1.1,
) -> List[str]:
    missing: List[str] = []
    # Purple-blue family close to the reference visual.
    colors = ["#5B84C4", "#6B9BD2", "#8E73BC", "#BCA6D8", "#6D6DAF", "#9C8BC9"]
    linestyles = ["-", "--", "-.", ":", (0, (3, 2)), (0, (1.2, 1.2))]
    curve_data: List[Tuple[np.ndarray, np.ndarray]] = []

    fig, ax = plt.subplots(1, 1, figsize=(4.7, 3.6))
    for i, (run_name, label) in enumerate(run_items):
        if run_name not in metric_map:
            missing.append(run_name)
            continue
        x, y = metric_map[run_name]
        x, y = _crop_epoch(x, y, epoch_min, epoch_max)
        ax.plot(
            x,
            y,
            color=colors[i % len(colors)],
            linestyle=linestyles[i % len(linestyles)],
            linewidth=2.2,
            label=label,
        )
        curve_data.append((x, y))

    ax.set_xlabel("Epoch")
    ax.set_ylabel(y_label)
    ax.set_xlim(epoch_min, epoch_max)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.0f"))
    if log_y:
        ax.set_yscale("log")

    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)

    handles, labels = ax.get_legend_handles_labels()
    if handles:
        # Legend placement: same preferred location for same metric type,
        # then fallback to corner candidates if overlap with curves is high.
        candidates = list(legend_candidates_r2 if metric_kind == "r2" else legend_candidates_loss)
        if not candidates:
            candidates = ["upper right", "upper left", "lower right", "lower left"]

        # Detect R2 "top-plateau" curves (typical case that causes legend overlap near upper-right).
        # If detected, prefer an inner upper-right anchor to avoid covering the top band.
        r2_top_plateau = False
        if metric_kind == "r2" and curve_data:
            frac_list: List[float] = []
            for xx, yy in curve_data:
                m = np.isfinite(xx) & np.isfinite(yy) & (xx >= max(epoch_min + 2.0, 3.0))
                if not np.any(m):
                    continue
                frac_list.append(float(np.mean(yy[m] >= 0.965)))
            if frac_list and float(np.mean(frac_list)) >= 0.70:
                r2_top_plateau = True

        if not bool(legend_auto_relocate):
            if metric_kind == "r2" and (r2_top_plateau or bool(legend_r2_force_inner_anchor)):
                anchor_x = legend_r2_top_inner_anchor_x
                anchor_y = legend_r2_top_inner_anchor_y
                if str(group_name) == "encoding_ablation_unet16_bs256":
                    anchor_x = legend_r2_top_inner_anchor_x_encoding
                    anchor_y = legend_r2_top_inner_anchor_y_encoding
                _add_inset_legend(
                    ax,
                    loc="upper right",
                    bbox_to_anchor=(anchor_x, anchor_y),
                    fontsize=legend_fontsize,
                    handlelength=legend_handlelength,
                    labelspacing=legend_labelspacing,
                    borderpad=legend_borderpad,
                    borderaxespad=legend_borderaxespad,
                    framealpha=legend_framealpha,
                    edgecolor=legend_edgecolor,
                    linewidth=legend_linewidth,
                )
            else:
                _add_inset_legend(
                    ax,
                    loc=candidates[0],
                    fontsize=legend_fontsize,
                    handlelength=legend_handlelength,
                    labelspacing=legend_labelspacing,
                    borderpad=legend_borderpad,
                    borderaxespad=legend_borderaxespad,
                    framealpha=legend_framealpha,
                    edgecolor=legend_edgecolor,
                    linewidth=legend_linewidth,
                )
            leg = ax.get_legend()
            if leg is not None:
                fig.canvas.draw()
                renderer = fig.canvas.get_renderer()
                if not _legend_bbox_within_axes(ax, leg, renderer, pad_px=10.0):
                    loc_now = candidates[0]
                    leg.remove()
                    _add_inset_legend(
                        ax,
                        loc=loc_now,
                        fontsize=legend_fontsize,
                        handlelength=legend_handlelength,
                        labelspacing=legend_labelspacing,
                        borderpad=legend_borderpad,
                        borderaxespad=max(legend_borderaxespad, 0.9),
                        framealpha=legend_framealpha,
                        edgecolor=legend_edgecolor,
                        linewidth=legend_linewidth,
                    )
            fig.tight_layout()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(out_path, dpi=dpi, bbox_inches="tight", pad_inches=0.04)
            plt.close(fig)
            return missing

        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        all_pts: List[np.ndarray] = []
        for ln in ax.get_lines():
            xd = np.asarray(ln.get_xdata(), dtype=float)
            yd = np.asarray(ln.get_ydata(), dtype=float)
            m = np.isfinite(xd) & np.isfinite(yd)
            if not np.any(m):
                continue
            xd = xd[m]
            yd = yd[m]
            if xd.size > 900:
                idx = np.linspace(0, xd.size - 1, 900).astype(int)
                xd = xd[idx]
                yd = yd[idx]
            pts = np.column_stack([xd, yd])
            disp = ax.transData.transform(pts)
            all_pts.append(disp)
        cloud = np.concatenate(all_pts, axis=0) if all_pts else np.zeros((0, 2), dtype=float)

        best_loc = candidates[0]
        best_score = float("inf")
        chosen = None
        for cand in candidates:
            lg = _add_inset_legend(
                ax,
                loc=cand,
                fontsize=legend_fontsize,
                handlelength=legend_handlelength,
                labelspacing=legend_labelspacing,
                borderpad=legend_borderpad,
                borderaxespad=legend_borderaxespad,
                framealpha=legend_framealpha,
                edgecolor=legend_edgecolor,
                linewidth=legend_linewidth,
            )
            fig.canvas.draw()
            bbox = lg.get_window_extent(renderer=renderer)
            if cloud.shape[0] == 0:
                score = 0.0
            else:
                inside = (
                    (cloud[:, 0] >= bbox.x0)
                    & (cloud[:, 0] <= bbox.x1)
                    & (cloud[:, 1] >= bbox.y0)
                    & (cloud[:, 1] <= bbox.y1)
                )
                score = float(np.mean(inside))
            if score < best_score:
                best_score = score
                best_loc = cand
            if score <= float(legend_overlap_threshold):
                chosen = cand
                lg.remove()
                break
            lg.remove()
        final_loc = chosen if chosen is not None else best_loc

        _add_inset_legend(
            ax,
            loc=final_loc,
            fontsize=legend_fontsize,
            handlelength=legend_handlelength,
            labelspacing=legend_labelspacing,
            borderpad=legend_borderpad,
            borderaxespad=max(legend_borderaxespad, 0.9),
            framealpha=legend_framealpha,
            edgecolor=legend_edgecolor,
            linewidth=legend_linewidth,
        )
        leg = ax.get_legend()
        if leg is not None:
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            if not _legend_bbox_within_axes(ax, leg, renderer, pad_px=10.0):
                leg.remove()
                _add_inset_legend(
                    ax,
                    loc=final_loc,
                    fontsize=legend_fontsize,
                    handlelength=legend_handlelength,
                    labelspacing=legend_labelspacing,
                    borderpad=legend_borderpad,
                    borderaxespad=1.05,
                    framealpha=legend_framealpha,
                    edgecolor=legend_edgecolor,
                    linewidth=legend_linewidth,
                )

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    return missing


def _parse_runtime_to_seconds(text: str) -> float:
    """
    Parse runtime strings like: '2h 3m 26s', '15m 10s', '42s', '1h 2m'.
    Returns seconds (float). Unknown formats -> NaN.
    """
    if text is None:
        return float("nan")
    s = str(text).strip().lower()
    if not s:
        return float("nan")
    total = 0.0
    num = ""
    found = False
    for ch in s:
        if ch.isdigit() or ch == ".":
            num += ch
            continue
        if ch in ("h", "m", "s") and num:
            v = float(num)
            if ch == "h":
                total += v * 3600.0
            elif ch == "m":
                total += v * 60.0
            else:
                total += v
            num = ""
            found = True
    if found:
        return total
    try:
        return float(s)
    except Exception:
        return float("nan")


def _runtime_seconds_series(df: pd.DataFrame) -> pd.Series:
    # Prefer numeric total_train_time if available; fallback to Runtime text parsing.
    col_total = _find_col(df.columns.tolist(), ["total_train_time", "total train time"])
    if col_total is not None:
        sec = pd.to_numeric(df[col_total], errors="coerce")
        if sec.notna().any():
            return sec.astype(float)

    col_runtime = _find_col(df.columns.tolist(), ["Runtime", "runtime", "run_time"])
    if col_runtime is None:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return df[col_runtime].apply(_parse_runtime_to_seconds).astype(float)


def _plot_runtime_bars_for_group(
    *,
    group_name: str,
    run_items: Sequence[Tuple[str, str]],
    runtime_df: pd.DataFrame,
    out_path: Path,
    dpi: int,
) -> List[str]:
    name_col = _find_col(runtime_df.columns.tolist(), ["Name", "name", "Run", "run"])
    if name_col is None:
        raise ValueError("runtime_csv must contain Name column")

    df = runtime_df.copy()
    df["__runtime_sec"] = _runtime_seconds_series(df)
    df = df.replace([np.inf, -np.inf], np.nan)

    name_to_sec: Dict[str, float] = {}
    for row in df[[name_col, "__runtime_sec"]].itertuples(index=False):
        rn = str(row[0])
        sec = float(row[1]) if pd.notna(row[1]) else float("nan")
        if np.isfinite(sec):
            name_to_sec[rn] = sec

    missing: List[str] = []
    labels: List[str] = []
    secs: List[float] = []
    for run_name, label in run_items:
        if run_name not in name_to_sec:
            missing.append(run_name)
            continue
        labels.append(label)
        secs.append(float(name_to_sec[run_name]))

    if not labels:
        return missing

    order = np.argsort(np.asarray(secs, dtype=float))[::-1]
    labels = [labels[i] for i in order]
    secs = [secs[i] for i in order]
    hrs = np.asarray(secs, dtype=float) / 3600.0

    fig, ax = plt.subplots(1, 1, figsize=(4.9, max(2.5, 0.58 * len(labels))))
    y = np.arange(len(labels))
    bars = ax.barh(y, hrs, color="#6B8FB9", edgecolor="black", linewidth=1.0)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.invert_yaxis()
    ax.set_xlabel("Training time (h)")
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.1f"))
    ax.set_xlim(0.0, float(np.max(hrs)) * 1.24 + 0.12)

    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)

    # Keep annotations compact and consistent with paper style.
    text_objs = []
    for rect, h in zip(bars, hrs):
        txt = ax.text(
            float(rect.get_width()) + max(0.02, 0.01 * float(np.max(hrs))),
            float(rect.get_y()) + float(rect.get_height()) * 0.5,
            f"{h:.1f}",
            va="center",
            ha="left",
            fontsize=8.6,
        )
        text_objs.append(txt)

    # Expand right x-limit until all value labels sit clearly inside the frame.
    for _ in range(4):
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        ax_bbox = ax.get_window_extent(renderer=renderer)
        rightmost = max((txt.get_window_extent(renderer=renderer).x1 for txt in text_objs), default=ax_bbox.x0)
        if rightmost <= ax_bbox.x1 - 12.0:
            break
        xmin, xmax = ax.get_xlim()
        ax.set_xlim(xmin, xmax * 1.08)

    fig.tight_layout()
    fig.subplots_adjust(right=0.965)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    return missing


def _plot_accuracy_cost_scatter(
    runtime_csv: str,
    out_path: Path,
    dpi: int,
    highlight_config: dict = None,
) -> None:
    """
    Plot Fig.S1: accuracy-cost scatter.

    X-axis: total training time (hours)
    Y-axis: best validation R2
    Color: model_type
    Marker: material_encoding_type
    Highlight: one specified configuration
    """
    df = _read_csv(runtime_csv).copy()
    if df.empty:
        raise ValueError("runtime_csv is empty")

    state_col = _find_col(df.columns.tolist(), ["State", "state", "status"])
    if state_col is not None:
        state_norm = df[state_col].astype(str).str.strip().str.lower()
        df = df.loc[state_norm == "finished"].copy()

    r2_col = _find_col(
        df.columns.tolist(),
        [
            "best_val_r2",
            "best val r2",
            "best_val_r^2",
            "best val r^2",
            "best/r2",
            "best val/r2",
            "val_r2_best",
        ],
    )
    if r2_col is None:
        raise ValueError("runtime_csv must contain best_val_r2 column")

    df["__best_val_r2"] = pd.to_numeric(df[r2_col], errors="coerce")
    df["__total_train_time_h"] = _runtime_seconds_series(df) / 3600.0
    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.loc[
        df["__best_val_r2"].notna()
        & df["__total_train_time_h"].notna()
        & (df["__best_val_r2"] > 0.95)
        & (df["__total_train_time_h"] > 0.0)
    ].copy()
    if df.empty:
        raise ValueError("No rows remain after filtering: State==finished and best_val_r2>0.95")

    name_col = _find_col(df.columns.tolist(), ["Name", "name", "Run", "run"])
    run_name_series = (
        df[name_col].astype(str).fillna("").str.strip()
        if name_col is not None
        else pd.Series([""] * len(df), index=df.index, dtype=str)
    )

    model_col = _find_col(
        df.columns.tolist(),
        ["model_type", "model type", "model", "arch", "architecture", "network_type"],
    )
    enc_col = _find_col(
        df.columns.tolist(),
        [
            "material_encoding_type",
            "material encoding type",
            "material_encoding",
            "encoding",
            "input_encoding",
        ],
    )
    bs_col = _find_col(
        df.columns.tolist(),
        ["batch_size", "batch size", "bs", "train_batch_size"],
    )

    def _canon_model_type(v: object) -> str:
        s = str(v).strip().lower()
        if ("unet16" in s) and ("attn" in s or "resse" in s or "medium" in s):
            return "unet16_resse_attn_medium"
        if "unet16" in s:
            return "unet16"
        if "resnet" in s or "rn11" in s or s == "rn" or "-rn-" in s:
            return "resnet"
        return s if s else "other"

    def _canon_encoding(v: object) -> str:
        s = str(v).strip().lower()
        if "simple_shift" in s:
            return "simple_shift"
        if "enc3c" in s or "3channel" in s:
            # Keep no_is variants under the same broad paper group.
            if "no_is" in s:
                return "2channel"
            return "3channel"
        if "enc2c" in s or "2channel" in s or "no_is" in s:
            return "2channel"
        return s if s else "other"

    def _infer_batch_size_from_name(run_name: str) -> float:
        if not run_name:
            return float("nan")
        m = re.search(r"(?:^|[-_])bs(\d+)(?:[-_]|$)", str(run_name).lower())
        if m:
            try:
                return float(int(m.group(1)))
            except Exception:
                return float("nan")
        return float("nan")

    if model_col is not None:
        model_series = df[model_col].astype(str).map(_canon_model_type)
    else:
        model_series = run_name_series.map(_canon_model_type)
    infer_model_series = run_name_series.map(_canon_model_type)
    model_series = np.where(model_series == "other", infer_model_series, model_series)
    df["__model_type"] = pd.Series(model_series, index=df.index, dtype=str)

    if enc_col is not None:
        enc_series = df[enc_col].astype(str).map(_canon_encoding)
    else:
        enc_series = run_name_series.map(_canon_encoding)
    infer_enc_series = run_name_series.map(_canon_encoding)
    enc_series = np.where(enc_series == "other", infer_enc_series, enc_series)
    df["__material_encoding_type"] = pd.Series(enc_series, index=df.index, dtype=str)

    if bs_col is not None:
        bs_series = pd.to_numeric(df[bs_col], errors="coerce")
    else:
        bs_series = run_name_series.map(_infer_batch_size_from_name)
    df["__batch_size"] = pd.to_numeric(bs_series, errors="coerce")

    model_color_map = {
        "unet16": "#4C78A8",
        "resnet": "#54A24B",
        "unet16_resse_attn_medium": "#F58518",
        "other": "#7F7F7F",
    }
    encoding_marker_map = {
        "3channel": "o",
        "2channel": "s",
        "simple_shift": "^",
        "other": "D",
    }
    model_display = {
        "unet16": "UNet16",
        "resnet": "ResNet11",
        "unet16_resse_attn_medium": "UNet16-Larger",
        "other": "Other model",
    }
    encoding_display = {
        "3channel": "3channel",
        "2channel": "2channel",
        "simple_shift": "simple_shift",
        "other": "Other encoding",
    }

    x = df["__total_train_time_h"].to_numpy(dtype=float)
    y = df["__best_val_r2"].to_numpy(dtype=float)
    model_arr = df["__model_type"].astype(str).to_numpy()
    enc_arr = df["__material_encoding_type"].astype(str).to_numpy()

    fig, ax = plt.subplots(1, 1, figsize=(4.8, 3.6))
    for i in range(len(df)):
        mt = model_arr[i] if model_arr[i] in model_color_map else "other"
        et = enc_arr[i] if enc_arr[i] in encoding_marker_map else "other"
        ax.scatter(
            float(x[i]),
            float(y[i]),
            s=52,
            marker=encoding_marker_map[et],
            color=model_color_map[mt],
            edgecolors="white",
            linewidths=0.6,
            alpha=0.90,
            zorder=3,
        )

    if highlight_config is None:
        highlight_config = {
            "model_type": "unet16",
            "material_encoding_type": "3channel",
            "batch_size": 128,
        }
    h_model = _canon_model_type(highlight_config.get("model_type", "unet16"))
    h_enc = _canon_encoding(highlight_config.get("material_encoding_type", "3channel"))
    h_bs_raw = highlight_config.get("batch_size", 128)
    try:
        h_bs = int(h_bs_raw) if h_bs_raw is not None else None
    except Exception:
        h_bs = None

    h_mask = (df["__model_type"] == h_model) & (df["__material_encoding_type"] == h_enc)
    if h_bs is not None:
        h_mask = h_mask & (df["__batch_size"].round().astype("Int64") == int(h_bs))

    if bool(h_mask.any()):
        hx = df.loc[h_mask, "__total_train_time_h"].to_numpy(dtype=float)
        hy = df.loc[h_mask, "__best_val_r2"].to_numpy(dtype=float)
        ax.scatter(
            hx,
            hy,
            s=170,
            marker="o",
            facecolors="none",
            edgecolors="red",
            linewidths=1.8,
            zorder=6,
        )
        ax.scatter(
            hx,
            hy,
            s=95,
            marker="*",
            color="red",
            edgecolors="white",
            linewidths=0.5,
            zorder=7,
        )

    ax.set_xlabel("Training time (h)")
    ax.set_ylabel("Validation $R^2$")
    ax.set_xlim(left=0.0)
    y_lo = max(0.95, float(np.nanmin(y)) - 0.004)
    y_hi = min(1.0, float(np.nanmax(y)) + 0.002)
    if y_hi <= y_lo:
        y_hi = min(1.0, y_lo + 0.01)
    ax.set_ylim(y_lo, y_hi)
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.1f"))
    ax.yaxis.set_major_formatter(FormatStrFormatter("%.3f"))

    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)

    model_order = ["unet16", "resnet", "unet16_resse_attn_medium"]
    enc_order = ["3channel", "2channel", "simple_shift"]
    present_models = [k for k in model_order if np.any(model_arr == k)]
    present_encs = [k for k in enc_order if np.any(enc_arr == k)]
    if np.any(~np.isin(model_arr, model_order)):
        present_models.append("other")
    if np.any(~np.isin(enc_arr, enc_order)):
        present_encs.append("other")

    handles: List[Line2D] = []
    for k in present_models:
        handles.append(
            Line2D(
                [0],
                [0],
                marker="o",
                color="none",
                markerfacecolor=model_color_map[k],
                markeredgecolor=model_color_map[k],
                markersize=6.5,
                linestyle="None",
                label=f"Model: {model_display[k]}",
            )
        )
    for k in present_encs:
        handles.append(
            Line2D(
                [0],
                [0],
                marker=encoding_marker_map[k],
                color="#222222",
                markerfacecolor="white",
                markeredgecolor="#222222",
                markersize=6.2,
                linestyle="None",
                label=f"Encoding: {encoding_display[k]}",
            )
        )
    if bool(h_mask.any()):
        h_lbl = f"Highlight: {h_model}+{h_enc}" + (f"+bs{h_bs}" if h_bs is not None else "")
        handles.append(
            Line2D(
                [0],
                [0],
                marker="*",
                color="red",
                markerfacecolor="red",
                markeredgecolor="white",
                markersize=8.5,
                linestyle="None",
                label=h_lbl,
            )
        )

    def _corner_density(loc: str) -> float:
        if x.size == 0:
            return 0.0
        x1, x2 = np.quantile(x, [0.35, 0.65])
        y1, y2 = np.quantile(y, [0.35, 0.65])
        if loc == "upper left":
            m = (x <= x1) & (y >= y2)
        else:  # lower right
            m = (x >= x2) & (y <= y1)
        return float(np.mean(m))

    legend_loc = "upper left"
    if _corner_density("lower right") < _corner_density("upper left"):
        legend_loc = "lower right"

    if handles:
        leg = ax.legend(
            handles=handles,
            loc=legend_loc,
            frameon=True,
            fancybox=False,
            framealpha=0.95,
            edgecolor="#1f1f1f",
            facecolor="white",
            ncol=1,
            fontsize=8.3,
            handlelength=1.2,
            labelspacing=0.18,
            borderpad=0.24,
            borderaxespad=0.58,
            columnspacing=0.8,
        )
        leg.get_frame().set_linewidth(1.0)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def _resolve_groups(
    group: str,
    runs: List[str],
    labels: List[str],
) -> Dict[str, List[Tuple[str, str]]]:
    g = str(group).strip().lower()
    if g == "all":
        return dict(GROUPS)
    if g == "paper_main":
        return {
            "encoding_ablation_unet16_bs256": GROUPS["encoding_ablation_unet16_bs256"],
            "model_ablation_3channel_bs256": GROUPS["model_ablation_3channel_bs256"],
        }
    if g == "paper_z":
        return {
            "z_model_ablation_corot_3channel_bs128": GROUPS["z_model_ablation_corot_3channel_bs128"],
            "z_model_ablation_abs_3channel_bs128": GROUPS["z_model_ablation_abs_3channel_bs128"],
        }
    if g == "model_all":
        return {
            "model_ablation_3channel_bs256": GROUPS["model_ablation_3channel_bs256"],
            "model_ablation_3channel_no_is_bs256": GROUPS["model_ablation_3channel_no_is_bs256"],
            "model_ablation_2channel_bs256": GROUPS["model_ablation_2channel_bs256"],
            "model_ablation_simple_shift_bs256": GROUPS["model_ablation_simple_shift_bs256"],
        }
    if g == "z_all":
        return {
            "z_model_ablation_corot_3channel_bs128": GROUPS["z_model_ablation_corot_3channel_bs128"],
            "z_model_ablation_abs_3channel_bs128": GROUPS["z_model_ablation_abs_3channel_bs128"],
        }
    if g == "custom":
        if not runs:
            raise ValueError("group=custom requires --runs")
        if labels and len(labels) != len(runs):
            raise ValueError("--labels length must match --runs")
        if labels:
            return {"custom": list(zip(runs, labels))}
        return {"custom": [(r, f"run_{i+1}") for i, r in enumerate(runs)]}
    if group in GROUPS:
        return {group: GROUPS[group]}
    raise ValueError(
        "Unknown group: {}. Choices: {}".format(
            group,
            list(GROUPS.keys()) + ["all", "paper_main", "paper_z", "model_all", "z_all", "custom"],
        )
    )


def _parse_plots(plots_text: str) -> List[str]:
    allowed = {"val_loss", "val_r2", "runtime", "accuracy_cost"}
    picks = [x.strip() for x in str(plots_text).split(",") if x.strip()]
    picks = [x for x in picks if x in allowed]
    if not picks:
        return ["val_loss", "val_r2", "accuracy_cost"]
    return picks


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Reference-style plotting for selected W&B runs")
    p.add_argument("--val_loss_csv", type=str, default=None)
    p.add_argument("--val_r2_csv", type=str, default=None)
    p.add_argument("--runtime_csv", type=str, default=None)
    p.add_argument("--out_dir", type=str, default=None)
    p.add_argument("--fmt", type=str, default=None, choices=["svg", "png", "pdf"])
    p.add_argument("--dpi", type=int, default=None)
    p.add_argument("--group", type=str, default=None)
    p.add_argument("--plots", type=str, default=None, help="comma list from {val_loss,val_r2,runtime,accuracy_cost}")
    p.add_argument("--runs", nargs="+", default=None)
    p.add_argument("--labels", nargs="+", default=None)
    p.add_argument("--epoch_min", type=float, default=None)
    p.add_argument("--epoch_max", type=float, default=None)
    p.add_argument("--legend_overlap_threshold", type=float, default=None)
    p.add_argument("--legend_candidates_loss", nargs="+", default=None)
    p.add_argument("--legend_candidates_r2", nargs="+", default=None)
    p.add_argument("--legend_auto_relocate", type=str, default=None, choices=["true", "false"])
    p.add_argument("--legend_fontsize", type=float, default=None)
    p.add_argument("--legend_handlelength", type=float, default=None)
    p.add_argument("--legend_labelspacing", type=float, default=None)
    p.add_argument("--legend_borderpad", type=float, default=None)
    p.add_argument("--legend_borderaxespad_loss", type=float, default=None)
    p.add_argument("--legend_borderaxespad_r2", type=float, default=None)
    p.add_argument("--legend_labelspacing_loss", type=float, default=None)
    p.add_argument("--legend_labelspacing_r2", type=float, default=None)
    p.add_argument("--legend_framealpha", type=float, default=None)
    p.add_argument("--legend_edgecolor", type=str, default=None)
    p.add_argument("--legend_linewidth", type=float, default=None)
    p.add_argument("--legend_r2_top_inner_anchor_x", type=float, default=None)
    p.add_argument("--legend_r2_top_inner_anchor_y", type=float, default=None)
    p.add_argument("--legend_r2_top_inner_anchor_x_encoding", type=float, default=None)
    p.add_argument("--legend_r2_top_inner_anchor_y_encoding", type=float, default=None)
    p.add_argument("--legend_r2_force_inner_anchor", type=str, default=None, choices=["true", "false"])
    return p


def main() -> None:
    args = _build_parser().parse_args()
    cfg = dict(MANUAL_CONFIG)
    for k, v in vars(args).items():
        if v is not None:
            cfg[k] = v

    _apply_reference_style()

    groups = _resolve_groups(
        group=str(cfg["group"]),
        runs=list(cfg.get("runs") or []),
        labels=list(cfg.get("labels") or []),
    )
    plots = _parse_plots(str(cfg.get("plots", "val_loss,val_r2,accuracy_cost")))

    val_loss_map: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    val_r2_map: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    runtime_df: pd.DataFrame | None = None
    if "val_loss" in plots:
        val_loss_map = _extract_metric_map(_read_csv(cfg["val_loss_csv"]), "val/loss")
    if "val_r2" in plots:
        val_r2_map = _extract_metric_map(_read_csv(cfg["val_r2_csv"]), "val/r2")
    if "runtime" in plots:
        runtime_df = _read_csv(cfg["runtime_csv"])

    out_dir = Path(str(cfg["out_dir"]))
    fmt = str(cfg["fmt"]).strip().lower()
    dpi = int(cfg["dpi"])
    epoch_min = float(cfg["epoch_min"])
    epoch_max = float(cfg["epoch_max"])
    legend_overlap_threshold = float(cfg.get("legend_overlap_threshold", 0.035))
    legend_candidates_loss = list(cfg.get("legend_candidates_loss", ["upper right", "upper left", "lower right", "lower left", "center right"]))
    legend_candidates_r2 = list(cfg.get("legend_candidates_r2", ["upper right", "upper left", "lower right", "lower left", "center right"]))
    if isinstance(cfg.get("legend_auto_relocate"), str):
        legend_auto_relocate = str(cfg.get("legend_auto_relocate")).strip().lower() == "true"
    else:
        legend_auto_relocate = bool(cfg.get("legend_auto_relocate", False))
    legend_fontsize = float(cfg.get("legend_fontsize", 8.9))
    legend_handlelength = float(cfg.get("legend_handlelength", 2.2))
    legend_labelspacing = float(cfg.get("legend_labelspacing", 0.22))
    legend_borderpad = float(cfg.get("legend_borderpad", 0.22))
    legend_borderaxespad_loss = float(cfg.get("legend_borderaxespad_loss", 0.82))
    legend_borderaxespad_r2 = float(cfg.get("legend_borderaxespad_r2", 0.82))
    legend_labelspacing_loss = float(cfg.get("legend_labelspacing_loss", legend_labelspacing))
    legend_labelspacing_r2 = float(cfg.get("legend_labelspacing_r2", legend_labelspacing))
    legend_framealpha = float(cfg.get("legend_framealpha", 0.86))
    legend_edgecolor = str(cfg.get("legend_edgecolor", "#b3b3b3"))
    legend_linewidth = float(cfg.get("legend_linewidth", 1.1))
    legend_r2_top_inner_anchor_x = float(cfg.get("legend_r2_top_inner_anchor_x", 0.98))
    legend_r2_top_inner_anchor_y = float(cfg.get("legend_r2_top_inner_anchor_y", 0.90))
    legend_r2_top_inner_anchor_x_encoding = float(cfg.get("legend_r2_top_inner_anchor_x_encoding", legend_r2_top_inner_anchor_x))
    legend_r2_top_inner_anchor_y_encoding = float(cfg.get("legend_r2_top_inner_anchor_y_encoding", 0.76))
    if isinstance(cfg.get("legend_r2_force_inner_anchor"), str):
        legend_r2_force_inner_anchor = str(cfg.get("legend_r2_force_inner_anchor")).strip().lower() == "true"
    else:
        legend_r2_force_inner_anchor = bool(cfg.get("legend_r2_force_inner_anchor", True))

    total_missing: List[str] = []
    for group_name, run_items in groups.items():
        if "val_loss" in plots:
            out_loss = out_dir / f"{group_name}_val_loss_ref.{fmt}"
            miss = _plot_reference_metric(
                group_name=group_name,
                run_items=run_items,
                metric_map=val_loss_map,
                y_label="Validation loss",
                out_path=out_loss,
                dpi=dpi,
                epoch_min=epoch_min,
                epoch_max=epoch_max,
                log_y=True,
                metric_kind="loss",
                legend_candidates_loss=legend_candidates_loss,
                legend_candidates_r2=legend_candidates_r2,
                legend_overlap_threshold=legend_overlap_threshold,
                legend_auto_relocate=legend_auto_relocate,
                legend_fontsize=legend_fontsize,
                legend_handlelength=legend_handlelength,
                legend_labelspacing=legend_labelspacing_loss,
                legend_borderpad=legend_borderpad,
                legend_borderaxespad=legend_borderaxespad_loss,
                legend_r2_top_inner_anchor_x=legend_r2_top_inner_anchor_x,
                legend_r2_top_inner_anchor_y=legend_r2_top_inner_anchor_y,
                legend_r2_top_inner_anchor_x_encoding=legend_r2_top_inner_anchor_x_encoding,
                legend_r2_top_inner_anchor_y_encoding=legend_r2_top_inner_anchor_y_encoding,
                legend_r2_force_inner_anchor=legend_r2_force_inner_anchor,
                legend_framealpha=legend_framealpha,
                legend_edgecolor=legend_edgecolor,
                legend_linewidth=legend_linewidth,
            )
            total_missing.extend([f"{m} [val/loss]" for m in miss])
            print(f"[OK] {out_loss}")

        if "val_r2" in plots:
            out_r2 = out_dir / f"{group_name}_val_r2_ref.{fmt}"
            miss = _plot_reference_metric(
                group_name=group_name,
                run_items=run_items,
                metric_map=val_r2_map,
                y_label="Validation $R^2$",
                out_path=out_r2,
                dpi=dpi,
                epoch_min=epoch_min,
                epoch_max=epoch_max,
                log_y=False,
                metric_kind="r2",
                legend_candidates_loss=legend_candidates_loss,
                legend_candidates_r2=legend_candidates_r2,
                legend_overlap_threshold=legend_overlap_threshold,
                legend_auto_relocate=legend_auto_relocate,
                legend_fontsize=legend_fontsize,
                legend_handlelength=legend_handlelength,
                legend_labelspacing=legend_labelspacing_r2,
                legend_borderpad=legend_borderpad,
                legend_borderaxespad=legend_borderaxespad_r2,
                legend_r2_top_inner_anchor_x=legend_r2_top_inner_anchor_x,
                legend_r2_top_inner_anchor_y=legend_r2_top_inner_anchor_y,
                legend_r2_top_inner_anchor_x_encoding=legend_r2_top_inner_anchor_x_encoding,
                legend_r2_top_inner_anchor_y_encoding=legend_r2_top_inner_anchor_y_encoding,
                legend_r2_force_inner_anchor=legend_r2_force_inner_anchor,
                legend_framealpha=legend_framealpha,
                legend_edgecolor=legend_edgecolor,
                legend_linewidth=legend_linewidth,
            )
            total_missing.extend([f"{m} [val/r2]" for m in miss])
            print(f"[OK] {out_r2}")

        if "runtime" in plots:
            if runtime_df is None:
                raise ValueError("runtime plot requested but runtime_csv not loaded")
            out_rt = out_dir / f"{group_name}_runtime_ref.{fmt}"
            miss = _plot_runtime_bars_for_group(
                group_name=group_name,
                run_items=run_items,
                runtime_df=runtime_df,
                out_path=out_rt,
                dpi=dpi,
            )
            total_missing.extend([f"{m} [runtime]" for m in miss])
            print(f"[OK] {out_rt}")

    if "accuracy_cost" in plots:
        out_acc = out_dir / f"fig_s1_accuracy_cost_ref.{fmt}"
        _plot_accuracy_cost_scatter(
            runtime_csv=str(cfg["runtime_csv"]),
            out_path=out_acc,
            dpi=dpi,
            highlight_config=dict(cfg.get("accuracy_cost_highlight_config") or {}),
        )
        print(f"[OK] {out_acc}")

    if total_missing:
        print("[WARN] Missing curves:")
        for m in sorted(set(total_missing)):
            print(f"  - {m}")


if __name__ == "__main__":
    main()
