#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Paper cases inverse runner (GDA top-1 only).

How to configure paths:
1) Edit MODEL_PATHS below (recommended).
2) You only need to set run directories for XY and Z forward models.
   This script auto-resolves:
   - <run_dir>/best_model.pth
   - <run_dir>/config.json
3) Optional environment variables can still override any path.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict

from run_demo_xyz import RUN_XYZ_CONFIG, run


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS_ROOT = PROJECT_ROOT / "results"


# ---------------------------------------------------------------------------
# Single dictionary entry-point for all model/data paths.
# You can leave *_ckpt / *_config empty and only set *_run_dir.
# ---------------------------------------------------------------------------
MODEL_PATHS: Dict[str, str] = {
    # Forward XY model run directory (contains best_model.pth and config.json)
    "forward_xy_run_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\model_results\xy\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1228",
    # Forward Z model run directory (contains best_model.pth and config.json)
    "forward_z_run_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\model_results\z\1188.-3in-uz-3channel_amp-amp_shape_z-unet16_z_light-1e3-wd10e3-bc0-bs512-s42-1217",
    # Inverse parent dir or ensemble dir (both supported)
    "inverse_ensemble_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\model_results\inverse_model",
    # Target NPZ and output dir
    "dataset_npz_path": str(RESULTS_ROOT / "inverse_data" / "paper_inverse_targets_16x16.npz"),
    "output_dir": r"D:\Academy\shcolar\3D_LCE_plate\results\fig\inverse_test",

    # Optional explicit paths (leave empty to auto-derive from run dirs above)
    "forward_xy_ckpt": "",
    "forward_xy_config": "",
    "forward_z_ckpt": "",
    "forward_z_config": "",
}

# Runtime options (edit here)
# - device: "cpu" | "cuda" | "auto"
#   If your PyTorch does not support your GPU architecture, use "cpu".
RUN_OPTIONS: Dict[str, str] = {
    "device": "cuda",
}


ENV_TO_KEY: Dict[str, str] = {
    "LCE_FWD_XY_RUN_DIR": "forward_xy_run_dir",
    "LCE_FWD_Z_RUN_DIR": "forward_z_run_dir",
    "LCE_FWD_XY_CKPT": "forward_xy_ckpt",
    "LCE_FWD_XY_CONFIG": "forward_xy_config",
    "LCE_FWD_Z_CKPT": "forward_z_ckpt",
    "LCE_FWD_Z_CONFIG": "forward_z_config",
    "LCE_INV_ENSEMBLE_DIR": "inverse_ensemble_dir",
    "LCE_INVERSE_TARGET_NPZ": "dataset_npz_path",
    "LCE_INVERSE_OUT_DIR": "output_dir",
}


def _assert_exists(path_str: str, name: str) -> None:
    p = Path(path_str)
    if not p.exists():
        raise FileNotFoundError(f"[{name}] path not found: {p}")


def _apply_env_overrides(paths: Dict[str, str]) -> Dict[str, str]:
    out = dict(paths)
    for env_key, cfg_key in ENV_TO_KEY.items():
        env_val = os.environ.get(env_key, "").strip()
        if env_val:
            out[cfg_key] = str(Path(env_val))
    return out


def _resolve_model_paths(path_cfg: Dict[str, str]) -> Dict[str, str]:
    out = _apply_env_overrides(path_cfg)

    xy_run_dir = Path(out.get("forward_xy_run_dir", "").strip()) if out.get("forward_xy_run_dir") else None
    z_run_dir = Path(out.get("forward_z_run_dir", "").strip()) if out.get("forward_z_run_dir") else None

    if not out.get("forward_xy_ckpt", "").strip():
        if xy_run_dir is None:
            raise ValueError("forward_xy_run_dir is empty and forward_xy_ckpt is not provided.")
        out["forward_xy_ckpt"] = str(xy_run_dir / "best_model.pth")
    if not out.get("forward_xy_config", "").strip():
        if xy_run_dir is None:
            raise ValueError("forward_xy_run_dir is empty and forward_xy_config is not provided.")
        out["forward_xy_config"] = str(xy_run_dir / "config.json")

    if not out.get("forward_z_ckpt", "").strip():
        if z_run_dir is None:
            raise ValueError("forward_z_run_dir is empty and forward_z_ckpt is not provided.")
        out["forward_z_ckpt"] = str(z_run_dir / "best_model.pth")
    if not out.get("forward_z_config", "").strip():
        if z_run_dir is None:
            raise ValueError("forward_z_run_dir is empty and forward_z_config is not provided.")
        out["forward_z_config"] = str(z_run_dir / "config.json")

    # Allow providing inverse parent dir; auto-resolve to actual ensemble dir.
    inv_dir = Path(out.get("inverse_ensemble_dir", "").strip()) if out.get("inverse_ensemble_dir") else None
    if inv_dir is not None and inv_dir.exists():
        if inv_dir.name == "inverse_model":
            candidate = inv_dir / "ensemble_16x16_3channels"
            if candidate.exists():
                out["inverse_ensemble_dir"] = str(candidate)
        elif not (inv_dir / "metadata.json").exists():
            candidates = sorted([p for p in inv_dir.glob("ensemble_*") if p.is_dir()])
            if len(candidates) == 1:
                out["inverse_ensemble_dir"] = str(candidates[0])

    return out


def build_config() -> dict:
    cfg = dict(RUN_XYZ_CONFIG)
    resolved_paths = _resolve_model_paths(MODEL_PATHS)

    # Paths (from this file only)
    cfg["forward_xy_ckpt"] = resolved_paths["forward_xy_ckpt"]
    cfg["forward_xy_config"] = resolved_paths["forward_xy_config"]
    cfg["forward_z_ckpt"] = resolved_paths["forward_z_ckpt"]
    cfg["forward_z_config"] = resolved_paths["forward_z_config"]
    cfg["inverse_ensemble_dir"] = resolved_paths["inverse_ensemble_dir"]
    cfg["dataset_npz_path"] = resolved_paths["dataset_npz_path"]
    cfg["output_dir"] = resolved_paths["output_dir"]

    # Runtime device override
    dev = str(RUN_OPTIONS.get("device", "auto")).strip().lower()
    if dev in ("cpu", "cuda"):
        cfg["device"] = dev
    else:
        cfg["device"] = None

    # Target dataset keys
    cfg["abs_x_keys"] = ["disp_abs_x_16x16", "disp_abs_x"]
    cfg["abs_y_keys"] = ["disp_abs_y_16x16", "disp_abs_y"]
    cfg["abs_z_keys"] = ["disp_abs_z_16x16", "disp_abs_z"]
    cfg["corot_z_keys"] = ["disp_corot_z_16x16", "disp_corot_z"]
    cfg["rigid_z_keys"] = ["disp_rigid_z_16x16", "disp_rigid_z"]
    cfg["material_keys"] = ["materials", "inBinary"]
    cfg["corot_rigid_source"] = "auto"
    # Keep inverse input consistent with model training (Z + corot XY).
    cfg["inverse_displacement_keys"] = ["disp_abs_z", "disp_corot_x", "disp_corot_y"]

    # Sample selection:
    # - eval_indices: select by local sample_index in current NPZ
    # - eval_npz_ids: select by raw NPZ ids stored in dataset["indices"]
    # Set only one of them. Examples:
    #   cfg["eval_indices"] = [2, 1, 11]
    #   cfg["eval_npz_ids"] = [120446, 150063, 8957]
    cfg["eval_indices"] = [2, 1, 11]
    cfg["eval_npz_ids"] = None
    cfg["n_samples"] = 10**9
    cfg["random_seed"] = 46

    # Strategy: GDA top-1 only
    cfg["topk_candidates"] = 1
    cfg["refine_strategy"] = "grad+discrete"
    cfg["select_best_by"] = "unscaled"

    # No strategy comparison / no ablation plots
    cfg["compare_strategies"] = False
    cfg["run_mode"] = "topk_gd_only"
    cfg["auto_plot_results"] = False
    cfg["ablation_plots_enabled"] = False

    # 3D surface style: align with analyze_reachable_shapes.py aesthetics.
    cfg["save_3d_surfaces"] = True
    # Must match forward model physical coordinates to avoid distorted-looking surfaces.
    cfg["physical_size_xy"] = (45.0, 45.0)
    cfg["surface_render_mode"] = "pred_only"
    cfg["surface_cmap"] = "RdBu_r"
    cfg["surface_clip_percentile"] = 99.5
    cfg["surface_view"] = (35.0, 45.0)
    cfg["surface_single_figsize"] = (4.6, 3.4)
    cfg["surface_compare_figsize"] = (9.2, 3.4)
    cfg["surface_show_axes"] = False
    cfg["surface_show_titles"] = False
    cfg["surface_show_suptitle"] = False
    cfg["surface_use_xy_deformation"] = False
    cfg["surface_transparent"] = True
    cfg["surface_add_colorbar"] = False
    cfg["surface_mesh_linewidth"] = 0.0
    cfg["surface_dpi"] = 300
    cfg["save_surface_overlay_compare"] = True
    cfg["surface_overlay_figsize"] = (4.8, 3.6)
    cfg["surface_overlay_target_color"] = "#1f77b4"
    cfg["surface_overlay_pred_color"] = "#d62728"
    cfg["surface_overlay_target_linestyle"] = "-"
    cfg["surface_overlay_pred_linestyle"] = "--"
    cfg["surface_overlay_linewidth"] = 0.9
    cfg["surface_overlay_show_legend"] = True
    cfg["surface_overlay_show_r2"] = True
    cfg["surface_overlay_transparent"] = True
    cfg["surface_overlay_dpi"] = 300
    cfg["surface_overlay_lock_scale_to_pred"] = True

    # Optional export-only filter (does not affect optimization):
    # examples: [2,1,11] or "2,1,11" or "2,5,8-10"
    cfg["export_indices"] = [2, 1, 11]

    return cfg


def main() -> None:
    cfg = build_config()

    # Fail fast on required paths
    _assert_exists(cfg["forward_xy_ckpt"], "forward_xy_ckpt")
    _assert_exists(cfg["forward_xy_config"], "forward_xy_config")
    _assert_exists(cfg["forward_z_ckpt"], "forward_z_ckpt")
    _assert_exists(cfg["forward_z_config"], "forward_z_config")
    _assert_exists(cfg["inverse_ensemble_dir"], "inverse_ensemble_dir")
    _assert_exists(cfg["dataset_npz_path"], "dataset_npz_path")

    print("[Resolved Paths]")
    print(f"  forward_xy_ckpt: {cfg['forward_xy_ckpt']}")
    print(f"  forward_xy_config: {cfg['forward_xy_config']}")
    print(f"  forward_z_ckpt: {cfg['forward_z_ckpt']}")
    print(f"  forward_z_config: {cfg['forward_z_config']}")
    print(f"  inverse_ensemble_dir: {cfg['inverse_ensemble_dir']}")
    print(f"  dataset_npz_path: {cfg['dataset_npz_path']}")
    print(f"  output_dir: {cfg['output_dir']}")

    out_dir = run(cfg)
    print(f"[OK] finished, outputs in: {out_dir}")


if __name__ == "__main__":
    main()
