#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
前向模型评估脚本 - 生成 Pred vs Target 散点图（带密度着色）

功能：
1. 加载训练好的前向模型 checkpoint
2. 在验证集上推理
3. 生成带密度着色的 Pred vs Target 散点图
4. 计算 R2 并标注
5. 导出数据为 .mat/.csv 供 Origin/MATLAB 使用

使用方法：
    python function/evaluate_forward_scatter.py

输出：
    - eval_scatter.svg: 散点图（矢量）
    - eval_scatter_data.mat: MATLAB 数据
    - eval_scatter_data.csv: Origin 数据
"""

import sys
from pathlib import Path
import json
from typing import Dict, List, Optional, Tuple
from collections import defaultdict, deque
import numpy as np
import torch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors
from scipy.io import savemat
import math
import hashlib

SAMPLE_KEYS_NPZ_KEY = "sample_keys"
SAMPLE_KEYS_ALGO = "sha256(uint8(materials>0))"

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
    # repo layout: shcolar/3D_LCE_plate/inverse_design/framework/forward_wrapper.py
    from inverse_design.framework.forward_wrapper import ForwardModelWrapper
except Exception:
    # legacy layout compatibility (e.g., Desktop/inverse_design/framework/...)
    from framework.forward_wrapper import ForwardModelWrapper


# ============================================================
# 配置区（纯字典配置，无命令行参数）
# ============================================================
#
# 📋 使用说明：
# 1. 直接修改下方 EVAL_CONFIG 字典中的参数
# 2. 无需命令行参数，所有配置在代码中集中管理
# 3. 修改后直接运行：python function/evaluate_forward_scatter.py
#
# 🔧 常见修改：
#   - 改模型路径: "checkpoint_path", "config_path"
#   - 改数据路径: "data_paths"
#   - 改输出目录: "output_dir", "output_prefix"
#   - 改图表风格: "figsize", "dpi", "cmap", "point_size", "alpha"
#   - 改设备: "device" (cuda/cpu)
#
# ⚠️ 重要：
#   - train_ratio 和 val_ratio 必须与训练时完全一致！
#   - random_seed 必须与训练时一致（通常是 42）！
#   - 这两点直接影响验证集的划分结果
#
# ============================================================

EVAL_CONFIG = {
    # -------------------- 模型配置 --------------------
    # 你需要同时评估 xy 和 z（两个不同模型）时，用 models 一次跑完（推荐）
    "models": [
        {
            "name": "xy",
            "checkpoint_path": r"E:\results\checkpoints\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1227\best_model.pth",
            "config_path": r"E:\results\checkpoints\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1227\config.json",
            "output_prefix": "xy_model",
            # 推荐设为 None：脚本会自动检测与 checkpoint 同目录的 val_indices.npz
            "val_indices_path": None,
        },
        {
            "name": "z",
            "checkpoint_path": r"E:\results\checkpoints\1145.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0104\best_model.pth",
            "config_path": r"E:\results\checkpoints\1145.-3in-uz-enc3c-mse-unet16_z_light-1e3-wd1e3-bc0-bs128-s42-0104\config.json",
            "output_prefix": "z_model",
            "val_indices_path": None,
        },
    ],

    # 单模型（兼容旧写法）：把 models 删掉/设为 None，然后配置下面两项
    # "checkpoint_path": r"E:\results\checkpoints\xxx\best_model.pth",
    # "config_path": r"E:\results\checkpoints\xxx\config.json",

    # -------------------- 数据配置 --------------------
    "data_paths": [
        r"E:\data\deduplicate\deduped_temp1_materials_abs&corot.npz",
        r"E:\data\deduplicate\deduped_temp2_materials_corot&abs.npz",
        r"E:\data\deduplicate\deduped_temp3_materials_abs&corot.npz",
        r"E:\data\deduplicate\deduped_temp4_materials_corot&abs.npz",
        # r"E:\data\temp4_duichen_mesh_random_15x15_100000_20251205_frame10_12k.npz",
        # r"E:\data\temp2_duichen_mesh_random_15x15_100000_20251205_frame1_10k.npz",
        # r"C:\Users\Administrator\Desktop\inverse_design\framework\synthetic_targets\synthetic_targets_16x16.npz",
    ],
    "train_ratio": 0.9,        # 训练集比例（与训练时一致）
    "val_ratio": 0.1,          # 验证集比例（与训练时一致）
    "random_seed": 42,         # 随机种子（必须与训练时一致！）
    # ⭐ 新增：直接加载训练时保存的验证集索引文件（推荐！100%保证与训练一致）
    # 设为 None 则使用传统的 seed + ratio 重新计算方式
    # 多模型模式下建议在每个 model 里单独设置 val_indices_path（或 None 自动检测）
    "val_indices_path": None,  # 例如: r"E:\results\checkpoints\xxx\val_indices.npz"
    # 是否优先使用 checkpoint 同目录 config.json 中记录的切分参数（更不容易配错）
    "prefer_config_split": True,
    # 跨多个 npz 合并时按 sample_key 去重（建议开启，避免 train/val 内容重叠）
    "deduplicate_by_sample_key": True,
    # val_sample_keys 匹配阈值（低于该比例时回退到 seed+ratio）
    "val_key_match_min_ratio": 0.995,
    # 是否做与训练类似的异常样本过滤（训练脚本可能启用；不启用会导致 R2 略低）
    "enable_outlier_filter": True,
    "outlier_threshold": 3.0,

    # -------------------- 输出配置 --------------------
    "output_dir": r"E:\results\eval_forward\unet_3channel",
    "output_prefix": "model",  # 单模型模式的输出文件前缀（多模型会被各自覆盖）

    # -------------------- 图表配置 --------------------
    "figsize": (7, 6),         # 图片尺寸
    "dpi": 600,                # 分辨率
    "figure_format": "svg",    # "svg" | "png"
    "cmap": "viridis",         # 密度着色 colormap
    "show_title": True,
    "show_colorbar_label": True,
    "point_size": 2,           # 点大小
    "alpha": 0.8,              # 透明度
    # 绘图方式：
    #   - "hexbin": 推荐（最快，适合百万点）
    #   - "scatter_hist": 散点 + 2D 直方图密度着色（比 KDE 快很多）
    #   - "kde": 旧版 KDE（最慢，仅用于兼容）
    "plot_method": "hexbin",
    "plot_max_points": 200000,   # 20M+ 点强烈建议限制绘图点数（可复现抽样）
    "plot_seed": 0,            # 仅在 plot_max_points 生效时用于可复现抽样
    # 绘图采样方式：
    # - "uniform": 均匀随机抽样（默认传统方式，离群点占比与全量一致）
    # - "density": 按密度加权抽样（更偏向高密度主云团，稀疏离群点更少，论文图更“聚拢”）
    "plot_sample_mode": "density",
    "plot_density_bins": 220,           # density 模式下 2D 直方图 bins（越大越精细，越慢）
    # 抽样权重：p(point) ∝ (bin_count ** alpha)
    # - alpha=0: 退化为“均匀抽样”（但仍可配合 ignore_outside 只在视窗内抽）
    # - 0<alpha<1: 轻度偏向高密度区域
    # - alpha=1: 中等偏向高密度区域
    # - alpha>1: 强烈偏向高密度区域（离群点更少，论文图更“聚”）
    "plot_density_alpha": 1.6,
    "plot_density_premax": 2000000,     # density 模式的预抽样上限（先均匀抽到该规模，再做密度加权）
    "plot_density_ignore_outside": True,  # True: 仅在坐标轴范围内做密度抽样（更稳）
    # 图中 N 的显示方式：
    #   - "plot": 仅显示参与绘图的点数（<= plot_max_points）
    #   - "total": 显示全量点数（用于计算 R2/RMSE/MAE 的点数）
    #   - "both": 同时显示 total 与 plot（推荐，避免误解）
    "annotate_n_mode": "both",
    "annotate_error_metrics": True,
    "annotate_r2_box": False,
    "annotate_r2_fontsize": 14,   # R² 标注字号（建议 13-16）
    "annotate_metrics_fontsize": 11,  # RMSE/MAE/N 标注字号
    "axis_clip_percentile": (1, 99),  # 去除极端离群点，避免坐标轴被拉爆
    "fixed_axis_limits": None,   # 论文风格固定范围；设为 None 则用 axis_clip_percentile 自动估计
    # 可选：为不同模型/分量指定不同坐标轴范围（优先级高于 fixed_axis_limits）
    # - XY 模型：用于 ux/uy 的 Pred vs Target 图
    # - Z 模型：分别用于 abs_z / corot_z 的 Pred vs Target 图
    "fixed_axis_limits_xy": (-25, 50),       # 例如 (-40.0, 40.0)
    "fixed_axis_limits_z_abs": (-25.0, 25.0),    # 例如 (-25.0, 25.0)
    "fixed_axis_limits_z_corot": (-15.0, 15.0),  # 例如 (-15.0, 15.0)
    "hexbin_gridsize": 180,    # hexbin 网格密度（越大越细，越慢）
    # hexbin 的密度显示：推荐 PowerNorm（视觉更接近“真实密度”，不夸大稀疏离群点；也不完全淹没低密度区）
    # - 不建议用 "log"：会把 1 个点与 1 万个点“拉得太近”，视觉上显得更散
    # - 不建议纯线性：会让低密度区几乎不可见
    "hexbin_bins": None,       # 建议保持 None（用 norm 控制密度显示）
    "hexbin_norm": "log",    # "power"（默认）| "log" | "linear"
    "hexbin_power_gamma": 0.5, # PowerNorm(gamma=0.3)
    "scatter_hist_bins": 220,  # scatter_hist 的 2D bins
    "save_residual_plot": True,
    "residual_hist_bins": 240,
    "residual_max_points": 2000000,
    "residual_hexbin_norm": "power",     # 与主图保持一致
    "residual_hexbin_power_gamma": 0.4,

    # -------------------- 其他 --------------------
    "device": "cuda",
    "batch_size": 256,

    # -------------------- 导出配置 --------------------
    "export_enabled": True,
    "export_max_points": 200000,  # 导出点数上限（避免 CSV/MAT 巨大且极慢）；None=全量导出
    "export_seed": 0,
    "export_density": True,       # 是否导出 density 列（使用 2D 直方图近似）
    "export_density_bins": 220,

    # -------------------- 评估口径 --------------------
    # 若训练使用 use_deformed_coords=True，则训练时 R2 可能是在“变形坐标空间”(x+ux, y+uy)算的；
    # 这里可选：
    #   - "displacement": 在纯位移(ux,uy)空间评估（更物理）
    #   - "deformed": 在变形坐标空间评估（更贴近训练脚本的 best_val_r2）
    "eval_space": "deformed",

    # -------------------- Z 专用：abs_z 评价与 corot_z 同时输出 --------------------
    # 典型流程：模型预测 corot_z，然后用 rigid_z_gt 复原 abs_z_pred = corot_z_pred + rigid_z_gt，再与 abs_z_gt 对比。
    # 这样能得到两个结果：corot_z（模型直接输出）与 abs_z（最终物理位移，用于论文展示）。
    "z_abs_compare": True,
    "z_abs_primary": True,  # True: z 模型主图使用 abs_z；同时额外输出 corot_z
    "abs_z_keys": ["disp_abs_z", "disp_abs_z_16x16"],
    "rigid_z_keys": ["disp_rigid_z", "disp_rigid_z_16x16"],  # 可选：若不存在则用 abs_z - corot_z
    "z_export_both": True,

    # -------------------- Z 专用：推理阶段硬约束边界条件（仅对 abs_z 评价生效） --------------------
    # 目标：让预测的 abs_z_pred 满足 Abaqus 中的 diagonal_2point BC（仅少量点约束，避免“看起来很散”）
    # - 点(0,0): uz=0
    # - 点(15,15): uz=0
    # - 点(0,15) 与 点(15,0): uz 相等（取两者平均）
    #
    # 注意：若模型输出的是 corot_z，则该 BC 通常定义在 abs_z（全局坐标）上；因此这里只对 abs_z_pred 生效。
    "z_enforce_bc": True,          # True: 对 abs_z_pred 做硬投影；False: 不做约束（仅评估）
    "z_bc_type": "diagonal_2point", # 目前仅实现 diagonal_2point

    # -------------------- XY 专用：推理阶段硬约束边界条件（可选） --------------------
    # 用途：评估/作图时让 XY 预测满足 Abaqus 中的 diagonal_2point BC（只约束少量点）
    # diagonal_2point:
    # - 点(0,0): ux=uy=0
    # - 点(15,15): ux=uy（取两者平均）
    "xy_enforce_bc": True,
    "xy_bc_type": "diagonal_2point",

}


# ============================================================
# 工具函数
# ============================================================

def compute_data_hash(data: np.ndarray, algorithm: str = 'md5') -> str:
    """计算数据的哈希值，用于验证数据一致性

    Args:
        data: 输入数组
        algorithm: 哈希算法 ('md5' 或 'sha256')

    Returns:
        哈希字符串
    """
    data_bytes = np.asarray(data).tobytes()
    if algorithm == 'sha256':
        return hashlib.sha256(data_bytes).hexdigest()
    else:
        return hashlib.md5(data_bytes).hexdigest()


def compute_sample_keys_from_materials_n2hw(
    materials_n2hw: np.ndarray,
    progress_prefix: str = "",
    progress_every_percent: int = 5,
) -> np.ndarray:
    """Compute per-sample sha256 keys from (N,2,H,W) materials."""
    mats = np.asarray(materials_n2hw, dtype=np.float32)
    mats_u8 = (mats > 0).astype(np.uint8, copy=False)
    mats_u8 = np.ascontiguousarray(mats_u8)

    n = int(mats_u8.shape[0])
    keys = []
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


def load_model_and_config(checkpoint_path: str, config_path: str, device: str):
    """
    加载模型和配置（使用 ForwardModelWrapper，保证评估口径与训练一致）

    说明：之前的脚本在评估时只做了 encode_materials_*，但缺少训练时的关键预处理：
      - 输入通道归一化（如 is_LCE: 0/1 -> -1/1）
      - 可选坐标通道与其归一化
      - use_deformed_coords=True 时：输出从变形坐标转换为纯位移（减去 initial_coords）
    这些不一致会直接导致散点图“形状怪 + R2 极端为负”。
    """
    wrapper = ForwardModelWrapper(
        checkpoint_path=checkpoint_path,
        config_path=config_path,
        device=device,
        denormalize_output=True,
    )
    return wrapper, dict(wrapper.config)


def _normalize_materials_to_N2HW(materials_raw: np.ndarray) -> np.ndarray:
    """将材料统一成 (N, 2, 15, 15)；保持 layer1 取值 {0,2}（不要强制改成 {0,1}）。"""
    arr = np.asarray(materials_raw)
    if arr.ndim != 4:
        raise ValueError(f"材料数组维度异常: {arr.shape}")

    # 常见：MATLAB (H,W,2,N) -> (N,H,W,2)
    if arr.shape[-1] != 2:
        arr = np.transpose(arr, (3, 0, 1, 2))

    # 兜底：若仍不是 (N,H,W,2)，尝试转置
    if arr.shape[-1] != 2 and arr.shape[2] == 2:
        arr = np.transpose(arr, (0, 1, 3, 2))

    if arr.shape[-1] != 2:
        raise ValueError(f"无法识别材料数组: {arr.shape}")

    N, H, W, _ = arr.shape
    if (H, W) != (15, 15):
        raise ValueError(f"材料网格应为 15x15，实际 {(H, W)}")

    mats = np.transpose(arr, (0, 3, 1, 2)).astype(np.float32)  # (N,2,15,15)
    return mats


def _to_nhw(field: np.ndarray, n_samples: int) -> np.ndarray:
    """将位移字段统一成 (N,H,W)。"""
    arr = np.asarray(field)
    if arr.ndim == 4:
        arr = np.squeeze(arr)

    if arr.ndim != 3:
        raise ValueError(f"位移场维度异常: {arr.shape}")

    H0, W0 = int(arr.shape[0]), int(arr.shape[1])
    if (H0, W0) in [(61, 61), (16, 16)]:
        # (H,W,N)
        nhw = np.transpose(arr, (2, 0, 1))
    else:
        # (N,H,W)
        nhw = arr

    if int(nhw.shape[0]) != int(n_samples):
        raise ValueError(f"位移样本数不匹配: N_mat={n_samples}, N_disp={nhw.shape[0]}")

    return nhw.astype(np.float32)


def _downsample_stride_nhw(nhw: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    """
    固定步长抽样 (N,H,W)->(N,out_h,out_w)。要求 (H-1)%(out_h-1)==0（与 61->16 一致）。
    """
    arr = np.asarray(nhw, dtype=np.float32)
    N, H, W = arr.shape
    if (H, W) == (out_h, out_w):
        return arr

    dy_num = H - 1
    dx_num = W - 1
    dy_den = out_h - 1
    dx_den = out_w - 1
    if (dy_num % dy_den) != 0 or (dx_num % dx_den) != 0:
        raise ValueError(f"stride downsample 不可整除: {(H, W)} -> {(out_h, out_w)}")

    sy = dy_num // dy_den
    sx = dx_num // dx_den
    iy = (np.arange(out_h, dtype=np.int64) * sy).clip(0, H - 1)
    ix = (np.arange(out_w, dtype=np.int64) * sx).clip(0, W - 1)
    out = arr[:, iy][:, :, ix]
    if out.shape != (N, out_h, out_w):
        raise RuntimeError(f"Unexpected downsampled shape: {out.shape}")
    return out.astype(np.float32)


def load_validation_data(
    config_dict: dict,
    eval_config: dict,
    extra_disp_keys: Optional[List[str]] = None,
    optional_extra_disp_keys: Optional[List[str]] = None,
):
    """
    加载验证集数据（内存优化版本）

    直接从 NPZ 文件加载，在加载时就进行降采样，避免大内存占用。
    """
    def _normalize_path_list(raw) -> List[str]:
        out: List[str] = []
        if raw is None:
            return out
        if isinstance(raw, (list, tuple, set)):
            for x in raw:
                out.extend(_normalize_path_list(x))
            return out
        v = str(raw).strip()
        if v:
            out.append(v)
        return out

    def _resolve_eval_data_paths() -> Tuple[List[str], str]:
        # Priority 1: per-run checkpoint config
        for key in ("data_paths", "data_path"):
            paths = _normalize_path_list(config_dict.get(key))
            if paths:
                return list(dict.fromkeys(paths)), f"config.json::{key}"

        # Priority 2: eval config fallback
        paths = _normalize_path_list(eval_config.get("data_paths"))
        if paths:
            return list(dict.fromkeys(paths)), "eval_config::data_paths"
        return [], "none"

    data_paths, data_paths_source = _resolve_eval_data_paths()
    if not data_paths:
        raise RuntimeError("No data paths resolved from config.json(data_path/data_paths) or eval_config(data_paths).")
    val_ratio = float(eval_config["val_ratio"])
    train_ratio = float(eval_config.get("train_ratio", 1.0 - val_ratio))
    seed = int(eval_config["random_seed"])

    if bool(eval_config.get("prefer_config_split", True)):
        train_ratio = float(config_dict.get("train_ratio", train_ratio))
        val_ratio = float(config_dict.get("val_ratio", val_ratio))
        seed = int(config_dict.get("random_seed", seed))

    def _resolve_val_indices_path() -> Optional[str]:
        """Resolve val_indices.npz path, preferring explicit config then auto-detecting next to checkpoint/config."""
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

    # 配置参数
    target_h = int(config_dict.get('target_height', 16))
    target_w = int(config_dict.get('target_width', 16))
    disp_keys = list(config_dict.get('displacement_keys', ['disp_abs_x', 'disp_abs_y']))
    extra_disp_keys = list(extra_disp_keys or [])
    optional_extra_disp_keys = list(optional_extra_disp_keys or [])
    deduplicate_by_sample_key = bool(eval_config.get("deduplicate_by_sample_key", True))

    print(f"  data_paths source: {data_paths_source}")
    print(f"  数据文件: {len(data_paths)} 个")
    print(f"  目标网格: {target_h}x{target_w}")
    print(f"  位移键: {disp_keys}")
    if extra_disp_keys or optional_extra_disp_keys:
        if extra_disp_keys:
            print(f"  额外加载键(必需): {extra_disp_keys}")
        if optional_extra_disp_keys:
            print(f"  额外加载键(可选): {optional_extra_disp_keys}")
    if deduplicate_by_sample_key:
        print("  去重: deduplicate_by_sample_key=True")

    # ============================================================
    # 内存优化：直接从 NPZ 加载并降采样
    # ============================================================
    all_materials = []
    all_displacements = []
    all_sample_keys = []
    all_extra: Dict[str, List[np.ndarray]] = {k: [] for k in (extra_disp_keys + optional_extra_disp_keys)}

    for path in data_paths:
        print(f"  加载: {Path(path).name}")
        if path.endswith('.npz'):
            # 直接加载 NPZ（不使用 load_multiple_matlab_data 避免内存爆炸）
            npz_data = np.load(path, allow_pickle=True)
            npz_files = set(getattr(npz_data, "files", []))

            # 1. 加载材料分布
            if 'inBinary' in npz_files:
                materials_raw = npz_data['inBinary']  # 通常是 (H, W, 2, N) 或 (N, H, W, 2)
            elif 'materials' in npz_files:
                materials_raw = npz_data['materials']
            else:
                raise KeyError(f"NPZ 中找不到材料键 (inBinary/materials)")

            materials_n2hw = _normalize_materials_to_N2HW(materials_raw)
            n_samples = materials_n2hw.shape[0]
            print(f"    样本数: {n_samples}")
            print(f"    材料形状: {materials_n2hw.shape}")

            # sample_keys: prefer stored per-sample keys in NPZ; fall back to computing from materials.
            sample_keys = None
            if SAMPLE_KEYS_NPZ_KEY in npz_files:
                try:
                    keys_raw = npz_data[SAMPLE_KEYS_NPZ_KEY]
                    if int(np.asarray(keys_raw).shape[0]) == int(n_samples):
                        sample_keys = np.array([str(x) for x in keys_raw], dtype="<U64")
                    else:
                        print(f"    [WARN] {SAMPLE_KEYS_NPZ_KEY} length mismatch; recomputing keys")
                except Exception as e:
                    print(f"    [WARN] failed to load {SAMPLE_KEYS_NPZ_KEY} from NPZ; recomputing keys: {e}")

            if sample_keys is None:
                # Sidecar cache to avoid rewriting large NPZs
                sidecar_path = str(Path(path)) + ".sample_keys.npz"
                if bool(eval_config.get("save_sample_keys_sidecar", True)) and Path(sidecar_path).exists():
                    try:
                        with np.load(sidecar_path, allow_pickle=True) as sk:
                            if SAMPLE_KEYS_NPZ_KEY in sk.files and int(np.asarray(sk[SAMPLE_KEYS_NPZ_KEY]).shape[0]) == int(n_samples):
                                sample_keys = np.array([str(x) for x in sk[SAMPLE_KEYS_NPZ_KEY]], dtype="<U64")
                                print(f"    [INFO] loaded sample_keys from sidecar: {Path(sidecar_path).name}")
                    except Exception as e:
                        print(f"    [WARN] failed to load sidecar sample_keys; recomputing: {e}")

                if sample_keys is None:
                    sample_keys = compute_sample_keys_from_materials_n2hw(
                        materials_n2hw,
                        progress_prefix=f"    [INFO] computing {SAMPLE_KEYS_NPZ_KEY} for {Path(path).name}:",
                    )
                    if bool(eval_config.get("save_sample_keys_sidecar", True)):
                        try:
                            np.savez_compressed(
                                sidecar_path,
                                sample_keys=sample_keys,
                                sample_keys_algorithm=np.array(SAMPLE_KEYS_ALGO),
                                source_npz=np.array(str(path)),
                            )
                            print(f"    [OK] wrote sidecar sample_keys: {Path(sidecar_path).name}")
                        except Exception as e:
                            print(f"    [WARN] failed to write sidecar sample_keys: {e}")

            all_sample_keys.append(sample_keys)

            # 2. 加载位移场（按通道分别加载并降采样，避免大内存）
            disp_channels = []
            for key in disp_keys:
                base_key = str(key)
                # 优先使用 *_16x16 小尺寸键，避免加载 61×61 的巨型数组
                key_candidates = []
                if base_key.endswith("_16x16"):
                    key_candidates = [base_key, base_key[:-6]]
                else:
                    key_candidates = [f"{base_key}_16x16", base_key]

                chosen_key = None
                for cand in key_candidates:
                    if cand and (cand in npz_files):
                        chosen_key = cand
                        break

                if chosen_key is None:
                    raise KeyError(f"NPZ 中找不到位移键: {base_key} (尝试: {key_candidates})")

                disp_raw = npz_data[chosen_key]
                if chosen_key != base_key:
                    print(f"    {base_key} -> 使用 {chosen_key} (避免大内存加载)")
                print(f"    {chosen_key} 原始形状: {disp_raw.shape}")

                disp_nhw = _to_nhw(disp_raw, n_samples=n_samples)
                print(f"    {key} 转换后: {disp_nhw.shape}")

                current_h, current_w = int(disp_nhw.shape[1]), int(disp_nhw.shape[2])
                if current_h != target_h or current_w != target_w:
                    disp_nhw = _downsample_stride_nhw(disp_nhw, out_h=target_h, out_w=target_w)

                disp_channels.append(disp_nhw.astype(np.float32))
                print(f"    {key} 最终: {disp_nhw.shape}")

            # 3. 额外键（例如 abs_z / rigid_z，用于 corot->abs 复原对比）
            for extra_key in extra_disp_keys:
                base_key = str(extra_key)
                key_candidates = []
                if base_key.endswith("_16x16"):
                    key_candidates = [base_key, base_key[:-6]]
                else:
                    key_candidates = [f"{base_key}_16x16", base_key]

                chosen_key = None
                for cand in key_candidates:
                    if cand and (cand in npz_files):
                        chosen_key = cand
                        break

                if chosen_key is None:
                    raise KeyError(f"NPZ 中找不到额外位移键: {base_key} (尝试: {key_candidates})")

                extra_raw = npz_data[chosen_key]
                if chosen_key != base_key:
                    print(f"    extra {base_key} -> 使用 {chosen_key}")
                extra_nhw = _to_nhw(extra_raw, n_samples=n_samples)
                current_h, current_w = int(extra_nhw.shape[1]), int(extra_nhw.shape[2])
                if current_h != target_h or current_w != target_w:
                    extra_nhw = _downsample_stride_nhw(extra_nhw, out_h=target_h, out_w=target_w)
                all_extra[base_key].append(extra_nhw.astype(np.float32))

            # 4. 可选额外键：不存在则跳过（例如不少数据集没有 rigid_z）
            for extra_key in optional_extra_disp_keys:
                base_key = str(extra_key)
                key_candidates = []
                if base_key.endswith("_16x16"):
                    key_candidates = [base_key, base_key[:-6]]
                else:
                    key_candidates = [f"{base_key}_16x16", base_key]

                chosen_key = None
                for cand in key_candidates:
                    if cand and (cand in npz_files):
                        chosen_key = cand
                        break

                if chosen_key is None:
                    # optional: skip silently (but print once per file to avoid confusion)
                    print(f"    [opt] 跳过缺失键 {base_key} (尝试: {key_candidates})")
                    continue

                extra_raw = npz_data[chosen_key]
                if chosen_key != base_key:
                    print(f"    extra(opt) {base_key} -> 使用 {chosen_key}")
                extra_nhw = _to_nhw(extra_raw, n_samples=n_samples)
                current_h, current_w = int(extra_nhw.shape[1]), int(extra_nhw.shape[2])
                if current_h != target_h or current_w != target_w:
                    extra_nhw = _downsample_stride_nhw(extra_nhw, out_h=target_h, out_w=target_w)
                all_extra[base_key].append(extra_nhw.astype(np.float32))

            # 堆叠为 (N, C, H, W)
            displacements = np.stack(disp_channels, axis=1)

            all_materials.append(materials_n2hw)
            all_displacements.append(displacements)

            npz_data.close()
        else:
            raise ValueError(f"暂不支持非 NPZ 格式: {path}")

    # 合并多个文件
    materials_encoded = np.concatenate(all_materials, axis=0) if len(all_materials) > 1 else all_materials[0]
    displacements = np.concatenate(all_displacements, axis=0) if len(all_displacements) > 1 else all_displacements[0]
    sample_keys_all = np.concatenate(all_sample_keys, axis=0) if len(all_sample_keys) > 1 else all_sample_keys[0]
    extras_all: Dict[str, np.ndarray] = {}
    for k, parts in all_extra.items():
        if not parts:
            continue
        extras_all[k] = np.concatenate(parts, axis=0) if len(parts) > 1 else parts[0]

    if deduplicate_by_sample_key:
        n_before = int(materials_encoded.shape[0])
        keep_idx: List[int] = []
        seen_keys: set = set()
        dup_count = 0
        for i, k in enumerate(sample_keys_all):
            ks = str(k)
            if ks in seen_keys:
                dup_count += 1
            else:
                seen_keys.add(ks)
                keep_idx.append(i)
        if dup_count > 0:
            print(f"  去重移除(全局): {dup_count}/{n_before}")
            keep = np.asarray(keep_idx, dtype=np.int64)
            materials_encoded = materials_encoded[keep]
            displacements = displacements[keep]
            sample_keys_all = np.asarray(sample_keys_all, dtype="<U64")[keep]
            for k in list(extras_all.keys()):
                extras_all[k] = extras_all[k][keep]

    n_samples = materials_encoded.shape[0]
    print(f"  总样本数: {n_samples}")
    print(f"  材料形状: {materials_encoded.shape}")
    print(f"  位移场形状: {displacements.shape}")

    # ============================================================
    # 可选：异常样本过滤（训练脚本可能启用；不启用会导致 R2 略低）
    # ============================================================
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
        print(f"  异常过滤: enable_outlier_filter=True threshold={thr}σ")
        print(f"    max|u| 统计: mean={global_mean:.6f} std={global_std:.6f} -> [{lower:.6f}, {upper:.6f}]")
        print(f"    移除样本: {removed}/{n0} ({(removed/max(1,n0))*100:.2f}%)")

        materials_encoded = materials_encoded[valid]
        displacements = displacements[valid]
        sample_keys_all = sample_keys_all[valid]
        for k in list(extras_all.keys()):
            extras_all[k] = extras_all[k][valid]
        n_samples = materials_encoded.shape[0]
        print(f"    过滤后样本数: {n_samples}")

    # ============================================================
    # 数据切分（必须与训练时完全一致！）
    # ============================================================
    # ⭐ 优先从文件加载验证集索引（100% 保证与训练一致）
    val_indices_path = _resolve_val_indices_path()
    use_loaded_indices = False
    used_key_matching = False
    loaded_val_inputs_hash = ''
    loaded_val_targets_hash = ''
    loaded_val_sample_keys = None  # validation sample keys (sha256 hex)

    if val_indices_path is not None and Path(val_indices_path).exists():
        print(f"  [INFO] 从文件加载验证集索引: {val_indices_path}")
        loaded_indices = np.load(val_indices_path, allow_pickle=True)
        val_indices = loaded_indices['val_indices']
        loaded_n_samples = int(loaded_indices['n_samples'])
        loaded_seed = loaded_indices.get('random_seed', None)
        loaded_train_ratio = float(loaded_indices.get('train_ratio', train_ratio))
        loaded_val_ratio = float(loaded_indices.get('val_ratio', val_ratio))

        # 加载存储的哈希值（验证集数据的哈希）
        loaded_val_inputs_hash = str(loaded_indices.get('val_inputs_hash', ''))
        loaded_val_targets_hash = str(loaded_indices.get('val_targets_hash', ''))

        # Prefer val split by keys (Plan B)
        for key_name in ("val_sample_keys", "val_hashes_set", "val_sample_hashes"):
            if key_name in getattr(loaded_indices, "files", []):
                loaded_val_sample_keys = loaded_indices[key_name]
                print(f"  [INFO] Loaded {len(loaded_val_sample_keys)} validation sample keys ({key_name})")
                break

        prefer_val_keys = bool(eval_config.get("prefer_val_keys", True))
        min_ratio = float(eval_config.get("val_key_match_min_ratio", 0.995))

        # Plan B: match val split by keys (works even when dataset size/order changed)
        if prefer_val_keys and loaded_val_sample_keys is not None and len(loaded_val_sample_keys) > 0:
            if loaded_n_samples != n_samples:
                print(f"  [INFO] n_samples mismatch: file={loaded_n_samples}, current={n_samples}; using key-based matching")
            else:
                print(f"  [INFO] Using key-based matching for validation split")

            key_to_indices: Dict[str, deque] = defaultdict(deque)
            for i in range(int(n_samples)):
                k = str(sample_keys_all[i])
                key_to_indices[k].append(int(i))
            dup_count = int(sum(max(0, len(v) - 1) for v in key_to_indices.values()))

            matched_indices = []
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
            if matched_total > 0 and matched_ratio >= min_ratio:
                val_indices = np.array(matched_indices, dtype=np.int64)
                use_loaded_indices = True
                used_key_matching = True
                print(
                    f"  [OK] Key match: matched={matched_total}/{loaded_total} "
                    f"({matched_ratio:.2%}) missing={missing_count} dup_in_current={dup_count}"
                )
            else:
                print(
                    f"  [WARN] Key match insufficient: matched={matched_total}/{loaded_total} "
                    f"({matched_ratio:.2%}) < min_ratio={min_ratio:.2%}; fallback"
                )
                val_indices_path = None

        # Fall back: use stored indices only when dataset size matches
        if not use_loaded_indices:
            if loaded_n_samples != n_samples:
                print(f"  [WARN] val_indices.npz n_samples mismatch; falling back to seed+ratio split")
                val_indices_path = None
            else:
                use_loaded_indices = True
                num_train = int(n_samples * loaded_train_ratio)
                num_val = len(val_indices)
                print(f"  [OK] Loaded val indices from file: val={num_val}")

                if loaded_val_inputs_hash and loaded_val_targets_hash:
                    print(f"  [INFO] val_inputs_hash/val_targets_hash loaded; will verify after extracting")
                else:
                    print(f"  [INFO] val_inputs_hash/val_targets_hash not present; skip hash verification")

    # 传统方式：使用 seed + ratio 重新计算（回退方案）
    if not use_loaded_indices:
        if val_indices_path is not None and not Path(val_indices_path).exists():
            print(f"  [WARN] 索引文件不存在: {val_indices_path}，使用传统 seed+ratio 方式")

        torch.manual_seed(int(seed))
        indices = torch.randperm(n_samples).numpy()

        num_train = int(n_samples * train_ratio)
        num_val = int(n_samples * val_ratio)

        val_indices = indices[num_train:num_train + num_val]
        print(f"  数据划分 (seed+ratio): train={num_train}, val={num_val} (seed={seed})")
        print(f"  验证集索引范围: [{num_train}, {num_train + num_val})")

    X_val = materials_encoded[val_indices]
    Y_val = displacements[val_indices]
    extras_val: Dict[str, np.ndarray] = {k: v[val_indices] for k, v in extras_all.items()}

    print(f"  验证集样本数: {len(val_indices)}")
    print(f"  材料形状: {X_val.shape}, 位移形状: {Y_val.shape}")

    # ⭐ 验证集数据哈希验证（在提取数据后进行）
    # 默认关闭：md5 校验要求评估端与训练端对 inputs/targets 的字节口径完全一致；
    # 若只需要通过 sample_keys 找回验证集样本，不需要这层校验。
    verify_val_hash = bool(eval_config.get("verify_val_hash", False))
    if verify_val_hash and use_loaded_indices and (not used_key_matching) and loaded_val_inputs_hash and loaded_val_targets_hash:
        print(f"  [INFO] 验证验证集数据哈希...")
        current_val_inputs_hash = compute_data_hash(X_val)
        current_val_targets_hash = compute_data_hash(Y_val)

        hash_match = True
        if current_val_inputs_hash != loaded_val_inputs_hash:
            print(f"  [WARN] 验证集材料数据哈希不匹配!")
            print(f"       索引文件: {loaded_val_inputs_hash[:32]}...")
            print(f"       当前数据: {current_val_inputs_hash[:32]}...")
            hash_match = False

        if current_val_targets_hash != loaded_val_targets_hash:
            print(f"  [WARN] 验证集位移数据哈希不匹配!")
            print(f"       索引文件: {loaded_val_targets_hash[:32]}...")
            print(f"       当前数据: {current_val_targets_hash[:32]}...")
            hash_match = False

        if hash_match:
            print(f"  [OK] 验证集哈希验证通过：数据与训练时完全一致")
            print(f"       inputs={current_val_inputs_hash[:16]}...")
        else:
            print(f"  [WARN] 验证集哈希不匹配：评估结果可能不准确")
            print(f"       可能原因：数据预处理方式不同、数据文件版本不同")

    return X_val, Y_val, disp_keys, extras_val


def inference_on_validation(
    wrapper: ForwardModelWrapper,
    X_val: np.ndarray,
    batch_size: int,
    return_deformed: bool = False,
) -> np.ndarray:
    """
    在验证集上推理（保证与训练时一致的输入编码/归一化/坐标处理）。

    Args:
        wrapper: ForwardModelWrapper
        X_val: (N, 2, 15, 15) 离散材料（layer1 为 {0,2}）
        batch_size: batch size

    Returns:
        predictions: (N, C_out, 16, 16)
            - return_deformed=False: 返回纯位移（若训练为变形坐标，则自动减去 initial_coords）
            - return_deformed=True: 返回模型输出空间（通常为变形坐标，取决于训练设置）
    """
    model = wrapper.model
    model.eval()

    n_samples = int(X_val.shape[0])
    n_batches = (n_samples + int(batch_size) - 1) // int(batch_size)
    print(f"  推理中... ({n_batches} batches)")

    coords = None
    if bool(getattr(wrapper, "use_deformed_coords", False)) and hasattr(wrapper, "initial_coords"):
        coords = torch.from_numpy(wrapper.initial_coords.astype(np.float32)).to(wrapper.device).unsqueeze(0)  # (1,2,16,16)

    predictions: list = []
    with torch.no_grad():
        for bi in range(n_batches):
            start = bi * int(batch_size)
            end = min(start + int(batch_size), n_samples)
            mats = X_val[start:end].astype(np.float32)  # (B,2,15,15)

            # 批量编码（复用 wrapper 的单样本编码，保证 100% 一致）
            xb = torch.cat([wrapper._encode_material(mats[i]) for i in range(mats.shape[0])], dim=0)  # (B,C,16,16)
            y = model(xb)  # normalized

            if wrapper.denormalize_output:
                y = y * wrapper.disp_std + wrapper.disp_mean

            # 若训练使用变形坐标：
            #   - return_deformed=False: 转回纯位移（只对前两通道）
            #   - return_deformed=True: 保持输出空间（用于对齐训练脚本 best_val_r2）
            if (not return_deformed) and (coords is not None) and y.shape[1] >= 2:
                y[:, :2] = y[:, :2] - coords

            predictions.append(y.detach().cpu().numpy().astype(np.float32))

    return np.concatenate(predictions, axis=0)


def compute_r2(y_true, y_pred):
    """计算 R2 决定系数"""
    ss_res = np.sum((y_true - y_pred) ** 2)
    ss_tot = np.sum((y_true - np.mean(y_true)) ** 2)
    r2 = 1 - ss_res / ss_tot
    return r2


def compute_rmse_flat(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.float32).reshape(-1)
    y_pred = np.asarray(y_pred, dtype=np.float32).reshape(-1)
    return float(np.sqrt(np.mean((y_true - y_pred) ** 2)))


def compute_mae_flat(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    y_true = np.asarray(y_true, dtype=np.float32).reshape(-1)
    y_pred = np.asarray(y_pred, dtype=np.float32).reshape(-1)
    return float(np.mean(np.abs(y_true - y_pred)))


def compute_r2_per_sample(y_true: np.ndarray, y_pred: np.ndarray) -> np.ndarray:
    """
    按样本计算 R2（每个样本把所有通道/像素展平后计算一次）。

    说明：全局 flatten 的 R2 会被“样本数×像素数”稀释；
    你看到的“散开”往往来自少数难样本，按样本 R2 更直观。
    """
    yt = np.asarray(y_true, dtype=np.float32)
    yp = np.asarray(y_pred, dtype=np.float32)
    if yt.shape != yp.shape:
        raise ValueError(f"y_true/y_pred shape mismatch: {yt.shape} vs {yp.shape}")
    if yt.ndim != 4:
        raise ValueError(f"Expected (N,C,H,W), got {yt.shape}")
    N = int(yt.shape[0])
    yt2 = yt.reshape(N, -1)
    yp2 = yp.reshape(N, -1)
    sse = np.sum((yt2 - yp2) ** 2, axis=1)
    mean = np.mean(yt2, axis=1, keepdims=True)
    sst = np.sum((yt2 - mean) ** 2, axis=1)
    r2 = 1.0 - sse / (sst + 1e-12)
    return r2.astype(np.float32)


def summarize_r2_array(r2: np.ndarray) -> dict:
    r2 = np.asarray(r2, dtype=np.float32).reshape(-1)
    return {
        "mean": float(np.mean(r2)),
        "median": float(np.median(r2)),
        "p05": float(np.quantile(r2, 0.05)),
        "p95": float(np.quantile(r2, 0.95)),
        "min": float(np.min(r2)),
        "max": float(np.max(r2)),
    }


def _subsample_pairs(
    x: np.ndarray,
    y: np.ndarray,
    max_points: Optional[int],
    seed: int,
) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    n = int(x.size)
    if (max_points is None) or (n <= int(max_points)):
        return x, y, None
    rng = np.random.default_rng(int(seed))
    idx = rng.choice(n, size=int(max_points), replace=False)
    return x[idx], y[idx], idx


def _subsample_pairs_density(
    x: np.ndarray,
    y: np.ndarray,
    *,
    max_points: Optional[int],
    seed: int,
    lims: Tuple[float, float],
    bins: int = 220,
    alpha: float = 1.6,
    premax: int = 2_000_000,
    ignore_outside: bool = True,
) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray]]:
    """
    Density-biased subsampling:
      1) (optional) uniform pre-subsample to `premax` to keep memory/time bounded
      2) build 2D histogram on (x,y) within `lims`
      3) sample points with probability ∝ (bin_count ** alpha)

    This biases samples toward the high-density core and suppresses sparse outliers.
    """
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    n = int(x.size)
    if (max_points is None) or (n <= int(max_points)):
        return x, y, None

    rng = np.random.default_rng(int(seed))

    # 预抽样：避免对 1e7+ 点直接构建权重向量
    premax = int(max(10, premax))
    if n > premax:
        idx0 = rng.choice(n, size=premax, replace=False)
        x0 = x[idx0]
        y0 = y[idx0]
    else:
        idx0 = None
        x0 = x
        y0 = y

    lo, hi = float(lims[0]), float(lims[1])
    if ignore_outside:
        m = (x0 >= lo) & (x0 <= hi) & (y0 >= lo) & (y0 <= hi)
        if not np.any(m):
            # 极端情况：范围内没有点，退化为均匀抽样
            return _subsample_pairs(x, y, max_points=max_points, seed=int(seed))
        x1 = x0[m]
        y1 = y0[m]
        if idx0 is None:
            idx1 = np.flatnonzero(m)
        else:
            idx1 = idx0[np.flatnonzero(m)]
    else:
        x1, y1 = x0, y0
        idx1 = np.arange(int(x0.size), dtype=np.int64) if idx0 is None else idx0

    n1 = int(x1.size)
    if n1 <= int(max_points):
        return x1, y1, idx1

    bins = int(max(10, bins))
    # 2D histogram counts inside lims
    H, xedges, yedges = np.histogram2d(x1, y1, bins=bins, range=[[lo, hi], [lo, hi]])
    ix = np.searchsorted(xedges, x1, side="right") - 1
    iy = np.searchsorted(yedges, y1, side="right") - 1
    ix = np.clip(ix, 0, H.shape[0] - 1)
    iy = np.clip(iy, 0, H.shape[1] - 1)
    c = H[ix, iy].astype(np.float64)

    # weights ∝ count^alpha (alpha>1 -> stronger focus on dense regions)
    a = float(alpha)
    if not np.isfinite(a):
        a = 1.0
    if a < 0:
        a = 0.0
    w = np.power(np.maximum(c, 1.0), a)
    sw = float(np.sum(w))
    if (not np.isfinite(sw)) or sw <= 0:
        return _subsample_pairs(x1, y1, max_points=max_points, seed=int(seed))
    p = (w / sw).astype(np.float64)

    sel_local = rng.choice(n1, size=int(max_points), replace=False, p=p)
    sel_local = np.asarray(sel_local, dtype=np.int64)
    return x1[sel_local], y1[sel_local], idx1[sel_local]


def _compute_axis_lims(
    x: np.ndarray,
    y: np.ndarray,
    clip_percentile: Tuple[float, float],
) -> Tuple[float, float]:
    lo, hi = float(clip_percentile[0]), float(clip_percentile[1])
    lo = max(0.0, min(49.0, lo))
    hi = min(100.0, max(51.0, hi))
    v_lo = float(np.nanmin([np.percentile(x, lo), np.percentile(y, lo)]))
    v_hi = float(np.nanmax([np.percentile(x, hi), np.percentile(y, hi)]))
    if (not np.isfinite(v_lo)) or (not np.isfinite(v_hi)) or (v_hi <= v_lo):
        v_lo = float(min(np.min(x), np.min(y)))
        v_hi = float(max(np.max(x), np.max(y)))
    pad = 0.02 * (v_hi - v_lo + 1e-12)
    return v_lo - pad, v_hi + pad


def _density_hist2d(
    x: np.ndarray,
    y: np.ndarray,
    bins: int,
    lims: Tuple[float, float],
) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    y = np.asarray(y, dtype=np.float32)
    lo, hi = float(lims[0]), float(lims[1])
    bins = int(max(10, bins))
    H, xedges, yedges = np.histogram2d(
        x, y, bins=bins, range=[[lo, hi], [lo, hi]]
    )
    ix = np.searchsorted(xedges, x, side="right") - 1
    iy = np.searchsorted(yedges, y, side="right") - 1
    ix = np.clip(ix, 0, H.shape[0] - 1)
    iy = np.clip(iy, 0, H.shape[1] - 1)
    return H[ix, iy].astype(np.float32)


def _resolve_fixed_axis_limits(cfg: dict, *, kind: str) -> Optional[Tuple[float, float]]:
    """
    Resolve fixed axis limits for different plots.

    kind:
      - "xy"
      - "z_abs"
      - "z_corot"
      - "default"
    """
    key = f"fixed_axis_limits_{str(kind).strip().lower()}"
    v = cfg.get(key, None)
    if v is None:
        v = cfg.get("fixed_axis_limits", None)
    if v is None:
        return None
    try:
        lo, hi = float(v[0]), float(v[1])
        if (not np.isfinite(lo)) or (not np.isfinite(hi)) or (hi <= lo):
            return None
        return (lo, hi)
    except Exception:
        return None


def enforce_diagonal_2point_bc_z(field: np.ndarray, *, copy: bool = True) -> np.ndarray:
    """
    Enforce diagonal_2point boundary conditions on a (N,16,16) or (16,16) z-field.

    BC from LCE_3D_Plate_Simulation_3point_middle_contact_2020.py (diagonal_2point):
      - (0,0): u3 = 0
      - (15,15): u3 = 0
      - (0,15) and (15,0): coupled u3 (same value) -> set both to their average
    """
    z = np.asarray(field, dtype=np.float32)
    if z.ndim == 2:
        if z.shape != (16, 16):
            return z.copy() if copy else z
        out = z.copy() if copy else z
        out[0, 0] = 0.0
        out[15, 15] = 0.0
        m = 0.5 * (out[0, 15] + out[15, 0])
        out[0, 15] = m
        out[15, 0] = m
        return out

    if z.ndim == 3:
        if z.shape[1:] != (16, 16):
            return z.copy() if copy else z
        out = z.copy() if copy else z
        out[:, 0, 0] = 0.0
        out[:, 15, 15] = 0.0
        m = 0.5 * (out[:, 0, 15] + out[:, 15, 0])
        out[:, 0, 15] = m
        out[:, 15, 0] = m
        return out

    return z.copy() if copy else z


def enforce_diagonal_2point_bc_xy(field: np.ndarray, *, copy: bool = True) -> np.ndarray:
    """
    Enforce diagonal_2point boundary conditions on XY displacement field.

    Expected input:
      - (N,2,16,16) or (2,16,16)

    BC from LCE_3D_Plate_Simulation_3point_middle_contact_2020.py (diagonal_2point):
      - Point 1 (0,0): u1=0, u2=0
      - Point 4 (15,15): constraint u1=u2 (diagonal direction) -> set both to their average

    Note: diagonal_2point does NOT constrain (0,15)/(15,0) for u1/u2; only u3 couples those.
    """
    x = np.asarray(field, dtype=np.float32)
    if x.ndim == 3:
        if x.shape != (2, 16, 16):
            return x.copy() if copy else x
        out = x.copy() if copy else x
        out[0, 0, 0] = 0.0
        out[1, 0, 0] = 0.0
        m = 0.5 * (out[0, 15, 15] + out[1, 15, 15])
        out[0, 15, 15] = m
        out[1, 15, 15] = m
        return out

    if x.ndim == 4:
        if x.shape[1:] != (2, 16, 16):
            return x.copy() if copy else x
        out = x.copy() if copy else x
        out[:, 0, 0, 0] = 0.0
        out[:, 1, 0, 0] = 0.0
        m = 0.5 * (out[:, 0, 15, 15] + out[:, 1, 15, 15])
        out[:, 0, 15, 15] = m
        out[:, 1, 15, 15] = m
        return out

    return x.copy() if copy else x


def plot_scatter_with_density(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    output_path: Path,
    title: str = "Predicted vs Target",
    xlabel: str = "Target value",
    ylabel: str = "Predicted value",
    figsize: tuple = (7, 6),
    dpi: int = 300,
    cmap: str = "viridis",
    point_size: int = 2,
    alpha: float = 0.8,
    method: str = "hexbin",
    max_points: Optional[int] = None,
    seed: int = 0,
    axis_clip_percentile: Tuple[float, float] = (0.2, 99.8),
    hexbin_gridsize: int = 180,
    hexbin_bins: Optional[str] = None,
    hexbin_norm: str = "power",          # "power" | "log" | "linear"
    hexbin_power_gamma: float = 0.3,
    scatter_hist_bins: int = 220,
    fixed_axis_limits: Optional[Tuple[float, float]] = None,
    annotate_metrics: Optional[dict] = None,
    annotate_n_mode: str = "both",  # "plot" | "total" | "both"
    annotate_error_metrics: bool = True,
    annotate_r2_box: bool = False,
    annotate_r2_fontsize: int = 11,
    annotate_metrics_fontsize: int = 10,
    show_title: bool = True,
    show_colorbar_label: bool = True,
    # sampling controls
    sample_mode: str = "uniform",   # "uniform" | "density"
    density_bins: int = 220,
    density_alpha: float = 1.6,
    density_premax: int = 2000000,
    density_ignore_outside: bool = True,
):
    """
    绘制 Pred vs Target 图（默认 hexbin，适合大数据量；可选 scatter_hist 或 kde）

    Args:
        y_true: 真实值（展平）
        y_pred: 预测值（展平）
        output_path: 输出路径
        method: "hexbin" | "scatter_hist" | "kde"
        max_points: 绘图点数上限（None=全量；仅对 scatter/hexbin 输入采样）
        axis_clip_percentile: 坐标轴按分位数裁剪，避免极端离群点拉爆范围
    """
    y_true = np.asarray(y_true).reshape(-1).astype(np.float32)
    y_pred = np.asarray(y_pred).reshape(-1).astype(np.float32)
    if y_true.shape != y_pred.shape:
        raise ValueError(f"y_true/y_pred 形状不一致: {y_true.shape} vs {y_pred.shape}")

    r2 = compute_r2(y_true, y_pred)
    if fixed_axis_limits is not None:
        lims = (float(fixed_axis_limits[0]), float(fixed_axis_limits[1]))
    else:
        lims = _compute_axis_lims(y_true, y_pred, clip_percentile=axis_clip_percentile)

    method = str(method).strip().lower()
    smode = str(sample_mode).strip().lower()
    if smode == "density":
        x_plot, y_plot, _ = _subsample_pairs_density(
            y_true,
            y_pred,
            max_points=max_points,
            seed=seed,
            lims=lims,
            bins=int(density_bins),
            alpha=float(density_alpha),
            premax=int(density_premax),
            ignore_outside=bool(density_ignore_outside),
        )
    else:
        x_plot, y_plot, _ = _subsample_pairs(y_true, y_pred, max_points=max_points, seed=seed)
    n_total = int(y_true.size)
    n_plot = int(x_plot.size)

    density: Optional[np.ndarray] = None
    fig, ax = plt.subplots(figsize=figsize)

    if method == "hexbin":
        # 关键：用 PowerNorm 替代 log/linear，让高密度区域更聚焦，同时避免稀疏离群点被“抬亮”造成视觉发散
        norm_mode = str(hexbin_norm).strip().lower()
        if norm_mode == "power":
            norm = mcolors.PowerNorm(gamma=float(hexbin_power_gamma))
        elif norm_mode == "log":
            norm = mcolors.LogNorm()
        else:
            norm = None

        hb = ax.hexbin(
            x_plot,
            y_plot,
            gridsize=int(hexbin_gridsize),
            bins=hexbin_bins,
            norm=norm,
            mincnt=1,
            cmap=cmap,
            linewidths=0.0,
        )
        cbar = plt.colorbar(hb, ax=ax, fraction=0.046, pad=0.02)
        if show_colorbar_label and norm_mode == "power":
            cbar.set_label(f"Counts (PowerNorm γ={float(hexbin_power_gamma):.2f})", fontsize=10)
        elif show_colorbar_label and norm_mode == "log":
            cbar.set_label("Counts (LogNorm)", fontsize=10)
        elif show_colorbar_label:
            cbar.set_label("Counts", fontsize=10)

    elif method == "scatter_hist":
        print("  计算点密度（2D histogram）...")
        density = _density_hist2d(x_plot, y_plot, bins=int(scatter_hist_bins), lims=lims)
        order = density.argsort()
        sc = ax.scatter(
            x_plot[order],
            y_plot[order],
            c=density[order],
            s=point_size,
            cmap=cmap,
            alpha=alpha,
            edgecolors="none",
            rasterized=True,
        )
        cbar = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.02)
        if show_colorbar_label:
            cbar.set_label("Bin counts", fontsize=10)

    elif method == "kde":
        print("  计算点密度（KDE，较慢）...")
        from scipy import stats
        xy = np.vstack([x_plot, y_plot])
        n_points = int(x_plot.size)
        if n_points > 50000:
            subsample_idx = np.random.default_rng(int(seed)).choice(n_points, 50000, replace=False)
            xy_sub = xy[:, subsample_idx]
            kde = stats.gaussian_kde(xy_sub)
        else:
            kde = stats.gaussian_kde(xy)
        density = kde(xy).astype(np.float32)
        order = density.argsort()
        sc = ax.scatter(
            x_plot[order],
            y_plot[order],
            c=density[order],
            s=point_size,
            cmap=cmap,
            alpha=alpha,
            edgecolors="none",
            rasterized=True,
        )
        cbar = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.02)
        if show_colorbar_label:
            cbar.set_label("Relative density", fontsize=10)

    else:
        raise ValueError("plot_method must be one of: 'hexbin', 'scatter_hist', 'kde'")

    ax.plot([lims[0], lims[1]], [lims[0], lims[1]], "--", color="orange", linewidth=1.5, zorder=10)
    r2_line = f"$R^2$ = {r2:.3f}"
    extra_lines: List[str] = []
    if bool(annotate_error_metrics) and annotate_metrics:
        if "rmse" in annotate_metrics:
            extra_lines.append(f"RMSE = {float(annotate_metrics['rmse']):.3f}")
        if "mae" in annotate_metrics:
            extra_lines.append(f"MAE = {float(annotate_metrics['mae']):.3f}")
    mode = str(annotate_n_mode).strip().lower()
    if mode == "plot":
        extra_lines.append(f"N = {n_plot:,}")
    elif mode == "total":
        extra_lines.append(f"N = {n_total:,}")
    elif mode == "both":
        extra_lines.append(f"N = {n_total:,} (plot={n_plot:,})")

    if annotate_r2_box:
        ax.text(
            0.05,
            0.95,
            r2_line,
            transform=ax.transAxes,
            fontsize=int(annotate_r2_fontsize),
            verticalalignment="top",
            bbox=dict(boxstyle="square,pad=0.2", facecolor="white", edgecolor="black", linewidth=0.8, alpha=0.95),
        )
        if extra_lines:
            ax.text(
                0.05,
                0.885,
                "\n".join(extra_lines),
                transform=ax.transAxes,
                fontsize=int(annotate_metrics_fontsize),
                verticalalignment="top",
            )
    else:
        lines = [r2_line] + extra_lines
        ax.text(
            0.05,
            0.95,
            "\n".join(lines),
            transform=ax.transAxes,
            fontsize=int(annotate_r2_fontsize),
            verticalalignment="top",
        )

    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    if bool(show_title) and str(title).strip():
        ax.set_title(title, fontsize=12)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlim(lims[0], lims[1])
    ax.set_ylim(lims[0], lims[1])

    plt.tight_layout()
    suffix = str(output_path.suffix).lower()
    if suffix == ".svg":
        fig.savefig(output_path, format="svg", bbox_inches="tight", transparent=True)
    else:
        fig.savefig(output_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)

    print(f"  散点图已保存: {output_path}")
    print(f"  R2 = {r2:.6f}")

    return r2, density


def save_residual_diagnostics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    out_path: Path,
    bins: int = 240,
    max_points: Optional[int] = 2000000,
    seed: int = 0,
    x_lims: Optional[Tuple[float, float]] = None,
    hexbin_norm: str = "power",          # "power" | "log" | "linear"
    hexbin_power_gamma: float = 0.3,
) -> None:
    """
    保存残差诊断图：
      - 左：Target vs Residual (hexbin)
      - 右：Residual 直方图
    为避免 2e7+ 点爆内存，默认做抽样绘图。
    """
    y_true = np.asarray(y_true).reshape(-1).astype(np.float32)
    y_pred = np.asarray(y_pred).reshape(-1).astype(np.float32)
    x_plot, y_plot, _ = _subsample_pairs(y_true, y_pred, max_points=max_points, seed=seed)
    resid = (y_plot - x_plot).astype(np.float32)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    ax0, ax1 = axes[0], axes[1]

    # 与主图一致：PowerNorm 作为默认密度可视化（避免 log 夸大低密度离群点）
    norm_mode = str(hexbin_norm).strip().lower()
    if norm_mode == "power":
        norm = mcolors.PowerNorm(gamma=float(hexbin_power_gamma))
    elif norm_mode == "log":
        norm = mcolors.LogNorm()
    else:
        norm = None
    hb = ax0.hexbin(
        x_plot,
        resid,
        gridsize=180,
        bins=None,
        norm=norm,
        mincnt=1,
        cmap="viridis",
        linewidths=0.0,
    )
    cbar = plt.colorbar(hb, ax=ax0, fraction=0.046, pad=0.02)
    if norm_mode == "power":
        cbar.set_label(f"Counts (PowerNorm γ={float(hexbin_power_gamma):.2f})", fontsize=10)
    elif norm_mode == "log":
        cbar.set_label("Counts (LogNorm)", fontsize=10)
    else:
        cbar.set_label("Counts", fontsize=10)
    ax0.axhline(0.0, color="orange", linestyle="--", linewidth=1.2)
    ax0.set_xlabel("Target value (mm)")
    ax0.set_ylabel("Residual (pred-target) (mm)")
    if x_lims is not None:
        ax0.set_xlim(float(x_lims[0]), float(x_lims[1]))

    # 直方图（对称范围用分位数稳健估计）
    if resid.size > 0:
        r_lo = float(np.quantile(resid, 0.005))
        r_hi = float(np.quantile(resid, 0.995))
        r = max(abs(r_lo), abs(r_hi))
        if not np.isfinite(r) or r <= 1e-6:
            r = float(max(1.0, np.std(resid)))
        rng = (-r, r)
    else:
        rng = (-1.0, 1.0)
    ax1.hist(resid, bins=int(bins), range=rng, color="#4c72b0", alpha=0.9, density=False)
    ax1.axvline(0.0, color="orange", linestyle="--", linewidth=1.2)
    ax1.set_xlabel("Residual (mm)")
    ax1.set_ylabel("Counts")
    ax1.set_title("Residual distribution")
    ax1.grid(True, axis="y", linestyle="--", alpha=0.35)

    plt.tight_layout()
    suffix = str(out_path.suffix).lower()
    if suffix == ".svg":
        fig.savefig(out_path, format="svg", bbox_inches="tight", transparent=True)
    else:
        fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def compute_metrics_streaming(y_true: np.ndarray, y_pred: np.ndarray, chunk_points: int = 2_000_000) -> dict:
    """大数组友好：分块计算 R2/RMSE/MAE，避免一次性生成超大中间数组。"""
    yt = np.asarray(y_true).reshape(-1).astype(np.float32)
    yp = np.asarray(y_pred).reshape(-1).astype(np.float32)
    n = int(yt.size)
    if n == 0:
        return {"n": 0, "r2": 0.0, "rmse": 0.0, "mae": 0.0}

    sum_y = 0.0
    sum_y2 = 0.0
    sse = 0.0
    abs_sum = 0.0

    step = int(max(1, chunk_points))
    for s in range(0, n, step):
        e = min(s + step, n)
        t = yt[s:e]
        p = yp[s:e]
        d = (p - t)
        sum_y += float(np.sum(t))
        sum_y2 += float(np.sum(t * t))
        sse += float(np.sum(d * d))
        abs_sum += float(np.sum(np.abs(d)))

    sst = sum_y2 - (sum_y * sum_y) / float(n)
    r2 = 0.0 if sst <= 1e-12 else float(1.0 - sse / (sst + 1e-12))
    rmse = float(math.sqrt(sse / float(n)))
    mae = float(abs_sum / float(n))
    return {"n": n, "r2": r2, "rmse": rmse, "mae": mae}


def export_data(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    density: Optional[np.ndarray],
    r2: float,
    output_dir: Path,
    prefix: str,
    disp_keys: list,
    extra_stats: Optional[dict] = None,
):
    """导出数据为 .mat 和 .csv"""
    y_true = np.asarray(y_true).reshape(-1).astype(np.float32)
    y_pred = np.asarray(y_pred).reshape(-1).astype(np.float32)
    if density is None:
        density = np.zeros_like(y_true, dtype=np.float32)
    else:
        density = np.asarray(density).reshape(-1).astype(np.float32)
        if density.shape != y_true.shape:
            raise ValueError(f"density 形状不一致: {density.shape} vs {y_true.shape}")

    # MAT 文件
    mat_path = output_dir / f"{prefix}_scatter_data.mat"
    extra_stats_json = ""
    if extra_stats:
        # scipy.io.savemat 对包含 None 的 dict 支持不好；用 JSON 字符串保存最稳妥。
        extra_stats_json = json.dumps(extra_stats, ensure_ascii=False)
    mat_data = {
        "target": y_true.astype(np.float32),
        "predicted": y_pred.astype(np.float32),
        "density": density.astype(np.float32),
        "r2": float(r2),
        "n_points": len(y_true),
        "displacement_keys": disp_keys,
        "extra_stats_json": extra_stats_json,
    }
    savemat(str(mat_path), mat_data, do_compression=True)
    print(f"  MAT 数据已保存: {mat_path}")

    # CSV 文件（三列格式，适合 Origin）
    csv_path = output_dir / f"{prefix}_scatter_data.csv"
    csv_data = np.column_stack([y_true, y_pred, density])
    np.savetxt(
        csv_path, csv_data, delimiter=",",
        header="target,predicted,density", comments="", fmt="%.8e"
    )
    print(f"  CSV 数据已保存: {csv_path}")

    # 保存统计信息
    stats_path = output_dir / f"{prefix}_stats.json"
    stats_data = {
        "r2": float(r2),
        "n_points": len(y_true),
        "target_min": float(y_true.min()),
        "target_max": float(y_true.max()),
        "target_mean": float(y_true.mean()),
        "target_std": float(y_true.std()),
        "pred_min": float(y_pred.min()),
        "pred_max": float(y_pred.max()),
        "pred_mean": float(y_pred.mean()),
        "pred_std": float(y_pred.std()),
        "mae": float(np.mean(np.abs(y_true - y_pred))),
        "rmse": float(np.sqrt(np.mean((y_true - y_pred) ** 2))),
        "displacement_keys": disp_keys,
    }
    if extra_stats:
        stats_data.update(extra_stats)
    with open(stats_path, 'w', encoding='utf-8') as f:
        json.dump(stats_data, f, indent=2, ensure_ascii=False)
    print(f"  统计信息已保存: {stats_path}")


# ============================================================
# 主函数
# ============================================================

def _run_one_eval(cfg: dict):
    print("=" * 60)
    print("前向模型评估 - Pred vs Target 散点图")
    print("=" * 60)

    # 创建输出目录
    output_dir = Path(cfg["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    device = cfg["device"]
    if device == "cuda" and not torch.cuda.is_available():
        device = "cpu"
        print("  [警告] CUDA 不可用，使用 CPU")

    # 1. 加载模型
    print("\n[1] 加载模型...")
    wrapper, config_dict = load_model_and_config(
        cfg["checkpoint_path"], cfg["config_path"], device
    )
    try:
        best_val_r2 = float((config_dict.get("training_results") or {}).get("best_val_r2"))
        print(f"  (config.json 记录) best_val_r2 = {best_val_r2:.6f}")
    except Exception:
        best_val_r2 = None

    # 2. 加载验证集
    print("\n[2] 加载验证集...")
    disp_keys_cfg = list(config_dict.get("displacement_keys", []))
    is_z_corot_model = (len(disp_keys_cfg) == 1) and ("corot_z" in str(disp_keys_cfg[0]).lower())

    required_extra_keys = []
    if bool(cfg.get("z_abs_compare", True)) and is_z_corot_model:
        # 只需要加载 abs_z，rigid_z 直接从 abs_z - corot_z 计算（数据集中没有 rigid_z）
        required_extra_keys.extend(list(cfg.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"])))
        seen = set()
        required_extra_keys = [k for k in required_extra_keys if not (k in seen or seen.add(k))]

    X_val, Y_val, disp_keys, extras_val = load_validation_data(
        config_dict,
        cfg,
        extra_disp_keys=required_extra_keys,
    )

    # 3. 推理
    print("\n[3] 在验证集上推理...")
    pred_out = inference_on_validation(
        wrapper, X_val, cfg["batch_size"], return_deformed=True
    )

    coords_np = None
    if bool(getattr(wrapper, "use_deformed_coords", False)) and hasattr(wrapper, "initial_coords"):
        coords_np = wrapper.initial_coords.astype(np.float32)[None, ...]  # (1,2,16,16)

    pred_disp = pred_out
    if coords_np is not None and pred_out.ndim == 4 and pred_out.shape[1] >= 2:
        pred_disp = pred_out.copy()
        pred_disp[:, :2] = pred_disp[:, :2] - coords_np

    # 推理阶段硬约束：XY 模型可选对 (ux,uy) 做 boundary condition 投影（用于评估/作图对齐物理 BC）
    if bool(cfg.get("xy_enforce_bc", False)) and pred_disp.ndim == 4 and pred_disp.shape[1] >= 2:
        bc_type = str(cfg.get("xy_bc_type", "diagonal_2point")).strip().lower()
        if bc_type != "diagonal_2point":
            print(f"  [warn] xy_enforce_bc=True 但 xy_bc_type={bc_type!r} 未实现，跳过")
        else:
            print("  [xy] enforce_bc: diagonal_2point -> (0,0)=0; (15,15): ux=uy")
            # 只投影前两通道 (ux,uy)
            pred_disp = pred_disp.copy()
            pred_disp[:, :2] = enforce_diagonal_2point_bc_xy(pred_disp[:, :2], copy=False)
            # 若模型输出的是 deformed coords（x+ux,y+uy），同步修正 deformed 输出以便 eval_space='deformed' 一致
            if coords_np is not None and pred_out.ndim == 4 and pred_out.shape[1] >= 2:
                pred_out = pred_out.copy()
                pred_out[:, :2] = pred_disp[:, :2] + coords_np

    # 4. 展平数据
    print("\n[4] 准备绘图数据...")
    eval_space = str(cfg.get("eval_space", "displacement")).strip().lower()
    if eval_space not in ("displacement", "deformed", "auto"):
        raise ValueError("eval_space must be 'displacement' or 'deformed' or 'auto'")
    prefix = cfg["output_prefix"]

    r2_disp = compute_r2(Y_val.reshape(-1), pred_disp.reshape(-1))
    r2_def = None
    Y_def = None
    P_def = None
    if coords_np is not None and Y_val.ndim == 4 and Y_val.shape[1] >= 2:
        Y_def = Y_val.copy()
        Y_def[:, :2] = Y_def[:, :2] + coords_np
        P_def = pred_out
        r2_def = compute_r2(Y_def.reshape(-1), P_def.reshape(-1))

    if r2_def is not None:
        print(f"  R2 (displacement): {r2_disp:.6f}")
        print(f"  R2 (deformed):     {r2_def:.6f}")
    else:
        print(f"  R2: {r2_disp:.6f}")

    # 按样本 R2（更能解释“看起来分散”是否来自少数难样本）
    try:
        r2_disp_ps = compute_r2_per_sample(Y_val, pred_disp)
        stats_disp_ps = summarize_r2_array(r2_disp_ps)
        print(f"  per-sample R2 (displacement): mean={stats_disp_ps['mean']:.6f} "
              f"p05={stats_disp_ps['p05']:.6f} p95={stats_disp_ps['p95']:.6f} min={stats_disp_ps['min']:.6f}")
    except Exception as e:
        r2_disp_ps = None
        stats_disp_ps = None
        print(f"  [warn] per-sample R2 (displacement) 计算失败: {e}")

    if r2_def is not None and Y_def is not None and P_def is not None:
        try:
            r2_def_ps = compute_r2_per_sample(Y_def, P_def)
            stats_def_ps = summarize_r2_array(r2_def_ps)
            print(f"  per-sample R2 (deformed):     mean={stats_def_ps['mean']:.6f} "
                  f"p05={stats_def_ps['p05']:.6f} p95={stats_def_ps['p95']:.6f} min={stats_def_ps['min']:.6f}")
        except Exception as e:
            r2_def_ps = None
            stats_def_ps = None
            print(f"  [warn] per-sample R2 (deformed) 计算失败: {e}")
    else:
        r2_def_ps = None
        stats_def_ps = None

    # 保存 per-sample R2 分布（便于论文/诊断）
    try:
        prefix_out = f"{prefix}_{eval_space}"
        per_sample_path = output_dir / f"{prefix_out}_r2_per_sample.json"
        payload = {
            "eval_space": eval_space,
            "r2_displacement_global": float(r2_disp),
            "r2_deformed_global": float(r2_def) if r2_def is not None else None,
            "per_sample_displacement": None if r2_disp_ps is None else {
                "summary": stats_disp_ps,
                "values": r2_disp_ps.astype(float).tolist(),
            },
            "per_sample_deformed": None if r2_def_ps is None else {
                "summary": stats_def_ps,
                "values": r2_def_ps.astype(float).tolist(),
            },
        }
        per_sample_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  per-sample R2 已保存: {per_sample_path}")
    except Exception as e:
        print(f"  [warn] per-sample R2 保存失败: {e}")

    if eval_space == "auto":
        eval_space = "deformed" if (Y_def is not None and P_def is not None) else "displacement"

    if eval_space == "deformed" and (Y_def is None or P_def is None):
        print("  [warn] eval_space='deformed' 但当前模型不支持，自动回退 displacement")
        eval_space = "displacement"

    if eval_space == "deformed":
        Y_plot = Y_def
        P_plot = P_def
    else:
        Y_plot = Y_val
        P_plot = pred_disp

    # ============================================================
    # Z-only：abs_z 作为最终评价，同时输出 corot_z 与 abs_z 两套图
    # ============================================================
    z_abs_compare = bool(cfg.get("z_abs_compare", True)) and is_z_corot_model and (Y_val.ndim == 4 and Y_val.shape[1] == 1)
    z_bundle = None
    if z_abs_compare:
        # 查找 abs_z
        abs_z = None
        for k in cfg.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"]):
            if str(k) in extras_val:
                abs_z = extras_val[str(k)]
                break

        if abs_z is None:
            print("  [warn] z_abs_compare=True 但未加载到 abs_z_keys，将仅输出 corot_z")
        else:
            corot_gt = Y_val[:, 0]           # (N,16,16)
            corot_pred = pred_disp[:, 0]     # (N,16,16)
            # rigid_z 直接从 abs_z - corot_z 计算（数据集中没有 rigid_z 字段）
            rigid_z = (abs_z - corot_gt).astype(np.float32)
            abs_pred = (corot_pred + rigid_z).astype(np.float32)

            # 推理阶段硬约束：只对 abs_z_pred 生效（BC 通常定义在 abs 坐标）
            if bool(cfg.get("z_enforce_bc", False)):
                bc_type = str(cfg.get("z_bc_type", "diagonal_2point")).strip().lower()
                if bc_type != "diagonal_2point":
                    print(f"  [warn] z_enforce_bc=True 但 z_bc_type={bc_type!r} 未实现，跳过")
                else:
                    abs_pred = enforce_diagonal_2point_bc_z(abs_pred, copy=False)

            z_bundle = {
                "corot_gt": corot_gt,
                "corot_pred": corot_pred,
                "abs_gt": abs_z,
                "abs_pred": abs_pred,
            }

            if bool(cfg.get("z_abs_primary", True)):
                Y_plot = abs_z
                P_plot = abs_pred
                disp_keys = ["abs_z(recomposed)"]
            else:
                Y_plot = corot_gt
                P_plot = corot_pred
                disp_keys = ["corot_z"]

    # 注意：flatten() 会复制 2e7+ 点数组导致额外内存；这里用 reshape(-1) 保持 view
    y_true = Y_plot.reshape(-1)
    y_pred = P_plot.reshape(-1)
    print(f"  总点数: {int(y_true.size):,} (eval_space={eval_space})")

    # 5. 绘制散点图
    print("\n[5] 绘制散点图...")
    prefix_out = f"{prefix}_{eval_space}"
    disp_label = ", ".join([k.replace("disp_", "") for k in disp_keys])
    fig_ext = str(cfg.get("figure_format", "svg")).strip().lower()
    if fig_ext not in ("svg", "png"):
        fig_ext = "svg"

    # 不同模型/分量允许使用不同坐标轴范围（用于论文图更“聚拢”且保持可比性）
    fixed_axis_limits_main = _resolve_fixed_axis_limits(cfg, kind="default")
    if is_z_corot_model:
        if z_bundle is not None and bool(cfg.get("z_abs_primary", True)):
            fixed_axis_limits_main = _resolve_fixed_axis_limits(cfg, kind="z_abs")
        else:
            fixed_axis_limits_main = _resolve_fixed_axis_limits(cfg, kind="z_corot")
    elif len(disp_keys_cfg) == 2:
        fixed_axis_limits_main = _resolve_fixed_axis_limits(cfg, kind="xy")

    metrics_plot = compute_metrics_streaming(y_true, y_pred)
    show_title = bool(cfg.get("show_title", True))
    show_colorbar_label = bool(cfg.get("show_colorbar_label", True))
    annotate_error_metrics = bool(cfg.get("annotate_error_metrics", True))
    annotate_r2_box = bool(cfg.get("annotate_r2_box", False))
    annotate_r2_fontsize = int(cfg.get("annotate_r2_fontsize", 11))
    annotate_metrics_fontsize = int(cfg.get("annotate_metrics_fontsize", 10))
    annotate_n_mode = str(cfg.get("annotate_n_mode", "both"))
    r2, _density_plot = plot_scatter_with_density(
        y_true, y_pred,
        output_path=output_dir / f"{prefix_out}_scatter.{fig_ext}",
        title=f"Forward Model: Predicted vs Target ({disp_label}, eval_space={eval_space})",
        xlabel="Target value (mm)",
        ylabel="Predicted value (mm)",
        figsize=cfg["figsize"],
        dpi=cfg["dpi"],
        cmap=cfg["cmap"],
        point_size=cfg["point_size"],
        alpha=cfg["alpha"],
        method=str(cfg.get("plot_method", "hexbin")),
        max_points=cfg.get("plot_max_points", None),
        seed=int(cfg.get("plot_seed", 0)),
        axis_clip_percentile=tuple(cfg.get("axis_clip_percentile", (0.2, 99.8))),
        fixed_axis_limits=fixed_axis_limits_main,
        hexbin_gridsize=int(cfg.get("hexbin_gridsize", 180)),
        hexbin_bins=cfg.get("hexbin_bins", None),
        hexbin_norm=str(cfg.get("hexbin_norm", "power")),
        hexbin_power_gamma=float(cfg.get("hexbin_power_gamma", 0.3)),
        scatter_hist_bins=int(cfg.get("scatter_hist_bins", 220)),
        sample_mode=str(cfg.get("plot_sample_mode", "uniform")),
        density_bins=int(cfg.get("plot_density_bins", cfg.get("scatter_hist_bins", 220))),
        density_alpha=float(cfg.get("plot_density_alpha", 1.6)),
        density_premax=int(cfg.get("plot_density_premax", 2000000)),
        density_ignore_outside=bool(cfg.get("plot_density_ignore_outside", True)),
        annotate_metrics={"rmse": metrics_plot["rmse"], "mae": metrics_plot["mae"]} if annotate_error_metrics else None,
        annotate_n_mode=annotate_n_mode,
        annotate_error_metrics=annotate_error_metrics,
        annotate_r2_box=annotate_r2_box,
        annotate_r2_fontsize=annotate_r2_fontsize,
        annotate_metrics_fontsize=annotate_metrics_fontsize,
        show_title=show_title,
        show_colorbar_label=show_colorbar_label,
    )

    # Z-only：强制输出两套图（abs_z 与 corot_z）
    if z_bundle is not None:
        print("\n[5z] Z 对比输出 (abs_z + corot_z)...")

        def _plot_one(tag: str, gt: np.ndarray, pred: np.ndarray, title: str) -> None:
            gt1 = gt.reshape(-1)
            pr1 = pred.reshape(-1)
            m = compute_metrics_streaming(gt1, pr1)
            if tag == "abs_z":
                fixed_axis_limits_tag = _resolve_fixed_axis_limits(cfg, kind="z_abs")
            elif tag == "corot_z":
                fixed_axis_limits_tag = _resolve_fixed_axis_limits(cfg, kind="z_corot")
            else:
                fixed_axis_limits_tag = _resolve_fixed_axis_limits(cfg, kind="default")
            plot_scatter_with_density(
                gt1,
                pr1,
                output_path=output_dir / f"{prefix_out}_{tag}_scatter.{fig_ext}",
                title=title,
                xlabel="Target value (mm)",
                ylabel="Predicted value (mm)",
                figsize=cfg["figsize"],
                dpi=cfg["dpi"],
                cmap=cfg["cmap"],
                point_size=cfg["point_size"],
                alpha=cfg["alpha"],
                method=str(cfg.get("plot_method", "hexbin")),
                max_points=cfg.get("plot_max_points", None),
                seed=int(cfg.get("plot_seed", 0)),
                axis_clip_percentile=tuple(cfg.get("axis_clip_percentile", (0.2, 99.8))),
                fixed_axis_limits=fixed_axis_limits_tag,
                hexbin_gridsize=int(cfg.get("hexbin_gridsize", 180)),
                hexbin_bins=cfg.get("hexbin_bins", None),
                hexbin_norm=str(cfg.get("hexbin_norm", "power")),
                hexbin_power_gamma=float(cfg.get("hexbin_power_gamma", 0.3)),
                scatter_hist_bins=int(cfg.get("scatter_hist_bins", 220)),
                sample_mode=str(cfg.get("plot_sample_mode", "uniform")),
                density_bins=int(cfg.get("plot_density_bins", cfg.get("scatter_hist_bins", 220))),
                density_alpha=float(cfg.get("plot_density_alpha", 1.6)),
                density_premax=int(cfg.get("plot_density_premax", 2000000)),
                density_ignore_outside=bool(cfg.get("plot_density_ignore_outside", True)),
                annotate_metrics={"rmse": m["rmse"], "mae": m["mae"]} if annotate_error_metrics else None,
                annotate_n_mode=annotate_n_mode,
                annotate_error_metrics=annotate_error_metrics,
                annotate_r2_box=annotate_r2_box,
                annotate_r2_fontsize=annotate_r2_fontsize,
                annotate_metrics_fontsize=annotate_metrics_fontsize,
                show_title=show_title,
                show_colorbar_label=show_colorbar_label,
            )
            if bool(cfg.get("save_residual_plot", True)):
                save_residual_diagnostics(
                    gt1,
                    pr1,
                    out_path=output_dir / f"{prefix_out}_{tag}_residual.{fig_ext}",
                    bins=int(cfg.get("residual_hist_bins", 240)),
                    max_points=cfg.get("residual_max_points", cfg.get("plot_max_points", 2000000)),
                    seed=int(cfg.get("plot_seed", 0)),
                    x_lims=fixed_axis_limits_tag,
                    hexbin_norm=str(cfg.get("residual_hexbin_norm", cfg.get("hexbin_norm", "power"))),
                    hexbin_power_gamma=float(cfg.get("residual_hexbin_power_gamma", cfg.get("hexbin_power_gamma", 0.3))),
                )

        # 输出 corot_z
        _plot_one(
            "corot_z",
            z_bundle["corot_gt"],
            z_bundle["corot_pred"],
            "Forward Z: Predicted vs Target (corot_z)",
        )
        # 输出 abs_z（用 rigid_z = abs_z_gt - corot_z_gt 复原）
        _plot_one(
            "abs_z",
            z_bundle["abs_gt"],
            z_bundle["abs_pred"],
            "Forward Z: abs_z (corot_z_pred + rigid_z; rigid_z = abs_z_gt - corot_z_gt)",
        )

    # 按通道分别输出散点图（更容易诊断）
    # Z-only abs/corot 已经在 [5z] 单独输出，这里跳过以免重复
    if (z_bundle is None) and (Y_plot.ndim == 4 and P_plot.ndim == 4 and Y_plot.shape[1] == P_plot.shape[1]):
        for ci, key in enumerate(disp_keys):
            y_t = Y_plot[:, ci].reshape(-1)
            y_p = P_plot[:, ci].reshape(-1)
            metrics_ch = compute_metrics_streaming(y_t, y_p)
            _r2, _density = plot_scatter_with_density(
                y_t, y_p,
                output_path=output_dir / f"{prefix_out}_scatter_{ci}_{key.replace('disp_', '')}.{fig_ext}",
                title=f"Forward Model: Predicted vs Target ({key.replace('disp_', '')}, eval_space={eval_space})",
                xlabel="Target value (mm)",
                ylabel="Predicted value (mm)",
                figsize=cfg["figsize"],
                dpi=cfg["dpi"],
                cmap=cfg["cmap"],
                point_size=cfg["point_size"],
                alpha=cfg["alpha"],
                method=str(cfg.get("plot_method", "hexbin")),
                max_points=cfg.get("plot_max_points", None),
                seed=int(cfg.get("plot_seed", 0)),
                axis_clip_percentile=tuple(cfg.get("axis_clip_percentile", (0.2, 99.8))),
                fixed_axis_limits=fixed_axis_limits_main,
                hexbin_gridsize=int(cfg.get("hexbin_gridsize", 180)),
                hexbin_bins=cfg.get("hexbin_bins", None),
                hexbin_norm=str(cfg.get("hexbin_norm", "power")),
                hexbin_power_gamma=float(cfg.get("hexbin_power_gamma", 0.3)),
                scatter_hist_bins=int(cfg.get("scatter_hist_bins", 220)),
                sample_mode=str(cfg.get("plot_sample_mode", "uniform")),
                density_bins=int(cfg.get("plot_density_bins", cfg.get("scatter_hist_bins", 220))),
                density_alpha=float(cfg.get("plot_density_alpha", 1.6)),
                density_premax=int(cfg.get("plot_density_premax", 2000000)),
                density_ignore_outside=bool(cfg.get("plot_density_ignore_outside", True)),
                annotate_metrics={"rmse": metrics_ch["rmse"], "mae": metrics_ch["mae"]} if annotate_error_metrics else None,
                annotate_n_mode=annotate_n_mode,
                annotate_error_metrics=annotate_error_metrics,
                annotate_r2_box=annotate_r2_box,
                annotate_r2_fontsize=annotate_r2_fontsize,
                annotate_metrics_fontsize=annotate_metrics_fontsize,
                show_title=show_title,
                show_colorbar_label=show_colorbar_label,
            )
            print(f"  Channel {ci} ({key}) R2 = {_r2:.6f}")

    # 残差诊断图（论文更有说服力）
    if bool(cfg.get("save_residual_plot", True)):
        print("\n[5b] 残差诊断图...")
        try:
            save_residual_diagnostics(
                y_true,
                y_pred,
                out_path=output_dir / f"{prefix_out}_residual.{fig_ext}",
                bins=int(cfg.get("residual_hist_bins", 240)),
                max_points=cfg.get("residual_max_points", cfg.get("plot_max_points", 2000000)),
                seed=int(cfg.get("plot_seed", 0)),
                x_lims=fixed_axis_limits_main,
                hexbin_norm=str(cfg.get("residual_hexbin_norm", cfg.get("hexbin_norm", "power"))),
                hexbin_power_gamma=float(cfg.get("residual_hexbin_power_gamma", cfg.get("hexbin_power_gamma", 0.3))),
            )
            print(f"  残差图已保存: {output_dir / f'{prefix_out}_residual.{fig_ext}'}")
        except Exception as e:
            print(f"  [warn] 残差图生成失败: {e}")

    # 6. 导出数据
    print("\n[6] 导出数据...")
    if bool(cfg.get("export_enabled", True)):
        max_export = cfg.get("export_max_points", 200000)
        y_true_exp, y_pred_exp, _ = _subsample_pairs(
            np.asarray(y_true).reshape(-1),
            np.asarray(y_pred).reshape(-1),
            max_points=None if (max_export is None) else int(max_export),
            seed=int(cfg.get("export_seed", 0)),
        )

        density_exp = None
        if bool(cfg.get("export_density", True)):
            lims_all = _compute_axis_lims(
                np.asarray(y_true).reshape(-1),
                np.asarray(y_pred).reshape(-1),
                clip_percentile=tuple(cfg.get("axis_clip_percentile", (0.2, 99.8))),
            )
            density_exp = _density_hist2d(
                y_true_exp,
                y_pred_exp,
                bins=int(cfg.get("export_density_bins", 220)),
                lims=lims_all,
            )

        export_data(
            y_true_exp,
            y_pred_exp,
            density_exp,
            float(r2),
            output_dir,
            prefix_out,
            disp_keys,
            extra_stats={
                "eval_space": eval_space,
                "r2_displacement": float(r2_disp),
                "r2_deformed": float(r2_def) if r2_def is not None else None,
                "best_val_r2_config": float(best_val_r2) if best_val_r2 is not None else None,
            },
        )
    else:
        print("  已跳过导出（export_enabled=False）")

    print("\n" + "=" * 60)
    print("评估完成!")
    if r2_def is not None:
        print(f"  R2 (displacement) = {r2_disp:.6f}")
        print(f"  R2 (deformed)     = {r2_def:.6f}")
        print(f"  (plot/export) R2  = {r2:.6f} (eval_space={eval_space})")
    else:
        print(f"  R2 = {r2:.6f}")
    print(f"  输出目录: {output_dir}")
    print("=" * 60)


def main():
    base_cfg = EVAL_CONFIG

    def _iter_model_cfgs(cfg: dict):
        models = cfg.get("models")
        if models is None:
            yield cfg
            return
        if not isinstance(models, (list, tuple)):
            raise TypeError("EVAL_CONFIG['models'] 必须是 list[dict] 或 None")
        if len(models) == 0:
            raise ValueError("EVAL_CONFIG['models'] 为空；请删除该键或提供至少一个模型配置")

        for i, m in enumerate(models):
            if not isinstance(m, dict):
                raise TypeError(f"EVAL_CONFIG['models'][{i}] 必须是 dict")
            run_cfg = dict(cfg)
            run_cfg.pop("models", None)
            run_cfg.update(m)
            yield run_cfg

    for run_i, cfg in enumerate(_iter_model_cfgs(base_cfg), start=1):
        model_name = str(cfg.get("name") or cfg.get("output_prefix") or f"model_{run_i}")
        print("\n" + "-" * 60)
        print(f"[RUN {run_i}] model = {model_name}")
        print("-" * 60)
        _run_one_eval(cfg)


if __name__ == "__main__":
    main()
