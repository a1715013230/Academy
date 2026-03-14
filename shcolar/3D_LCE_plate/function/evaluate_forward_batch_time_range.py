#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
批量评估前向模型 checkpoint（按时间窗口筛选）。
功能：
1. 在 checkpoint 根目录中扫描包含 best_model.pth + config.json 的运行目录。
2. 按时间区间过滤候选运行。
3. 复用 evaluate_forward_scatter.py 的评估口径完成推理与指标统计。
4. 导出每个运行的 R2/RMSE/MAE 到 CSV（便于论文和消融汇总）。
用法示例（命令行覆盖）：
python function/evaluate_forward_batch_time_range.py ^
  --checkpoint-root E:\\results\\checkpoints ^
  --start-time "2026-01-27 00:00:00" ^
  --end-time "2026-01-31 23:59:59" ^
  --output-dir E:\\results\\eval_forward_batch ^
  --output-csv eval_r2_time_window.csv

说明：
- 本脚本只负责批量扫描与执行，不单独维护评估参数。
- 评估口径（split、BC、eval_space、device、batch_size 等）
  默认读取 evaluate_forward_scatter.py 里的 EVAL_CONFIG。
- 数据路径优先读取每个 checkpoint 对应 config.json 中的 data_path/data_paths；
  若缺失，再回退到本文件 PATH_CONFIG/BATCH_EVAL_CONFIG 的 data_paths。
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
import tempfile
import time
import traceback
import zipfile
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn.functional as F


CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

from evaluate_forward_scatter import (  # noqa: E402
    EVAL_CONFIG as SCATTER_DEFAULT_CONFIG,
    _run_one_eval as run_scatter_eval_one,
    compute_mae_flat,
    compute_r2,
    compute_rmse_flat,
    enforce_diagonal_2point_bc_xy,
    enforce_diagonal_2point_bc_z,
    load_model_and_config,
)


MODEL_TYPE_ALIASES: Dict[str, str] = {
    # Legacy naming in old checkpoints/configs
    "resnet": "rn11",
    "rn": "rn11",
}

SAMPLE_KEYS_NPZ_KEY = "sample_keys"
SAMPLE_KEYS_ALGO = "sha256(uint8(materials>0))"


def _default_batch_output_dir() -> str:
    # Keep batch output independent from evaluate_forward_scatter.py::output_dir
    # to avoid hidden path coupling/override.
    return str(Path(r"E:\results\eval_model_results") / "batch_time_range")


# ============================================================
# Path Config (edit paths here first)
# ============================================================
PATH_CONFIG: Dict[str, Any] = {
    # Checkpoint roots
    "checkpoint_root_legacy": r"E:\results\checkpoints",
    "checkpoint_root_xy": r"E:\results\checkpoints\test_xy",
    "checkpoint_root_z": r"E:\results\checkpoints\test_z",

    # Optional fallback for eval data paths.
    # Preferred behavior: read per-run data_path/data_paths from each checkpoint config.json.
    # Keep [] unless you want to force a global fallback.
    "data_paths": [],

    # Output root
    "output_dir": _default_batch_output_dir(),
}

BATCH_EVAL_CONFIG: Dict[str, Any] = {
    # -------------------- 时间窗口配置（优先修改） --------------------
    # - 2026-01-30
    # - 2026-01-30 12:30:00
    # - 20260130_123000
    "start_time": "2026-01-4 01:20:00",
    "end_time": "2026-3-30 23:59:59",
    "time_ref": "max_file_mtime",  # max_file_mtime | dir_mtime

    # -------------------- 扫描配置 --------------------
    # 旧入口（当 checkpoint_root_xy / checkpoint_root_z 均为空时生效）
    "checkpoint_root": str(PATH_CONFIG.get("checkpoint_root_legacy", r"E:\results\checkpoints")),
    # 新入口：可分别填写 XY / Z 模型目录，实现分开扫描
    "checkpoint_root_xy": str(PATH_CONFIG.get("checkpoint_root_xy", "")),
    "checkpoint_root_z": str(PATH_CONFIG.get("checkpoint_root_z", "")),
    "recursive": False,

    # -------------------- 运行模式 --------------------
    "mode": "interactive",  # eval | plot | eval_and_plot | list | interactive
    "interactive_select": False,
    "interactive_default_submode": "eval_and_plot",
    # 仅对 interactive_select=True 生效；可选 both | xy | z（interactive 模式会再次询问）
    "kind_scope": "both",

    # -------------------- 输出配置 --------------------
    "output_dir": str(PATH_CONFIG.get("output_dir")),
    "data_paths": list(PATH_CONFIG.get("data_paths", [])),
    "output_csv": "forward_eval_r2_summary.csv",
    "output_json": "forward_eval_r2_summary.json",
    "catalog_csv": "run_catalog.csv",
    # 按 run_name 单独导出评估汇总
    "save_per_run_reports": True,
    "per_run_subdir": "by_run",
    "per_run_file_prefix": "",
    "skip_existing_ok": True,
    "eval_selector": {
        "kinds": [],
        "run_names": [],
        "run_name_contains": [],
        "run_name_regex": "",
        "batch_sizes": [],
        "model_types": [],
        "material_encodings": [],
        "limit": None,
    },
    "plot_selector_xy": {
        "run_names": [],
        "run_name_contains": [],
        "run_name_regex": "",
        "batch_sizes": [],
        "model_types": [],
        "material_encodings": [],
        "limit": None,
    },
    "plot_selector_z": {
        "run_names": [],
        "run_name_contains": [],
        "run_name_regex": "",
        "batch_sizes": [],
        "model_types": [],
        "material_encodings": [],
        "limit": None,
    },
    "plot_only_successful_eval": True,
    "plot_output_subdir": "scatter_selected",
    "plot_skip_if_exists": True,
    # 失败重绘：仅重画上次绘图失败的 run（依赖 plot_status_json 记录）
    "plot_failed_only": False,
    # 可指定历史记录路径；留空则使用 output_dir/plot_status_json
    "plot_failed_from": "",
    # 每次绘图后会写入本次状态与失败详情
    "plot_status_json": "plot_status.json",
    "plot_failed_json": "plot_failed_reasons.json",
    # plot_failed_only=True 时，仅当目标 run 文件夹下没有 *_scatter 图才重画
    "plot_retry_missing_only": True,
    # Windows 常见路径限制（保守值）；超限时自动缩短 output_prefix
    "plot_path_soft_limit": 240,
    # 批量绘图时覆盖 evaluate_forward_scatter.py 的图形风格
    "plot_eval_overrides": {
        "cmap": "magma",
        "show_title": False,
        "show_colorbar_label": False,
        # Keep density-based sampling, but reduce center over-concentration
        # so point cloud looks more spread out.
        "plot_sample_mode": "density",
        "plot_density_alpha": 0.75,
        "annotate_r2_box": False,
        "annotate_r2_fontsize": 18,
        "annotate_metrics_fontsize": 12,
        "annotate_error_metrics": False,
        "annotate_n_mode": "none",
    },
}


def _compute_sample_keys_from_materials_n2hw(
    materials_n2hw: np.ndarray,
    progress_prefix: str = "",
    progress_every_percent: int = 5,
) -> np.ndarray:
    mats = np.asarray(materials_n2hw, dtype=np.float32)
    mats_u8 = (mats > 0).astype(np.uint8, copy=False)
    mats_u8 = np.ascontiguousarray(mats_u8)

    n = int(mats_u8.shape[0])
    keys: List[str] = []
    next_pct = 0
    report_step = max(1, int(progress_every_percent))

    for i in range(n):
        h = hashlib.sha256()
        h.update(memoryview(mats_u8[i]))
        keys.append(h.hexdigest())

        if progress_prefix and n >= 20000:
            pct = int((i + 1) * 100 / n)
            if pct >= next_pct:
                print(f"{progress_prefix} {pct}% ({i + 1}/{n})")
                next_pct = min(100, ((pct // report_step) + 1) * report_step)

    return np.array(keys, dtype="<U64")


def _normalize_materials_to_n2hw(materials_raw: np.ndarray) -> np.ndarray:
    arr = np.asarray(materials_raw)
    if arr.ndim != 4:
        raise ValueError(f"Unexpected materials shape: {arr.shape}")

    if arr.shape[1] == 2 and arr.shape[2] in (15, 16, 61) and arr.shape[3] in (15, 16, 61):
        mats = arr
    elif arr.shape[-1] == 2:
        mats = np.transpose(arr, (0, 3, 1, 2))
    elif arr.shape[2] == 2:
        mats = np.transpose(arr, (3, 2, 0, 1))
    elif arr.shape[-2] == 2:
        mats = np.transpose(arr, (0, 2, 1, 3))
    else:
        shape = list(arr.shape)
        n_axis = int(np.argmax(shape))
        channel_axes = [i for i, s in enumerate(shape) if s == 2 and i != n_axis]
        if not channel_axes:
            raise ValueError(f"Cannot infer channel axis from materials shape={arr.shape}")
        c_axis = int(channel_axes[0])
        hw_axes = [i for i in range(4) if i not in (n_axis, c_axis)]
        mats = np.transpose(arr, (n_axis, c_axis, hw_axes[0], hw_axes[1]))

    if int(mats.shape[1]) != 2:
        raise ValueError(f"Normalized materials must have 2 channels, got {mats.shape}")
    if tuple(mats.shape[2:]) != (15, 15):
        raise ValueError(f"Material grid must be 15x15, got {mats.shape}")
    return np.asarray(mats, dtype=np.float32, order="C")


def _is_array_memory_error(exc: BaseException) -> bool:
    if isinstance(exc, MemoryError):
        return True
    name = exc.__class__.__name__.lower()
    if "arraymemoryerror" in name:
        return True
    msg = str(exc).lower()
    return ("unable to allocate" in msg) and ("array" in msg or "memory" in msg)


def _extract_npz_key_to_temp_npy(npz_path: Path, key: str, tmp_dir: Optional[Path] = None) -> Path:
    safe_key = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in str(key))
    target_dir = str(tmp_dir) if tmp_dir is not None else None
    with zipfile.ZipFile(str(npz_path), mode="r") as zf:
        names = set(zf.namelist())
        member = None
        for cand in (f"{key}.npy", str(key)):
            if cand in names:
                member = cand
                break
        if member is None:
            raise KeyError(f"Could not find member for key='{key}' in npz: {npz_path}")
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=f"_{safe_key}.npy",
            prefix="npz_extract_",
            dir=target_dir,
            delete=False,
        ) as tmpf:
            with zf.open(member, mode="r") as src:
                shutil.copyfileobj(src, tmpf, length=8 * 1024 * 1024)
            return Path(tmpf.name)


def _load_npz_key_resilient(
    npz_data: Any,
    npz_path: Path,
    key: str,
    eval_config: Dict[str, Any],
) -> Tuple[np.ndarray, Optional[Path]]:
    try:
        return npz_data[key], None
    except Exception as exc:
        if (not bool(eval_config.get("npz_memmap_fallback", True))) or (not _is_array_memory_error(exc)):
            raise
        tmp_cfg = eval_config.get("npz_memmap_tmp_dir", None)
        tmp_dir = Path(str(tmp_cfg)) if (tmp_cfg is not None and str(tmp_cfg).strip() != "") else None
        tmp_npy = _extract_npz_key_to_temp_npy(npz_path=npz_path, key=key, tmp_dir=tmp_dir)
        arr = np.load(str(tmp_npy), mmap_mode="r", allow_pickle=False)
        print(f"    [WARN] key '{key}' direct load OOM; using mmap fallback.")
        return arr, tmp_npy


def _close_mmap_if_needed(arr: Any) -> None:
    mm = getattr(arr, "_mmap", None)
    if mm is not None:
        try:
            mm.close()
        except Exception:
            pass


def _to_nhw(field: np.ndarray, n_samples: int, cast_float32: bool = True) -> np.ndarray:
    arr = np.asarray(field)
    if arr.ndim == 4:
        arr = np.squeeze(arr)
    if arr.ndim == 2:
        arr = arr[None, :, :]
    if arr.ndim != 3:
        raise ValueError(f"Unexpected displacement ndim: {arr.shape}")

    sample_axis: Optional[int] = None
    for ax, sz in enumerate(arr.shape):
        if int(sz) == int(n_samples):
            sample_axis = int(ax)
            break
    if sample_axis is None:
        h0, w0 = int(arr.shape[0]), int(arr.shape[1])
        sample_axis = 2 if (h0, w0) in ((61, 61), (16, 16)) else 0

    if sample_axis == 0:
        nhw = arr
    elif sample_axis == 1:
        nhw = np.transpose(arr, (1, 0, 2))
    elif sample_axis == 2:
        nhw = np.transpose(arr, (2, 0, 1))
    else:
        raise RuntimeError(f"Invalid sample_axis={sample_axis}")

    if int(nhw.shape[0]) != int(n_samples):
        raise ValueError(f"N mismatch after normalize: N_mat={n_samples}, N_disp={nhw.shape[0]}, raw={arr.shape}")
    return np.asarray(nhw, dtype=np.float32) if cast_float32 else nhw


def _downsample_stride_nhw(
    nhw: np.ndarray,
    out_h: int,
    out_w: int,
    batch_size: int = 2000,
) -> np.ndarray:
    arr = np.asarray(nhw)
    n, h, w = arr.shape
    if (h, w) == (out_h, out_w):
        return np.asarray(arr, dtype=np.float32)

    dy_num = h - 1
    dx_num = w - 1
    dy_den = out_h - 1
    dx_den = out_w - 1
    if (dy_num % dy_den) != 0 or (dx_num % dx_den) != 0:
        raise ValueError(f"stride downsample requires divisibility: {(h, w)} -> {(out_h, out_w)}")

    sy = dy_num // dy_den
    sx = dx_num // dx_den
    iy = (np.arange(out_h, dtype=np.int64) * sy).clip(0, h - 1)
    ix = (np.arange(out_w, dtype=np.int64) * sx).clip(0, w - 1)

    step = max(1, int(batch_size))
    out = np.empty((n, out_h, out_w), dtype=np.float32)
    for i in range(0, n, step):
        end = min(i + step, n)
        batch = np.asarray(arr[i:end], dtype=np.float32)
        out[i:end] = batch[:, iy][:, :, ix]
    return out


def _pick_existing_npz_key(npz_files: set, base_key: str) -> Tuple[Optional[str], List[str]]:
    if str(base_key).endswith("_16x16"):
        key_candidates = [str(base_key), str(base_key)[:-6]]
    else:
        key_candidates = [f"{base_key}_16x16", str(base_key)]
    for cand in key_candidates:
        if cand and (cand in npz_files):
            return cand, key_candidates
    return None, key_candidates


def _load_npz_key_to_target_nhw(
    npz_data: Any,
    npz_path: Path,
    key: str,
    n_samples: int,
    target_h: int,
    target_w: int,
    eval_config: Dict[str, Any],
) -> np.ndarray:
    arr, tmp_npy = _load_npz_key_resilient(npz_data=npz_data, npz_path=npz_path, key=key, eval_config=eval_config)
    try:
        nhw = _to_nhw(arr, n_samples=n_samples, cast_float32=False)
        h, w = int(nhw.shape[1]), int(nhw.shape[2])
        if (h, w) != (int(target_h), int(target_w)):
            nhw = _downsample_stride_nhw(
                nhw,
                out_h=int(target_h),
                out_w=int(target_w),
                batch_size=int(eval_config.get("downsample_batch_size", 2000)),
            )
        else:
            nhw = np.asarray(nhw, dtype=np.float32)
        return np.asarray(nhw, dtype=np.float32)
    finally:
        _close_mmap_if_needed(arr)
        if tmp_npy is not None:
            try:
                tmp_npy.unlink(missing_ok=True)
            except Exception:
                pass


def _normalize_path_list(raw: Any) -> List[str]:
    out: List[str] = []
    if raw is None:
        return out
    if isinstance(raw, (str, Path)):
        v = str(raw).strip()
        if v:
            out.append(v)
        return out
    if isinstance(raw, (list, tuple, set)):
        for x in raw:
            out.extend(_normalize_path_list(x))
        return out
    v = str(raw).strip()
    if v:
        out.append(v)
    return out


def _resolve_eval_data_paths(
    config_dict: Dict[str, Any],
    eval_config: Dict[str, Any],
) -> Tuple[List[str], str]:
    # Priority 1: per-run checkpoint config
    for key in ("data_paths", "data_path"):
        paths = _normalize_path_list(config_dict.get(key))
        if paths:
            deduped = list(dict.fromkeys(paths))
            return deduped, f"config.json::{key}"

    # Priority 2: batch/global fallback
    fallback = _normalize_path_list(eval_config.get("data_paths"))
    if fallback:
        deduped = list(dict.fromkeys(fallback))
        return deduped, "batch_eval_config::data_paths"

    return [], "none"


def _load_validation_data_batch(
    config_dict: Dict[str, Any],
    eval_config: Dict[str, Any],
    extra_disp_keys: Optional[List[str]] = None,
    optional_extra_disp_keys: Optional[List[str]] = None,
) -> Tuple[np.ndarray, np.ndarray, List[str], Dict[str, np.ndarray]]:
    data_paths, data_paths_source = _resolve_eval_data_paths(config_dict=config_dict, eval_config=eval_config)
    if not data_paths:
        raise RuntimeError("No data paths resolved from config.json(data_path/data_paths) or batch fallback data_paths.")
    val_ratio = float(eval_config["val_ratio"])
    train_ratio = float(eval_config.get("train_ratio", 1.0 - val_ratio))
    seed = int(eval_config["random_seed"])

    if bool(eval_config.get("prefer_config_split", True)):
        train_ratio = float(config_dict.get("train_ratio", train_ratio))
        val_ratio = float(config_dict.get("val_ratio", val_ratio))
        seed = int(config_dict.get("random_seed", seed))

    def _resolve_val_indices_path() -> Optional[str]:
        explicit = eval_config.get("val_indices_path")
        if explicit and Path(explicit).exists():
            return str(explicit)
        if explicit:
            print(f"  [INFO] val_indices_path not found: {explicit}")
        if bool(eval_config.get("auto_val_indices_path", True)):
            for base in (eval_config.get("config_path"), eval_config.get("checkpoint_path")):
                if not base:
                    continue
                try:
                    cand = str(Path(base).parent / "val_indices.npz")
                except Exception:
                    continue
                if Path(cand).exists():
                    print(f"  [INFO] auto-detected val_indices_path: {cand}")
                    return cand
        return str(explicit) if explicit else None

    target_h = int(config_dict.get("target_height", 16))
    target_w = int(config_dict.get("target_width", 16))
    disp_keys = list(config_dict.get("displacement_keys", ["disp_abs_x", "disp_abs_y"]))
    extra_disp_keys = list(extra_disp_keys or [])
    optional_extra_disp_keys = list(optional_extra_disp_keys or [])
    deduplicate_by_sample_key = bool(eval_config.get("deduplicate_by_sample_key", True))

    print(f"  data_paths source: {data_paths_source}")
    print(f"  data files: {len(data_paths)}")
    print(f"  目标网格: {target_h}x{target_w}")
    print(f"  位移键: {disp_keys}")
    if extra_disp_keys:
        print(f"  额外加载键(必需): {extra_disp_keys}")
    if optional_extra_disp_keys:
        print(f"  额外加载键(可选): {optional_extra_disp_keys}")
    if deduplicate_by_sample_key:
        print("  去重: deduplicate_by_sample_key=True")

    all_materials: List[np.ndarray] = []
    all_displacements: List[np.ndarray] = []
    all_sample_keys: List[np.ndarray] = []
    all_extra: Dict[str, List[np.ndarray]] = {k: [] for k in (extra_disp_keys + optional_extra_disp_keys)}
    seen_global_keys: set = set()
    total_dup_removed = 0

    for path in data_paths:
        path_obj = Path(path)
        print(f"  加载: {path_obj.name}")
        if path_obj.suffix.lower() != ".npz":
            raise ValueError(f"Unsupported data format: {path}")

        with np.load(str(path_obj), allow_pickle=True) as npz_data:
            npz_files = set(getattr(npz_data, "files", []))
            if "inBinary" in npz_files:
                mat_key = "inBinary"
            elif "materials" in npz_files:
                mat_key = "materials"
            else:
                raise KeyError("NPZ missing materials key (inBinary/materials)")

            materials_raw, tmp_mat = _load_npz_key_resilient(npz_data=npz_data, npz_path=path_obj, key=mat_key, eval_config=eval_config)
            try:
                materials_n2hw = _normalize_materials_to_n2hw(materials_raw)
            finally:
                _close_mmap_if_needed(materials_raw)
                if tmp_mat is not None:
                    try:
                        tmp_mat.unlink(missing_ok=True)
                    except Exception:
                        pass

            n_samples = int(materials_n2hw.shape[0])
            print(f"    样本数: {n_samples}")
            print(f"    材料形状: {materials_n2hw.shape}")

            sample_keys: Optional[np.ndarray] = None
            if SAMPLE_KEYS_NPZ_KEY in npz_files:
                try:
                    keys_raw = npz_data[SAMPLE_KEYS_NPZ_KEY]
                    if int(np.asarray(keys_raw).shape[0]) == n_samples:
                        sample_keys = np.array([str(x) for x in keys_raw], dtype="<U64")
                    else:
                        print(f"    [WARN] {SAMPLE_KEYS_NPZ_KEY} length mismatch; recomputing")
                except Exception as e:
                    print(f"    [WARN] failed to load {SAMPLE_KEYS_NPZ_KEY}; recomputing: {e}")

            if sample_keys is None:
                sidecar_path = str(path_obj) + ".sample_keys.npz"
                if bool(eval_config.get("save_sample_keys_sidecar", True)) and Path(sidecar_path).exists():
                    try:
                        with np.load(sidecar_path, allow_pickle=True) as sk:
                            if SAMPLE_KEYS_NPZ_KEY in sk.files and int(np.asarray(sk[SAMPLE_KEYS_NPZ_KEY]).shape[0]) == n_samples:
                                sample_keys = np.array([str(x) for x in sk[SAMPLE_KEYS_NPZ_KEY]], dtype="<U64")
                                print(f"    [INFO] loaded sample_keys from sidecar: {Path(sidecar_path).name}")
                    except Exception as e:
                        print(f"    [WARN] failed to load sidecar sample_keys; recomputing: {e}")

                if sample_keys is None:
                    sample_keys = _compute_sample_keys_from_materials_n2hw(
                        materials_n2hw,
                        progress_prefix=f"    [INFO] computing {SAMPLE_KEYS_NPZ_KEY} for {path_obj.name}:",
                    )
                    if bool(eval_config.get("save_sample_keys_sidecar", True)):
                        try:
                            np.savez_compressed(
                                sidecar_path,
                                sample_keys=sample_keys,
                                sample_keys_algorithm=np.array(SAMPLE_KEYS_ALGO),
                                source_npz=np.array(str(path_obj)),
                            )
                            print(f"    [OK] wrote sidecar sample_keys: {Path(sidecar_path).name}")
                        except Exception as e:
                            print(f"    [WARN] failed to write sidecar sample_keys: {e}")

            disp_channels: List[np.ndarray] = []
            for key in disp_keys:
                base_key = str(key)
                chosen_key, key_candidates = _pick_existing_npz_key(npz_files=npz_files, base_key=base_key)
                if chosen_key is None:
                    raise KeyError(f"NPZ missing displacement key: {base_key} (tried: {key_candidates})")
                if chosen_key != base_key:
                    print(f"    {base_key} -> 使用 {chosen_key}")
                disp_nhw = _load_npz_key_to_target_nhw(
                    npz_data=npz_data,
                    npz_path=path_obj,
                    key=chosen_key,
                    n_samples=n_samples,
                    target_h=target_h,
                    target_w=target_w,
                    eval_config=eval_config,
                )
                print(f"    {base_key} 最终: {disp_nhw.shape}")
                disp_channels.append(np.asarray(disp_nhw, dtype=np.float32))
            displacements = np.stack(disp_channels, axis=1).astype(np.float32)

            extras_file: Dict[str, np.ndarray] = {}
            for extra_key in extra_disp_keys:
                base_key = str(extra_key)
                chosen_key, key_candidates = _pick_existing_npz_key(npz_files=npz_files, base_key=base_key)
                if chosen_key is None:
                    raise KeyError(f"NPZ missing required extra key: {base_key} (tried: {key_candidates})")
                extras_file[base_key] = _load_npz_key_to_target_nhw(
                    npz_data=npz_data,
                    npz_path=path_obj,
                    key=chosen_key,
                    n_samples=n_samples,
                    target_h=target_h,
                    target_w=target_w,
                    eval_config=eval_config,
                )

            for extra_key in optional_extra_disp_keys:
                base_key = str(extra_key)
                chosen_key, key_candidates = _pick_existing_npz_key(npz_files=npz_files, base_key=base_key)
                if chosen_key is None:
                    print(f"    [opt] skip missing key {base_key} (tried: {key_candidates})")
                    continue
                extras_file[base_key] = _load_npz_key_to_target_nhw(
                    npz_data=npz_data,
                    npz_path=path_obj,
                    key=chosen_key,
                    n_samples=n_samples,
                    target_h=target_h,
                    target_w=target_w,
                    eval_config=eval_config,
                )

            if deduplicate_by_sample_key:
                keep_idx: List[int] = []
                dup_count = 0
                for i, k in enumerate(sample_keys):
                    ks = str(k)
                    if ks in seen_global_keys:
                        dup_count += 1
                    else:
                        seen_global_keys.add(ks)
                        keep_idx.append(i)
                if dup_count > 0:
                    total_dup_removed += int(dup_count)
                    print(f"    去重移除: {dup_count}/{n_samples}")
                if not keep_idx:
                    continue
                keep = np.asarray(keep_idx, dtype=np.int64)
                materials_n2hw = materials_n2hw[keep]
                displacements = displacements[keep]
                sample_keys = np.asarray(sample_keys, dtype="<U64")[keep]
                for k in list(extras_file.keys()):
                    extras_file[k] = extras_file[k][keep]
            else:
                sample_keys = np.asarray(sample_keys, dtype="<U64")

            all_materials.append(np.asarray(materials_n2hw, dtype=np.float32))
            all_displacements.append(np.asarray(displacements, dtype=np.float32))
            all_sample_keys.append(np.asarray(sample_keys, dtype="<U64"))
            for k, v in extras_file.items():
                all_extra[k].append(np.asarray(v, dtype=np.float32))

    if not all_materials:
        raise RuntimeError("No valid samples loaded from data_paths")

    materials_encoded = np.concatenate(all_materials, axis=0) if len(all_materials) > 1 else all_materials[0]
    displacements = np.concatenate(all_displacements, axis=0) if len(all_displacements) > 1 else all_displacements[0]
    sample_keys_all = np.concatenate(all_sample_keys, axis=0) if len(all_sample_keys) > 1 else all_sample_keys[0]
    extras_all: Dict[str, np.ndarray] = {}
    for k, parts in all_extra.items():
        if parts:
            extras_all[k] = np.concatenate(parts, axis=0) if len(parts) > 1 else parts[0]

    n_samples = int(materials_encoded.shape[0])
    print(f"  总样本数: {n_samples}")
    print(f"  材料形状: {materials_encoded.shape}")
    print(f"  位移场形状: {displacements.shape}")
    if deduplicate_by_sample_key:
        print(f"  去重总移除: {total_dup_removed}")

    if bool(eval_config.get("enable_outlier_filter", False)) and displacements.ndim == 4 and displacements.shape[1] >= 2:
        thr = float(eval_config.get("outlier_threshold", 3.0))
        n0 = int(materials_encoded.shape[0])
        dx = displacements[:, 0]
        dy = displacements[:, 1]
        mag_max = np.max(np.sqrt(dx * dx + dy * dy), axis=(1, 2))
        global_mean = float(np.mean(mag_max))
        global_std = float(np.std(mag_max))
        upper = global_mean + thr * global_std
        lower = max(0.0, global_mean - thr * global_std)
        has_nan_inf = np.any(~np.isfinite(displacements.reshape(displacements.shape[0], -1)), axis=1)
        valid = (mag_max >= lower) & (mag_max <= upper) & (~has_nan_inf)

        removed = n0 - int(np.sum(valid))
        print(f"  异常过滤: enable_outlier_filter=True threshold={thr}")
        print(f"    max|u|: mean={global_mean:.6f} std={global_std:.6f} -> [{lower:.6f}, {upper:.6f}]")
        print(f"    移除样本: {removed}/{n0} ({(removed/max(1,n0))*100:.2f}%)")

        materials_encoded = materials_encoded[valid]
        displacements = displacements[valid]
        sample_keys_all = sample_keys_all[valid]
        for k in list(extras_all.keys()):
            extras_all[k] = extras_all[k][valid]
        n_samples = int(materials_encoded.shape[0])
        print(f"    过滤后样本数: {n_samples}")

    val_indices_path = _resolve_val_indices_path()
    use_loaded_indices = False
    used_key_matching = False
    loaded_val_sample_keys = None

    if val_indices_path is not None and Path(val_indices_path).exists():
        print(f"  [INFO] 从文件加载验证集索引: {val_indices_path}")
        with np.load(val_indices_path, allow_pickle=True) as loaded:
            val_indices = np.array(loaded["val_indices"], dtype=np.int64, copy=True)
            loaded_n_samples = int(loaded["n_samples"])
            loaded_train_ratio = float(loaded.get("train_ratio", train_ratio))
            loaded_val_ratio = float(loaded.get("val_ratio", val_ratio))
            for key_name in ("val_sample_keys", "val_hashes_set", "val_sample_hashes"):
                if key_name in getattr(loaded, "files", []):
                    loaded_val_sample_keys = np.array(loaded[key_name], copy=True)
                    print(f"  [INFO] Loaded {len(loaded_val_sample_keys)} validation sample keys ({key_name})")
                    break

        prefer_val_keys = bool(eval_config.get("prefer_val_keys", True))
        if prefer_val_keys and loaded_val_sample_keys is not None and len(loaded_val_sample_keys) > 0:
            if loaded_n_samples != n_samples:
                print(f"  [INFO] n_samples mismatch: file={loaded_n_samples}, current={n_samples}; using key matching")
            key_to_indices: Dict[str, deque] = defaultdict(deque)
            for i in range(int(n_samples)):
                key_to_indices[str(sample_keys_all[i])].append(int(i))
            dup_count = int(sum(max(0, len(v) - 1) for v in key_to_indices.values()))
            if dup_count > 0:
                print(f"  [WARN] duplicate sample_keys in current data: {dup_count}")

            matched_indices: List[int] = []
            missing_count = 0
            for k in loaded_val_sample_keys:
                ks = str(k)
                q = key_to_indices.get(ks, None)
                if q is not None and len(q) > 0:
                    matched_indices.append(int(q.popleft()))
                else:
                    missing_count += 1

            matched_total = int(len(matched_indices))
            loaded_total = int(len(loaded_val_sample_keys))
            matched_ratio = float(matched_total / max(1, loaded_total))
            min_ratio = float(eval_config.get("val_key_match_min_ratio", 0.995))
            if matched_total > 0 and matched_ratio >= min_ratio:
                val_indices = np.array(matched_indices, dtype=np.int64)
                use_loaded_indices = True
                used_key_matching = True
                print(
                    f"  [OK] Key match: matched={matched_total}/{loaded_total} "
                    f"({matched_ratio:.2%}) missing={missing_count}"
                )
            else:
                print(
                    f"  [WARN] Key match insufficient: matched={matched_total}/{loaded_total} "
                    f"({matched_ratio:.2%}) < min_ratio={min_ratio:.2%}; fallback"
                )
                val_indices_path = None

        if not use_loaded_indices:
            if loaded_n_samples != n_samples:
                print(f"  [WARN] val_indices n_samples mismatch: file={loaded_n_samples}, current={n_samples}; fallback")
                val_indices_path = None
            else:
                use_loaded_indices = True
                print(f"  [OK] Loaded val indices from file: val={len(val_indices)}")
                _ = loaded_train_ratio, loaded_val_ratio

    if not use_loaded_indices:
        if val_indices_path is not None and not Path(val_indices_path).exists():
            print(f"  [WARN] 索引文件不存在: {val_indices_path}，使用 seed+ratio")
        torch.manual_seed(int(seed))
        indices = torch.randperm(n_samples).numpy()
        num_train = int(n_samples * train_ratio)
        num_val = int(n_samples * val_ratio)
        val_indices = indices[num_train:num_train + num_val]
        print(f"  数据划分 (seed+ratio): train={num_train}, val={num_val} (seed={seed})")

    val_indices = np.asarray(val_indices, dtype=np.int64)
    val_indices = val_indices[(val_indices >= 0) & (val_indices < n_samples)]
    if val_indices.size == 0:
        raise RuntimeError("Validation indices are empty after filtering")
    if used_key_matching:
        val_indices = np.unique(val_indices)

    X_val = materials_encoded[val_indices]
    Y_val = displacements[val_indices]
    extras_val: Dict[str, np.ndarray] = {k: v[val_indices] for k, v in extras_all.items()}

    print(f"  验证集样本数: {len(val_indices)}")
    print(f"  材料形状: {X_val.shape}, 位移形状: {Y_val.shape}")
    return X_val, Y_val, disp_keys, extras_val

def _to_float(x: Any) -> Optional[float]:
    try:
        if x is None or x == "":
            return None
        return float(x)
    except Exception:
        return None


def _parse_time(s: Optional[str]) -> Optional[datetime]:
    if s is None:
        return None
    text = str(s).strip()
    if not text:
        return None

    fmts = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%Y%m%d_%H%M%S",
        "%Y%m%d",
    )
    for fmt in fmts:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"无法解析时间: {s!r}")


def _get_candidate_time(run_dir: Path, ckpt: Path, cfg: Path, time_ref: str) -> datetime:
    if str(time_ref).strip().lower() == "dir_mtime":
        ts = run_dir.stat().st_mtime
    else:
        ts = max(run_dir.stat().st_mtime, ckpt.stat().st_mtime, cfg.stat().st_mtime)
    return datetime.fromtimestamp(ts)


def _find_candidates(root: Path, recursive: bool, time_ref: str) -> List[Dict[str, Any]]:
    candidates: List[Dict[str, Any]] = []
    pattern = "**/best_model.pth" if recursive else "*/best_model.pth"
    for ckpt in root.glob(pattern):
        run_dir = ckpt.parent
        cfg = run_dir / "config.json"
        if not cfg.exists():
            continue
        t = _get_candidate_time(run_dir, ckpt, cfg, time_ref=time_ref)
        candidates.append(
            {
                "run_dir": run_dir,
                "run_name": run_dir.name,
                "checkpoint_path": ckpt,
                "config_path": cfg,
                "candidate_time": t,
            }
        )
    candidates.sort(key=lambda d: d["candidate_time"])
    return candidates


def _collect_scan_roots(cfg: Dict[str, Any]) -> List[Tuple[str, Path]]:
    roots_raw: List[Tuple[str, str]] = []
    root_xy = str(cfg.get("checkpoint_root_xy", "") or "").strip()
    root_z = str(cfg.get("checkpoint_root_z", "") or "").strip()
    if root_xy:
        roots_raw.append(("xy", root_xy))
    if root_z:
        roots_raw.append(("z", root_z))
    if not roots_raw:
        root_default = str(cfg.get("checkpoint_root", "") or "").strip()
        if root_default:
            roots_raw.append(("all", root_default))

    out: List[Tuple[str, Path]] = []
    seen: set = set()
    for kind_hint, p in roots_raw:
        path = Path(str(p))
        key = _normalize_path_key(path)
        if key in seen:
            continue
        seen.add(key)
        out.append((kind_hint, path))
    return out


def _merge_candidates_unique(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    chosen: Dict[str, Dict[str, Any]] = {}
    for c in candidates:
        key = _normalize_path_key(c.get("checkpoint_path", ""))
        if not key:
            continue
        prev = chosen.get(key, None)
        if prev is None or c.get("candidate_time") > prev.get("candidate_time"):
            chosen[key] = dict(c)
    out = list(chosen.values())
    out.sort(key=lambda d: d["candidate_time"])
    return out


def _filter_by_time(
    candidates: List[Dict[str, Any]],
    start_time: Optional[datetime],
    end_time: Optional[datetime],
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for c in candidates:
        t = c["candidate_time"]
        if start_time is not None and t < start_time:
            continue
        if end_time is not None and t > end_time:
            continue
        out.append(c)
    return out


def _read_config_json(config_path: Path) -> Dict[str, Any]:
    try:
        return json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _infer_run_kind(config_dict: Dict[str, Any]) -> str:
    keys = [str(k).lower() for k in list(config_dict.get("displacement_keys", []))]
    if not keys:
        return "unknown"
    if len(keys) == 1 and ("z" in keys[0]):
        return "z"
    if any(("abs_x" in k) or ("abs_y" in k) or ("ux" in k) or ("uy" in k) for k in keys):
        return "xy"
    if any("z" in k for k in keys):
        return "z"
    return "unknown"


def _parse_batch_size(run_name: str, config_dict: Dict[str, Any]) -> Optional[int]:
    bs = _to_float(config_dict.get("batch_size"))
    if bs is not None:
        return int(bs)
    m = re.search(r"-bs(\d+)", str(run_name).lower())
    if m:
        try:
            return int(m.group(1))
        except Exception:
            return None
    return None


def _enrich_candidates_with_meta(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for c in candidates:
        config_path = Path(c["config_path"])
        cfg_dict = _read_config_json(config_path)
        row = dict(c)
        row["run_kind"] = _infer_run_kind(cfg_dict)
        row["batch_size"] = _parse_batch_size(str(c.get("run_name", "")), cfg_dict)
        row["model_type"] = str(cfg_dict.get("model_type", "")).strip()
        row["material_encoding_type"] = str(
            cfg_dict.get("material_encoding_type", cfg_dict.get("material_encoding", ""))
        ).strip()
        row["displacement_keys"] = ";".join([str(k) for k in list(cfg_dict.get("displacement_keys", []))])
        out.append(row)
    return out


def _selector_has_any_rule(selector: Dict[str, Any]) -> bool:
    if not selector:
        return False
    for k in (
        "kinds",
        "run_names",
        "run_name_contains",
        "batch_sizes",
        "model_types",
        "material_encodings",
    ):
        v = selector.get(k, None)
        if isinstance(v, list) and len(v) > 0:
            return True
    if str(selector.get("run_name_regex", "")).strip():
        return True
    if selector.get("limit", None) is not None:
        return True
    return False


def _candidate_matches_selector(c: Dict[str, Any], selector: Dict[str, Any], forced_kind: Optional[str] = None) -> bool:
    if not selector:
        selector = {}

    run_name = str(c.get("run_name", ""))
    run_name_l = run_name.lower()
    kind = str(c.get("run_kind", "unknown")).lower()
    if forced_kind is not None and kind != str(forced_kind).lower():
        return False

    kinds = [str(x).lower() for x in list(selector.get("kinds", []))]
    if kinds and kind not in kinds:
        return False

    run_names = {str(x).strip() for x in list(selector.get("run_names", [])) if str(x).strip()}
    if run_names and run_name not in run_names:
        return False

    contains_tokens = [str(x).lower().strip() for x in list(selector.get("run_name_contains", [])) if str(x).strip()]
    if contains_tokens and any(tok not in run_name_l for tok in contains_tokens):
        return False

    regex = str(selector.get("run_name_regex", "")).strip()
    if regex:
        try:
            if re.search(regex, run_name) is None:
                return False
        except re.error:
            return False

    batch_sizes = [int(x) for x in list(selector.get("batch_sizes", []))]
    c_bs = c.get("batch_size", None)
    if batch_sizes and (c_bs is None or int(c_bs) not in batch_sizes):
        return False

    model_types = {str(x).lower().strip() for x in list(selector.get("model_types", [])) if str(x).strip()}
    if model_types and str(c.get("model_type", "")).lower().strip() not in model_types:
        return False

    mat_encs = {str(x).lower().strip() for x in list(selector.get("material_encodings", [])) if str(x).strip()}
    if mat_encs and str(c.get("material_encoding_type", "")).lower().strip() not in mat_encs:
        return False

    return True


def _select_candidates(
    candidates: List[Dict[str, Any]],
    selector: Dict[str, Any],
    forced_kind: Optional[str] = None,
) -> List[Dict[str, Any]]:
    out = [c for c in candidates if _candidate_matches_selector(c, selector, forced_kind=forced_kind)]
    limit = selector.get("limit", None) if selector else None
    if limit is not None:
        try:
            n = int(limit)
            if n >= 0:
                out = out[:n]
        except Exception:
            pass
    return out


def _write_catalog_csv(candidates: List[Dict[str, Any]], csv_path: Path) -> None:
    headers = [
        "run_name",
        "run_kind",
        "batch_size",
        "model_type",
        "material_encoding_type",
        "displacement_keys",
        "candidate_time",
        "run_dir",
        "checkpoint_path",
        "config_path",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for c in candidates:
            w.writerow(
                {
                    "run_name": str(c.get("run_name", "")),
                    "run_kind": str(c.get("run_kind", "")),
                    "batch_size": "" if c.get("batch_size", None) is None else int(c.get("batch_size")),
                    "model_type": str(c.get("model_type", "")),
                    "material_encoding_type": str(c.get("material_encoding_type", "")),
                    "displacement_keys": str(c.get("displacement_keys", "")),
                    "candidate_time": str(c.get("candidate_time", "")),
                    "run_dir": str(c.get("run_dir", "")),
                    "checkpoint_path": str(c.get("checkpoint_path", "")),
                    "config_path": str(c.get("config_path", "")),
                }
            )


def _print_group_summary(candidates: List[Dict[str, Any]], title: str) -> None:
    print(title)
    if not candidates:
        print("  (empty)")
        return
    counts: Dict[Tuple[str, str], int] = defaultdict(int)
    for c in candidates:
        kind = str(c.get("run_kind", "unknown"))
        bs = c.get("batch_size", None)
        bs_text = "NA" if bs is None else str(int(bs))
        counts[(kind, bs_text)] += 1
    for (kind, bs_text), n in sorted(counts.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        print(f"  kind={kind:<8} bs={bs_text:<4} count={n}")


def _parse_index_tokens(text: str, n: int) -> Optional[List[int]]:
    raw = str(text or "").strip().lower()
    if raw in ("", "a", "all"):
        return list(range(n))
    out: List[int] = []
    try:
        for token in [t.strip() for t in raw.split(",") if t.strip()]:
            idx = int(token)
            if not (1 <= idx <= n):
                return None
            out.append(idx - 1)
        out = sorted(set(out))
        return out
    except Exception:
        return None


def _interactive_pick_values(label: str, values: List[str]) -> List[str]:
    vals = [str(v) for v in values if str(v).strip() != ""]
    vals = sorted(set(vals))
    if not vals:
        return []
    if len(vals) == 1:
        print(f"[pick] {label}: only one -> {vals[0]}")
        return vals

    print(f"[pick] {label}:")
    for i, v in enumerate(vals, start=1):
        print(f"  [{i}] {v}")
    while True:
        s = input(f"Select {label} index list (e.g. 1,3), Enter=all: ").strip()
        idxs = _parse_index_tokens(s, len(vals))
        if idxs is None:
            print("  invalid input, try again.")
            continue
        return [vals[i] for i in idxs]


def _interactive_pick_runs(
    candidates: List[Dict[str, Any]],
    purpose: str,
) -> List[Dict[str, Any]]:
    if not candidates:
        print(f"[pick:{purpose}] no candidates")
        return []

    print(f"[pick:{purpose}] run list ({len(candidates)}):")
    for i, c in enumerate(candidates, start=1):
        rn = str(c.get("run_name", ""))
        kind = str(c.get("run_kind", ""))
        bs = c.get("batch_size", None)
        enc = str(c.get("material_encoding_type", ""))
        mt = str(c.get("model_type", ""))
        bs_text = "NA" if bs is None else str(int(bs))
        print(f"  [{i}] {rn} | {kind} | bs={bs_text} | enc={enc} | model={mt}")

    while True:
        s = input("Select run indices, Enter=all: ").strip()
        idxs = _parse_index_tokens(s, len(candidates))
        if idxs is None:
            print("  invalid input, try again.")
            continue
        return [candidates[i] for i in idxs]


def _interactive_select_candidates(
    candidates: List[Dict[str, Any]],
    purpose: str,
    forced_kind: Optional[str] = None,
) -> List[Dict[str, Any]]:
    pool = list(candidates)
    if forced_kind is not None:
        pool = [c for c in pool if str(c.get("run_kind", "")).lower() == str(forced_kind).lower()]
        print(f"[pick:{purpose}] force kind={forced_kind}, remaining={len(pool)}")
    else:
        kinds = sorted(set(str(c.get("run_kind", "unknown")).lower() for c in pool))
        sel_kinds = _interactive_pick_values("kind", kinds)
        pool = [c for c in pool if str(c.get("run_kind", "unknown")).lower() in set(sel_kinds)]
        print(f"[pick:{purpose}] after kind -> {len(pool)}")

    if not pool:
        return []

    bs_vals = sorted(set("NA" if c.get("batch_size", None) is None else str(int(c.get("batch_size"))) for c in pool))
    sel_bs = set(_interactive_pick_values("batch_size", bs_vals))
    pool = [
        c for c in pool
        if ("NA" if c.get("batch_size", None) is None else str(int(c.get("batch_size")))) in sel_bs
    ]
    print(f"[pick:{purpose}] after batch_size -> {len(pool)}")
    if not pool:
        return []

    enc_vals = sorted(set(str(c.get("material_encoding_type", "")) for c in pool))
    sel_enc = set(_interactive_pick_values("encoding", enc_vals))
    pool = [c for c in pool if str(c.get("material_encoding_type", "")) in sel_enc]
    print(f"[pick:{purpose}] after encoding -> {len(pool)}")
    if not pool:
        return []

    model_vals = sorted(set(str(c.get("model_type", "")) for c in pool))
    sel_model = set(_interactive_pick_values("model_type", model_vals))
    pool = [c for c in pool if str(c.get("model_type", "")) in sel_model]
    print(f"[pick:{purpose}] after model_type -> {len(pool)}")
    if not pool:
        return []

    pool = sorted(pool, key=lambda x: str(x.get("candidate_time", "")))
    return _interactive_pick_runs(pool, purpose=purpose)


def _interactive_pick_kind_scope(default_scope: str = "both") -> str:
    options = ["both", "xy", "z"]
    default_scope = default_scope if default_scope in options else "both"
    print("[interactive] choose model scope:")
    for i, m in enumerate(options, start=1):
        mark = " (default)" if m == default_scope else ""
        print(f"  [{i}] {m}{mark}")
    while True:
        s = input("Select scope index, Enter=default: ").strip()
        if s == "":
            return default_scope
        try:
            idx = int(s)
            if 1 <= idx <= len(options):
                return options[idx - 1]
        except Exception:
            pass
        print("  invalid input, try again.")


def _interactive_pick_submode(default_mode: str = "eval_and_plot") -> str:
    options = ["eval", "plot", "eval_and_plot", "list"]
    default_mode = default_mode if default_mode in options else "eval_and_plot"
    print("[interactive] choose mode:")
    for i, m in enumerate(options, start=1):
        mark = " (default)" if m == default_mode else ""
        print(f"  [{i}] {m}{mark}")
    while True:
        s = input("Select mode index, Enter=default: ").strip()
        if s == "":
            return default_mode
        try:
            idx = int(s)
            if 1 <= idx <= len(options):
                return options[idx - 1]
        except Exception:
            pass
        print("  invalid input, try again.")


def _strip_output_prefix_in_dir(run_out_dir: Path, prefix: str) -> None:
    prefix = str(prefix).strip()
    if not prefix:
        return
    head = f"{prefix}_"
    for p in run_out_dir.glob(f"{head}*"):
        if not p.is_file():
            continue
        name_new = p.name[len(head):]
        if not name_new:
            continue
        dst = p.with_name(name_new)
        try:
            p.replace(dst)
        except Exception:
            # 非关键路径：重命名失败不应中断整批绘图
            pass


def _load_plot_failures(plot_status_json: Path) -> Dict[str, Dict[str, Any]]:
    if not plot_status_json.exists():
        return {}
    try:
        payload = json.loads(plot_status_json.read_text(encoding="utf-8"))
    except Exception:
        return {}

    rows = payload.get("results", [])
    if not isinstance(rows, list):
        return {}

    failed: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        st = str(r.get("status", "")).strip().lower()
        if st != "failed":
            continue
        ck = _normalize_path_key(r.get("checkpoint_path", ""))
        if ck:
            failed[ck] = dict(r)
    return failed


def _prepare_plot_config_path_compat(config_path: Path) -> Tuple[Path, Optional[Path], Optional[str]]:
    """
    For plotting path only: map legacy model_type aliases to supported names.
    Returns:
      (config_path_to_use, temp_path_to_cleanup, alias_note)
    """
    try:
        raw_cfg = json.loads(config_path.read_text(encoding="utf-8"))
    except Exception:
        return config_path, None, None

    mt_raw = str(raw_cfg.get("model_type", "")).strip()
    if not mt_raw:
        return config_path, None, None

    mt_mapped = MODEL_TYPE_ALIASES.get(mt_raw.lower(), "")
    if not mt_mapped or mt_mapped == mt_raw:
        return config_path, None, None

    raw_cfg["model_type"] = mt_mapped
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".json",
        delete=False,
        encoding="utf-8",
    ) as f:
        json.dump(raw_cfg, f, ensure_ascii=False, indent=2)
        temp_cfg = Path(f.name)
    alias_note = f"model_type alias: {mt_raw} -> {mt_mapped}"
    return temp_cfg, temp_cfg, alias_note


def _run_selected_plots(
    candidates: List[Dict[str, Any]],
    cfg: Dict[str, Any],
    eval_cfg_template: Dict[str, Any],
    out_dir: Path,
    plot_xy_candidates: Optional[List[Dict[str, Any]]] = None,
    plot_z_candidates: Optional[List[Dict[str, Any]]] = None,
    previous_failed_map: Optional[Dict[str, Dict[str, Any]]] = None,
    force_retry_missing_only: bool = False,
) -> Tuple[Dict[str, int], List[Dict[str, Any]]]:
    plot_xy = plot_xy_candidates if plot_xy_candidates is not None else _select_candidates(
        candidates, dict(cfg.get("plot_selector_xy", {}) or {}), forced_kind="xy"
    )
    plot_z = plot_z_candidates if plot_z_candidates is not None else _select_candidates(
        candidates, dict(cfg.get("plot_selector_z", {}) or {}), forced_kind="z"
    )

    seen: set = set()
    plot_targets: List[Dict[str, Any]] = []
    for c in list(plot_xy) + list(plot_z):
        ck = _normalize_path_key(c.get("checkpoint_path", ""))
        if ck in seen:
            continue
        seen.add(ck)
        plot_targets.append(c)

    print(f"[plot] targets: total={len(plot_targets)} (xy={len(plot_xy)}, z={len(plot_z)})")
    if not plot_targets:
        return {"plot_requested": 0, "plot_ok": 0, "plot_failed": 0, "plot_skipped": 0}, []

    skip_if_exists = bool(cfg.get("plot_skip_if_exists", True))
    subdir = str(cfg.get("plot_output_subdir", "scatter_selected")).strip() or "scatter_selected"
    fig_ext = str(eval_cfg_template.get("figure_format", "svg")).strip().lower()
    if fig_ext not in ("svg", "png"):
        fig_ext = "svg"
    style_overrides = dict(cfg.get("plot_eval_overrides", {}) or {})
    try:
        path_soft_limit = int(cfg.get("plot_path_soft_limit", 240))
    except Exception:
        path_soft_limit = 240

    ok = 0
    failed = 0
    skipped = 0
    plot_results: List[Dict[str, Any]] = []
    for i, c in enumerate(plot_targets, start=1):
        run_name = str(c.get("run_name", f"run_{i:03d}"))
        run_name_safe = _safe_filename_token(run_name, default=f"run_{i:03d}")
        ckpt_path = str(c.get("checkpoint_path", ""))
        ckpt_key = _normalize_path_key(ckpt_path)
        run_out_dir = out_dir / subdir / run_name_safe
        run_out_dir.mkdir(parents=True, exist_ok=True)

        plot_cfg = dict(eval_cfg_template)
        plot_cfg.pop("models", None)
        if style_overrides:
            plot_cfg.update(style_overrides)
        config_path_src = Path(c["config_path"])
        cfg_path_for_plot, tmp_cfg_path, alias_note = _prepare_plot_config_path_compat(config_path_src)
        plot_cfg["checkpoint_path"] = str(c["checkpoint_path"])
        plot_cfg["config_path"] = str(cfg_path_for_plot)
        plot_cfg["output_dir"] = str(run_out_dir)
        output_prefix_effective, naming_meta = _choose_plot_prefix_with_path_guard(
            run_out_dir=run_out_dir,
            requested_prefix=run_name_safe,
            fig_ext=fig_ext,
            path_soft_limit=path_soft_limit,
        )
        plot_cfg["output_prefix"] = output_prefix_effective

        has_scatter = any(run_out_dir.glob(f"*_scatter.{fig_ext}"))
        if (skip_if_exists or force_retry_missing_only) and has_scatter:
            print(f"[plot {i}/{len(plot_targets)}] {run_name} -> SKIP (exists)")
            skipped += 1
            row = {
                "run_name": run_name,
                "run_out_dir": str(run_out_dir),
                "checkpoint_path": ckpt_path,
                "status": "skipped",
                "error": "exists",
                "has_scatter": True,
                "figure_format": fig_ext,
            }
            row.update(naming_meta)
            if previous_failed_map and ckpt_key in previous_failed_map:
                row["previous_error"] = str(previous_failed_map[ckpt_key].get("error", ""))
            plot_results.append(row)
            if tmp_cfg_path is not None:
                try:
                    tmp_cfg_path.unlink(missing_ok=True)
                except Exception:
                    pass
            continue

        print(f"[plot {i}/{len(plot_targets)}] {run_name}")
        if bool(naming_meta.get("path_shortened", False)):
            print(
                "  -> auto-shortened output prefix: "
                f"{naming_meta.get('output_prefix_original', '')} -> {naming_meta.get('output_prefix_effective', '')} "
                f"(max_path {naming_meta.get('estimated_max_path_original', 0)} -> "
                f"{naming_meta.get('estimated_max_path_effective', 0)}, limit={naming_meta.get('path_soft_limit', 0)})"
            )
            if str(naming_meta.get("name_alias_main", "")).strip():
                print(f"  -> name alias(main): {naming_meta.get('name_alias_main', '')}")
        if alias_note:
            print(f"  -> {alias_note}")
        try:
            run_scatter_eval_one(plot_cfg)
            _strip_output_prefix_in_dir(run_out_dir, prefix=output_prefix_effective)
            ok += 1
            row = {
                "run_name": run_name,
                "run_out_dir": str(run_out_dir),
                "checkpoint_path": ckpt_path,
                "status": "ok",
                "error": "",
                "has_scatter": any(run_out_dir.glob(f"*_scatter.{fig_ext}")),
                "figure_format": fig_ext,
            }
            row.update(naming_meta)
            if previous_failed_map and ckpt_key in previous_failed_map:
                row["previous_error"] = str(previous_failed_map[ckpt_key].get("error", ""))
            plot_results.append(row)
        except Exception as e:
            failed += 1
            err_text = f"{type(e).__name__}: {e}"
            print(f"  -> PLOT FAILED: {err_text}")
            row = {
                "run_name": run_name,
                "run_out_dir": str(run_out_dir),
                "checkpoint_path": ckpt_path,
                "status": "failed",
                "error": err_text,
                "has_scatter": any(run_out_dir.glob(f"*_scatter.{fig_ext}")),
                "figure_format": fig_ext,
            }
            row.update(naming_meta)
            if previous_failed_map and ckpt_key in previous_failed_map:
                row["previous_error"] = str(previous_failed_map[ckpt_key].get("error", ""))
            plot_results.append(row)
        finally:
            if tmp_cfg_path is not None:
                try:
                    tmp_cfg_path.unlink(missing_ok=True)
                except Exception:
                    pass

    return {
        "plot_requested": len(plot_targets),
        "plot_ok": ok,
        "plot_failed": failed,
        "plot_skipped": skipped,
    }, plot_results


def _resolve_effective_cfg(args: argparse.Namespace) -> Dict[str, Any]:
    cfg = dict(BATCH_EVAL_CONFIG)
    cfg["_output_dir_source"] = "path_config"

    cli_overrides = {
        "checkpoint_root": args.checkpoint_root,
        "checkpoint_root_xy": args.checkpoint_root_xy,
        "checkpoint_root_z": args.checkpoint_root_z,
        "start_time": args.start_time,
        "end_time": args.end_time,
        "time_ref": args.time_ref,
        "mode": args.mode,
        "kind_scope": args.kind_scope,
        "output_dir": args.output_dir,
        "output_csv": args.output_csv,
        "output_json": args.output_json,
        "plot_failed_only": args.plot_failed_only,
        "plot_failed_from": args.plot_failed_from,
        "recursive": args.recursive,
        "skip_existing_ok": args.skip_existing_ok,
        "interactive_select": args.interactive_select,
    }
    for k, v in cli_overrides.items():
        if v is not None:
            cfg[k] = v
            if k == "output_dir":
                cfg["_output_dir_source"] = "cli --output-dir"

    if not str(cfg.get("output_dir", "")).strip():
        cfg["output_dir"] = _default_batch_output_dir()
        cfg["_output_dir_source"] = "scatter_default_fallback"

    return cfg


def _load_model_and_config_compat(
    checkpoint_path: Path,
    config_path: Path,
    device: str,
) -> Tuple[Any, Dict[str, Any], str, str]:
    """
    Load model/config with backward-compatible model_type alias handling.
    Returns:
      wrapper, config_dict, model_type_original, model_type_used
    """
    try:
        wrapper, config_dict = load_model_and_config(str(checkpoint_path), str(config_path), device)
        mt = str(config_dict.get("model_type", ""))
        return wrapper, config_dict, mt, mt
    except ValueError as e:
        msg = str(e)
        if "Unknown model_type" not in msg:
            raise

        raw_cfg = json.loads(config_path.read_text(encoding="utf-8"))
        mt_raw = str(raw_cfg.get("model_type", "")).strip()
        mt_mapped = MODEL_TYPE_ALIASES.get(mt_raw.lower(), "")
        if not mt_mapped:
            raise

        raw_cfg["model_type"] = mt_mapped
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".json",
            delete=False,
            encoding="utf-8",
        ) as f:
            json.dump(raw_cfg, f, ensure_ascii=False, indent=2)
            temp_cfg_path = Path(f.name)

        try:
            wrapper, config_dict = load_model_and_config(
                str(checkpoint_path),
                str(temp_cfg_path),
                device,
            )
        finally:
            try:
                temp_cfg_path.unlink(missing_ok=True)
            except Exception:
                pass

        return wrapper, config_dict, mt_raw, mt_mapped


def _encode_material_batch_compat(materials_n2hw: np.ndarray, wrapper: Any) -> torch.Tensor:
    mats = np.asarray(materials_n2hw, dtype=np.float32)
    if mats.ndim != 4 or int(mats.shape[1]) != 2:
        raise ValueError(f"Expected materials shape (B,2,H,W), got {mats.shape}")

    cfg = dict(getattr(wrapper, "config", {}) or {})
    encoding_type_raw = cfg.get("material_encoding_type", cfg.get("material_encoding", "3channel"))
    encoding_type = str(encoding_type_raw).strip().lower()
    if encoding_type == "3channel_overleap":
        encoding_type = "3channel_overlap"

    use_coords = bool(cfg.get("use_coordinate_encoding", cfg.get("use_coords", False)))
    if encoding_type == "matlab_2channel":
        use_coords = False

    try:
        from forward.data import (
            encode_materials_2channel,
            encode_materials_3channel,
            encode_materials_3channel_overlap,
        )
    except ImportError:
        from data import (  # type: ignore
            encode_materials_2channel,
            encode_materials_3channel,
            encode_materials_3channel_overlap,
        )

    layer0 = mats[:, 0].astype(np.float64, copy=False)
    layer1 = mats[:, 1].astype(np.float64, copy=False)
    materials_raw = np.stack([layer0, layer1], axis=-1)  # (B,H,W,2)

    if encoding_type == "2channel":
        encoded, _ = encode_materials_2channel(materials_raw)
        coord_start = 2
    elif encoding_type in ("3channel", "3channel_amp"):
        normalize_overlap = (encoding_type == "3channel")
        try:
            encoded, _ = encode_materials_3channel(materials_raw, normalize_overlap=normalize_overlap)
        except TypeError:
            encoded, _ = encode_materials_3channel(materials_raw)
            if not normalize_overlap:
                overlap = (materials_raw[..., 0] > 0) & (materials_raw[..., 1] > 0)
                if np.any(overlap):
                    encoded[..., 1][overlap] = 1.0
                    encoded[..., 2][overlap] = 1.0
        coord_start = 3
    elif encoding_type == "3channel_overlap":
        encoded, _ = encode_materials_3channel_overlap(materials_raw)
        coord_start = 3
    elif encoding_type == "3channel_no_is":
        mats3, _ = encode_materials_3channel(materials_raw)
        encoded = np.asarray(mats3[..., 1:3], dtype=np.float64)
        coord_start = 2
    elif encoding_type == "simple_shift":
        has_0deg = (materials_raw[..., 0] > 0).astype(np.float32)
        has_90deg = (materials_raw[..., 1] > 0).astype(np.float32)
        material_values = np.zeros_like(has_0deg, dtype=np.float32)
        material_values[has_0deg > 0] = 1.0
        material_values[has_90deg > 0] = 2.0  # overlap keeps 90deg priority (same as training code)
        encoded = (material_values - 1.0)[..., None].astype(np.float64)  # {-1,0,1}
        coord_start = 1
    elif encoding_type == "matlab_2channel":
        encoded = np.asarray(materials_raw[..., :2], dtype=np.float64)
        sigma = cfg.get("matlab_material_sigma", None)
        mu = cfg.get("matlab_material_mu", None)
        if sigma is not None:
            sigma_v = float(sigma)
            if abs(sigma_v) < 1e-8:
                sigma_v = 1.0
            if mu is None:
                mu_v = float(np.mean(encoded))
            else:
                mu_v = float(mu)
            encoded = (encoded - mu_v) / sigma_v
        coord_start = 2
    else:
        encoded, _ = encode_materials_2channel(materials_raw)
        coord_start = 2

    encoded = np.asarray(encoded, dtype=np.float32)
    c_now = int(encoded.shape[-1])
    if encoding_type == "2channel":
        if c_now >= 2:
            encoded[..., :2] = encoded[..., :2] * 2.0 - 1.0
    elif encoding_type in ("3channel", "3channel_amp"):
        if c_now >= 1:
            encoded[..., 0] = encoded[..., 0] * 2.0 - 1.0
        if c_now >= 3:
            encoded[..., 1] = np.clip(encoded[..., 1], -1.0, 1.0)
            encoded[..., 2] = np.clip(encoded[..., 2], -1.0, 1.0)
    elif encoding_type == "3channel_no_is":
        if c_now >= 2:
            encoded[..., 0] = np.clip(encoded[..., 0], -1.0, 1.0)
            encoded[..., 1] = np.clip(encoded[..., 1], -1.0, 1.0)
    elif encoding_type == "simple_shift":
        # Match current training preprocessing path for simple_shift checkpoints.
        if c_now >= 1:
            encoded[..., 0] = encoded[..., 0] * 2.0 - 1.0
    elif encoding_type not in ("3channel_overlap", "matlab_2channel"):
        for i in range(min(c_now, 3)):
            encoded[..., i] = encoded[..., i] * 2.0 - 1.0

    if use_coords:
        bsz, h, w, _ = encoded.shape
        xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
        ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[::-1]
        xx, yy = np.meshgrid(xs, ys)
        rr = np.sqrt(xx ** 2 + yy ** 2).astype(np.float32)
        coords = np.stack([xx, yy, rr], axis=-1)[None, ...]  # (1,H,W,3)
        if bsz > 1:
            coords = np.repeat(coords, bsz, axis=0)
        encoded = np.concatenate([encoded, coords], axis=-1)

        if int(encoded.shape[-1]) >= int(coord_start + 3):
            encoded[..., coord_start] = encoded[..., coord_start] * 2.0 - 1.0
            encoded[..., coord_start + 1] = encoded[..., coord_start + 1] * 2.0 - 1.0
            r_max = float(np.sqrt(2.0))
            encoded[..., coord_start + 2] = (encoded[..., coord_start + 2] / r_max) * 2.0 - 1.0

    x = np.transpose(encoded, (0, 3, 1, 2)).astype(np.float32)  # (B,C,H,W)
    x_t = torch.from_numpy(x)

    model_type = str(cfg.get("model_type", "")).strip().lower()
    is_unet_family = ("unet" in model_type)
    if is_unet_family:
        target_h = int(cfg.get("target_height", 16))
        target_w = int(cfg.get("target_width", 16))
        if tuple(x_t.shape[-2:]) != (target_h, target_w):
            x_t = F.interpolate(x_t, size=(target_h, target_w), mode="bilinear", align_corners=False)

    return x_t.to(wrapper.device)


def _inference_on_validation_compat(
    wrapper: Any,
    X_val: np.ndarray,
    batch_size: int,
    return_deformed: bool = False,
) -> np.ndarray:
    model = wrapper.model
    model.eval()

    n_samples = int(X_val.shape[0])
    n_batches = (n_samples + int(batch_size) - 1) // int(batch_size)
    print(f"  推理中... ({n_batches} batches)")

    coords = None
    if bool(getattr(wrapper, "use_deformed_coords", False)) and hasattr(wrapper, "initial_coords"):
        coords = torch.from_numpy(wrapper.initial_coords.astype(np.float32)).to(wrapper.device).unsqueeze(0)

    expected_in = None
    if hasattr(wrapper, "_infer_first_conv_in_channels"):
        try:
            expected_in = wrapper._infer_first_conv_in_channels()
        except Exception:
            expected_in = None

    predictions: List[np.ndarray] = []
    with torch.no_grad():
        for bi in range(n_batches):
            start = bi * int(batch_size)
            end = min(start + int(batch_size), n_samples)
            mats = np.asarray(X_val[start:end], dtype=np.float32)

            xb = _encode_material_batch_compat(mats, wrapper)
            if expected_in is not None and int(xb.shape[1]) != int(expected_in):
                raise ValueError(
                    "Input channel mismatch after compat encoding: "
                    f"encoded_channels={int(xb.shape[1])}, expected_in_channels={int(expected_in)}, "
                    f"encoding={wrapper.config.get('material_encoding_type')}."
                )

            y = model(xb)
            if wrapper.denormalize_output:
                y = y * wrapper.disp_std + wrapper.disp_mean

            if (not return_deformed) and (coords is not None) and y.shape[1] >= 2:
                coords_use = coords
                if tuple(coords_use.shape[-2:]) != tuple(y.shape[-2:]):
                    coords_use = F.interpolate(coords_use, size=tuple(y.shape[-2:]), mode="bilinear", align_corners=False)
                y[:, :2] = y[:, :2] - coords_use

            predictions.append(y.detach().cpu().numpy().astype(np.float32))

    return np.concatenate(predictions, axis=0)


def _evaluate_one_checkpoint(
    eval_cfg: Dict[str, Any],
    checkpoint_path: Path,
    config_path: Path,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {}
    t0 = time.perf_counter()

    device = str(eval_cfg.get("device", "cuda"))
    if device == "cuda" and not torch.cuda.is_available():
        device = "cpu"

    wrapper, config_dict, model_type_original, model_type_used = _load_model_and_config_compat(
        checkpoint_path=checkpoint_path,
        config_path=config_path,
        device=device,
    )

    disp_keys_cfg = list(config_dict.get("displacement_keys", []))
    is_z_corot_model = (len(disp_keys_cfg) == 1) and ("corot_z" in str(disp_keys_cfg[0]).lower())

    required_extra_keys: List[str] = []
    optional_extra_keys: List[str] = []
    if bool(eval_cfg.get("z_abs_compare", True)) and is_z_corot_model:
        seen = set()
        for k in eval_cfg.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"]):
            ks = str(k)
            if ks not in seen:
                # z corot 评估时，abs_z 仅用于“额外对比”；缺失时应回退到 corot_z，
                # 避免整条 run 因数据键缺失直接失败。
                optional_extra_keys.append(ks)
                seen.add(ks)

    X_val, Y_val, disp_keys, extras_val = _load_validation_data_batch(
        config_dict,
        eval_cfg,
        extra_disp_keys=required_extra_keys,
        optional_extra_disp_keys=optional_extra_keys,
    )

    pred_out = _inference_on_validation_compat(
        wrapper,
        X_val,
        int(eval_cfg.get("batch_size", 256)),
        return_deformed=True,
    )

    coords_np = None
    if bool(getattr(wrapper, "use_deformed_coords", False)) and hasattr(wrapper, "initial_coords"):
        coords_np = wrapper.initial_coords.astype(np.float32)[None, ...]

    pred_disp = pred_out
    if coords_np is not None and pred_out.ndim == 4 and pred_out.shape[1] >= 2:
        pred_disp = pred_out.copy()
        pred_disp[:, :2] = pred_disp[:, :2] - coords_np

    if bool(eval_cfg.get("xy_enforce_bc", False)) and pred_disp.ndim == 4 and pred_disp.shape[1] >= 2:
        bc_type = str(eval_cfg.get("xy_bc_type", "diagonal_2point")).strip().lower()
        if bc_type == "diagonal_2point":
            pred_disp = pred_disp.copy()
            pred_disp[:, :2] = enforce_diagonal_2point_bc_xy(pred_disp[:, :2], copy=False)
            if coords_np is not None and pred_out.ndim == 4 and pred_out.shape[1] >= 2:
                pred_out = pred_out.copy()
                pred_out[:, :2] = pred_disp[:, :2] + coords_np

    r2_disp = compute_r2(Y_val.reshape(-1), pred_disp.reshape(-1))
    r2_def: Optional[float] = None
    Y_def = None
    P_def = None
    if coords_np is not None and Y_val.ndim == 4 and Y_val.shape[1] >= 2:
        Y_def = Y_val.copy()
        Y_def[:, :2] = Y_def[:, :2] + coords_np
        P_def = pred_out
        r2_def = compute_r2(Y_def.reshape(-1), P_def.reshape(-1))

    eval_space_requested = str(eval_cfg.get("eval_space", "displacement")).strip().lower()
    eval_space_used = eval_space_requested
    if eval_space_used == "auto":
        eval_space_used = "deformed" if (Y_def is not None and P_def is not None) else "displacement"
    if eval_space_used == "deformed" and (Y_def is None or P_def is None):
        eval_space_used = "displacement"

    Y_main = Y_def if eval_space_used == "deformed" else Y_val
    P_main = P_def if eval_space_used == "deformed" else pred_disp
    eval_target = eval_space_used

    # Z-model 专用：可选使用 abs_z 作为主评估目标
    r2_corot_z: Optional[float] = None
    r2_abs_z: Optional[float] = None
    if is_z_corot_model and Y_val.ndim == 4 and Y_val.shape[1] == 1:
        corot_gt = Y_val[:, 0]
        corot_pred = pred_disp[:, 0]
        r2_corot_z = compute_r2(corot_gt.reshape(-1), corot_pred.reshape(-1))

        if bool(eval_cfg.get("z_abs_compare", True)):
            abs_z = None
            for k in eval_cfg.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"]):
                if str(k) in extras_val:
                    abs_z = extras_val[str(k)]
                    break

            if abs_z is not None:
                rigid_z = (abs_z - corot_gt).astype(np.float32)
                abs_pred = (corot_pred + rigid_z).astype(np.float32)
                if bool(eval_cfg.get("z_enforce_bc", False)):
                    bc_type = str(eval_cfg.get("z_bc_type", "diagonal_2point")).strip().lower()
                    if bc_type == "diagonal_2point":
                        abs_pred = enforce_diagonal_2point_bc_z(abs_pred, copy=False)

                r2_abs_z = compute_r2(abs_z.reshape(-1), abs_pred.reshape(-1))
                if bool(eval_cfg.get("z_abs_primary", True)):
                    Y_main = abs_z
                    P_main = abs_pred
                    eval_target = "abs_z"
                else:
                    Y_main = corot_gt
                    P_main = corot_pred
                    eval_target = "corot_z"
            else:
                # 缺少 abs_z 时继续输出 corot_z 结果，不中断批量评估。
                eval_target = "corot_z"

    y_true = np.asarray(Y_main, dtype=np.float32).reshape(-1)
    y_pred = np.asarray(P_main, dtype=np.float32).reshape(-1)
    r2_main = compute_r2(y_true, y_pred)
    rmse_main = compute_rmse_flat(y_true, y_pred)
    mae_main = compute_mae_flat(y_true, y_pred)

    best_val_r2_cfg = _to_float((config_dict.get("training_results") or {}).get("best_val_r2"))
    model_type = str(config_dict.get("model_type", ""))
    material_encoding_type = str(config_dict.get("material_encoding_type", ""))
    input_channels = _to_float(config_dict.get("input_channels"))
    output_channels = _to_float(config_dict.get("output_channels"))

    row.update(
        {
            "status": "ok",
            "error": "",
            "eval_space_requested": eval_space_requested,
            "eval_space_used": eval_space_used,
            "eval_target": eval_target,
            "val_samples": int(X_val.shape[0]),
            "model_type": model_type,
            "model_type_original": model_type_original,
            "model_type_used": model_type_used,
            "material_encoding_type": material_encoding_type,
            "input_channels": int(input_channels) if input_channels is not None else "",
            "output_channels": int(output_channels) if output_channels is not None else "",
            "displacement_keys": ";".join([str(k) for k in disp_keys]),
            "best_val_r2_config": best_val_r2_cfg if best_val_r2_cfg is not None else "",
            "r2_main": float(r2_main),
            "rmse_main": float(rmse_main),
            "mae_main": float(mae_main),
            "r2_displacement_global": float(r2_disp),
            "r2_deformed_global": "" if r2_def is None else float(r2_def),
            "r2_corot_z": "" if r2_corot_z is None else float(r2_corot_z),
            "r2_abs_z": "" if r2_abs_z is None else float(r2_abs_z),
        }
    )

    row["elapsed_sec"] = round(time.perf_counter() - t0, 3)
    return row


def _read_existing_csv_rows(csv_path: Path) -> List[Dict[str, Any]]:
    if not csv_path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with csv_path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(dict(row))
    return rows


def _normalize_path_key(path_like: Any) -> str:
    return str(path_like).strip().replace("/", "\\").lower()


def _write_csv(rows: List[Dict[str, Any]], csv_path: Path) -> None:
    if not rows:
        csv_path.write_text("", encoding="utf-8")
        return

    field_order = [
        "status",
        "error",
        "run_name",
        "run_dir",
        "checkpoint_path",
        "config_path",
        "candidate_time",
        "eval_space_requested",
        "eval_space_used",
        "eval_target",
        "val_samples",
        "model_type",
        "model_type_original",
        "model_type_used",
        "material_encoding_type",
        "input_channels",
        "output_channels",
        "displacement_keys",
        "best_val_r2_config",
        "r2_main",
        "rmse_main",
        "mae_main",
        "r2_displacement_global",
        "r2_deformed_global",
        "r2_corot_z",
        "r2_abs_z",
        "elapsed_sec",
    ]

    all_keys = set(field_order)
    for r in rows:
        all_keys.update(r.keys())
    extra_keys = sorted([k for k in all_keys if k not in field_order])
    headers = field_order + extra_keys

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _safe_filename_token(text: Any, default: str = "unknown") -> str:
    token = re.sub(r"[^A-Za-z0-9._-]+", "_", str(text).strip())
    token = token.strip("._-")
    return token or default


def _short_hash_token(text: Any, n: int = 8) -> str:
    k = max(4, int(n))
    return hashlib.sha1(str(text).encode("utf-8", errors="ignore")).hexdigest()[:k]


def _estimate_plot_target_paths(run_out_dir: Path, prefix: str, fig_ext: str) -> List[Path]:
    ext = str(fig_ext).strip().lower()
    if ext not in ("svg", "png"):
        ext = "svg"
    suffixes = [
        f"_deformed_scatter.{ext}",
        f"_deformed_residual.{ext}",
        f"_deformed_scatter_0_abs_x.{ext}",
        f"_deformed_scatter_1_abs_y.{ext}",
        f"_deformed_scatter_0_corot_z.{ext}",
        f"_deformed_scatter_0_abs_z.{ext}",
        f"_deformed_corot_z_scatter.{ext}",
        f"_deformed_abs_z_scatter.{ext}",
        f"_deformed_abs_z_residual.{ext}",
        "_deformed_r2_per_sample.json",
        "_deformed_stats.json",
    ]
    return [run_out_dir / f"{prefix}{sfx}" for sfx in suffixes]


def _shorten_plot_prefix(prefix: str, max_head_len: int = 28) -> str:
    token = _safe_filename_token(prefix, default="run")
    head = token[:max_head_len].rstrip("._-") if len(token) > max_head_len else token
    if not head:
        head = "run"
    return f"{head}_{_short_hash_token(token, 8)}"


def _choose_plot_prefix_with_path_guard(
    run_out_dir: Path,
    requested_prefix: str,
    fig_ext: str,
    path_soft_limit: int,
) -> Tuple[str, Dict[str, Any]]:
    req = _safe_filename_token(requested_prefix, default="run")
    req_paths = _estimate_plot_target_paths(run_out_dir, req, fig_ext)
    req_max = max([len(str(p)) for p in req_paths], default=0)

    eff = req
    reason = ""
    eff_paths = req_paths
    eff_max = req_max

    if req_max > int(path_soft_limit):
        reason = f"path_too_long({req_max}>{int(path_soft_limit)})"
        eff = _shorten_plot_prefix(req)
        eff_paths = _estimate_plot_target_paths(run_out_dir, eff, fig_ext)
        eff_max = max([len(str(p)) for p in eff_paths], default=0)
        if eff_max > int(path_soft_limit):
            eff = f"r_{_short_hash_token(req, 12)}"
            eff_paths = _estimate_plot_target_paths(run_out_dir, eff, fig_ext)
            eff_max = max([len(str(p)) for p in eff_paths], default=0)

    ext = str(fig_ext).strip().lower()
    if ext not in ("svg", "png"):
        ext = "svg"

    alias_main = ""
    alias_channel0 = ""
    if eff != req:
        alias_main = f"{req}_deformed_scatter.{ext} -> {eff}_deformed_scatter.{ext}"
        alias_channel0 = f"{req}_deformed_scatter_0_abs_x.{ext} -> {eff}_deformed_scatter_0_abs_x.{ext}"

    meta = {
        "output_prefix_original": req,
        "output_prefix_effective": eff,
        "path_shortened": bool(eff != req),
        "path_shorten_reason": reason,
        "path_soft_limit": int(path_soft_limit),
        "estimated_max_path_original": int(req_max),
        "estimated_max_path_effective": int(eff_max),
        "name_alias_main": alias_main,
        "name_alias_channel0": alias_channel0,
    }
    return eff, meta


def _pick_row_run_name(row: Dict[str, Any]) -> str:
    run_name = str(row.get("run_name", "")).strip()
    if run_name:
        return run_name

    for key in ("model_type_used", "model_type", "model_type_original"):
        value = str(row.get(key, "")).strip()
        if value:
            return value

    run_kind = str(row.get("run_kind", "")).strip().lower()
    if run_kind in ("xy", "z"):
        return run_kind
    return "unknown_run"


def _summarize_rows_for_run(
    rows: List[Dict[str, Any]],
    run_name: str,
    csv_path: Path,
) -> Dict[str, Any]:
    ok_rows = [r for r in rows if str(r.get("status", "")).strip().lower() == "ok"]
    failed_rows = [r for r in rows if str(r.get("status", "")).strip().lower() != "ok"]

    r2_vals: List[float] = []
    rmse_vals: List[float] = []
    mae_vals: List[float] = []
    for r in ok_rows:
        v = _to_float(r.get("r2_main"))
        if v is not None:
            r2_vals.append(float(v))
        v = _to_float(r.get("rmse_main"))
        if v is not None:
            rmse_vals.append(float(v))
        v = _to_float(r.get("mae_main"))
        if v is not None:
            mae_vals.append(float(v))

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "run_name": run_name,
        "row_count": len(rows),
        "ok_count": len(ok_rows),
        "failed_count": len(failed_rows),
        "r2_main_mean": None if not r2_vals else float(np.mean(r2_vals)),
        "r2_main_min": None if not r2_vals else float(np.min(r2_vals)),
        "r2_main_max": None if not r2_vals else float(np.max(r2_vals)),
        "rmse_main_mean": None if not rmse_vals else float(np.mean(rmse_vals)),
        "mae_main_mean": None if not mae_vals else float(np.mean(mae_vals)),
        "csv_path": str(csv_path),
    }


def _write_per_run_reports(
    rows: List[Dict[str, Any]],
    out_dir: Path,
    subdir: str,
    file_prefix: str,
) -> Dict[str, Any]:
    report_dir = out_dir / str(subdir).strip() if str(subdir).strip() else out_dir
    report_dir.mkdir(parents=True, exist_ok=True)

    prefix_raw = str(file_prefix).strip()
    prefix = _safe_filename_token(prefix_raw, default="") if prefix_raw else ""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        run_name = _pick_row_run_name(row)
        grouped[run_name].append(dict(row))

    run_reports: List[Dict[str, Any]] = []
    for run_name in sorted(grouped.keys(), key=lambda x: str(x).lower()):
        run_rows = grouped[run_name]
        safe_run_name = _safe_filename_token(run_name, default="unknown_run")
        if prefix:
            run_csv = report_dir / f"{prefix}_{safe_run_name}.csv"
            run_json = report_dir / f"{prefix}_{safe_run_name}.json"
        else:
            run_csv = report_dir / f"{safe_run_name}.csv"
            run_json = report_dir / f"{safe_run_name}.json"

        _write_csv(run_rows, run_csv)
        run_summary = _summarize_rows_for_run(run_rows, run_name=run_name, csv_path=run_csv)
        run_json.write_text(json.dumps(run_summary, ensure_ascii=False, indent=2), encoding="utf-8")

        run_reports.append(
            {
                "run_name": run_name,
                "safe_run_name": safe_run_name,
                "csv_path": str(run_csv),
                "json_path": str(run_json),
                "row_count": int(run_summary["row_count"]),
                "ok_count": int(run_summary["ok_count"]),
                "failed_count": int(run_summary["failed_count"]),
            }
        )

    index_stem = f"{prefix}_index" if prefix else "index"
    index_json = report_dir / f"{index_stem}.json"
    index_payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "report_dir": str(report_dir),
        "run_count": len(run_reports),
        "runs": run_reports,
    }
    index_json.write_text(json.dumps(index_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "report_dir": str(report_dir),
        "run_count": len(run_reports),
        "runs": run_reports,
        "index_json": str(index_json),
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="按时间窗口批量评估 forward checkpoint 并导出 R2 CSV")
    p.add_argument("--checkpoint-root", type=str, default=None)
    p.add_argument("--checkpoint-root-xy", type=str, default=None)
    p.add_argument("--checkpoint-root-z", type=str, default=None)
    p.add_argument("--start-time", type=str, default=None)
    p.add_argument("--end-time", type=str, default=None)
    p.add_argument("--time-ref", type=str, default=None, choices=["max_file_mtime", "dir_mtime"])
    p.add_argument("--mode", type=str, default=None, choices=["eval", "plot", "eval_and_plot", "list", "interactive"])
    p.add_argument("--kind-scope", type=str, default=None, choices=["both", "xy", "z"])
    p.add_argument("--recursive", action="store_true")
    p.add_argument("--output-dir", type=str, default=None)
    p.add_argument("--output-csv", type=str, default=None)
    p.add_argument("--output-json", type=str, default=None)
    p.add_argument("--plot-failed-only", dest="plot_failed_only", action="store_true")
    p.add_argument("--no-plot-failed-only", dest="plot_failed_only", action="store_false")
    p.add_argument("--plot-failed-from", type=str, default=None)
    p.add_argument("--skip-existing-ok", dest="skip_existing_ok", action="store_true")
    p.add_argument("--no-skip-existing-ok", dest="skip_existing_ok", action="store_false")
    p.add_argument("--interactive-select", dest="interactive_select", action="store_true")
    p.add_argument("--no-interactive-select", dest="interactive_select", action="store_false")
    p.set_defaults(skip_existing_ok=None)
    p.set_defaults(interactive_select=None)
    p.set_defaults(plot_failed_only=None)
    return p


def main() -> None:
    args = _build_arg_parser().parse_args()
    cfg = _resolve_effective_cfg(args)
    out_dir = Path(str(cfg["output_dir"])).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg["output_dir"] = str(out_dir)

    print("=" * 70)
    print(f"script_file: {Path(__file__).resolve()}")
    print(f"output_dir_source: {cfg.get('_output_dir_source', 'unknown')}")
    print(f"output_dir_effective: {out_dir}")
    print("=" * 70)

    mode = str(cfg.get("mode", "eval")).strip().lower()
    # If user does not pass --mode, enter interactive mode selector first.
    if args.mode is None:
        mode = "interactive"
    if mode not in ("eval", "plot", "eval_and_plot", "list", "interactive"):
        raise ValueError(f"Invalid mode={mode!r}, must be one of eval/plot/eval_and_plot/list/interactive")
    interactive_select = bool(cfg.get("interactive_select", False))
    if mode == "interactive":
        sub_default = str(cfg.get("interactive_default_submode", "eval_and_plot")).strip().lower()
        mode = _interactive_pick_submode(default_mode=sub_default)
        interactive_select = True

    eval_cfg_template = dict(SCATTER_DEFAULT_CONFIG)
    eval_cfg_template.setdefault("downsample_batch_size", 2000)
    eval_cfg_template.setdefault("npz_memmap_fallback", True)
    eval_cfg_template.setdefault("npz_memmap_tmp_dir", None)
    eval_cfg_template.setdefault("deduplicate_by_sample_key", True)
    eval_cfg_template.setdefault("val_key_match_min_ratio", 0.995)
    eval_cfg_template.pop("models", None)

    cfg_data_paths = [str(p).strip() for p in list(cfg.get("data_paths", []) or []) if str(p).strip()]
    if cfg_data_paths:
        eval_cfg_template["data_paths"] = cfg_data_paths
        print(f"[cfg] using data_paths override from top config: {len(cfg_data_paths)} files")

    eval_cfg_template["data_paths"] = [str(p).strip() for p in list(eval_cfg_template.get("data_paths", [])) if str(p).strip()]
    if not eval_cfg_template.get("data_paths"):
        print("[cfg] global fallback data_paths is empty; will read data_path/data_paths from each run config.json")
    scan_roots = _collect_scan_roots(cfg)
    if not scan_roots:
        raise ValueError("No checkpoint root configured. Please set checkpoint_root_xy / checkpoint_root_z / checkpoint_root.")
    for kind_hint, scan_root in scan_roots:
        if not scan_root.exists():
            raise FileNotFoundError(f"checkpoint root ({kind_hint}) not found: {scan_root}")

    start_dt = _parse_time(cfg.get("start_time"))
    end_dt = _parse_time(cfg.get("end_time"))
    if (start_dt is not None) and (end_dt is not None) and start_dt > end_dt:
        raise ValueError("start_time cannot be later than end_time")

    out_csv = out_dir / str(cfg["output_csv"])
    out_json = out_dir / str(cfg["output_json"])
    catalog_csv = out_dir / str(cfg.get("catalog_csv", "run_catalog.csv"))

    print("=" * 70)
    print("Forward batch evaluate / plot")
    print("=" * 70)
    print(f"mode: {mode}")
    print("checkpoint_roots:")
    for kind_hint, scan_root in scan_roots:
        print(f"  - [{kind_hint}] {scan_root}")
    print(f"time range: [{start_dt}, {end_dt}]")
    print(f"time_ref: {cfg.get('time_ref')}")
    print(f"recursive: {bool(cfg.get('recursive', False))}")
    print("eval config source: evaluate_forward_scatter.py::EVAL_CONFIG")
    print(f"device: {eval_cfg_template.get('device')}  batch_size: {eval_cfg_template.get('batch_size')}")
    print(f"eval_space: {eval_cfg_template.get('eval_space')}")
    print(f"data_paths: {len(eval_cfg_template.get('data_paths', []))} files")
    print(f"skip_existing_ok: {bool(cfg.get('skip_existing_ok', True))}")
    print(f"plot_failed_only: {bool(cfg.get('plot_failed_only', False))}")
    print(f"output_dir: {out_dir}")
    kind_scope = str(cfg.get("kind_scope", "both")).strip().lower()
    if kind_scope not in ("both", "xy", "z"):
        kind_scope = "both"
    if interactive_select:
        kind_scope = _interactive_pick_kind_scope(default_scope=kind_scope)
    print(f"kind_scope: {kind_scope}")

    candidates_all: List[Dict[str, Any]] = []
    for kind_hint, scan_root in scan_roots:
        one = _find_candidates(
            root=scan_root,
            recursive=bool(cfg.get("recursive", False)),
            time_ref=str(cfg.get("time_ref", "max_file_mtime")),
        )
        for c in one:
            c["scan_kind_hint"] = kind_hint
        candidates_all.extend(one)
    candidates = _merge_candidates_unique(candidates_all)
    selected_time = _filter_by_time(candidates, start_time=start_dt, end_time=end_dt)
    selected = _enrich_candidates_with_meta(selected_time)
    for c in selected:
        if str(c.get("run_kind", "")).strip().lower() == "unknown":
            hint = str(c.get("scan_kind_hint", "")).strip().lower()
            if hint in ("xy", "z"):
                c["run_kind"] = hint
    if kind_scope in ("xy", "z"):
        selected = [c for c in selected if str(c.get("run_kind", "")).strip().lower() == kind_scope]
    _write_catalog_csv(selected, catalog_csv)

    print(f"candidates found: total={len(candidates)}, in_time_window={len(selected)}")
    print(f"run catalog exported: {catalog_csv}")
    _print_group_summary(selected, "[catalog] grouped by kind/batch_size")

    plot_xy_candidates_override: Optional[List[Dict[str, Any]]] = None
    plot_z_candidates_override: Optional[List[Dict[str, Any]]] = None

    if interactive_select:
        if mode in ("eval", "eval_and_plot"):
            eval_candidates = _interactive_select_candidates(selected, purpose="eval", forced_kind=None)
        else:
            eval_candidates = []

        if mode in ("plot", "eval_and_plot"):
            plot_xy_candidates_override = _interactive_select_candidates(selected, purpose="plot_xy", forced_kind="xy")
            plot_z_candidates_override = _interactive_select_candidates(selected, purpose="plot_z", forced_kind="z")
    else:
        eval_selector = dict(cfg.get("eval_selector", {}) or {})
        if _selector_has_any_rule(eval_selector):
            eval_candidates = _select_candidates(selected, eval_selector)
        else:
            eval_candidates = list(selected)
    print(f"[eval-select] selected runs: {len(eval_candidates)}")
    _print_group_summary(eval_candidates, "[eval-select] grouped by kind/batch_size")

    if mode == "list":
        summary = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "mode": mode,
            "checkpoint_roots": {k: str(p) for k, p in scan_roots},
            "kind_scope": kind_scope,
            "start_time": None if start_dt is None else start_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "end_time": None if end_dt is None else end_dt.strftime("%Y-%m-%d %H:%M:%S"),
            "total_candidates": len(candidates),
            "selected_by_time": len(selected),
            "selected_by_eval_selector": len(eval_candidates),
            "catalog_csv": str(catalog_csv),
        }
        out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print("=" * 70)
        print(f"Summary exported: {out_json}")
        print("=" * 70)
        return

    rows: List[Dict[str, Any]] = []
    skipped_existing_count = 0
    do_eval = mode in ("eval", "eval_and_plot")

    existing_ok_by_ckpt: Dict[str, Dict[str, Any]] = {}
    skip_existing_ok = bool(cfg.get("skip_existing_ok", True))
    if do_eval and skip_existing_ok and out_csv.exists():
        try:
            existing_rows = _read_existing_csv_rows(out_csv)
            for r in existing_rows:
                ck = _normalize_path_key(r.get("checkpoint_path", ""))
                st = str(r.get("status", "")).strip().lower()
                if ck and st == "ok":
                    existing_ok_by_ckpt[ck] = dict(r)
            print(
                f"[resume] loaded existing CSV: total_rows={len(existing_rows)}, "
                f"reusable_ok={len(existing_ok_by_ckpt)}"
            )
        except Exception as e:
            print(f"[resume] failed to read existing CSV, disable skip: {e}")
            existing_ok_by_ckpt = {}

    if do_eval:
        for i, c in enumerate(eval_candidates, start=1):
            run_name = str(c["run_name"])
            ckpt = Path(c["checkpoint_path"])
            cfg_path = Path(c["config_path"])
            ctime = c["candidate_time"]

            print("-" * 70)
            print(f"[{i}/{len(eval_candidates)}] {run_name}")
            print(f"  time={ctime}  ckpt={ckpt}")

            base_row = {
                "run_name": run_name,
                "run_kind": str(c.get("run_kind", "")),
                "batch_size": "" if c.get("batch_size", None) is None else int(c.get("batch_size")),
                "run_dir": str(c["run_dir"]),
                "checkpoint_path": str(ckpt),
                "config_path": str(cfg_path),
                "candidate_time": ctime.strftime("%Y-%m-%d %H:%M:%S"),
            }

            ckpt_key = _normalize_path_key(ckpt)
            if skip_existing_ok and ckpt_key in existing_ok_by_ckpt:
                row = dict(existing_ok_by_ckpt[ckpt_key])
                row.update(base_row)
                row["status"] = "ok"
                row["error"] = ""
                rows.append(row)
                skipped_existing_count += 1
                _write_csv(rows, out_csv)
                r2_prev = _to_float(row.get("r2_main"))
                if r2_prev is None:
                    print("  -> SKIPPED (existing ok result)")
                else:
                    print(f"  -> SKIPPED (existing ok result, R2(main)={r2_prev:.6f})")
                print(f"  -> progress saved: {out_csv}")
                continue

            try:
                eval_cfg = dict(eval_cfg_template)
                eval_cfg["checkpoint_path"] = str(ckpt)
                eval_cfg["config_path"] = str(cfg_path)
                eval_row = _evaluate_one_checkpoint(eval_cfg, ckpt, cfg_path)
                row = dict(base_row)
                row.update(eval_row)
                print(
                    "  -> R2(main)={:.6f}, R2(disp)={:.6f}, elapsed={}s".format(
                        float(row["r2_main"]),
                        float(row["r2_displacement_global"]),
                        row["elapsed_sec"],
                    )
                )
            except Exception as e:
                row = dict(base_row)
                row.update(
                    {
                        "status": "failed",
                        "error": f"{type(e).__name__}: {e}",
                        "elapsed_sec": "",
                    }
                )
                print(f"  -> FAILED: {row['error']}")
                print(traceback.format_exc(limit=2))

            rows.append(row)
            _write_csv(rows, out_csv)
            print(f"  -> progress saved: {out_csv}")

    ok_rows = [r for r in rows if r.get("status") == "ok"]
    failed_rows = [r for r in rows if r.get("status") != "ok"]

    do_plot = mode in ("plot", "eval_and_plot")
    plot_pool: List[Dict[str, Any]] = list(selected)
    plot_failed_only = bool(cfg.get("plot_failed_only", False))
    prev_failed_map: Dict[str, Dict[str, Any]] = {}
    if do_plot and mode == "eval_and_plot" and bool(cfg.get("plot_only_successful_eval", True)):
        ok_ckpt = {_normalize_path_key(r.get("checkpoint_path", "")) for r in ok_rows}
        plot_pool = [c for c in selected if _normalize_path_key(c.get("checkpoint_path", "")) in ok_ckpt]
    elif do_plot and mode == "plot" and bool(cfg.get("plot_only_successful_eval", True)) and out_csv.exists():
        try:
            prev_rows = _read_existing_csv_rows(out_csv)
            ok_ckpt = {
                _normalize_path_key(r.get("checkpoint_path", ""))
                for r in prev_rows
                if str(r.get("status", "")).strip().lower() == "ok"
            }
            plot_pool = [c for c in selected if _normalize_path_key(c.get("checkpoint_path", "")) in ok_ckpt]
            print(f"[plot] filtered by existing successful eval rows: {len(plot_pool)}")
        except Exception as e:
            print(f"[plot] failed to read previous CSV for success filter, fallback all selected: {e}")

    if do_plot and plot_failed_only:
        failed_from_text = str(cfg.get("plot_failed_from", "")).strip()
        failed_from = Path(failed_from_text) if failed_from_text else (out_dir / str(cfg.get("plot_status_json", "plot_status.json")))
        prev_failed_map = _load_plot_failures(failed_from)
        if not prev_failed_map:
            print(f"[plot-failed-only] no previous failed records found: {failed_from}")
            plot_pool = []
        else:
            before_n = len(plot_pool)
            plot_pool = [
                c for c in plot_pool
                if _normalize_path_key(c.get("checkpoint_path", "")) in prev_failed_map
            ]
            print(f"[plot-failed-only] filtered {before_n} -> {len(plot_pool)} using {failed_from}")

    plot_stats = {
        "plot_requested": 0,
        "plot_ok": 0,
        "plot_failed": 0,
        "plot_skipped": 0,
    }
    plot_status_json = out_dir / str(cfg.get("plot_status_json", "plot_status.json"))
    plot_failed_json = out_dir / str(cfg.get("plot_failed_json", "plot_failed_reasons.json"))
    plot_results: List[Dict[str, Any]] = []
    if do_plot:
        plot_stats, plot_results = _run_selected_plots(
            candidates=plot_pool,
            cfg=cfg,
            eval_cfg_template=eval_cfg_template,
            out_dir=out_dir,
            plot_xy_candidates=plot_xy_candidates_override,
            plot_z_candidates=plot_z_candidates_override,
            previous_failed_map=prev_failed_map if prev_failed_map else None,
            force_retry_missing_only=plot_failed_only and bool(cfg.get("plot_retry_missing_only", True)),
        )

        status_payload = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "mode": mode,
            "plot_failed_only": plot_failed_only,
            "plot_retry_missing_only": bool(cfg.get("plot_retry_missing_only", True)),
            "summary": dict(plot_stats),
            "results": plot_results,
        }
        plot_status_json.write_text(json.dumps(status_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        failed_plot_rows = [r for r in plot_results if str(r.get("status", "")).lower() == "failed"]
        failed_payload = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "failed_count": len(failed_plot_rows),
            "failures": failed_plot_rows,
        }
        plot_failed_json.write_text(json.dumps(failed_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[plot] status json: {plot_status_json}")
        print(f"[plot] failed json: {plot_failed_json}")

    per_run_export: Dict[str, Any] = {
        "report_dir": "",
        "run_count": 0,
        "runs": [],
        "index_json": "",
        "source": "none",
    }
    save_per_run_reports = bool(cfg.get("save_per_run_reports", cfg.get("save_per_model_reports", False)))
    if save_per_run_reports:
        rows_for_export = list(rows)
        per_run_source = "none"
        if rows_for_export:
            per_run_source = "current_run"
        elif out_csv.exists():
            try:
                rows_for_export = _read_existing_csv_rows(out_csv)
                per_run_source = "existing_csv"
            except Exception as e:
                print(f"[per-run] failed to read {out_csv}: {e}")
                rows_for_export = []
                per_run_source = "read_failed"

        if rows_for_export:
            per_run_export = _write_per_run_reports(
                rows=rows_for_export,
                out_dir=out_dir,
                subdir=str(cfg.get("per_run_subdir", cfg.get("per_model_subdir", "by_run"))),
                file_prefix=str(cfg.get("per_run_file_prefix", cfg.get("per_model_file_prefix", ""))),
            )
            per_run_export["source"] = per_run_source
            print(
                f"[per-run] exported {per_run_export.get('run_count', 0)} run files -> "
                f"{per_run_export.get('report_dir', '')}"
            )
        else:
            per_run_export["source"] = per_run_source
            print("[per-run] no rows available, skip export.")

    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "mode": mode,
        "checkpoint_roots": {k: str(p) for k, p in scan_roots},
        "kind_scope": kind_scope,
        "start_time": None if start_dt is None else start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "end_time": None if end_dt is None else end_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "total_candidates": len(candidates),
        "selected_by_time": len(selected),
        "selected_by_eval_selector": len(eval_candidates),
        "skipped_existing_ok": int(skipped_existing_count),
        "evaluated_now": int(max(0, len(eval_candidates) - skipped_existing_count) if do_eval else 0),
        "success_count": len(ok_rows),
        "failed_count": len(failed_rows),
        "r2_main_mean": None if not ok_rows else float(np.mean([float(r["r2_main"]) for r in ok_rows])),
        "r2_main_min": None if not ok_rows else float(np.min([float(r["r2_main"]) for r in ok_rows])),
        "r2_main_max": None if not ok_rows else float(np.max([float(r["r2_main"]) for r in ok_rows])),
        "csv_path": str(out_csv),
        "catalog_csv": str(catalog_csv),
        "plot_failed_only": bool(plot_failed_only),
        "plot_status_json": "" if not do_plot else str(plot_status_json),
        "plot_failed_json": "" if not do_plot else str(plot_failed_json),
        "per_run_reports_enabled": save_per_run_reports,
        "per_run_report_dir": str(per_run_export.get("report_dir", "")),
        "per_run_count": int(per_run_export.get("run_count", 0)),
        "per_run_index_json": str(per_run_export.get("index_json", "")),
        "per_run_names": [str(m.get("run_name", "")) for m in list(per_run_export.get("runs", []))],
        "per_run_source": str(per_run_export.get("source", "none")),
    }
    summary.update(plot_stats)
    out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 70)
    if do_eval:
        print(f"CSV exported: {out_csv}")
    print(f"Summary exported: {out_json}")
    print(
        "done: eval_success={} eval_failed={} skipped_existing_ok={} | plot_ok={} plot_failed={} plot_skipped={}".format(
            summary["success_count"],
            summary["failed_count"],
            summary["skipped_existing_ok"],
            summary["plot_ok"],
            summary["plot_failed"],
            summary["plot_skipped"],
        )
    )
    print("=" * 70)


if __name__ == "__main__":
    main()
