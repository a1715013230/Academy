#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Deep Ensemble robust prediction + uncertainty quantification + conservative fusion (16x16 inverse diffusion).

This script is intentionally configuration-driven (Python dict), not CLI-driven.
It is intended to generate paper-ready evidence that:
  - Deep Ensemble reduces seed sensitivity and improves robustness of inverse predictions;
  - Pixelwise epistemic uncertainty can be quantified via model disagreement (variance);
  - A conservative fusion rule can refine the ensemble mean prediction without aggressive flips.

Key design choices (to keep the story defensible):
  1) Uncertainty and fusion are computed from *actual sampling* results (not teacher-forced logits).
  2) Per-model probabilities are estimated via Monte Carlo sampling (multiple samples per model).
  3) A conservative "confident-vote flip" rule only flips when the opposite side has a clear
     advantage and enough models are uncertain.

Outputs (under CONFIG["output_dir"]):
  - summary.json
  - per_sample_metrics.csv
  - exported_materials.csv
  - aggregate_metrics.json
  - visualizations/sample_XXXX.png (selected samples)
  - material_svgs/sample_XXXXXX/target_layer0.svg
  - material_svgs/sample_XXXXXX/target_layer1.svg
  - material_svgs/sample_XXXXXX/pred_layer0.svg
  - material_svgs/sample_XXXXXX/pred_layer1.svg
  - arrays/ (optional saved numpy arrays for selected samples)
"""

from __future__ import annotations

import csv
import json
import math
import random
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib as mpl
import numpy as np
import torch
import torch.nn.functional as F

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.patches import Rectangle

from data_loader_temporal_16x16 import LceDatasetTemporal16x16
from single_layer_diffusion_temporal_dual_channel import build_temporal_model


CONFIG: Dict = {
    # Required: ensemble dir with model_*/best_model.pth + config.json
    "ensemble_dir": r"E:\results\inverse_design\ensemble_16x16",
    # Required: inverse dataset (NPZ) used by LceDatasetTemporal16x16
    "data_path": r"E:\data\inverse_design\lce_plate_15x15_16x16_tempall_abs&corot_chunks\dataset_manifest.json",
    # Optional: choose displacement keys explicitly, otherwise dataset auto-detects.
    # Examples:
    #   - XY: ["disp_abs_x", "disp_abs_y"]
    #   - Z-only: ["disp_corot_z_16x16"]
    #   - 3-channel inverse: ["disp_abs_z", "disp_corot_x", "disp_corot_y"]
    "displacement_keys": ["disp_abs_z", "disp_corot_x", "disp_corot_y"],

    # Evaluation split (deterministic)
    "enable_split": True,
    "val_ratio": 0.1,
    "split_seed": 42,
    # If enable_split=False, samples are taken from the full dataset.

    # Which samples to visualize (indices in the selected eval set)
    "num_visualize": 0,
    "visualize_seed": 42,
    "save_panel_png": False,

    # Monte Carlo sampling per model (to estimate per-model probabilities)
    "mc_samples_per_model": 8,
    "sample_steps": 50,
    "temperature": 1.0,
    "threshold": 0.5,

    # Conservative fusion parameters (confident-vote flip)
    # Interpret per-model probability p(x)=P(material=1) at each pixel.
    "t_low": 0.35,
    "t_high": 0.65,
    "k_uncertain_ratio": 0.5,   # k_uncertain = ceil(M * ratio)
    "margin": 1,                # opposite side needs >= margin votes

    # Optional: condition corruption for robustness experiments (0 disables)
    "cond_noise_sigma": 0.0,
    "cond_dropout_p": 0.0,

    # Output
    "output_dir": None,  # None -> ensemble_dir/robust_ensemble/<timestamp>
    "save_arrays": False,
    "export_material_svgs": True,
    "material_svg_subdir": "material_svgs",
    "material_svg_prediction": "refined",  # refined | base
    "material_svg_num_samples": 5,
    "material_svg_seed": 42,
    # Global dataset indices. Empty -> sample from eval_idx using material_svg_num_samples/material_svg_seed.
    "material_svg_sample_indices": [],
    "material_svg_include_target": True,
}


THEME: Dict[str, str] = {
    "active": "#744865",
    "passive": "#8FB79E",
    "grid": "#DDD8CF",
    "border": "#222222",
}


@dataclass(frozen=True)
class EnsembleOutputs:
    mean_prob: np.ndarray     # (2,15,15)
    var_prob: np.ndarray      # (2,15,15) variance across models of per-model mean prob
    base_pred: np.ndarray     # (2,15,15) binary from mean_prob >= threshold
    refined_pred: np.ndarray  # (2,15,15) after conservative fusion
    flip_mask: np.ndarray     # (2,15,15) bool mask where refined != base
    uncertain_count: np.ndarray  # (2,15,15) number of uncertain models


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False


def _safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _setup_rcparams() -> None:
    mpl.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
            "axes.unicode_minus": False,
        }
    )


def _material_cmap() -> ListedColormap:
    return ListedColormap([THEME["passive"], THEME["active"]], name="inverse_material")


def _save_material_svg(mat_layer: np.ndarray, out_path: Path) -> None:
    arr = (np.asarray(mat_layer, dtype=np.float32) > 0.5).astype(np.float32)
    h, w = arr.shape
    xe = np.arange(w + 1, dtype=np.float32)
    ye = np.arange(h + 1, dtype=np.float32)
    xg, yg = np.meshgrid(xe, ye)

    fig, ax = plt.subplots(figsize=(2.2, 2.2))
    ax.pcolormesh(
        xg,
        yg,
        arr,
        cmap=_material_cmap(),
        vmin=0.0,
        vmax=1.0,
        shading="flat",
        edgecolors=THEME["grid"],
        linewidth=0.55,
        antialiased=False,
    )
    ax.add_patch(
        Rectangle(
            (0.0, 0.0),
            float(w),
            float(h),
            fill=False,
            edgecolor=THEME["border"],
            linewidth=0.85,
            joinstyle="miter",
            zorder=5,
        )
    )
    ax.set_xlim(0.0, float(w))
    ax.set_ylim(float(h), 0.0)
    ax.set_aspect("equal")
    ax.set_axis_off()
    fig.subplots_adjust(left=0.0, right=1.0, bottom=0.0, top=1.0)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.02, transparent=True)
    plt.close(fig)


def _normalize_index_list(indices: object) -> List[int]:
    if indices is None:
        return []
    if isinstance(indices, str):
        out: List[int] = []
        for tok in indices.replace(";", ",").replace(" ", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            try:
                out.append(int(tok))
            except Exception:
                pass
        return out
    if isinstance(indices, (list, tuple, np.ndarray)):
        out = []
        for v in indices:
            try:
                out.append(int(v))
            except Exception:
                pass
        return out
    return []


def _choose_export_global_indices(eval_idx: np.ndarray, cfg: Dict) -> List[int]:
    explicit = _normalize_index_list(cfg.get("material_svg_sample_indices", []))
    eval_set = {int(v) for v in np.asarray(eval_idx, dtype=np.int64).tolist()}
    if explicit:
        return [idx for idx in explicit if idx in eval_set]

    k = int(cfg.get("material_svg_num_samples", 12))
    seed = int(cfg.get("material_svg_seed", 42))
    local_indices = _choose_visual_indices(len(eval_idx), k, seed)
    return [int(eval_idx[i]) for i in local_indices]


def _to_binary_target(design_15: np.ndarray) -> np.ndarray:
    """
    Dataset design uses layer1 encoding {0,2}. Convert both layers to {0,1}.
    Returns (2,15,15) float32 in {0,1}.
    """
    d = design_15.astype(np.float32, copy=True)
    d0 = (d[0] > 0).astype(np.float32)
    d1 = (d[1] > 0).astype(np.float32)
    return np.stack([d0, d1], axis=0)


def compute_acc_iou(pred: np.ndarray, target: np.ndarray) -> Dict[str, float]:
    """
    pred/target: (2,15,15) binary float arrays in {0,1}.
    """
    pred_b = pred.astype(bool)
    targ_b = target.astype(bool)
    acc = float(np.mean(pred_b == targ_b))

    def _iou(a: np.ndarray, b: np.ndarray) -> float:
        inter = float(np.logical_and(a, b).sum())
        union = float(np.logical_or(a, b).sum())
        return inter / (union + 1e-8)

    iou0 = _iou(pred_b[0], targ_b[0])
    iou1 = _iou(pred_b[1], targ_b[1])
    miou = float((iou0 + iou1) / 2.0)
    return {"acc": acc, "iou0": float(iou0), "iou1": float(iou1), "miou": miou}


def compute_material_diff_stats(pred: np.ndarray, target: np.ndarray) -> Dict[str, float]:
    pred_b = pred.astype(bool)
    targ_b = target.astype(bool)
    diff = np.logical_xor(pred_b, targ_b)

    layer0_count = int(diff[0].sum())
    layer1_count = int(diff[1].sum())
    total_count = int(diff.sum())
    layer_pixels = int(diff.shape[1] * diff.shape[2])
    total_pixels = int(diff.size)

    return {
        "mismatch_count_total": float(total_count),
        "mismatch_ratio_total": float(total_count / max(total_pixels, 1)),
        "mismatch_count_layer0": float(layer0_count),
        "mismatch_ratio_layer0": float(layer0_count / max(layer_pixels, 1)),
        "mismatch_count_layer1": float(layer1_count),
        "mismatch_ratio_layer1": float(layer1_count / max(layer_pixels, 1)),
        "active_pixels_pred_total": float(pred_b.sum()),
        "active_pixels_target_total": float(targ_b.sum()),
        "active_pixels_pred_layer0": float(pred_b[0].sum()),
        "active_pixels_target_layer0": float(targ_b[0].sum()),
        "active_pixels_pred_layer1": float(pred_b[1].sum()),
        "active_pixels_target_layer1": float(targ_b[1].sum()),
    }


def load_inverse_models(ensemble_dir: Path, device: torch.device) -> List[Tuple[int, torch.nn.Module, Dict]]:
    model_dirs = sorted(ensemble_dir.glob("model_*"))
    if not model_dirs:
        raise FileNotFoundError(f"No model_* directories found under: {ensemble_dir}")

    models: List[Tuple[int, torch.nn.Module, Dict]] = []
    for model_dir in model_dirs:
        ckpt_path = model_dir / "best_model.pth"
        cfg_path = model_dir / "config.json"
        if not ckpt_path.exists() or not cfg_path.exists():
            continue

        config = json.loads(cfg_path.read_text(encoding="utf-8"))
        n_frames = int(config.get("n_frames", 1))
        channels_per_frame = int(config.get("channels_per_frame", 2))
        base_channels = int(config.get("base_channels", 64))
        dropout = float(config.get("dropout", 0.1))
        timesteps = int(config.get("timesteps", 1000))
        threshold = float(config.get("threshold", 0.5))
        loss_type = str(config.get("loss_type", "bce"))

        model = build_temporal_model(
            loss_type=loss_type,
            objective="x0",
            base_channels=base_channels,
            dropout=dropout,
            timesteps=timesteps,
            threshold=threshold,
            n_frames=n_frames,
            channels_per_frame=channels_per_frame,
            output_channels=2,
        )

        try:
            ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
        except TypeError:
            ckpt = torch.load(ckpt_path, map_location=device)
        state_dict = ckpt.get("model_state_dict", ckpt)
        model.load_state_dict(state_dict)
        model.to(device)
        model.eval()

        try:
            model_id = int(model_dir.name.split("_", 1)[1])
        except Exception:
            model_id = len(models)

        models.append((model_id, model, config))

    if not models:
        raise FileNotFoundError(f"No valid models found under: {ensemble_dir}")
    return models


def split_indices(n: int, val_ratio: float, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    idx = np.arange(n, dtype=int)
    rng.shuffle(idx)
    n_val = int(round(n * val_ratio))
    n_val = max(1, min(n_val, n - 1)) if n > 1 else 1
    val_idx = idx[:n_val]
    train_idx = idx[n_val:]
    return train_idx, val_idx


def _corrupt_condition(x: torch.Tensor, noise_sigma: float, dropout_p: float) -> torch.Tensor:
    if noise_sigma <= 0.0 and dropout_p <= 0.0:
        return x
    y = x.clone().float()
    if noise_sigma > 0.0:
        y = y + torch.randn_like(y) * float(noise_sigma)
    if dropout_p > 0.0:
        keep = (torch.rand_like(y) >= float(dropout_p)).float()
        y = y * keep
    return y


@torch.no_grad()
def estimate_per_model_prob_15(
    model: torch.nn.Module,
    shape_temporal: torch.Tensor,   # (1,C,T,16,16)
    mc_samples: int,
    sample_steps: int,
    temperature: float,
    threshold: float,
    device: torch.device,
) -> np.ndarray:
    """
    Returns per-model probability estimate on 15x15 grid: (2,15,15) in [0,1].
    Uses MC sampling; each sample returns a binary mask.
    """
    shape_temporal = shape_temporal.to(device)
    cond = model.flatten_temporal_channels(shape_temporal)  # (1,C*T,16,16)
    acc = torch.zeros((2, 15, 15), device=device, dtype=torch.float32)

    for _ in range(int(mc_samples)):
        pred16 = model.sample(
            cond,
            num_steps=int(sample_steps),
            temperature=float(temperature),
            threshold=float(threshold),
            device=device,
        )  # (1,2,16,16) binary
        pred15 = F.adaptive_avg_pool2d(pred16, (15, 15))
        pred15 = (pred15 >= float(threshold)).float()  # keep binary
        acc += pred15.squeeze(0)

    prob = (acc / float(mc_samples)).clamp(0.0, 1.0)
    return prob.detach().cpu().numpy().astype(np.float32)


def conservative_fusion(
    per_model_prob: np.ndarray,  # (M,2,15,15)
    threshold: float,
    t_low: float,
    t_high: float,
    k_uncertain: int,
    margin: int,
) -> EnsembleOutputs:
    """
    Conservative "confident-vote flip" based on per-model probability maps.
    """
    M, C, H, W = per_model_prob.shape
    if C != 2 or (H, W) != (15, 15):
        raise ValueError(f"Expected (M,2,15,15), got {per_model_prob.shape}")

    mean_prob = per_model_prob.mean(axis=0)  # (2,15,15)
    var_prob = per_model_prob.var(axis=0)    # (2,15,15)
    base = (mean_prob >= threshold).astype(np.float32)

    conf_pos = (per_model_prob >= t_high).sum(axis=0)  # (2,15,15)
    conf_neg = (per_model_prob <= t_low).sum(axis=0)   # (2,15,15)
    uncertain = (M - conf_pos - conf_neg).astype(np.int32)

    flip = np.zeros((2, 15, 15), dtype=bool)
    # base==1, but confident negatives dominate
    cond1 = (base == 1.0) & (uncertain >= k_uncertain) & (conf_neg >= (conf_pos + margin))
    # base==0, but confident positives dominate
    cond2 = (base == 0.0) & (uncertain >= k_uncertain) & (conf_pos >= (conf_neg + margin))
    flip = cond1 | cond2

    refined = base.copy()
    refined[flip] = 1.0 - refined[flip]

    return EnsembleOutputs(
        mean_prob=mean_prob.astype(np.float32),
        var_prob=var_prob.astype(np.float32),
        base_pred=base.astype(np.float32),
        refined_pred=refined.astype(np.float32),
        flip_mask=flip,
        uncertain_count=uncertain,
    )


def _choose_visual_indices(n: int, k: int, seed: int) -> List[int]:
    if n <= 0 or k <= 0:
        return []
    k = min(k, n)
    rng = np.random.default_rng(seed)
    idx = np.arange(n, dtype=int)
    rng.shuffle(idx)
    return idx[:k].tolist()


def _save_sample_figure(
    out_path: Path,
    target_design: np.ndarray,        # (2,15,15) binary
    ens_out: EnsembleOutputs,
    sample_title: str,
) -> None:
    # Layout: 2 layers x (target, mean_prob, var, base, refined, flip)
    fig, axes = plt.subplots(2, 6, figsize=(18, 6))

    titles = ["target", "mean_prob", "var", "base", "refined", "flip"]
    for layer in range(2):
        maps = [
            target_design[layer],
            ens_out.mean_prob[layer],
            ens_out.var_prob[layer],
            ens_out.base_pred[layer],
            ens_out.refined_pred[layer],
            ens_out.flip_mask[layer].astype(np.float32),
        ]
        cmaps = ["gray", "viridis", "hot", "gray", "gray", "Reds"]
        vmins = [0, 0, 0, 0, 0, 0]
        vmaxs = [1, 1, float(max(ens_out.var_prob[layer].max(), 1e-6)), 1, 1, 1]

        for j in range(6):
            ax = axes[layer, j]
            im = ax.imshow(maps[j], cmap=cmaps[j], vmin=vmins[j], vmax=vmaxs[j], aspect="equal")
            ax.set_xticks([])
            ax.set_yticks([])
            if layer == 0:
                ax.set_title(titles[j])
            if j in (1, 2):
                plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

        axes[layer, 0].set_ylabel(f"layer{layer}")

    fig.suptitle(sample_title)
    plt.tight_layout()
    fig.savefig(out_path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def _export_material_svgs_for_sample(
    out_root: Path,
    global_index: int,
    pred_design: np.ndarray,
    target_design: Optional[np.ndarray],
    prediction_tag: str,
    include_target: bool,
) -> Dict[str, str]:
    sample_dir = out_root / f"sample_{int(global_index):06d}"
    sample_dir.mkdir(parents=True, exist_ok=True)

    pred_l0 = sample_dir / "pred_layer0.svg"
    pred_l1 = sample_dir / "pred_layer1.svg"
    _save_material_svg(pred_design[0], pred_l0)
    _save_material_svg(pred_design[1], pred_l1)

    row = {
        "global_index": str(int(global_index)),
        "prediction_tag": str(prediction_tag),
        "sample_dir": str(sample_dir),
        "pred_layer0_svg": str(pred_l0),
        "pred_layer1_svg": str(pred_l1),
    }

    if include_target and target_design is not None:
        tgt_l0 = sample_dir / "target_layer0.svg"
        tgt_l1 = sample_dir / "target_layer1.svg"
        _save_material_svg(target_design[0], tgt_l0)
        _save_material_svg(target_design[1], tgt_l1)
        row["target_layer0_svg"] = str(tgt_l0)
        row["target_layer1_svg"] = str(tgt_l1)

    return row


def run(config: Optional[Dict] = None) -> Path:
    cfg = dict(CONFIG)
    cfg.update(config or {})

    if not cfg.get("ensemble_dir"):
        raise ValueError("CONFIG['ensemble_dir'] is required")
    if not cfg.get("data_path"):
        raise ValueError("CONFIG['data_path'] is required")

    _setup_rcparams()
    set_seed(int(cfg.get("split_seed", 42)))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    script_dir = Path(__file__).resolve().parent
    ensemble_dir = Path(cfg["ensemble_dir"])
    output_dir_cfg = cfg.get("output_dir")
    if output_dir_cfg is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = ensemble_dir / "robust_ensemble" / ts
    else:
        out_dir = Path(output_dir_cfg)
    _safe_mkdir(out_dir)
    vis_dir = out_dir / "visualizations"
    if bool(cfg.get("save_panel_png", True)):
        _safe_mkdir(vis_dir)
    arrays_dir = out_dir / "arrays"
    if bool(cfg.get("save_arrays", False)):
        _safe_mkdir(arrays_dir)
    material_dir = out_dir / str(cfg.get("material_svg_subdir", "material_svgs"))
    if bool(cfg.get("export_material_svgs", True)):
        _safe_mkdir(material_dir)

    displacement_keys = cfg.get("displacement_keys")
    if isinstance(displacement_keys, str):
        displacement_keys = [k.strip() for k in displacement_keys.split(",") if k.strip()]
    if displacement_keys is not None and not isinstance(displacement_keys, list):
        raise ValueError("CONFIG['displacement_keys'] must be list[str], comma-separated str, or None")

    dataset = LceDatasetTemporal16x16(
        cfg["data_path"],
        frame_indices=[0],
        max_samples=None,
        enable_augmentation=False,
        augment_prob=0.0,
        displacement_keys=displacement_keys,
    )

    n_total = len(dataset)
    if n_total <= 0:
        raise RuntimeError("Dataset is empty")

    if bool(cfg.get("enable_split", True)):
        _, eval_idx = split_indices(n_total, float(cfg.get("val_ratio", 0.1)), int(cfg.get("split_seed", 42)))
        eval_idx = np.sort(eval_idx)
    else:
        eval_idx = np.arange(n_total, dtype=int)

    models = load_inverse_models(ensemble_dir, device)
    M = len(models)
    k_uncertain = int(math.ceil(M * float(cfg.get("k_uncertain_ratio", 0.5))))
    k_uncertain = max(0, min(k_uncertain, M))

    sample_steps = int(cfg.get("sample_steps", 50))
    temperature = float(cfg.get("temperature", 1.0))
    threshold = float(cfg.get("threshold", 0.5))
    mc_samples = int(cfg.get("mc_samples_per_model", 8))
    t_low = float(cfg.get("t_low", 0.35))
    t_high = float(cfg.get("t_high", 0.65))
    margin = int(cfg.get("margin", 1))
    cond_noise_sigma = float(cfg.get("cond_noise_sigma", 0.0))
    cond_dropout_p = float(cfg.get("cond_dropout_p", 0.0))

    vis_indices_local = _choose_visual_indices(len(eval_idx), int(cfg.get("num_visualize", 12)), int(cfg.get("visualize_seed", 42)))
    vis_indices = [int(eval_idx[i]) for i in vis_indices_local]
    export_global_indices = set(_choose_export_global_indices(eval_idx, cfg))
    export_prediction_tag = str(cfg.get("material_svg_prediction", "refined")).strip().lower()
    if export_prediction_tag not in ("refined", "base"):
        export_prediction_tag = "refined"
    include_target_svgs = bool(cfg.get("material_svg_include_target", False))

    per_sample_rows: List[Dict] = []
    exported_rows: List[Dict[str, str]] = []
    agg_base = []
    agg_ref = []
    agg_flip = []
    agg_var = []

    for local_i, global_i in enumerate(eval_idx.tolist()):
        sample = dataset[int(global_i)]
        shape = sample["shape"]  # (C,T,16,16)
        design_gt = sample["design"].numpy().astype(np.float32)  # (2,15,15)
        target = _to_binary_target(design_gt)

        shape_temporal = shape.unsqueeze(0).contiguous()  # (1,C,T,16,16)
        shape_temporal = _corrupt_condition(shape_temporal, cond_noise_sigma, cond_dropout_p)

        # Estimate per-model probabilities
        per_model_prob = []
        for _model_id, model, _cfg_model in models:
            prob15 = estimate_per_model_prob_15(
                model=model,
                shape_temporal=shape_temporal,
                mc_samples=mc_samples,
                sample_steps=sample_steps,
                temperature=temperature,
                threshold=threshold,
                device=device,
            )
            per_model_prob.append(prob15)
        per_model_prob = np.stack(per_model_prob, axis=0).astype(np.float32)  # (M,2,15,15)

        ens_out = conservative_fusion(
            per_model_prob=per_model_prob,
            threshold=threshold,
            t_low=t_low,
            t_high=t_high,
            k_uncertain=k_uncertain,
            margin=margin,
        )

        base_metrics = compute_acc_iou(ens_out.base_pred, target)
        ref_metrics = compute_acc_iou(ens_out.refined_pred, target)
        base_diff = compute_material_diff_stats(ens_out.base_pred, target)
        ref_diff = compute_material_diff_stats(ens_out.refined_pred, target)

        flip_ratio = float(ens_out.flip_mask.mean())
        mean_var = float(ens_out.var_prob.mean())
        max_var = float(ens_out.var_prob.max())

        row = {
            "global_index": int(global_i),
            "local_eval_index": int(local_i),
            "acc_base": base_metrics["acc"],
            "miou_base": base_metrics["miou"],
            "iou0_base": base_metrics["iou0"],
            "iou1_base": base_metrics["iou1"],
            "acc_refined": ref_metrics["acc"],
            "miou_refined": ref_metrics["miou"],
            "iou0_refined": ref_metrics["iou0"],
            "iou1_refined": ref_metrics["iou1"],
            "mismatch_ratio_base": base_diff["mismatch_ratio_total"],
            "mismatch_ratio_refined": ref_diff["mismatch_ratio_total"],
            "mismatch_count_base": base_diff["mismatch_count_total"],
            "mismatch_count_refined": ref_diff["mismatch_count_total"],
            "mismatch_ratio_l0_base": base_diff["mismatch_ratio_layer0"],
            "mismatch_ratio_l1_base": base_diff["mismatch_ratio_layer1"],
            "mismatch_ratio_l0_refined": ref_diff["mismatch_ratio_layer0"],
            "mismatch_ratio_l1_refined": ref_diff["mismatch_ratio_layer1"],
            "flip_ratio": flip_ratio,
            "mean_var": mean_var,
            "max_var": max_var,
        }
        per_sample_rows.append(row)

        agg_base.append(base_metrics["miou"])
        agg_ref.append(ref_metrics["miou"])
        agg_flip.append(flip_ratio)
        agg_var.append(mean_var)

        # Visualize selected samples
        if bool(cfg.get("save_panel_png", True)) and int(global_i) in vis_indices:
            title = f"idx={global_i} M={M} mc={mc_samples} T={temperature} steps={sample_steps}"
            fig_path = vis_dir / f"sample_{int(global_i):06d}.png"
            _save_sample_figure(fig_path, target, ens_out, title)

            if bool(cfg.get("save_arrays", False)):
                np.save(arrays_dir / f"sample_{int(global_i):06d}_mean_prob.npy", ens_out.mean_prob)
                np.save(arrays_dir / f"sample_{int(global_i):06d}_var_prob.npy", ens_out.var_prob)
                np.save(arrays_dir / f"sample_{int(global_i):06d}_base.npy", ens_out.base_pred)
                np.save(arrays_dir / f"sample_{int(global_i):06d}_refined.npy", ens_out.refined_pred)
                np.save(arrays_dir / f"sample_{int(global_i):06d}_flip.npy", ens_out.flip_mask.astype(np.uint8))

        if bool(cfg.get("export_material_svgs", True)) and int(global_i) in export_global_indices:
            pred_design = ens_out.refined_pred if export_prediction_tag == "refined" else ens_out.base_pred
            pred_diff = ref_diff if export_prediction_tag == "refined" else base_diff
            pred_metrics = ref_metrics if export_prediction_tag == "refined" else base_metrics
            export_row = _export_material_svgs_for_sample(
                out_root=material_dir,
                global_index=int(global_i),
                pred_design=pred_design,
                target_design=target if include_target_svgs else None,
                prediction_tag=export_prediction_tag,
                include_target=include_target_svgs,
            )
            export_row["acc"] = str(pred_metrics["acc"])
            export_row["miou"] = str(pred_metrics["miou"])
            export_row["iou_layer0"] = str(pred_metrics["iou0"])
            export_row["iou_layer1"] = str(pred_metrics["iou1"])
            export_row["mismatch_count_total"] = str(pred_diff["mismatch_count_total"])
            export_row["mismatch_ratio_total"] = str(pred_diff["mismatch_ratio_total"])
            export_row["mismatch_count_layer0"] = str(pred_diff["mismatch_count_layer0"])
            export_row["mismatch_ratio_layer0"] = str(pred_diff["mismatch_ratio_layer0"])
            export_row["mismatch_count_layer1"] = str(pred_diff["mismatch_count_layer1"])
            export_row["mismatch_ratio_layer1"] = str(pred_diff["mismatch_ratio_layer1"])
            export_row["flip_ratio"] = str(flip_ratio)
            exported_rows.append(export_row)

    # Save per-sample CSV
    csv_path = out_dir / "per_sample_metrics.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        headers = list(per_sample_rows[0].keys()) if per_sample_rows else []
        f.write(",".join(headers) + "\n")
        for r in per_sample_rows:
            f.write(",".join(str(r[h]) for h in headers) + "\n")

    aggregate = {
        "eval_samples": int(len(eval_idx)),
        "num_models": int(M),
        "mc_samples_per_model": int(mc_samples),
        "sample_steps": int(sample_steps),
        "temperature": float(temperature),
        "threshold": float(threshold),
        "fusion": {
            "t_low": float(t_low),
            "t_high": float(t_high),
            "k_uncertain": int(k_uncertain),
            "k_uncertain_ratio": float(cfg.get("k_uncertain_ratio", 0.5)),
            "margin": int(margin),
        },
        "condition_corruption": {
            "cond_noise_sigma": float(cond_noise_sigma),
            "cond_dropout_p": float(cond_dropout_p),
        },
        "metrics": {
            "miou_base_mean": float(np.mean(agg_base)) if agg_base else None,
            "miou_base_std": float(np.std(agg_base)) if agg_base else None,
            "miou_refined_mean": float(np.mean(agg_ref)) if agg_ref else None,
            "miou_refined_std": float(np.std(agg_ref)) if agg_ref else None,
            "flip_ratio_mean": float(np.mean(agg_flip)) if agg_flip else None,
            "mean_var_mean": float(np.mean(agg_var)) if agg_var else None,
        },
    }

    (out_dir / "aggregate_metrics.json").write_text(
        json.dumps(aggregate, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    exported_csv_path = out_dir / "exported_materials.csv"
    if exported_rows:
        headers = list(exported_rows[0].keys())
        with open(exported_csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            writer.writerows(exported_rows)

    summary = {
        "time": datetime.now().isoformat(),
        "ensemble_dir": str(ensemble_dir),
        "data_path": str(cfg["data_path"]),
        "displacement_keys": displacement_keys,
        "enable_split": bool(cfg.get("enable_split", True)),
        "val_ratio": float(cfg.get("val_ratio", 0.1)),
        "split_seed": int(cfg.get("split_seed", 42)),
        "eval_count": int(len(eval_idx)),
        "visualized_count": int(len(vis_indices)) if bool(cfg.get("save_panel_png", True)) else 0,
        "material_svg_count": int(len(exported_rows)),
        "material_svg_prediction": export_prediction_tag,
        "output_dir": str(out_dir),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 70)
    print("Robust ensemble prediction finished")
    print(f"Output dir: {out_dir}")
    print(f"Eval samples: {len(eval_idx)}")
    print(f"Models: {M}, mc_samples_per_model: {mc_samples}")
    print(f"mIoU base mean: {aggregate['metrics']['miou_base_mean']}")
    print(f"mIoU refined mean: {aggregate['metrics']['miou_refined_mean']}")
    if exported_rows:
        print(f"Exported material SVG samples: {len(exported_rows)} -> {material_dir}")
    print("=" * 70)

    return out_dir


if __name__ == "__main__":
    run(CONFIG)
