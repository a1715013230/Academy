#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Compare abs_z vs corot_z using per-sample statistics on labels (no model needed).

Metrics per sample:
1) range(u) = max(u) - min(u)
2) std(u)
3) planar_ratio = Var(u_plane) / Var(u)

Plot:
- boxplot + light jitter per metric
- abs_z vs corot_z
- optional log10 transform for range/std
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional, Tuple, List

import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


CONFIG: Dict[str, object] = {
    # -------------------- Data --------------------
    # "dataset_npz_path": r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp2_materials_corot&abs.npz",
    # Support list loading (merge multiple NPZs for statistics).
    # If dataset_npz_paths is non-empty, it overrides dataset_npz_path.
    "dataset_npz_paths": [
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp1_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp2_materials_corot&abs.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp3_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp4_materials_corot&abs.npz",
    ],
    # key in NPZ. If None, use the first array key.
    "array_key": "disp_abs_z",
    # Optional: run multiple keys in one call (overrides array_key when non-empty)
    "array_keys": ["disp_abs_z", "disp_corot_z"],
    # channel component for 4D arrays; None auto-picks if C==1
    "component": None,
    # -------------------- Sampling --------------------
    # 0 means use all samples
    "max_samples": 0,
    "random_seed": 42,
    # -------------------- Downsample --------------------
    "enable_downsample": True,
    "target_height": 16,
    "target_width": 16,
    # -------------------- Metrics --------------------
    "metrics": ["range", "std", "planar_ratio"],
    "log10_metrics": ["range", "std"],
    "log10_eps": 1e-12,
    "chunk_size": 4096,
    # -------------------- Plot style --------------------
    "figure_width_per_metric": 3.4,
    "figure_height": 3.2,
    "jitter": True,
    "jitter_alpha": 0.25,
    "jitter_scale": 0.08,
    "jitter_size": 6,
    "box_showfliers": False,
    "colors": {
        "disp_abs_z": "#F28E2B",
        "disp_corot_z": "#4E79A7",
    },
    "labels": {
        "disp_abs_z": "abs_z",
        "disp_corot_z": "corot_z",
    },
    # Optional text annotation in the corner, e.g.
    # "abs_z: R2=0.91, RMSE=0.03\ncorot_z: R2=0.96, RMSE=0.02"
    "model_metrics_text": "",
    # -------------------- Output --------------------
    "out_dir": r"results\dist_check",
    "out_prefix": "distcheck_stats",
    "save_svg": True,
    "dpi": 600,
}


def infer_key(npz_obj, key=None) -> str:
    if key is not None:
        if key not in npz_obj.files:
            raise KeyError(f"Key '{key}' not found. Available keys: {npz_obj.files}")
        return key
    if len(npz_obj.files) == 0:
        raise ValueError("NPZ contains no arrays.")
    return npz_obj.files[0]


def load_array(npz_path: Path, key=None) -> Tuple[np.ndarray, str]:
    data = np.load(str(npz_path))
    use_key = infer_key(data, key)
    arr = data[use_key]
    return np.asarray(arr), use_key


def pick_component(arr: np.ndarray, component: Optional[int]) -> np.ndarray:
    """
    Accept shapes:
    - (N,H,W) -> return as is
    - (H,W,N) -> transpose to (N,H,W)
    - (N,C,H,W) or (N,H,W,C) -> select channel
    - (H,W,C,N) -> transpose to (N,H,W,C) then select channel
    """
    if arr.ndim == 3:
        if arr.shape[0] in (16, 61) and arr.shape[1] in (16, 61) and arr.shape[2] not in (16, 61):
            return np.transpose(arr, (2, 0, 1))
        return arr

    if arr.ndim != 4:
        raise ValueError(f"Expected ndim 3 or 4, got shape {arr.shape}")

    if arr.shape[0] in (16, 61) and arr.shape[1] in (16, 61) and arr.shape[2] in (1, 2, 3):
        arr = np.transpose(arr, (3, 0, 1, 2))

    if arr.shape[1] in (1, 2, 3):
        C = arr.shape[1]
        c = 0 if (component is None and C == 1) else component
        if c is None:
            raise ValueError(f"Array has {C} channels; please set component.")
        return arr[:, c, :, :]

    if arr.shape[-1] in (1, 2, 3):
        C = arr.shape[-1]
        c = 0 if (component is None and C == 1) else component
        if c is None:
            raise ValueError(f"Array has {C} channels; please set component.")
        return arr[:, :, :, c]

    raise ValueError(f"Cannot infer channel dimension from shape {arr.shape}")


def downsample_hw(arr: np.ndarray, target_h: int, target_w: int) -> np.ndarray:
    if arr.ndim != 3:
        raise ValueError(f"downsample expects (N,H,W), got {arr.shape}")
    if target_h is None or target_w is None:
        return arr
    if arr.shape[1] == target_h and arr.shape[2] == target_w:
        return arr

    h, w = arr.shape[1], arr.shape[2]
    step_h = int((h - 1) / (target_h - 1))
    step_w = int((w - 1) / (target_w - 1))
    if step_h <= 0 or step_w <= 0:
        raise ValueError(f"invalid downsample step: ({step_h}, {step_w}) for {arr.shape}")
    out = arr[:, ::step_h, ::step_w]
    if out.shape[1] != target_h or out.shape[2] != target_w:
        idx_h = np.linspace(0, h - 1, target_h).round().astype(int)
        idx_w = np.linspace(0, w - 1, target_w).round().astype(int)
        out = arr[:, idx_h][:, :, idx_w]
    return out


def load_arrays_from_paths(
    dataset_paths: Tuple[Path, ...],
    key: Optional[str],
    component: Optional[int],
    enable_downsample: bool = False,
    target_h: Optional[int] = None,
    target_w: Optional[int] = None,
) -> Tuple[np.ndarray, str, Dict[str, str], Tuple[int, ...]]:
    arrays = []
    counts = []
    key_used_global = None
    key_used_per_file: Dict[str, str] = {}
    for p in dataset_paths:
        arr_raw, key_used = load_array(p, key)
        arr = pick_component(arr_raw, component)
        if enable_downsample:
            arr = downsample_hw(arr, int(target_h), int(target_w))
        arr = arr.astype(np.float32, copy=False)
        if key_used_global is None:
            key_used_global = key_used
        key_used_per_file[str(p)] = key_used
        arrays.append(arr)
        counts.append(arr.shape[0])
    hw = arrays[0].shape[1:]
    for a in arrays:
        if a.shape[1:] != hw:
            raise ValueError(f"shape mismatch across datasets: {a.shape} vs expected (*,{hw[0]},{hw[1]})")
    merged = np.concatenate(arrays, axis=0)
    return merged, str(key_used_global), key_used_per_file, tuple(counts)


def build_plane_cache(h: int, w: int) -> Tuple[np.ndarray, np.ndarray]:
    xs = np.linspace(-1.0, 1.0, int(w))
    ys = np.linspace(-1.0, 1.0, int(h))
    grid_x, grid_y = np.meshgrid(xs, ys, indexing="xy")
    A = np.column_stack([grid_x.ravel(), grid_y.ravel(), np.ones(h * w)])
    pinv = np.linalg.pinv(A)
    return A, pinv


def compute_metrics(
    arr: np.ndarray,
    metrics: List[str],
    chunk_size: int,
    log10_metrics: List[str],
    log10_eps: float,
) -> Dict[str, np.ndarray]:
    N, H, W = arr.shape
    results: Dict[str, np.ndarray] = {m: np.empty(N, dtype=np.float32) for m in metrics}
    need_plane = "planar_ratio" in metrics
    A = None
    pinv = None
    if need_plane:
        A, pinv = build_plane_cache(H, W)
        A = A.astype(np.float64, copy=False)
        pinv = pinv.astype(np.float64, copy=False)

    for start in range(0, N, chunk_size):
        end = min(start + chunk_size, N)
        chunk = arr[start:end]
        flat = chunk.reshape(end - start, -1)

        if "range" in results:
            results["range"][start:end] = np.ptp(flat, axis=1)
        if "std" in results:
            results["std"][start:end] = np.std(flat, axis=1)

        if need_plane:
            var_u = np.var(flat, axis=1)
            coeffs = pinv @ flat.T
            plane = A @ coeffs
            var_plane = np.var(plane, axis=0)
            results["planar_ratio"][start:end] = (var_plane / (var_u + float(log10_eps))).astype(np.float32)

    for m in log10_metrics:
        if m in results:
            results[m] = np.log10(np.maximum(results[m], float(log10_eps)))

    return results


def summarize_values(values: np.ndarray) -> Dict[str, float]:
    vals = values[np.isfinite(values)]
    if vals.size == 0:
        return {"count": 0, "mean": np.nan, "std": np.nan, "median": np.nan, "q25": np.nan, "q75": np.nan}
    return {
        "count": int(vals.size),
        "mean": float(np.mean(vals)),
        "std": float(np.std(vals)),
        "median": float(np.median(vals)),
        "q25": float(np.quantile(vals, 0.25)),
        "q75": float(np.quantile(vals, 0.75)),
    }


def plot_metrics(
    metrics_by_key: Dict[str, Dict[str, np.ndarray]],
    keys: List[str],
    metrics: List[str],
    cfg: Dict[str, object],
    out_path: Path,
) -> None:
    matplotlib.rcParams.update(
        {
            "font.family": "Arial",
            "svg.fonttype": "none",
            "axes.unicode_minus": False,
            "figure.facecolor": "white",
        }
    )

    fig_w = float(cfg.get("figure_width_per_metric", 3.4)) * len(metrics)
    fig_h = float(cfg.get("figure_height", 3.2))
    fig, axes = plt.subplots(1, len(metrics), figsize=(fig_w, fig_h))
    if len(metrics) == 1:
        axes = [axes]

    labels_map = cfg.get("labels", {})
    colors_map = cfg.get("colors", {})
    jitter = bool(cfg.get("jitter", True))
    jitter_alpha = float(cfg.get("jitter_alpha", 0.25))
    jitter_scale = float(cfg.get("jitter_scale", 0.08))
    jitter_size = float(cfg.get("jitter_size", 6))
    show_fliers = bool(cfg.get("box_showfliers", False))
    rng = np.random.default_rng(int(cfg.get("random_seed", 0)))

    metric_title = {
        "range": "log10(range(u))" if "range" in cfg.get("log10_metrics", []) else "range(u)",
        "std": "log10(std(u))" if "std" in cfg.get("log10_metrics", []) else "std(u)",
        "planar_ratio": "r = Var(plane) / Var(u)",
    }

    for ax, metric in zip(axes, metrics):
        data_groups = [metrics_by_key[k][metric] for k in keys]
        label_groups = [labels_map.get(k, k) for k in keys]
        colors = [colors_map.get(k, "#999999") for k in keys]

        bp = ax.boxplot(
            data_groups,
            labels=label_groups,
            patch_artist=True,
            showfliers=show_fliers,
            medianprops={"color": "black"},
        )
        for patch, color in zip(bp["boxes"], colors):
            patch.set_facecolor(color)
            patch.set_alpha(0.6)

        if jitter:
            for i, values in enumerate(data_groups, start=1):
                x = i + rng.uniform(-jitter_scale, jitter_scale, size=len(values))
                ax.scatter(x, values, s=jitter_size, alpha=jitter_alpha, color=colors[i - 1], edgecolors="none")

        ax.set_title(metric_title.get(metric, metric))
        ax.grid(axis="y", alpha=0.2)

    text = str(cfg.get("model_metrics_text") or "").strip()
    if text:
        fig.text(
            0.99,
            0.98,
            text,
            ha="right",
            va="top",
            fontsize=9,
            bbox=dict(facecolor="white", edgecolor="#cccccc", boxstyle="round,pad=0.3"),
        )

    fig.tight_layout()
    fig.savefig(str(out_path), dpi=int(cfg.get("dpi", 300)))
    plt.close(fig)


def main():
    cfg = dict(CONFIG)
    out_dir = Path(str(cfg.get("out_dir", "results/dist_check")))
    out_dir.mkdir(parents=True, exist_ok=True)

    dataset_list = cfg.get("dataset_npz_paths", [])
    if isinstance(dataset_list, (list, tuple)) and len(dataset_list) > 0:
        dataset_paths = tuple(Path(str(p)) for p in dataset_list)
    else:
        dataset_paths = (Path(str(cfg["dataset_npz_path"])),)

    keys = cfg.get("array_keys", [])
    if not isinstance(keys, (list, tuple)) or len(keys) == 0:
        keys = [cfg.get("array_key", None)]
    keys = [k for k in keys if k]
    if not keys:
        raise ValueError("array_key or array_keys must be provided.")

    enable_downsample = bool(cfg.get("enable_downsample", False))
    target_h = int(cfg.get("target_height", 16))
    target_w = int(cfg.get("target_width", 16))
    max_samples = int(cfg.get("max_samples", 0) or 0)
    rng = np.random.default_rng(int(cfg.get("random_seed", 0)))

    metrics = list(cfg.get("metrics", ["range", "std", "planar_ratio"]))
    log10_metrics = list(cfg.get("log10_metrics", []))
    log10_eps = float(cfg.get("log10_eps", 1e-12))
    chunk_size = int(cfg.get("chunk_size", 4096))

    metrics_by_key: Dict[str, Dict[str, np.ndarray]] = {}
    summary_rows = []

    for key in keys:
        arr, key_used, key_used_per_file, _ = load_arrays_from_paths(
            dataset_paths,
            key,
            cfg.get("component", None),
            enable_downsample=enable_downsample,
            target_h=target_h,
            target_w=target_w,
        )

        if max_samples and arr.shape[0] > max_samples:
            idx = rng.choice(arr.shape[0], size=max_samples, replace=False)
            arr = arr[idx]

        stats = compute_metrics(
            arr,
            metrics=metrics,
            chunk_size=chunk_size,
            log10_metrics=log10_metrics,
            log10_eps=log10_eps,
        )

        metrics_by_key[key] = stats

        for metric_name, values in stats.items():
            summary = summarize_values(values)
            summary_rows.append(
                {
                    "key": key_used,
                    "metric": metric_name,
                    "count": summary["count"],
                    "mean": summary["mean"],
                    "std": summary["std"],
                    "median": summary["median"],
                    "q25": summary["q25"],
                    "q75": summary["q75"],
                    "dataset_npz_paths": ";".join(str(p) for p in dataset_paths),
                    "key_used_per_file": json.dumps(key_used_per_file),
                }
            )

    out_prefix = str(cfg.get("out_prefix", "distcheck_stats"))
    out_png = out_dir / f"{out_prefix}.png"
    plot_metrics(metrics_by_key, keys, metrics, cfg, out_png)

    if bool(cfg.get("save_svg", False)):
        out_svg = out_dir / f"{out_prefix}.svg"
        plot_metrics(metrics_by_key, keys, metrics, cfg, out_svg)

    if summary_rows:
        out_csv = out_dir / f"{out_prefix}_summary.csv"
        header = ["key", "metric", "count", "mean", "std", "median", "q25", "q75", "dataset_npz_paths", "key_used_per_file"]
        lines = [",".join(header)]
        for row in summary_rows:
            lines.append(",".join(str(row[h]) for h in header))
        out_csv.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
