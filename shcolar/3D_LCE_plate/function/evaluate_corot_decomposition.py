#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
共回转分解可视化脚本（独立版）

功能：
1) 加载 XY 前向模型（预测 abs_x/abs_y）
2) 加载 Z 前向模型（通常预测 corot_z，并可用 rigid_z_gt 复原 abs_z_pred）
3) 在验证集上推理若干样本
4) 对 target_abs_xyz / pred_abs_xyz 做 Kabsch best-fit 分解，输出：
   - z_corot (target/pred/error)
   - z_pose(best-fit) (target/pred/error) [可选]
   - z_abs (target/pred/error)

输出：
- 每个样本一个子目录：val_XXXXXX/
  - val_XXXXXX_corot_panel.svg  (z_corot + 分解行)
  - val_XXXXXX_abs_panel.svg    (z_abs + 3D surface)
  - abs_xyz_target_pred.npz (可选：保存 target/pred 以便复现)

运行：
  python function/evaluate_corot_decomposition.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import inspect

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# 添加项目根目录
current_dir = Path(__file__).parent
project_root = current_dir.parent
sys.path.insert(0, str(project_root))

try:
    # repo layout: shcolar/3D_LCE_plate/inverse_design/framework/plot_corot_decomposition_figure.py
    from inverse_design.framework.plot_corot_decomposition_figure import (
        plot_corot_abs_reference_figures,
        PLOT_CONFIG as COROT_PLOT_DEFAULT_CFG,
    )
except Exception:
    # legacy layout compatibility (e.g., Desktop/inverse_design/framework/...)
    from framework.plot_corot_decomposition_figure import (
        plot_corot_abs_reference_figures,
        PLOT_CONFIG as COROT_PLOT_DEFAULT_CFG,
    )

# Help debug plot inconsistencies: print which plot module is actually used.
try:
    _plot_src = inspect.getsourcefile(plot_corot_abs_reference_figures)
    print(f"[evaluate_corot_decomposition] plot func = {plot_corot_abs_reference_figures.__module__} ({_plot_src})")
except Exception:
    pass

# 复用 evaluate_forward_scatter.py 的“数据加载/切分/推理/BC”口径，避免重复实现导致口径不一致
from function.evaluate_forward_scatter import (
    load_model_and_config,
    load_validation_data,
    inference_on_validation,
    enforce_diagonal_2point_bc_xy,
    enforce_diagonal_2point_bc_z,
)


DECOMP_CONFIG: Dict[str, object] = {
    # -------------------- 模型配置 --------------------
    "xy_model": {
        "checkpoint_path": r"E:\results\checkpoints\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1227\best_model.pth",
        "config_path": r"E:\results\checkpoints\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1227\config.json",
    },
    "z_model": {
        "checkpoint_path": r"E:\results\checkpoints\1145.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0104\best_model.pth",
        "config_path": r"E:\results\checkpoints\1145.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0104\config.json",
    },

    # -------------------- 数据配置 --------------------
    "data_paths": [
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp1_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp2_materials_corot&abs.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp3_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp4_materials_corot&abs.npz",
    ],
    "train_ratio": 0.9,
    "val_ratio": 0.1,
    "random_seed": 42,
    "val_indices_path": None,
    "prefer_config_split": True,
    "enable_outlier_filter": True,
    "outlier_threshold": 3.0,

    # -------------------- 推理/评估配置 --------------------
    "device": "cuda",
    "batch_size": 256,

    # 需要从 NPZ 加载的 target abs 位移键
    "abs_x_key": "disp_abs_x",
    "abs_y_key": "disp_abs_y",
    "abs_z_keys": ["disp_abs_z", "disp_abs_z_16x16"],
    "rigid_z_keys": ["disp_rigid_z", "disp_rigid_z_16x16"],  # optional

    # 若 z 模型输出 corot_z，则复原 abs_z_pred=corot_z_pred + rigid_z_gt（若无 rigid_z 则用 abs_z_gt - corot_z_gt）
    "z_abs_compare": True,
    "z_enforce_bc": True,
    "z_bc_type": "diagonal_2point",
    "xy_enforce_bc": True,
    "xy_bc_type": "diagonal_2point",

    # -------------------- 选取哪些验证样本出图 --------------------
    # 这是验证集数组中的索引（不是全数据集全局索引）
    "sample_indices": None,  # e.g. [0, 3, 12]
    "num_samples": 5,
    "sample_seed": 0,

    # -------------------- 输出 --------------------
    "output_dir": r"E:\results\corot_decomposition_demo",
    "save_npz": True,

    # plot_corot_decomposition_figure.py 配置覆盖
    "plot_cfg_overrides": {
        "figure_format": "svg",
        # Prefer Arial for paper figures; keep a CJK fallback in case you switch to Chinese titles.
        "font_family": ["Arial", "Microsoft YaHei", "DejaVu Sans"],
        "save_pose_z": True,
        "size_xy": (1.0, 1.0),  # 建议写板的实际尺寸（单位与位移一致）
        "error_quantile": 0.99,
        # Annotated plots (titles + colorbar ticks). If you want "only plots, no text", set these to False.
        "center_title_corot": "Corotational displacement",
        "center_title_3d": "Absolute displacement (3D)",
        "show_titles": True,
        "show_suptitle": True,
        "show_center_text": True,
        "show_colorbar_ticks": True,
        # Axis tick marks on the heatmaps (and their labels).
        "show_ticks": True,
        "tick_values": [0, 5, 10, 15],
        "show_3d_axis": False,
    },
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


def _pick_extra(extras_val: Dict[str, np.ndarray], keys: List[str]) -> Optional[np.ndarray]:
    for k in keys:
        if k in extras_val:
            return np.asarray(extras_val[k], dtype=np.float32)
    return None


def run(cfg: Dict[str, object]) -> Path:
    output_dir = Path(str(cfg["output_dir"]))
    output_dir.mkdir(parents=True, exist_ok=True)

    device = str(cfg.get("device", "cuda"))
    if device == "cuda" and not torch.cuda.is_available():
        device = "cpu"
        print("  [warn] CUDA not available -> cpu")

    xy_model = dict(cfg.get("xy_model", {}))
    z_model = dict(cfg.get("z_model", {}))
    if not xy_model or not z_model:
        raise ValueError("DECOMP_CONFIG requires both xy_model and z_model")

    print("=" * 60)
    print("[1] Load models")
    print("=" * 60)
    xy_wrapper, xy_config = load_model_and_config(str(xy_model["checkpoint_path"]), str(xy_model["config_path"]), device)
    z_wrapper, z_config = load_model_and_config(str(z_model["checkpoint_path"]), str(z_model["config_path"]), device)

    print("\n" + "=" * 60)
    print("[2] Load validation set (use Z split)")
    print("=" * 60)

    extra_keys = [str(cfg.get("abs_x_key", "disp_abs_x")), str(cfg.get("abs_y_key", "disp_abs_y"))]
    extra_keys.extend([str(k) for k in list(cfg.get("abs_z_keys", []))])
    # de-dup
    seen = set()
    extra_keys = [k for k in extra_keys if not (k in seen or seen.add(k))]

    X_val, Y_val, disp_keys_z, extras_val = load_validation_data(
        z_config,
        cfg,  # eval_config
        extra_disp_keys=extra_keys,
        optional_extra_disp_keys=[str(k) for k in list(cfg.get("rigid_z_keys", []))],
    )

    abs_x_key = str(cfg.get("abs_x_key", "disp_abs_x"))
    abs_y_key = str(cfg.get("abs_y_key", "disp_abs_y"))
    abs_x = _pick_extra(extras_val, [abs_x_key, f"{abs_x_key}_16x16"])
    abs_y = _pick_extra(extras_val, [abs_y_key, f"{abs_y_key}_16x16"])
    if abs_x is None or abs_y is None:
        raise KeyError(f"missing abs_x/abs_y extras: {abs_x_key!r}, {abs_y_key!r}")

    abs_z = _pick_extra(extras_val, [str(k) for k in list(cfg.get("abs_z_keys", []))])
    if abs_z is None:
        raise KeyError("missing abs_z extras; set DECOMP_CONFIG['abs_z_keys']")

    # Determine whether z model output is corot_z
    disp_keys_cfg = list(z_config.get("displacement_keys", []))
    is_z_corot_model = (len(disp_keys_cfg) == 1) and ("corot_z" in str(disp_keys_cfg[0]).lower())
    target_corot_z = None
    if is_z_corot_model:
        target_corot_z = np.asarray(Y_val, dtype=np.float32)
        if target_corot_z.ndim == 4:
            target_corot_z = target_corot_z[:, 0]

    print("\n" + "=" * 60)
    print("[3] Inference")
    print("=" * 60)
    batch_size = int(cfg.get("batch_size", 256))
    pred_xy_raw = inference_on_validation(xy_wrapper, X_val, batch_size=batch_size, return_deformed=True)
    pred_xy_disp = _to_displacement_space(xy_wrapper, pred_xy_raw)
    if bool(cfg.get("xy_enforce_bc", False)) and pred_xy_disp.ndim == 4 and pred_xy_disp.shape[1] >= 2:
        if str(cfg.get("xy_bc_type", "diagonal_2point")).strip().lower() == "diagonal_2point":
            pred_xy_disp[:, :2] = enforce_diagonal_2point_bc_xy(pred_xy_disp[:, :2], copy=False)

    pred_abs_x = pred_xy_disp[:, 0]
    pred_abs_y = pred_xy_disp[:, 1]

    pred_z_raw = inference_on_validation(z_wrapper, X_val, batch_size=batch_size, return_deformed=True)
    pred_z_disp = _to_displacement_space(z_wrapper, pred_z_raw)
    if pred_z_disp.ndim == 4:
        pred_z_disp = pred_z_disp[:, 0]
    pred_corot_or_abs_z = np.asarray(pred_z_disp, dtype=np.float32)

    pred_abs_z = pred_corot_or_abs_z.copy()
    if bool(cfg.get("z_abs_compare", True)) and is_z_corot_model and (target_corot_z is not None):
        rigid = _pick_extra(extras_val, [str(k) for k in list(cfg.get("rigid_z_keys", []))])
        if rigid is None:
            rigid = abs_z - target_corot_z
        pred_abs_z = pred_corot_or_abs_z + np.asarray(rigid, dtype=np.float32)
        if bool(cfg.get("z_enforce_bc", False)) and str(cfg.get("z_bc_type", "diagonal_2point")).strip().lower() == "diagonal_2point":
            pred_abs_z = enforce_diagonal_2point_bc_z(pred_abs_z, copy=False)

    n_val = int(X_val.shape[0])
    sample_indices = cfg.get("sample_indices", None)
    if sample_indices is None:
        k = int(cfg.get("num_samples", 3))
        rng = np.random.default_rng(int(cfg.get("sample_seed", 0)))
        sample_indices = rng.choice(np.arange(n_val), size=min(k, n_val), replace=False).tolist()
    else:
        sample_indices = [int(x) for x in sample_indices]
        sample_indices = [i for i in sample_indices if 0 <= i < n_val]

    plot_cfg = dict(COROT_PLOT_DEFAULT_CFG)
    plot_cfg.update(dict(cfg.get("plot_cfg_overrides", {})))

    print("\n" + "=" * 60)
    print("[4] Plot decomposition figures")
    print("=" * 60)
    for vi in sample_indices:
        sample_dir = output_dir / f"val_{vi:06d}"
        sample_dir.mkdir(parents=True, exist_ok=True)
        tgt_abs_xyz = np.stack([abs_x[vi], abs_y[vi], abs_z[vi]], axis=0)
        pr_abs_xyz = np.stack([pred_abs_x[vi], pred_abs_y[vi], pred_abs_z[vi]], axis=0)

        if bool(cfg.get("save_npz", True)):
            np.savez_compressed(
                sample_dir / "abs_xyz_target_pred.npz",
                target_abs_xyz=tgt_abs_xyz.astype(np.float32),
                pred_abs_xyz=pr_abs_xyz.astype(np.float32),
                val_index=np.array(int(vi)),
            )

        paths = plot_corot_abs_reference_figures(
            target_abs_xyz=tgt_abs_xyz,
            pred_abs_xyz=pr_abs_xyz,
            out_dir=sample_dir,
            file_prefix=f"val_{vi:06d}",
            cfg=plot_cfg,
        )
        print(f"  [OK] val_index={vi} -> {', '.join([p.name for p in paths.values()])}")

    print(f"\n[Done] output_dir: {output_dir}")
    return output_dir


def main() -> None:
    run(DECOMP_CONFIG)


if __name__ == "__main__":
    main()
