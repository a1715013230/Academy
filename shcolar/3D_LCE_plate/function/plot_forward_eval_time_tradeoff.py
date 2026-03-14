#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Plot forward-model accuracy vs evaluation-time tradeoff from
evaluate_forward_batch_time_range.py outputs.

Input CSV schema:
- run_name
- run_kind
- model_type / model_type_used
- material_encoding_type
- displacement_keys
- r2_main
- elapsed_sec
- val_samples

Output:
- SVG scatter with reference-style frame and compact labels.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd


MANUAL_CONFIG = {
    "input_csv": r"D:\Academy\shcolar\3D_LCE_plate\results\eval_model_results\batch_time_range\forward_eval_r2_summary.csv",
    "out_path": r"D:\Academy\shcolar\3D_LCE_plate\results\fig\forward_eval_r2_vs_eval_time_ref.svg",
    "dpi": 300,
}


def _apply_reference_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
            "font.size": 10,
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
            "xtick.major.size": 4.0,
            "ytick.major.size": 4.0,
            "axes.grid": False,
        }
    )


def _pick_col(df: pd.DataFrame, *names: str) -> str:
    for name in names:
        if name in df.columns:
            return name
    raise KeyError(f"Missing required columns. Tried: {names}")


def _short_label(row: pd.Series) -> str:
    kind = str(row.get("run_kind", "")).strip().lower()
    model = str(row.get("model_type_used", row.get("model_type", ""))).strip().lower()
    enc = str(row.get("material_encoding_type", "")).strip().lower()
    disp = str(row.get("displacement_keys", "")).strip().lower()

    if "unet16_resse_attn_medium" in model:
        model_tag = "U16-L"
    elif "unet16_z_light" in model:
        model_tag = "U16-ZL"
    elif "unet16" in model:
        model_tag = "U16"
    elif "rn11" in model or "resnet" in model:
        model_tag = "RN11"
    else:
        model_tag = model or "model"

    if kind == "xy":
        if enc == "3channel":
            prefix = "3c"
        elif enc == "3channel_no_is":
            prefix = "2c-norm"
        elif enc == "2channel":
            prefix = "2c"
        elif enc == "simple_shift":
            prefix = "ss"
        else:
            prefix = enc or "xy"
        return f"{prefix}-{model_tag}"

    if "corot" in disp:
        prefix = "corot"
    elif "abs" in disp:
        prefix = "abs"
    else:
        prefix = kind or "z"
    return f"{prefix}-{model_tag}"


def _prepare_df(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    status_col = "status" if "status" in df.columns else None
    if status_col is not None:
        df = df.loc[df[status_col].astype(str).str.lower() == "ok"].copy()

    r2_col = _pick_col(df, "r2_main")
    time_col = _pick_col(df, "elapsed_sec")
    n_col = _pick_col(df, "val_samples")
    model_col = _pick_col(df, "model_type_used", "model_type")

    df["r2_main"] = pd.to_numeric(df[r2_col], errors="coerce")
    df["elapsed_sec"] = pd.to_numeric(df[time_col], errors="coerce")
    df["val_samples"] = pd.to_numeric(df[n_col], errors="coerce")
    df["model_type_plot"] = df[model_col].astype(str)
    df["eval_ms_per_sample"] = 1000.0 * df["elapsed_sec"] / df["val_samples"].clip(lower=1.0)
    df = df.replace([np.inf, -np.inf], np.nan)
    df = df.loc[df["r2_main"].notna() & df["eval_ms_per_sample"].notna()].copy()
    df["label_short"] = df.apply(_short_label, axis=1)
    return df


def _plot(df: pd.DataFrame, out_path: Path, dpi: int) -> None:
    colors: Dict[str, str] = {
        "xy": "#6B8FB9",
        "z": "#B7748F",
    }
    markers: Dict[str, str] = {
        "unet16": "o",
        "unet16_resse_attn_medium": "D",
        "rn11": "s",
        "resnet": "s",
        "unet16_z_light": "^",
    }

    fig, ax = plt.subplots(1, 1, figsize=(6.2, 4.3))

    df = df.sort_values(["run_kind", "eval_ms_per_sample", "r2_main"]).reset_index(drop=True)
    x_min = float(df["eval_ms_per_sample"].min())
    x_max = float(df["eval_ms_per_sample"].max())
    y_min = float(df["r2_main"].min())
    y_max = float(df["r2_main"].max())

    x_pad = max(0.05, 0.08 * (x_max - x_min if x_max > x_min else 1.0))
    y_pad = max(0.005, 0.12 * (y_max - y_min if y_max > y_min else 0.02))

    for idx, row in df.iterrows():
        kind = str(row.get("run_kind", "xy")).strip().lower()
        model = str(row.get("model_type_plot", "")).strip().lower()
        color = colors.get(kind, "#7F7F7F")
        marker = markers.get(model, "o")
        x = float(row["eval_ms_per_sample"])
        y = float(row["r2_main"])
        ax.scatter(
            [x],
            [y],
            s=58,
            marker=marker,
            c=[color],
            edgecolors="black",
            linewidths=0.8,
            zorder=3,
        )

        dx = 0.012 * (x_max - x_min if x_max > x_min else 1.0)
        dy = (0.0025 if idx % 2 == 0 else -0.0035)
        ax.text(
            x + dx,
            y + dy,
            str(row["label_short"]),
            fontsize=8.2,
            ha="left",
            va="center",
        )

    ax.set_xlabel("Evaluation time per sample (ms)")
    ax.set_ylabel(r"Forward evaluation $R^2$")
    ax.set_xlim(x_min - x_pad, x_max + 3.0 * x_pad)
    ax.set_ylim(max(0.0, y_min - y_pad), min(1.0, y_max + y_pad))

    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.2)

    kind_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=colors["xy"],
            markeredgecolor="black",
            markeredgewidth=0.8,
            markersize=7,
            label="XY runs",
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=colors["z"],
            markeredgecolor="black",
            markeredgewidth=0.8,
            markersize=7,
            label="Z runs",
        ),
    ]
    model_handles = [
        Line2D([0], [0], marker="o", color="black", linestyle="None", markersize=6, label="UNet16"),
        Line2D([0], [0], marker="D", color="black", linestyle="None", markersize=6, label="UNet16-Larger"),
        Line2D([0], [0], marker="s", color="black", linestyle="None", markersize=6, label="ResNet11"),
        Line2D([0], [0], marker="^", color="black", linestyle="None", markersize=6, label="UNet16-ZLight"),
    ]

    leg1 = ax.legend(
        handles=kind_handles,
        loc="lower right",
        frameon=True,
        fancybox=False,
        framealpha=0.95,
        edgecolor="#1f1f1f",
        facecolor="white",
        borderpad=0.28,
        labelspacing=0.18,
    )
    leg1.get_frame().set_linewidth(1.0)
    ax.add_artist(leg1)

    leg2 = ax.legend(
        handles=model_handles,
        loc="lower center",
        bbox_to_anchor=(0.50, 0.02),
        ncol=2,
        frameon=True,
        fancybox=False,
        framealpha=0.95,
        edgecolor="#1f1f1f",
        facecolor="white",
        borderpad=0.28,
        labelspacing=0.18,
        columnspacing=0.8,
        handletextpad=0.45,
    )
    leg2.get_frame().set_linewidth(1.0)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot forward evaluation R2 vs evaluation time")
    parser.add_argument("--input_csv", type=str, default=MANUAL_CONFIG["input_csv"])
    parser.add_argument("--out_path", type=str, default=MANUAL_CONFIG["out_path"])
    parser.add_argument("--dpi", type=int, default=int(MANUAL_CONFIG["dpi"]))
    args = parser.parse_args()

    _apply_reference_style()
    df = _prepare_df(Path(args.input_csv))
    _plot(df=df, out_path=Path(args.out_path), dpi=int(args.dpi))
    print(f"[OK] {args.out_path}")


if __name__ == "__main__":
    main()
