#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分析“模型可能达到的形状范围”（Shape Reachability）并导出论文可用图表。

核心思路
--------
你的 forward 模型能可靠预测的形状，首先受“训练分布”限制；因此最稳妥的做法是：
1) 从训练/验证用 NPZ 中读取 z 位移场（优先 *_16x16，避免 61×61 大数组与内存压力）；
2) 计算每个样本的形状特征（幅值、粗糙度、二次曲面拟合的主曲率/主方向等）；
3) 按“可解释的低阶形态族”做自动分类：
   - U 型弯曲（bending, 一主曲率占主导）
   - 斜向弯曲（bending_diag, 主曲率主方向约 45°/135°）
   - 马鞍（saddle, 主曲率异号）
   - 扭转（twist, 交叉项占主导）
   - 盆/穹顶（bowl/dome, 主曲率同号）
   - 低曲率/近似平面（low_curvature / flat）
   - 波纹/复杂（wavy / complex, 二次曲面拟合不足以解释）
   - 其他（other）
4) 导出：每类代表样本 SVG（无标注、透明底）、分布散点图、统计 JSON/CSV。

用法
----
直接修改下方 SHAPE_ANALYSIS_CONFIG，然后运行：
    python function/analyze_reachable_shapes.py

说明
----
- 该脚本默认分析“数据集覆盖的形态范围”，作为“模型可达形态”的保守近似；
  若你希望分析“模型输出（pred）”的形态范围，可在后续扩展为：采样材料 -> forward 推理 -> 走同一套特征/分类。
"""

from __future__ import annotations

import json
import math
import shutil
import tempfile
import zipfile
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap


SHAPE_ANALYSIS_CONFIG: Dict = {
    # -------------------- 数据源（训练分布） --------------------
    "dataset_npz_path": r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp1_materials_abs&corot.npz",
    # 支持列表加载（可将多个 NPZ 合并分析）
    # 若 dataset_npz_paths 非空，则优先使用它；否则回退到 dataset_npz_path。
    "dataset_npz_paths": [
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp1_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp2_materials_corot&abs.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp3_materials_abs&corot.npz",
        r"D:\Academy\shcolar\data\3D_LCE_PLATE\duduped\deduped_temp4_materials_corot&abs.npz",
    ],
    # 形态分析的 z 空间：
    #   - "abs": 最终姿态（论文 3D 表面展示口径通常用 abs）
    #   - "corot": 更接近“纯形变”形态（分类会更“干净”）
    # 建议：用于“形态分类/挑选 demo”时用 corot（更接近纯形变，类别更丰富、更稳定）
    "analysis_z_space": "corot",  # "abs" | "corot"
    "z_key_candidates": {
        "corot": ["disp_corot_z_16x16", "disp_corot_z"],
        "abs": ["disp_abs_z_16x16", "disp_abs_z"],
    },
    # 3D 形状必须依赖 abs_xyz（用于构造变形后的 3D 表面）
    "abs_keys": {
        "x": ["disp_abs_x_16x16", "disp_abs_x"],
        "y": ["disp_abs_y_16x16", "disp_abs_y"],
        "z": ["disp_abs_z_16x16", "disp_abs_z"],
    },
    "physical_size_xy": (45.0, 45.0),  # 用于构造 3D 坐标 (X+ux, Y+uy, Z)
    # 最大分析样本数（注意：npz 解压仍会把数组读入内存；优先使用 *_16x16 键）
    "max_samples": 200000,
    # _to_n16(61x61 -> 16x16) 的批大小；减小可显著降低峰值内存
    "to_n16_batch_size": 2000,
    # 当 npz[key] 触发内存错误时，自动回退为：解压到临时 .npy + mmap 读取
    "npz_memmap_fallback": True,
    # 可选：指定临时 .npy 目录（None 使用系统临时目录）
    "npz_memmap_tmp_dir": None,
    "random_seed": 0,

    # -------------------- 输出 --------------------
    "output_dir": r"C:\Users\Administrator\Desktop\inverse_design\function\shape_reachability_test",
    "output_prefix": "reach",
    "save_svg": True,
    "save_png": False,
    # 不再导出可旋转 3D 图（HTML）；仅做 3D 指标统计 + 2D/SVG 图与解析函数描述
    "save_interactive_html": False,
    "dpi": 300,

    # -------------------- 分类阈值（可调） --------------------
    # flat 判定：幅值太小则认为几乎平面（单独成类，避免都进 other）
    "flat_amp_p95_max": 1e-8,
    # twist 判定：|c| 相对 (|2a|+|2b|) 的占比足够大（c 是 xy 交叉项系数的 Hessian 元素）
    "twist_ratio": 1.2,
    # 对于二次曲面拟合，twist 与 saddle 都是"主曲率异号"的情形；
    # 这里用主方向角度把"xy 交叉项主导的扭转"从 saddle 中分离出来（角度接近 45°/135°）。
    "twist_angle_band_deg": (32.0, 58.0),
    # bending 判定：主曲率比值（|k1|/|k2|）超过该值，视为 U 型弯曲主导
    # 更严格的 bending 判定：避免把"轻微 saddle"误归为 bending
    # ratio = |k1| / (|k2|+eps)，仅当一个主曲率显著占优才算 bending。
    "bend_ratio": 6.0,
    # bending 方向角度带（单位：deg），收紧以提高类别纯度
    # angle_deg in [0,180): 0≈x, 90≈y, 45/135≈diag
    "bend_angle_y_band_deg": (82.0, 98.0),
    # 如不需要对角弯曲，可把对角带收得更窄或在 display_classes 中移除 bending_diag。
    "bend_angle_diag_band_deg": (30.0, 60.0),
    # 曲率纯度约束：把"弱双曲（看起来更像单向弯）"从 saddle 中剔出
    # opp_curv_ratio = min(|k1|,|k2|)/max(|k1|,|k2|)
    # 提高到 0.25：次主曲率 < 主主曲率的 25% 时视为弱双曲，归入 bending 而非 saddle
    "bend_like_opp_curv_ratio_max": 0.25,
    # neg_gauss_norm = max(0, -k1*k2)/(k1^2+k2^2)
    # 收紧 saddle 判定：要求更强的负高斯曲率 + 更高的曲率比
    "saddle_min_opp_curv_ratio": 0.35,
    "saddle_min_neg_gauss_norm": 0.12,
    # saddle 额外约束：二次曲面拟合 R2 至少达到此值才判 saddle（排除噪声假 saddle）
    "saddle_min_quad_r2": 0.90,
    # 忽略噪声：当主曲率幅值都很小（相对幅值）则归为 other
    "min_curvature_rel": 0.02,
    # bending 方向细分：x / y / diag
    # angle_deg in [0,180): 0≈x, 90≈y, 45/135≈diag
    # 复杂形态：二次曲面拟合很差时单独标为 complex（常见于多波纹/高频细节）
    "complex_quad_r2_max": 0.985,
    # wavy：曲率不强但粗糙度（相对幅值）高
    "wavy_rough_rel_min": 0.22,
    # 频谱/模式辅助（用于把"多波纹/多峰"从 bend/saddle 中拆出来）
    "fft_high_energy_min": 0.18,           # 高频能量占比阈值（越小越容易归入 ripple）
    "fft_multi_min_k": 4,                  # 主频 index >= k 视为"多波纹"
    "fft_axis_energy_max_for_checker": 0.55,  # 轴向能量占比低 => 更像二维 pattern（checker/complex）

    # -------------------- 代表样本导出 --------------------
    "representatives_per_class": 5,
    # 展示时优先选择"形式最简单"的样本（R2 达标后再比简洁度）
    # 先在 (amp, rough) 的中位数附近取候选，再按"公式最简单"排序，避免边缘样本看起来像别的类
    "representative_pick_mode": "median_then_smooth",  # "simple" | "median_then_simple" | "median_then_smooth"
    # smooth_pick_weights: [w_rough, w_fft_high_energy_ratio]，分数越小越光滑
    "smooth_pick_weights": [0.7, 0.3],
    "representative_candidate_pool": 120,  # 每类候选上限（先筛后拟合）
    # 展示用代表样本：提高拟合门槛，保证形状更"干净"
    "representative_min_r2": 0.995,
    "representative_require_min_r2": False,
    # 展示的形状类别（更可辨识，避免模糊类）；"auto" 表示全部
    # 论文/展示优先：仅展示清晰、可辨识、且互不混淆的类别
    "display_classes": [
        "bending_x", "bending_y",
        "saddle",
    ],
    # 仅用于导出展示的色标裁剪（稳健）
    "clip_percentile": 99.5,
    "cmap": "RdBu_r",
    "surface_stride": 1,
    # Isometric-like view for surfaces (elev, azim)
    "surface_view": (35, 45),
    "surface_figsize": (4.6, 3.4),
    "surface_png_dpi": 300,
    "formula_digits": 4,
    "formula_fontsize": 9,
    # 导出"解析函数描述"（每类代表样本的二次曲面拟合公式）
    "export_analytic_markdown": False,
    # 解析拟合选项：尽量用三角函数项描述（拟合足够好才采用）
    "fit_model": "auto",          # "auto" | "cosine" | "quadratic"
    "fit_min_r2_for_trig": 0.99,  # 允许更低阈值以获得更简洁的 trig 表达
    # 注意：二次曲面在真实数据上通常只有 ~0.97-0.99 的 R2；若想要 trig 表达且 R2 很高，
    # 需要允许更高的 K（脚本会自动选"满足阈值的最小 K"，图上仍只展示 top-|a_mn| 项）。
    "cosine_max_mode": 8,         # 更低频，保证曲面更光滑
    "cosine_max_mode_hard": 15,   # Raise max mode up to 15 when needed to satisfy the R2 floor.
    "cosine_try_modes": list(range(1, 9)),
    "fit_show_max_terms": 6,      # 图像上最多显示 6 项（硬卡上限）

    # 余弦级数"论文友好化简"(Option 1)：<=max_terms 项 + 在该基上重新最小二乘拟合，
    # 并保证简化表达相对原始形状的 R2 >= 0.99。
    "cosine_simplify_enabled": True,
    # 选项：
    # - "omp": 默认贪心（类似 OMP），速度快，适合 <=20 项
    # - "exact": 在候选池里做"固定项数"的穷举最优（适合 3~5 项 + 候选项数 <= 30~50）
    "cosine_simplify_method": "omp",  # "omp" | "exact"
    # exact 模式下的候选池大小：按 |a_mn| 从大到小取前 N 项（你说的"30 项"就设 30）
    "cosine_simplify_candidate_top_n": 0,
    # 可选：限制简化表达式的最高频率（m,n <= max_mode），保证"更低频/更好看"；None/<=0 表示不限制
    "cosine_simplify_candidate_max_mode": 3,
    # 是否强制把常数项 (m,n)=(0,0) 纳入简化表达式（更好读，但会占用项数预算）
    "cosine_simplify_force_constant": True,
    # 是否强制"正好 max_terms 项"（用于你说的"三项拟合"）；否则达到误差阈值就可能提前停
    "cosine_simplify_exact_terms": False,
    # 简洁形式：项数上限硬卡 6（满足 R2>=0.99 前提下优先最少项）
    "cosine_simplify_max_terms": 4,
    "cosine_simplify_rel_l2_max": 0.03,    # 3%（放宽以换取更简洁系数）
    "cosine_simplify_coef_digits": 3,      # 系数显示有效数字（3 位更简洁）
    # 系数"简单化"：尝试用 s * 整数（优先 s=0.1；若误差不够好则允许 s=0.05）
    "cosine_simplify_coeff_scales": [0.1, 0.05],
    # 系数整数倍约束：优先 10 的倍数，其次 5 的倍数（更"好看"）
    "cosine_simplify_coeff_multiples": [10, 5],
    # 限制交叉项数量（m>0 且 n>0 的项），提升表达式可读性
    "cosine_simplify_max_cross_terms": 1,
    # 简化表达的最低 R2 门槛（相对原始形状），硬性要求 >= 0.99
    "cosine_simplify_min_r2": 0.99,
    # 若未达到最低 R2，允许增加项数的硬上限（硬卡 6）
    "cosine_simplify_max_terms_hard": 6,
    "cosine_simplify_coeff_refine_iters": 3,
    # Hard R2 constraint: if <=6 quantized terms cannot reach threshold, relax to high-fidelity expression.
    "cosine_simplify_enforce_min_r2": True,
    "cosine_simplify_fallback_max_terms": 256,
    "cosine_simplify_fallback_coef_digits": 6,
    "cosine_simplify_fallback_coef_min_abs": 1e-12,

    # -------------------- 导出模式 --------------------
    # "none"    : 只做分析/分类/可视化，不导出任何目标 NPZ（默认）
    # "typical" : 自动按规则选取代表样本并导出（原 export_typical_targets 功能）
    # "indices" : 按下方 export_indices 列表导出指定编号的样本（论文案例用）
    "export_mode": "indices",
    # 当 export_mode=="indices" 时，默认直接快速导出并返回，不做全量形状分析
    "indices_fast_export_only": True,

    # -------------------- 典型形态子集导出（export_mode == "typical"） --------------------
    "typical_output_npz": r"C:\Users\Administrator\Desktop\inverse_design\framework\typical_targets_16x16.npz",
    "typical_output_json": r"C:\Users\Administrator\Desktop\inverse_design\framework\typical_targets_meta.json",
    # 默认更丰富的类别；也可设为 "auto" 自动使用当前数据里出现的所有 label
    # 默认用 auto：把本次数据里出现的所有类别都导出典型子集（更容易覆盖“更多形状”）
    "typical_classes": "auto",
    # demo 典型子集：默认更密的分箱与更多样本数，提升覆盖“更多形状”的概率
    "typical_bins_amp": 4,
    "typical_bins_rough": 4,
    "typical_per_class_max": 5,
    "typical_allow_fallback": True,
    "typical_material_key_candidates": ["materials", "inBinary"],
    "typical_corot_x_key_candidates": ["disp_corot_x_16x16", "disp_corot_x"],
    "typical_corot_y_key_candidates": ["disp_corot_y_16x16", "disp_corot_y"],
    "typical_corot_z_key_candidates": ["disp_corot_z_16x16", "disp_corot_z"],
    "typical_rigid_z_key_candidates": ["disp_rigid_z_16x16", "disp_rigid_z"],
    # 典型子集可视化（建议开启：用于证明“规则化挑选”，不是 cherry-pick）
    "typical_visualize": True,
    "typical_visualize_dirname": "typical_subset_viz",

    # -------------------- 按指定编号导出逆向目标（export_mode == "indices"） --------------------
    # 填入从 3D 示意图上选定的全局 index（对应原始 NPZ 的行号）。
    "export_indices": [133513, 150063, 74019, 159186],  # e.g. [15911, 207696, 107377, 184180, 156990]
    "export_indices_output_npz": r"E:\results\inverse_design\paper_inverse_targets_16x16.npz",
    "export_indices_output_json": r"E:\results\inverse_design\paper_inverse_targets_meta.json",

    # -------------------- Demo: 规则化“光滑解析形态”生成（16×16 + diagonal_2point） --------------------
    # 仅生成 demo targets（不跑数据集分析/分类）。用于最终 demo 展示：简单、光滑、且严格遵循当前 BC 口径。
    "generate_demo_targets_only": False,
    "demo_output_npz": r"C:\Users\Administrator\Desktop\inverse_design\framework\demo_targets_smooth_16x16.npz",
    "demo_output_json": r"C:\Users\Administrator\Desktop\inverse_design\framework\demo_targets_smooth_meta.json",
    "demo_physical_size_xy": (45.0, 45.0),
    "demo_bc_type": "diagonal_2point",
    "demo_grid_hw": (16, 16),
    "demo_seed": 0,
    "demo_smooth_iters": 2,
    "demo_smooth_sigma": 0.8,
    # 形态族与每类数量
    "demo_classes": ["bend", "saddle", "twist", "dome", "wave"],
    "demo_per_class": 5,
    # 幅值（按 p95(|z|) 归一后缩放），单位与数据一致
    "demo_amp_list": [4.0, 6.0, 8.0, 10.0, 12.0],
    # 预览图（便于快速确认“光滑且简单”，不用于论文最终图）
    "demo_preview": True,
    "demo_preview_dir": r"C:\Users\Administrator\Desktop\inverse_design\function\shape_reachability\demo_preview",
}


def _pick_existing_key(files: Sequence[str], candidates: Sequence[str]) -> str:
    s = set(files)
    for k in candidates:
        if k in s:
            return k
    raise KeyError(f"None of the keys exist in NPZ: {list(candidates)}")


def _pick_existing_key_optional(files: Sequence[str], candidates: Sequence[str]) -> Optional[str]:
    s = set(files)
    for k in candidates:
        if k in s:
            return k
    return None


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


def _load_npz_key_resilient(npz: Any, npz_path: Path, key: str, cfg: Dict) -> Tuple[np.ndarray, Optional[Path]]:
    try:
        return npz[key], None
    except Exception as exc:
        if (not bool(cfg.get("npz_memmap_fallback", True))) or (not _is_array_memory_error(exc)):
            raise
        tmp_cfg = cfg.get("npz_memmap_tmp_dir", None)
        tmp_dir = Path(str(tmp_cfg)) if (tmp_cfg is not None and str(tmp_cfg).strip() != "") else None
        tmp_npy = _extract_npz_key_to_temp_npy(npz_path=npz_path, key=key, tmp_dir=tmp_dir)
        arr = np.load(str(tmp_npy), mmap_mode="r", allow_pickle=False)
        print(f"[WARN] npz key '{key}' too large for direct load; using mmap fallback via temp file.")
        return arr, tmp_npy


def _close_mmap_if_needed(arr: Any) -> None:
    mm = getattr(arr, "_mmap", None)
    if mm is not None:
        try:
            mm.close()
        except Exception:
            pass


def _load_npz_key_to_n16(npz: Any, npz_path: Path, key: str, cfg: Dict) -> np.ndarray:
    arr, tmp_npy = _load_npz_key_resilient(npz=npz, npz_path=npz_path, key=key, cfg=cfg)
    batch_size = int(cfg.get("to_n16_batch_size", 2000))
    try:
        return _to_n16(arr, batch_size=batch_size)
    finally:
        _close_mmap_if_needed(arr)
        if tmp_npy is not None:
            try:
                tmp_npy.unlink(missing_ok=True)
            except Exception:
                pass


def _load_npz_key_to_material_2x15x15(npz: Any, npz_path: Path, key: str, cfg: Dict) -> np.ndarray:
    arr, tmp_npy = _load_npz_key_resilient(npz=npz, npz_path=npz_path, key=key, cfg=cfg)
    try:
        return _to_material_2x15x15(arr)
    finally:
        _close_mmap_if_needed(arr)
        if tmp_npy is not None:
            try:
                tmp_npy.unlink(missing_ok=True)
            except Exception:
                pass


def _to_n16(field, batch_size: int = 10000) -> np.ndarray:
    """
    Normalize to (N,16,16). Accepts:
      - (N,16,16) or (16,16,N)
      - (N,61,61) or (61,61,N) -> stride downsample to 16×16
    For large 61×61 arrays, processes in batches to avoid OOM.
    """
    arr = np.asarray(field)
    if arr.ndim == 4:
        arr = np.squeeze(arr)
    if arr.ndim == 2:
        arr = arr[None, :, :]
    if arr.ndim != 3:
        raise ValueError(f"Expected 2D/3D array (or 4D with singleton dims), got shape={field.shape}")
    shape = arr.shape

    # infer (N,H,W) vs (H,W,N)
    if shape[0] in (16, 61) and shape[1] in (16, 61) and shape[2] not in (16, 61):
        # (H,W,N) -> need transpose
        N, H, W = shape[2], shape[0], shape[1]
        need_transpose = True
    else:
        N, H, W = shape
        need_transpose = False

    # Fast path: already 16×16
    if (H, W) == (16, 16):
        if need_transpose:
            out = arr.transpose(2, 0, 1)
        else:
            out = arr
        return out.astype(np.float32)

    # Slow path: 61×61 -> batch downsample
    if (H, W) == (61, 61):
        out = np.empty((N, 16, 16), dtype=np.float32)
        for i in range(0, N, batch_size):
            end = min(i + batch_size, N)
            if need_transpose:
                batch = arr[:, :, i:end].transpose(2, 0, 1)
            else:
                batch = arr[i:end]
            out[i:end] = _downsample_stride_nhw(batch, 16, 16)
        return out

    raise ValueError(f"Unexpected grid size: {(H, W)} (expected 16 or 61)")


def _downsample_stride_nhw(nhw: np.ndarray, out_h: int, out_w: int) -> np.ndarray:
    arr = np.asarray(nhw, dtype=np.float32)
    N, H, W = arr.shape
    dy_num = H - 1
    dx_num = W - 1
    dy_den = out_h - 1
    dx_den = out_w - 1
    if (dy_num % dy_den) != 0 or (dx_num % dx_den) != 0:
        raise ValueError(f"stride downsample requires divisibility: {(H, W)} -> {(out_h, out_w)}")
    sy = dy_num // dy_den
    sx = dx_num // dx_den
    iy = (np.arange(out_h, dtype=np.int64) * sy).clip(0, H - 1)
    ix = (np.arange(out_w, dtype=np.int64) * sx).clip(0, W - 1)
    out = arr[:, iy][:, :, ix]
    return out.astype(np.float32)


def _finite_diff_grad_energy_batch(z: np.ndarray) -> np.ndarray:
    zz = np.asarray(z, dtype=np.float32)
    dx = np.diff(zz, axis=2, append=zz[:, :, -1:])
    dy = np.diff(zz, axis=1, append=zz[:, -1:, :])
    g = np.sqrt(dx * dx + dy * dy)
    return np.mean(g, axis=(1, 2)).astype(np.float32)


def _enforce_diagonal_2point_bc_z_16(z: np.ndarray) -> np.ndarray:
    """
    Enforce diagonal_2point BC on a (16,16) z field:
      - (0,0)=0, (15,15)=0
      - (0,15) and (15,0) coupled -> set both to their average
    """
    out = np.asarray(z, dtype=np.float32).copy()
    if out.shape != (16, 16):
        raise ValueError(f"Expected (16,16), got {out.shape}")
    out[0, 0] = 0.0
    out[15, 15] = 0.0
    m = 0.5 * (out[0, 15] + out[15, 0])
    out[0, 15] = m
    out[15, 0] = m
    return out


def _gaussian_blur_2d(z: np.ndarray, sigma: float) -> np.ndarray:
    """
    Small, dependency-free Gaussian blur for (H,W) arrays.
    Uses separable conv with reflect padding.
    """
    a = np.asarray(z, dtype=np.float32)
    if sigma <= 0:
        return a.copy()
    radius = int(max(1, math.ceil(3.0 * float(sigma))))
    x = np.arange(-radius, radius + 1, dtype=np.float32)
    k = np.exp(-(x * x) / (2.0 * float(sigma) * float(sigma))).astype(np.float32)
    k = k / float(np.sum(k) + 1e-12)

    def _conv_axis(arr: np.ndarray, axis: int) -> np.ndarray:
        pad = radius
        pad_width = [(0, 0)] * arr.ndim
        pad_width[axis] = (pad, pad)
        arr_p = np.pad(arr, pad_width, mode="reflect")
        win = np.lib.stride_tricks.sliding_window_view(arr_p, window_shape=k.shape[0], axis=axis)
        return np.tensordot(win, k, axes=([-1], [0])).astype(np.float32)

    tmp = _conv_axis(a, axis=0)
    out = _conv_axis(tmp, axis=1)
    return out.astype(np.float32)


def _unit_p95_scale(z: np.ndarray, *, q: float = 0.95) -> np.ndarray:
    zz = np.asarray(z, dtype=np.float32)
    s = float(np.quantile(np.abs(zz), q) + 1e-12)
    return (zz / s).astype(np.float32)


def _rotate_xy(X: np.ndarray, Y: np.ndarray, theta_deg: float) -> Tuple[np.ndarray, np.ndarray]:
    th = float(theta_deg) * math.pi / 180.0
    c, s = math.cos(th), math.sin(th)
    Xr = c * X - s * Y
    Yr = s * X + c * Y
    return Xr.astype(np.float32), Yr.astype(np.float32)


def _generate_demo_targets(cfg: Dict) -> Tuple[Path, Path]:
    """
    Generate smooth analytic demo targets on a 16×16 grid with diagonal_2point BC.
    Exports an NPZ compatible with the pipeline's typical_targets format and a meta JSON.
    """
    seed = int(cfg.get("demo_seed", 0))
    rng = np.random.default_rng(seed)
    per_class = int(cfg.get("demo_per_class", 5))
    classes = list(cfg.get("demo_classes", ["bend", "saddle", "twist", "dome", "wave"]))
    amp_list = list(cfg.get("demo_amp_list", [4.0, 6.0, 8.0, 10.0, 12.0]))
    sigma = float(cfg.get("demo_smooth_sigma", 0.8))
    smooth_iters = int(cfg.get("demo_smooth_iters", 2))
    size_xy = tuple(cfg.get("demo_physical_size_xy", cfg.get("physical_size_xy", (45.0, 45.0))))

    # grid in [-1,1] for simple analytic surfaces
    u = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    X, Y = np.meshgrid(u, u, indexing="xy")

    def _post(z_raw: np.ndarray, amp: float) -> np.ndarray:
        z = _unit_p95_scale(z_raw) * float(amp)
        z = _enforce_diagonal_2point_bc_z_16(z)
        for _ in range(max(0, smooth_iters)):
            z = _gaussian_blur_2d(z, sigma=sigma)
            z = _enforce_diagonal_2point_bc_z_16(z)
        return z.astype(np.float32)

    items: List[Dict[str, object]] = []
    abs_z_list: List[np.ndarray] = []

    # fixed, paper-friendly parameter sets (5 each)
    bend_angles = [0.0, 90.0, 45.0, 30.0, 120.0]
    quad_kind = "parabola"
    for cls in classes:
        for k in range(per_class):
            amp = float(amp_list[k % len(amp_list)])
            if cls == "bend":
                theta = bend_angles[k % len(bend_angles)]
                Xr, Yr = _rotate_xy(X, Y, theta)
                d = Xr
                z_raw = (d * d) - float(np.mean(d * d))
                z = _post(z_raw, amp)
                items.append({"class": cls, "amp": amp, "theta_deg": theta, "kind": quad_kind})
            elif cls == "saddle":
                theta = (k * 18.0) % 90.0
                Xr, Yr = _rotate_xy(X, Y, theta)
                z_raw = (Xr * Xr) - (Yr * Yr)
                z = _post(z_raw, amp)
                items.append({"class": cls, "amp": amp, "theta_deg": theta})
            elif cls == "twist":
                theta = (k * 15.0) % 90.0
                Xr, Yr = _rotate_xy(X, Y, theta)
                z_raw = Xr * Yr
                if (k % 2) == 1:
                    z_raw = -z_raw
                z = _post(z_raw, amp)
                items.append({"class": cls, "amp": amp, "theta_deg": theta, "sign": -1 if (k % 2) else 1})
            elif cls == "dome":
                r2 = (X * X + Y * Y) / 2.0  # in [0,1]
                z_raw = 1.0 - r2
                z = _post(z_raw, amp)
                items.append({"class": cls, "amp": amp})
            elif cls == "wave":
                # low-frequency, smooth waves with different orientations
                uu = (X + 1.0) * 0.5  # [0,1]
                vv = (Y + 1.0) * 0.5
                mode = k % 5
                if mode == 0:
                    z_raw = np.sin(2.0 * math.pi * uu)
                    variant = "wave_x"
                elif mode == 1:
                    z_raw = np.sin(2.0 * math.pi * vv)
                    variant = "wave_y"
                elif mode == 2:
                    z_raw = np.sin(2.0 * math.pi * uu) * np.sin(math.pi * vv)
                    variant = "wave_x_taper"
                elif mode == 3:
                    z_raw = np.sin(2.0 * math.pi * uu) * np.sin(2.0 * math.pi * vv)
                    variant = "wave_xy"
                else:
                    Xr, Yr = _rotate_xy(X, Y, 45.0)
                    uu2 = (Xr + 1.0) * 0.5
                    z_raw = np.sin(2.0 * math.pi * uu2)
                    variant = "wave_diag"
                z = _post(z_raw, amp)
                items.append({"class": cls, "amp": amp, "variant": variant})
            else:
                # unknown class: fallback to a small random smooth field
                noise = rng.normal(size=(16, 16)).astype(np.float32)
                z = _post(noise, amp)
                items.append({"class": str(cls), "amp": amp, "variant": "noise_fallback"})

            abs_z_list.append(z)

    abs_z = np.stack(abs_z_list, axis=0).astype(np.float32)  # (N,16,16)
    N = int(abs_z.shape[0])
    abs_x = np.zeros((N, 16, 16), dtype=np.float32)
    abs_y = np.zeros((N, 16, 16), dtype=np.float32)

    # Compute corot/rigid via the same Kabsch split used elsewhere in this script.
    sx, sy = float(size_xy[0]), float(size_xy[1])
    corot_z = []
    rigid_z = []
    for i in range(N):
        cz_i, rz_i = _kabsch_corot_rigid_z_from_abs_xyz(abs_x[i], abs_y[i], abs_z[i], size_xy=(sx, sy))
        corot_z.append(cz_i)
        rigid_z.append(rz_i)
    corot_z = np.stack(corot_z, axis=0).astype(np.float32)
    rigid_z = np.stack(rigid_z, axis=0).astype(np.float32)

    out_npz = Path(str(cfg.get("demo_output_npz")))
    out_json = Path(str(cfg.get("demo_output_json")))
    out_npz.parent.mkdir(parents=True, exist_ok=True)
    out_json.parent.mkdir(parents=True, exist_ok=True)

    np.savez_compressed(
        str(out_npz),
        indices=np.arange(N, dtype=np.int64),
        disp_abs_x=abs_x,
        disp_abs_y=abs_y,
        disp_abs_z=abs_z,
        disp_abs_x_16x16=abs_x,
        disp_abs_y_16x16=abs_y,
        disp_abs_z_16x16=abs_z,
        disp_corot_z=corot_z,
        disp_corot_z_16x16=corot_z,
        disp_rigid_z=rigid_z,
        disp_rigid_z_16x16=rigid_z,
    )

    out_json.write_text(
        json.dumps(
            {
                "grid_hw": [16, 16],
                "bc_type": str(cfg.get("demo_bc_type", "diagonal_2point")),
                "smooth_iters": smooth_iters,
                "smooth_sigma": sigma,
                "size_xy": [sx, sy],
                "classes": classes,
                "per_class": per_class,
                "amp_list": [float(x) for x in amp_list],
                "items": items,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # optional preview montage
    if bool(cfg.get("demo_preview", True)):
        preview_dir = Path(str(cfg.get("demo_preview_dir", out_npz.parent / "demo_preview")))
        preview_dir.mkdir(parents=True, exist_ok=True)
        try:
            import matplotlib.pyplot as plt

            plt.rcParams.update({"font.family": "Arial", "savefig.facecolor": "white", "savefig.transparent": False})
            ncols = per_class
            for cls in classes:
                idxs = [i for i, it in enumerate(items) if str(it.get("class", "")) == cls]
                if not idxs:
                    continue
                fig, axes = plt.subplots(3, ncols, figsize=(2.2 * ncols, 6.2), constrained_layout=True)
                for j, ii in enumerate(idxs[:ncols]):
                    for r, (arr, title) in enumerate(
                        [
                            (abs_z[ii], "abs_z"),
                            (rigid_z[ii], "rigid_z"),
                            (corot_z[ii], "corot_z"),
                        ]
                    ):
                        ax = axes[r, j] if ncols > 1 else axes[r]
                        im = ax.imshow(arr, cmap="RdBu_r" if r < 2 else "RdBu_r", origin="upper")
                        ax.set_xticks([])
                        ax.set_yticks([])
                        if r == 0:
                            ax.set_title(f"{cls}#{j+1}", fontsize=10)
                        if j == ncols - 1:
                            fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)
                fig.savefig(preview_dir / f"demo_{cls}.png", dpi=200)
                plt.close(fig)
        except Exception:
            pass

    return out_npz, out_json


def _fft_shape_features_16x16(z: np.ndarray) -> Dict[str, float]:
    """
    Cheap spectral features on a 16×16 grid (for richer shape taxonomy).
    Returns:
      - top_kx, top_ky: argmax frequency index (excluding DC), kx in [0,15], ky in [0,8]
      - axis_energy_ratio: energy on axes (kx==0 or ky==0) / total (excluding DC)
      - high_energy_ratio: energy on high band (kx>=4 or ky>=4) / total (excluding DC)
    """
    zz = np.asarray(z, dtype=np.float32)
    if zz.shape != (16, 16):
        raise ValueError(f"_fft_shape_features_16x16 expects (16,16), got {zz.shape}")

    # remove DC to emphasize pattern
    zz = zz - float(np.mean(zz))
    F = np.fft.rfft2(zz)  # (16, 9)
    mag = np.abs(F).astype(np.float32)
    mag[0, 0] = 0.0
    total = float(np.sum(mag) + 1e-12)

    flat_idx = int(np.argmax(mag))
    kx = int(flat_idx // mag.shape[1])
    ky = int(flat_idx % mag.shape[1])

    axis_mask = np.zeros_like(mag, dtype=bool)
    axis_mask[0, :] = True
    axis_mask[:, 0] = True
    axis_mask[0, 0] = False

    high_mask = np.zeros_like(mag, dtype=bool)
    high_mask[4:, :] = True
    high_mask[:, 4:] = True
    high_mask[0, 0] = False

    axis_ratio = float(np.sum(mag[axis_mask]) / total)
    high_ratio = float(np.sum(mag[high_mask]) / total)

    return {
        "top_kx": float(kx),
        "top_ky": float(ky),
        "axis_energy_ratio": float(axis_ratio),
        "high_energy_ratio": float(high_ratio),
    }


class QuadFit:
    """Quadratic surface fit: z ≈ a x^2 + b y^2 + c x y + d x + e y + f."""

    __slots__ = ("a", "b", "c", "d", "e", "f")

    def __init__(self, a: float, b: float, c: float, d: float, e: float, f: float) -> None:
        self.a = float(a)
        self.b = float(b)
        self.c = float(c)
        self.d = float(d)
        self.e = float(e)
        self.f = float(f)

    def hessian(self) -> np.ndarray:
        return np.array([[2.0 * self.a, self.c], [self.c, 2.0 * self.b]], dtype=np.float32)


def _fit_quadratic_surface(z: np.ndarray) -> QuadFit:
    """Fit a quadratic surface on x,y in [-1,1] using least squares."""
    zz = np.asarray(z, dtype=np.float32)
    H, W = zz.shape
    xs = np.linspace(-1.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(-1.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys, indexing="xy")
    Xv = X.reshape(-1)
    Yv = Y.reshape(-1)
    Zv = zz.reshape(-1)
    A = np.stack([Xv * Xv, Yv * Yv, Xv * Yv, Xv, Yv, np.ones_like(Xv)], axis=1)
    coef, *_ = np.linalg.lstsq(A, Zv, rcond=None)
    return QuadFit(a=float(coef[0]), b=float(coef[1]), c=float(coef[2]), d=float(coef[3]), e=float(coef[4]), f=float(coef[5]))


def _classify_shape(
    fit: QuadFit,
    amp_p95: float,
    rough: float,
    quad_r2: Optional[float],
    fft_top_kx: float,
    fft_top_ky: float,
    fft_axis_energy_ratio: float,
    fft_high_energy_ratio: float,
    cfg: Dict,
) -> Tuple[str, Dict]:
    H = fit.hessian()
    w, V = np.linalg.eigh(H)  # w sorted asc
    k1 = float(w[0])
    k2 = float(w[1])
    # sort by magnitude (k_abs1 >= k_abs2)
    if abs(k2) > abs(k1):
        k_abs1, k_abs2 = k2, k1
        v1 = V[:, 1]
    else:
        k_abs1, k_abs2 = k1, k2
        v1 = V[:, 0]

    curv_mag = max(abs(k1), abs(k2))
    flat_amp = float(cfg.get("flat_amp_p95_max", 1e-8))
    if amp_p95 <= max(1e-12, flat_amp):
        return "flat", {"k1": k1, "k2": k2, "curv_mag": curv_mag}

    curv_rel = float(curv_mag / (amp_p95 + 1e-12))
    base = "other"
    if curv_rel < float(cfg.get("min_curvature_rel", 0.02)):
        base = "low_curvature"

    info: Dict = {"k1": k1, "k2": k2, "curv_mag": curv_mag, "curv_rel": curv_rel}
    if quad_r2 is not None:
        info["quad_r2"] = float(quad_r2)
    rough_rel = float(float(rough) / (float(amp_p95) + 1e-12))
    info["rough_rel"] = rough_rel
    info["fft_top_kx"] = float(fft_top_kx)
    info["fft_top_ky"] = float(fft_top_ky)
    info["fft_axis_energy_ratio"] = float(fft_axis_energy_ratio)
    info["fft_high_energy_ratio"] = float(fft_high_energy_ratio)

    if base == "other":
        # principal curvatures have opposite signs => potential saddle/twist/weak-bend
        if (k1 * k2) < 0:
            abs_k1 = abs(float(k1))
            abs_k2 = abs(float(k2))
            opp_curv_ratio = float(min(abs_k1, abs_k2) / (max(abs_k1, abs_k2) + 1e-12))
            neg_gauss_norm = float(max(0.0, -(float(k1) * float(k2))) / (abs_k1 * abs_k1 + abs_k2 * abs_k2 + 1e-12))
            info["opp_curv_ratio"] = opp_curv_ratio
            info["neg_gauss_norm"] = neg_gauss_norm

            # --- 严格的 bend vs saddle 分离 ---
            # 弱双曲（次主曲率远小于主主曲率）：视觉更像单向弯曲，不判为 saddle
            # 提高阈值：opp_curv_ratio <= 0.25 时归为 bending（而非 saddle）
            bend_like_max = float(cfg.get("bend_like_opp_curv_ratio_max", 0.25))
            if opp_curv_ratio <= bend_like_max:
                # 弱双曲 => 按主曲率方向归为 bending
                ratio = float(abs(k_abs1) / (abs(k_abs2) + 1e-12))
                ang = float(math.degrees(math.atan2(float(v1[1]), float(v1[0]))))
                ang = float((ang + 180.0) % 180.0)  # [0,180)
                info["ratio"] = float(ratio)
                info["angle_deg"] = float(ang)
                y0, y1 = tuple(cfg.get("bend_angle_y_band_deg", (82.0, 98.0)))
                d0, d1 = tuple(cfg.get("bend_angle_diag_band_deg", (30.0, 60.0)))
                if float(y0) <= ang <= float(y1):
                    base = "bending_y"
                elif (float(d0) <= ang <= float(d1)) or ((180.0 - float(d1)) <= ang <= (180.0 - float(d0))):
                    base = "bending_diag"
                else:
                    base = "bending_x"
            else:
                # twist heuristic A: xy term dominates the diagonal curvature terms
                twist_ratio = float(cfg.get("twist_ratio", 1.2))
                denom = abs(2.0 * fit.a) + abs(2.0 * fit.b) + 1e-12
                c_over_diag = float(abs(fit.c) / denom)
                info["c_over_diag"] = c_over_diag

                # twist heuristic B: principal direction near 45°/135° (xy-cross-term dominated)
                ang = float(math.degrees(math.atan2(float(v1[1]), float(v1[0]))))
                ang = float((ang + 180.0) % 180.0)  # [0,180)
                info["angle_deg"] = float(ang)
                a0, a1 = tuple(cfg.get("twist_angle_band_deg", (32.0, 58.0)))
                is_twist_angle = (float(a0) <= ang <= float(a1)) or ((180.0 - float(a1)) <= ang <= (180.0 - float(a0)))

                if c_over_diag >= twist_ratio or is_twist_angle:
                    base = "twist"
                else:
                    # 严格 saddle 判定：
                    # 1) 两个主曲率量级可比 (opp_curv_ratio >= saddle_min_ratio)
                    # 2) 负高斯曲率强度足够 (neg_gauss_norm >= saddle_min_negk)
                    # 3) 二次曲面拟合质量足够好（排除噪声导致的假 saddle）
                    saddle_min_ratio = float(cfg.get("saddle_min_opp_curv_ratio", 0.35))
                    saddle_min_negk = float(cfg.get("saddle_min_neg_gauss_norm", 0.12))
                    saddle_min_quad_r2 = float(cfg.get("saddle_min_quad_r2", 0.90))
                    quad_ok = (quad_r2 is None) or (float(quad_r2) >= saddle_min_quad_r2)
                    if (opp_curv_ratio >= saddle_min_ratio) and (neg_gauss_norm >= saddle_min_negk) and quad_ok:
                        base = "saddle"
                    else:
                        base = "other"
        else:
            # same-sign curvatures
            bend_ratio = float(cfg.get("bend_ratio", 6.0))
            ratio = float(abs(k_abs1) / (abs(k_abs2) + 1e-12))
            if ratio >= bend_ratio:
                ang = float(math.degrees(math.atan2(float(v1[1]), float(v1[0]))))
                ang = float((ang + 180.0) % 180.0)  # [0,180)
                info["ratio"] = float(ratio)
                info["angle_deg"] = float(ang)
                y0, y1 = tuple(cfg.get("bend_angle_y_band_deg", (82.0, 98.0)))
                d0, d1 = tuple(cfg.get("bend_angle_diag_band_deg", (30.0, 60.0)))
                if float(y0) <= ang <= float(y1):
                    base = "bending_y"
                elif (float(d0) <= ang <= float(d1)) or ((180.0 - float(d1)) <= ang <= (180.0 - float(d0))):
                    base = "bending_diag"
                else:
                    base = "bending_x"
            # same-sign bowl/dome
            elif (k1 > 0 and k2 > 0) or (k1 < 0 and k2 < 0):
                base = "bowl" if (k1 > 0 and k2 > 0) else "dome"

    # post-process: wavy/complex (only when not already a clean low-order class)
    if base in ("other", "low_curvature"):
        if quad_r2 is not None and float(quad_r2) < float(cfg.get("complex_quad_r2_max", 0.985)):
            base = "complex"
        elif rough_rel >= float(cfg.get("wavy_rough_rel_min", 0.22)):
            base = "wavy"

    # frequency-based refinement: separate “multi-lobe / ripple” patterns
    fft_high_min = float(cfg.get("fft_high_energy_min", 0.18))
    fft_multi_k = float(cfg.get("fft_multi_min_k", 4))
    axis_max_for_checker = float(cfg.get("fft_axis_energy_max_for_checker", 0.55))
    is_ripple = (float(fft_high_energy_ratio) >= fft_high_min) and (max(float(fft_top_kx), float(fft_top_ky)) >= fft_multi_k)

    if base == "bending_x" and is_ripple:
        base = "bending_x_ripple"
    elif base == "bending_y" and is_ripple:
        base = "bending_y_ripple"
    elif base in ("saddle", "twist") and is_ripple and float(fft_axis_energy_ratio) <= axis_max_for_checker:
        base = "checker_ripple"
    elif base in ("other", "wavy") and is_ripple and float(fft_axis_energy_ratio) <= axis_max_for_checker:
        base = "checker_ripple"

    return str(base), info


def _robust_vlim(vals: np.ndarray, clip_percentile: float, symmetric: bool = True) -> Tuple[float, float]:
    v = np.asarray(vals, dtype=np.float32).reshape(-1)
    q = float(np.percentile(np.abs(v), float(clip_percentile)))
    if not np.isfinite(q) or q <= 1e-12:
        q = float(np.max(np.abs(v)) + 1e-6)
    return (-q, q) if symmetric else (-q, q)


def _save_field_svg(out_path: Path, z: np.ndarray, cmap: str, vlim: Tuple[float, float], figsize: Tuple[float, float] = (2.6, 2.6)) -> None:
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(z, cmap=cmap, vmin=vlim[0], vmax=vlim[1], interpolation="nearest")
    ax.set_axis_off()
    fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _save_field_png(out_path: Path, z: np.ndarray, cmap: str, vlim: Tuple[float, float], dpi: int = 300, figsize: Tuple[float, float] = (3.0, 3.0)) -> None:
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(z, cmap=cmap, vmin=vlim[0], vmax=vlim[1], interpolation="nearest")
    ax.set_axis_off()
    fig.savefig(out_path, dpi=int(dpi), bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _save_material_field(
    out_path: Path,
    layer_bin: np.ndarray,
    passive_color: str = "#D6DADF",
    active_color: str = "#7FA6A0",
    figsize: Tuple[float, float] = (2.6, 2.6),
    dpi: Optional[int] = None,
    fmt: str = "svg",
) -> None:
    """
    保存二值材料图（无标注、透明底）。

    Args:
        layer_bin: (H,W) with values in {0,1}
    """
    arr = np.asarray(layer_bin, dtype=np.float32)
    arr = (arr > 0.5).astype(np.float32)
    cmap = ListedColormap([passive_color, active_color])

    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(arr, cmap=cmap, vmin=0.0, vmax=1.0, interpolation="nearest")
    ax.set_axis_off()
    if fmt.lower() == "png":
        fig.savefig(out_path, dpi=int(dpi) if dpi is not None else 300, bbox_inches="tight", pad_inches=0.0, transparent=True)
    else:
        fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _save_typical_subset_montage(
    out_path: Path,
    rows: List[Dict[str, Optional[np.ndarray]]],
    cmap_z: str,
    clip_percentile: float,
    dpi: int,
    save_svg: bool,
    save_png: bool,
) -> None:
    """
    导出典型子集的“无标注”蒙太奇：每行一个样本，列为 abs_z / corot_z / mat_L0 / mat_L1。
    """
    if not rows:
        return

    n = len(rows)
    fig_w = 2.15 * 4
    fig_h = 2.15 * n
    fig, axes = plt.subplots(nrows=n, ncols=4, figsize=(fig_w, fig_h))
    if n == 1:
        axes = np.expand_dims(axes, axis=0)

    abs_stack = np.stack([np.asarray(r["abs_z"], dtype=np.float32) for r in rows], axis=0)
    vlim_abs = _robust_vlim(abs_stack, clip_percentile=clip_percentile, symmetric=True)

    cor_list = [r.get("corot_z") for r in rows]
    if all(c is not None for c in cor_list):
        cor_stack = np.stack([np.asarray(c, dtype=np.float32) for c in cor_list if c is not None], axis=0)
        vlim_cor = _robust_vlim(cor_stack, clip_percentile=clip_percentile, symmetric=True)
    else:
        vlim_cor = vlim_abs

    passive = "#D6DADF"
    active0 = "#7FA6A0"
    active1 = "#B89B73"
    cmap_m0 = ListedColormap([passive, active0])
    cmap_m1 = ListedColormap([passive, active1])

    for i, r in enumerate(rows):
        # abs_z
        ax = axes[i, 0]
        ax.imshow(np.asarray(r["abs_z"], dtype=np.float32), cmap=cmap_z, vmin=vlim_abs[0], vmax=vlim_abs[1], interpolation="nearest")
        ax.set_axis_off()

        # corot_z (optional)
        ax = axes[i, 1]
        cor = r.get("corot_z")
        if cor is None:
            ax.set_axis_off()
        else:
            ax.imshow(np.asarray(cor, dtype=np.float32), cmap=cmap_z, vmin=vlim_cor[0], vmax=vlim_cor[1], interpolation="nearest")
            ax.set_axis_off()

        # materials (optional)
        m0 = r.get("mat0")
        m1 = r.get("mat1")
        ax = axes[i, 2]
        if m0 is None:
            ax.set_axis_off()
        else:
            ax.imshow((np.asarray(m0, dtype=np.float32) > 0.5).astype(np.float32), cmap=cmap_m0, vmin=0.0, vmax=1.0, interpolation="nearest")
            ax.set_axis_off()

        ax = axes[i, 3]
        if m1 is None:
            ax.set_axis_off()
        else:
            ax.imshow((np.asarray(m1, dtype=np.float32) > 0.5).astype(np.float32), cmap=cmap_m1, vmin=0.0, vmax=1.0, interpolation="nearest")
            ax.set_axis_off()

    plt.tight_layout(pad=0.0)
    if save_svg:
        fig.savefig(out_path.with_suffix(".svg"), format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    if save_png:
        fig.savefig(out_path.with_suffix(".png"), dpi=int(dpi), bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _surface_area_from_grid(X: np.ndarray, Y: np.ndarray, Z: np.ndarray) -> float:
    """Vectorized triangulated surface area for a regular grid."""
    X = np.asarray(X, dtype=np.float32)
    Y = np.asarray(Y, dtype=np.float32)
    Z = np.asarray(Z, dtype=np.float32)
    p00 = np.stack([X[:-1, :-1], Y[:-1, :-1], Z[:-1, :-1]], axis=-1)
    p01 = np.stack([X[:-1, 1:], Y[:-1, 1:], Z[:-1, 1:]], axis=-1)
    p10 = np.stack([X[1:, :-1], Y[1:, :-1], Z[1:, :-1]], axis=-1)
    p11 = np.stack([X[1:, 1:], Y[1:, 1:], Z[1:, 1:]], axis=-1)

    c1 = np.cross(p01 - p00, p11 - p00)
    c2 = np.cross(p11 - p00, p10 - p00)
    a1 = 0.5 * np.linalg.norm(c1, axis=-1)
    a2 = 0.5 * np.linalg.norm(c2, axis=-1)
    return float(np.sum(a1 + a2))


def _format_quadratic_markdown(a: float, b: float, c: float, d: float, e: float, f: float, digits: int = 4) -> str:
    """
    Return a compact Markdown/LaTeX string:
      z(u,v) = a x^2 + b y^2 + c x y + d x + e y + f,  x=2u-1, y=2v-1
    """
    def fmt(x: float) -> str:
        return f"{x:.{digits}g}"

    return (
        f"$z(u,v) \\approx {fmt(a)}x^2 + {fmt(b)}y^2 + {fmt(c)}xy + {fmt(d)}x + {fmt(e)}y + {fmt(f)}$, "
        f"where $x=2u-1,\\;y=2v-1$."
    )


def _format_quadratic_multiline_text(a: float, b: float, c: float, d: float, e: float, f: float, digits: int = 4) -> str:
    def fmt(x: float) -> str:
        return f"{x:.{digits}g}"

    # Avoid very long single-line mathtext; keep readable in figure corner.
    return (
        "Quadratic fit (normalized):\n"
        f"z ~= {fmt(a)} x^2 + {fmt(b)} y^2 + {fmt(c)} x y\n"
        f"    + {fmt(d)} x + {fmt(e)} y + {fmt(f)}\n"
        "x=2u-1, y=2v-1"
    )


def _r2_score(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    yt = np.asarray(y_true, dtype=np.float32).reshape(-1)
    yp = np.asarray(y_pred, dtype=np.float32).reshape(-1)
    if yt.size == 0:
        return 0.0
    ss_res = float(np.sum((yp - yt) ** 2))
    y0 = float(np.mean(yt))
    ss_tot = float(np.sum((yt - y0) ** 2))
    if ss_tot <= 1e-12:
        return 0.0
    return float(1.0 - ss_res / ss_tot)


def _cosine_design_matrix_16x16(max_mode: int) -> Tuple[np.ndarray, List[Tuple[int, int]]]:
    """
    Build A for z(u,v) ≈ Σ a_{mn} cos(mπu)cos(nπv), m,n=0..K.
    Returns:
      A: (256, (K+1)^2)
      terms: list of (m,n) aligned with columns.
    """
    K = int(max(0, max_mode))
    u = np.linspace(0.0, 1.0, 16, dtype=np.float32)
    v = np.linspace(0.0, 1.0, 16, dtype=np.float32)
    U, V = np.meshgrid(u, v, indexing="xy")
    Uv = U.reshape(-1)
    Vv = V.reshape(-1)
    cols: List[np.ndarray] = []
    terms: List[Tuple[int, int]] = []
    for m in range(K + 1):
        cm = np.cos(float(m) * math.pi * Uv)
        for n in range(K + 1):
            cn = np.cos(float(n) * math.pi * Vv)
            cols.append((cm * cn).astype(np.float32))
            terms.append((m, n))
    A = np.stack(cols, axis=1)  # (256, D)
    return A, terms


def _fit_cosine_series(z: np.ndarray, max_mode: int, cache: Dict[int, Tuple[np.ndarray, List[Tuple[int, int]]]]) -> Tuple[np.ndarray, float, List[Tuple[int, int]]]:
    """
    Fit cosine series on 16×16 grid. Returns (coef, r2, terms).
    """
    if int(max_mode) not in cache:
        cache[int(max_mode)] = _cosine_design_matrix_16x16(int(max_mode))
    A, terms = cache[int(max_mode)]
    y = np.asarray(z, dtype=np.float32).reshape(-1)
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    y_hat = A @ coef
    r2 = _r2_score(y, y_hat)
    return coef.astype(np.float32), float(r2), terms


def _top_terms_by_abs_coef(
    coef: np.ndarray,
    terms: List[Tuple[int, int]],
    max_terms: int,
) -> List[Tuple[int, int, float]]:
    coef = np.asarray(coef, dtype=np.float32).reshape(-1)
    order = np.argsort(-np.abs(coef))
    out: List[Tuple[int, int, float]] = []
    for idx in order:
        a = float(coef[int(idx)])
        if abs(a) <= 1e-12:
            continue
        m, n = terms[int(idx)]
        out.append((int(m), int(n), float(a)))
        if len(out) >= int(max_terms):
            break
    return out


def _format_cosine_terms_multiline(
    coef: np.ndarray,
    terms: List[Tuple[int, int]],
    r2: float,
    max_terms: int,
    digits: int,
) -> str:
    """
    Display top-|coef| terms in a compact multiline string.
    """
    top = _top_terms_by_abs_coef(coef, terms, max_terms=max_terms)

    def fmt(x: float) -> str:
        return f"{x:.{digits}g}"

    def cos1(k: int, var: str) -> str:
        if k == 1:
            return f"cos(pi*{var})"
        return f"cos({k}*pi*{var})"

    lines: List[str] = []
    lines.append(f"Trig fit (R2={r2:.4f}):")
    lines.append("z(u,v) ~= sum a_mn cos(m*pi*u)cos(n*pi*v)")
    for m, n, a in top:
        if m == 0 and n == 0:
            t = "1"
        elif m == 0:
            t = cos1(int(n), "v")
        elif n == 0:
            t = cos1(int(m), "u")
        else:
            t = f"{cos1(int(m), 'u')}*{cos1(int(n), 'v')}"
        sign = "+" if a >= 0 else "-"
        lines.append(f"{sign} {fmt(abs(a))} {t}")
    return "\n".join(lines)


def _format_cosine_markdown_expr(
    top_terms: List[Tuple[int, int, float]],
    digits: int,
) -> str:
    def fmt(x: float) -> str:
        return f"{x:.{int(digits)}g}"

    def cos1(k: int, var: str) -> str:
        if k == 1:
            return f"\\cos(\\pi {var})"
        return f"\\cos({k}\\pi {var})"

    pieces: List[str] = []
    for m, n, a in top_terms:
        a = float(a)
        if abs(a) <= 1e-12:
            continue
        if m == 0 and n == 0:
            basis = ""
        elif m == 0:
            basis = cos1(int(n), "v")
        elif n == 0:
            basis = cos1(int(m), "u")
        else:
            basis = cos1(int(m), "u") + cos1(int(n), "v")

        coeff = fmt(abs(a))
        if not pieces:
            sign = "-" if a < 0 else ""
            pieces.append(f"{sign}{coeff}{basis}")
        else:
            sign = "-" if a < 0 else "+"
            pieces.append(f" {sign} {coeff}{basis}")

    if not pieces:
        return "0"
    return "".join(pieces)


def _reconstruct_from_selected_terms(A: np.ndarray, indices: Sequence[int], values: Sequence[float]) -> np.ndarray:
    y = np.zeros((A.shape[0],), dtype=np.float32)
    for idx, val in zip(indices, values):
        y += float(val) * A[:, int(idx)]
    return y


def _quantize_coeffs_with_scale(
    beta: np.ndarray,
    A_sel: np.ndarray,
    y_full: np.ndarray,
    scale: float,
    max_iters: int = 2,
    multiple: int = 1,
) -> Tuple[np.ndarray, float]:
    """
    Quantize coefficients to scale * integers and do a few local refinements.
    Returns (ints, rel_l2_error) where rel_l2 compares to y_full.
    """
    b = np.asarray(beta, dtype=np.float32).reshape(-1)
    s = float(scale)
    if s <= 0:
        raise ValueError(f"scale must be positive, got {scale}")
    step = int(max(1, int(multiple)))
    denom = float(np.linalg.norm(y_full) + 1e-12)

    ints = (np.rint((b / s) / float(step)) * int(step)).astype(np.int64)

    def rel_for(v: np.ndarray) -> float:
        y_hat = A_sel @ (v.astype(np.float32) * s)
        return float(np.linalg.norm(y_full - y_hat) / denom)

    rel = rel_for(ints)
    if int(max_iters) <= 0:
        return ints, rel

    for _ in range(int(max_iters)):
        improved = False
        for j in range(ints.size):
            base = int(ints[j])
            best = base
            best_rel = rel
            for delta in (-step, step):
                ints_try = ints.copy()
                ints_try[j] = base + delta
                rel_try = rel_for(ints_try)
                if rel_try < best_rel - 1e-12:
                    best_rel = rel_try
                    best = int(base + delta)
            if best != base:
                ints[j] = best
                rel = best_rel
                improved = True
        if not improved:
            break

    return ints, rel


def _simplify_cosine_series(
    coef: np.ndarray,
    A: np.ndarray,
    terms: List[Tuple[int, int]],
    max_terms: int,
    rel_l2_max: float,
    *,
    method: str = "omp",
    candidate_top_n: int = 0,
    candidate_max_mode: Optional[int] = None,
    force_constant: bool = True,
    exact_terms: bool = False,
    max_cross_terms: Optional[int] = None,
) -> Tuple[List[int], float, np.ndarray, np.ndarray]:
    """
    Pick <= max_terms cosine terms so that ||full - partial||/||full|| <= rel_l2_max (if possible).

    Returns:
      sel_indices: indices into A/terms
      rel_l2: achieved rel L2 error vs full fit
      y_full: (256,) full prediction
      beta: (len(sel_indices),) least-squares coefficients for the simplified series
    """
    c_full = np.asarray(coef, dtype=np.float32).reshape(-1)
    y_full = (A @ c_full).astype(np.float32)  # (256,)
    denom = float(np.linalg.norm(y_full) + 1e-12)

    term_to_idx = {tuple(t): i for i, t in enumerate(terms)}
    sel: List[int] = []
    if bool(force_constant) and (0, 0) in term_to_idx:
        sel.append(int(term_to_idx[(0, 0)]))

    cross_mask = np.asarray([(int(m) > 0 and int(n) > 0) for (m, n) in terms], dtype=bool)

    def _cross_count(idx_list: List[int]) -> int:
        if not idx_list:
            return 0
        return int(np.sum(cross_mask[np.asarray(idx_list, dtype=np.int64)]))

    def solve_ls(sel_idx: List[int]) -> Tuple[np.ndarray, float]:
        As = A[:, sel_idx]
        beta, *_ = np.linalg.lstsq(As, y_full, rcond=None)
        y_hat = As @ beta
        rel = float(np.linalg.norm(y_full - y_hat) / denom)
        return beta.astype(np.float32), rel

    method_n = str(method).strip().lower()
    max_mode_cap: Optional[int] = None
    if candidate_max_mode is not None:
        try:
            cap = int(candidate_max_mode)
            if cap > 0:
                max_mode_cap = cap
        except Exception:
            max_mode_cap = None

    # Exact best-subset selection (practical only for small term budgets + small candidate pools).
    if method_n in ("exact", "bruteforce", "bestk", "best_k"):
        # build a candidate pool (default: top-|coef| indices, since users often say "30 terms")
        cand: List[int] = []
        if int(candidate_top_n) > 0:
            order = np.argsort(-np.abs(c_full))
            for idx in order.tolist():
                if abs(float(c_full[int(idx)])) <= 1e-12:
                    break
                cand.append(int(idx))
                if len(cand) >= int(candidate_top_n):
                    break
        else:
            # Safety default: exact search over all columns can explode.
            # If user didn't specify a candidate pool, cap it to a small top-N.
            order = np.argsort(-np.abs(c_full))
            for idx in order.tolist():
                if abs(float(c_full[int(idx)])) <= 1e-12:
                    break
                cand.append(int(idx))
                if len(cand) >= 30:
                    break

        for i in sel:
            if i not in cand:
                cand.insert(0, int(i))

        if max_mode_cap is not None:
            cand = [i for i in cand if int(terms[int(i)][0]) <= max_mode_cap and int(terms[int(i)][1]) <= max_mode_cap]
            for i in sel:
                if i not in cand and int(terms[int(i)][0]) <= max_mode_cap and int(terms[int(i)][1]) <= max_mode_cap:
                    cand.insert(0, int(i))
        if max_cross_terms is not None and int(max_cross_terms) <= 0:
            cand = [i for i in cand if not bool(cross_mask[int(i)])]
            for i in sel:
                if i not in cand and not bool(cross_mask[int(i)]):
                    cand.insert(0, int(i))

        if not cand:
            if max_mode_cap is None:
                cand = [int(np.argmax(np.abs(c_full)))]
            else:
                allowed0 = np.asarray(
                    [(int(m) <= max_mode_cap and int(n) <= max_mode_cap) for (m, n) in terms],
                    dtype=bool,
                )
                cc = np.abs(c_full).copy()
                cc[~allowed0] = -1.0
                cand = [int(np.argmax(cc))]

        # target term count (at least 1)
        k_target = int(max(1, max_terms))
        if len(cand) < k_target:
            # fall back to greedy selection if we don't have enough candidates
            method_n = "omp"
        else:
            # If exact_terms=False, allow using fewer terms when the error budget is already met.
            k_list = [k_target] if bool(exact_terms) else list(range(max(1, len(sel)), k_target + 1))

            best_sel: Optional[List[int]] = None
            best_beta: Optional[np.ndarray] = None
            best_rel = float("inf")
            best_freq = float("inf")

            for k_now in k_list:
                if k_now < len(sel):
                    continue
                pool = [i for i in cand if i not in sel]
                need = int(k_now - len(sel))
                if need <= 0:
                    beta0, rel0 = solve_ls(sel)
                    freq0 = float(sum(int(terms[i][0]) ** 2 + int(terms[i][1]) ** 2 for i in sel))
                    if (rel0 < best_rel - 1e-12) or (abs(rel0 - best_rel) <= 1e-12 and freq0 < best_freq):
                        best_rel, best_freq = rel0, freq0
                        best_sel, best_beta = list(sel), beta0
                    if not bool(exact_terms) and best_rel <= float(rel_l2_max):
                        break
                    continue

                # Hard guard: avoid blowing up on huge combination counts.
                try:
                    comb_cnt = math.comb(len(pool), need)
                except Exception:
                    comb_cnt = 10**9
                if comb_cnt > 500_000:
                    # too many combinations -> fall back to greedy OMP
                    method_n = "omp"
                    break

                for combo in combinations(pool, need):
                    sel_try = list(sel) + [int(x) for x in combo]
                    if max_cross_terms is not None and _cross_count(sel_try) > int(max_cross_terms):
                        continue
                    beta1, rel1 = solve_ls(sel_try)
                    # tie-breaker: prefer lower-frequency modes (smoother) if errors are essentially equal
                    freq1 = float(sum(int(terms[i][0]) ** 2 + int(terms[i][1]) ** 2 for i in sel_try))
                    if (rel1 < best_rel - 1e-12) or (abs(rel1 - best_rel) <= 1e-12 and freq1 < best_freq):
                        best_rel, best_freq = rel1, freq1
                        best_sel, best_beta = sel_try, beta1

                if best_sel is not None and (not bool(exact_terms)) and best_rel <= float(rel_l2_max):
                    break

            if method_n != "omp" and best_sel is not None and best_beta is not None:
                return best_sel, float(best_rel), y_full, best_beta.astype(np.float32)

    # Greedy OMP-like selection to minimize ||y_full - y_simpl||_2
    allowed = None
    if max_mode_cap is not None:
        allowed = np.asarray([(int(m) <= max_mode_cap and int(n) <= max_mode_cap) for (m, n) in terms], dtype=bool)
    if max_cross_terms is not None and int(max_cross_terms) <= 0:
        allowed = (~cross_mask) if allowed is None else (allowed & (~cross_mask))

    if not sel:
        if allowed is None:
            sel.append(int(np.argmax(np.abs(c_full))))
        else:
            cc = np.abs(c_full).copy()
            cc[~allowed] = -1.0
            sel.append(int(np.argmax(cc)))
    beta, rel = solve_ls(sel)
    if (not bool(exact_terms)) and (rel <= float(rel_l2_max) or int(max_terms) <= len(sel)):
        return sel, rel, y_full, beta

    for _ in range(max(0, int(max_terms) - len(sel))):
        As = A[:, sel]
        y_hat = As @ beta
        resid = y_full - y_hat
        corr = np.abs(A.T @ resid)  # (D,)
        corr[np.asarray(sel, dtype=np.int64)] = -1.0
        if allowed is not None:
            corr[~allowed] = -1.0
        if max_cross_terms is not None and _cross_count(sel) >= int(max_cross_terms):
            corr[cross_mask] = -1.0
        best = int(np.argmax(corr))
        if best in sel:
            break
        sel.append(best)
        beta, rel = solve_ls(sel)
        if (not bool(exact_terms)) and rel <= float(rel_l2_max):
            break

    return sel, rel, y_full, beta


def _format_cosine_terms_simplified(
    coef: np.ndarray,
    terms: List[Tuple[int, int]],
    A: np.ndarray,
    r2: float,
    cfg: Dict,
    y_true: np.ndarray,
) -> Tuple[str, Dict]:
    """
    Option 1 (paper-friendly):
    - choose <=K cosine bases;
    - refit coefficients by least squares on these bases;
    - enforce simplified surface close to full cosine fit on 16x16 grid.
    """
    max_terms = int(cfg.get("cosine_simplify_max_terms", 5))
    max_terms_hard = int(cfg.get("cosine_simplify_max_terms_hard", max_terms))
    rel_l2_max = float(cfg.get("cosine_simplify_rel_l2_max", 0.005))
    coef_digits = int(cfg.get("cosine_simplify_coef_digits", 4))
    method = str(cfg.get("cosine_simplify_method", "omp"))
    candidate_top_n = int(cfg.get("cosine_simplify_candidate_top_n", 0))
    candidate_max_mode = cfg.get("cosine_simplify_candidate_max_mode", None)
    force_constant = bool(cfg.get("cosine_simplify_force_constant", True))
    exact_terms = bool(cfg.get("cosine_simplify_exact_terms", False))
    coeff_scales = cfg.get("cosine_simplify_coeff_scales", [0.1, 0.05])
    coeff_multiples = cfg.get("cosine_simplify_coeff_multiples", [10, 5])
    max_cross_terms = cfg.get("cosine_simplify_max_cross_terms", None)
    coeff_refine_iters = int(cfg.get("cosine_simplify_coeff_refine_iters", 2))
    min_r2 = float(cfg.get("cosine_simplify_min_r2", 0.99))
    cosine_max_mode = int(cfg.get("cosine_max_mode", 3))
    enforce_min_r2 = bool(cfg.get("cosine_simplify_enforce_min_r2", True))
    fallback_max_terms = int(cfg.get("cosine_simplify_fallback_max_terms", max(len(terms), int(max_terms_hard))))
    fallback_coef_digits = int(cfg.get("cosine_simplify_fallback_coef_digits", max(int(coef_digits), 6)))
    fallback_coef_min_abs = float(cfg.get("cosine_simplify_fallback_coef_min_abs", 1e-12))

    def _normalize_scales(x) -> List[float]:
        out: List[float] = []
        if isinstance(x, (list, tuple)):
            for v in x:
                try:
                    fv = float(v)
                except Exception:
                    continue
                if fv > 0:
                    out.append(fv)
        else:
            try:
                fv = float(x)
                if fv > 0:
                    out.append(fv)
            except Exception:
                pass
        return out or [0.1, 0.05]

    def _normalize_multiples(x) -> List[int]:
        out: List[int] = []
        if isinstance(x, (list, tuple)):
            for v in x:
                try:
                    iv = int(v)
                except Exception:
                    continue
                if iv > 0:
                    out.append(iv)
        else:
            try:
                iv = int(x)
                if iv > 0:
                    out.append(iv)
            except Exception:
                pass
        return out or [1]

    def _build_tiers() -> List[Dict]:
        tiers: List[Dict] = []
        tiers.append(
            {
                "max_terms": int(max_terms),
                "max_terms_hard": int(max_terms_hard),
                "candidate_max_mode": candidate_max_mode,
                "max_cross_terms": max_cross_terms,
                "coeff_scales": _normalize_scales(coeff_scales),
                "coeff_multiples": _normalize_multiples(coeff_multiples),
            }
        )
        tiers.append(
            {
                "max_terms": int(max_terms),
                "max_terms_hard": max(int(max_terms_hard), int(max_terms) + 1),
                "candidate_max_mode": cosine_max_mode,
                "max_cross_terms": None if max_cross_terms is None else max(int(max_cross_terms), 2),
                "coeff_scales": _normalize_scales(coeff_scales),
                "coeff_multiples": _normalize_multiples(coeff_multiples),
            }
        )
        tiers.append(
            {
                "max_terms": int(max_terms),
                "max_terms_hard": max(int(max_terms_hard), int(max_terms) + 2),
                "candidate_max_mode": cosine_max_mode,
                "max_cross_terms": None,
                "coeff_scales": _normalize_scales(cfg.get("cosine_simplify_coeff_scales_fallback", [0.1, 0.05, 0.02])),
                "coeff_multiples": _normalize_multiples(cfg.get("cosine_simplify_coeff_multiples_fallback", [5, 1])),
            }
        )
        return tiers

    y_true_vec = np.asarray(y_true, dtype=np.float32).reshape(-1)

    best_scale = _normalize_scales(coeff_scales)[0]
    best_mult = _normalize_multiples(coeff_multiples)[0]
    best_ints = None
    best_rel = float("inf")
    best_r2 = -1.0
    best_sel: Optional[List[int]] = None
    best_terms = int(max_terms)
    best_tier = 0
    tiers = _build_tiers()
    for tier_idx, tier in enumerate(tiers):
        scales = _normalize_scales(tier.get("coeff_scales"))
        multiples = _normalize_multiples(tier.get("coeff_multiples"))
        t_max_terms = int(tier.get("max_terms", max_terms))
        t_max_terms_hard = int(tier.get("max_terms_hard", max_terms_hard))
        t_candidate_max_mode = tier.get("candidate_max_mode", candidate_max_mode)
        t_max_cross_terms = tier.get("max_cross_terms", max_cross_terms)

        for k_terms in range(int(t_max_terms), int(t_max_terms_hard) + 1):
            sel, rel_l2_total_ls, y_full, beta_ls = _simplify_cosine_series(
                coef=coef,
                A=A,
                terms=terms,
                max_terms=int(k_terms),
                rel_l2_max=rel_l2_max,
                method=method,
                candidate_top_n=candidate_top_n,
                candidate_max_mode=t_candidate_max_mode,
                force_constant=force_constant,
                exact_terms=exact_terms,
                max_cross_terms=None if t_max_cross_terms is None else int(t_max_cross_terms),
            )
            beta_ls = np.asarray(beta_ls, dtype=np.float32).reshape(-1)
            A_sel = A[:, sel]

            best_scale_k = scales[0]
            best_mult_k = multiples[0]
            best_ints_k = None
            best_rel_k = float("inf")
            first_meet = None
            for s in scales:
                for mult in multiples:
                    ints, rel = _quantize_coeffs_with_scale(
                        beta=beta_ls,
                        A_sel=A_sel,
                        y_full=y_full,
                        scale=float(s),
                        max_iters=coeff_refine_iters,
                        multiple=int(mult),
                    )
                    if rel <= float(rel_l2_max) and first_meet is None:
                        first_meet = (float(s), int(mult), ints, float(rel))
                        break
                    if rel < best_rel_k:
                        best_rel_k = float(rel)
                        best_scale_k = float(s)
                        best_mult_k = int(mult)
                        best_ints_k = ints
                if first_meet is not None:
                    break

            if first_meet is not None:
                best_scale_k, best_mult_k, best_ints_k, best_rel_k = first_meet
            elif best_ints_k is None:
                best_ints_k = (np.rint((beta_ls / float(best_scale_k)) / float(best_mult_k)) * int(best_mult_k)).astype(np.int64)
                best_rel_k = best_rel_k if np.isfinite(best_rel_k) else rel_l2_total_ls

            beta_quant_k = best_ints_k.astype(np.float32) * float(best_scale_k)
            y_simpl_k = (A_sel @ beta_quant_k).astype(np.float32)
            r2_simpl_k = _r2_score(y_true_vec, y_simpl_k)

            if r2_simpl_k > best_r2:
                best_r2 = float(r2_simpl_k)
                best_scale = float(best_scale_k)
                best_mult = int(best_mult_k)
                best_ints = best_ints_k.astype(np.int64)
                best_rel = float(best_rel_k)
                best_sel = list(sel)
                best_terms = int(k_terms)
                best_tier = int(tier_idx)

            if float(r2_simpl_k) >= float(min_r2):
                break

        if best_r2 >= float(min_r2):
            break

    if best_sel is None:
        best_sel = list(sel)
        best_ints = np.rint(beta_ls / float(best_scale)).astype(np.int64)

    beta_quant = best_ints.astype(np.float32) * float(best_scale)
    rel_l2_total = float(best_rel)
    A_sel = A[:, best_sel]
    y_simpl = (A_sel @ beta_quant).astype(np.float32)
    r2_simpl = _r2_score(y_true_vec, y_simpl)
    r2_full = float(r2)

    if bool(enforce_min_r2) and float(r2_simpl) < float(min_r2):
        coef_full = np.asarray(coef, dtype=np.float32).reshape(-1)
        order = np.argsort(-np.abs(coef_full))
        max_keep = int(max(1, min(len(order), int(fallback_max_terms))))
        sel_fb: List[int] = []
        sel_fb_set: set[int] = set()
        r2_fb = -1.0

        for pass_idx in range(2):
            for idx in order:
                iidx = int(idx)
                if iidx in sel_fb_set:
                    continue
                if len(sel_fb) >= max_keep:
                    break
                if pass_idx == 0 and abs(float(coef_full[iidx])) <= float(fallback_coef_min_abs):
                    continue
                sel_fb.append(iidx)
                sel_fb_set.add(iidx)
                y_fb = (A[:, sel_fb] @ coef_full[sel_fb]).astype(np.float32)
                r2_fb = _r2_score(y_true_vec, y_fb)
                if r2_fb >= float(min_r2):
                    break
            if r2_fb >= float(min_r2) or len(sel_fb) >= max_keep:
                break

        if not sel_fb:
            sel_fb = [int(order[0])]
            y_fb = (A[:, sel_fb] @ coef_full[sel_fb]).astype(np.float32)
            r2_fb = _r2_score(y_true_vec, y_fb)
        else:
            y_fb = (A[:, sel_fb] @ coef_full[sel_fb]).astype(np.float32)
            r2_fb = _r2_score(y_true_vec, y_fb)

        rel_fb = float(np.linalg.norm(y_true_vec - y_fb) / (np.linalg.norm(y_true_vec) + 1e-12))

        def cos1_fb(k: int, var: str) -> str:
            return f"cos(pi*{var})" if int(k) == 1 else f"cos({int(k)}*pi*{var})"

        def fmt_fb(x: float) -> str:
            return f"{float(x):.{int(fallback_coef_digits)}g}"

        terms_fb: List[Tuple[int, int, float]] = []
        for idx in sel_fb:
            m, n = terms[int(idx)]
            terms_fb.append((int(m), int(n), float(coef_full[int(idx)])))

        def _rank_fb(t: Tuple[int, int, float]) -> Tuple[int, int, int, int, int]:
            m, n, _a = t
            if m == 0 and n == 0:
                kind_rank = 0
            elif m > 0 and n > 0:
                kind_rank = 2
            else:
                kind_rank = 1
            mode = max(int(m), int(n))
            return (kind_rank, mode, int(m) + int(n), int(m), int(n))

        pieces_fb: List[str] = []
        for m, n, a in sorted(terms_fb, key=_rank_fb):
            if abs(float(a)) <= 1e-15:
                continue
            if int(m) == 0 and int(n) == 0:
                atom = fmt_fb(abs(float(a)))
            elif int(m) == 0:
                atom = f"{fmt_fb(abs(float(a)))}*{cos1_fb(int(n), 'v')}"
            elif int(n) == 0:
                atom = f"{fmt_fb(abs(float(a)))}*{cos1_fb(int(m), 'u')}"
            else:
                atom = f"{fmt_fb(abs(float(a)))}*{cos1_fb(int(m), 'u')}*{cos1_fb(int(n), 'v')}"
            if not pieces_fb:
                pieces_fb.append(f"-{atom}" if float(a) < 0 else atom)
            else:
                pieces_fb.append(("- " if float(a) < 0 else "+ ") + atom)

        expr_fb = " ".join(pieces_fb) if pieces_fb else "0"
        txt_fb = f"Trig fit (R2_vs_orig={float(r2_fb):.4f}):\n" + f"z(u,v) ~= {expr_fb}"
        meta_fb = {
            "fit_kind": "cosine",
            "fit_r2": float(r2_fb),
            "cosine_full_r2": float(r2_full),
            "cosine_simplify_method": str(method),
            "cosine_simplify_candidate_top_n": int(candidate_top_n),
            "cosine_simplify_candidate_max_mode": None if candidate_max_mode is None else int(candidate_max_mode),
            "cosine_simplify_force_constant": bool(force_constant),
            "cosine_simplify_exact_terms": bool(exact_terms),
            "cosine_simplify_coeff_scale": None,
            "cosine_simplify_coeff_multiple": None,
            "cosine_simplify_coeff_ints": None,
            "cosine_simplify_terms_used": int(len(sel_fb)),
            "cosine_simplify_min_r2": float(min_r2),
            "cosine_simplify_tier": int(best_tier),
            "cosine_simplify_relaxed": True,
            "cosine_rel_l2_max": float(rel_l2_max),
            "cosine_rel_l2_total_ls": float(rel_fb),
            "cosine_rel_l2_total": float(rel_fb),
            "cosine_terms_simplified": [(int(m), int(n), float(a)) for (m, n, a) in terms_fb],
            "text": txt_fb,
        }
        return txt_fb, meta_fb

    def fmt(x: float) -> str:
        return f"{float(x):.{int(coef_digits)}g}"

    def cos1(k: int, var: str) -> str:
        return f"cos(pi*{var})" if int(k) == 1 else f"cos({int(k)}*pi*{var})"

    terms_simplified: List[Tuple[int, int, float]] = []
    for j, idx in enumerate(best_sel):
        m, n = terms[int(idx)]
        terms_simplified.append((int(m), int(n), float(beta_quant[j])))

    # place constant first for nicer expression
    c0 = 0
    rest: List[Tuple[int, int, int]] = []
    for (m, n, _a), intval in zip(terms_simplified, best_ints.tolist()):
        if m == 0 and n == 0:
            c0 = int(intval)
        else:
            rest.append((int(m), int(n), int(intval)))

    lines: List[str] = []
    lines.append(f"Trig fit (R2_vs_orig={float(r2_simpl):.4f}):")
    scale_str = f"{float(best_scale):.3g}"
    pieces: List[str] = []
    if c0 != 0:
        pieces.append(str(int(c0)))
    for m, n, a_int in rest:
        if a_int == 0:
            continue
        if m == 0:
            basis = cos1(int(n), "v")
        elif n == 0:
            basis = cos1(int(m), "u")
        else:
            basis = f"{cos1(int(m), 'u')}*{cos1(int(n), 'v')}"
        if not pieces:
            if a_int < 0:
                pieces.append(f"-{abs(int(a_int))}*{basis}")
            else:
                pieces.append(f"{int(a_int)}*{basis}")
        else:
            sign = "-" if a_int < 0 else "+"
            pieces.append(f"{sign} {abs(int(a_int))}*{basis}")

    inner = " ".join(pieces) if pieces else "0"
    lines.append(f"z(u,v) ~= {scale_str}*({inner})")

    txt = "\n".join(lines)
    meta = {
        "fit_kind": "cosine",
        "fit_r2": float(r2_simpl),
        "cosine_full_r2": float(r2_full),
        "cosine_simplify_method": str(method),
        "cosine_simplify_candidate_top_n": int(candidate_top_n),
        "cosine_simplify_candidate_max_mode": None if candidate_max_mode is None else int(candidate_max_mode),
        "cosine_simplify_force_constant": bool(force_constant),
        "cosine_simplify_exact_terms": bool(exact_terms),
        "cosine_simplify_coeff_scale": float(best_scale),
        "cosine_simplify_coeff_multiple": int(best_mult),
        "cosine_simplify_coeff_ints": [int(x) for x in best_ints.tolist()],
        "cosine_simplify_terms_used": int(best_terms),
        "cosine_simplify_min_r2": float(min_r2),
        "cosine_simplify_tier": int(best_tier),
        "cosine_rel_l2_max": float(rel_l2_max),
        "cosine_rel_l2_total_ls": float(rel_l2_total_ls),
        "cosine_rel_l2_total": float(rel_l2_total),
        "cosine_terms_simplified": [(int(m), int(n), float(a)) for (m, n, a) in terms_simplified],
        "text": txt,
    }
    return txt, meta

    """
    Legacy coefficient prettification code (global 10^k / fraction / ln/lg/pi candidates) previously
    lived below. It is intentionally disabled (kept only as archived reference) because the paper
    uses Option 1: <=max_terms cosine terms + least-squares refit, reported with concise decimal coefficients.

    # prefer a global 10^k scale with integer coefficients: 10^{-k} * (integers)
    As = A[:, sel]
    denom_full = float(np.linalg.norm(y_full) + 1e-12)
    if bool(cfg.get("cosine_coeff_try_global_power10", True)):
        k_list = cfg.get("cosine_coeff_global_power10_candidates", [0, 1, 2, 3, 4])
        k_list = [int(k) for k in k_list]
        best_global = None  # (k, ints, rel)
        for k in k_list:
            if k < 0 or k > 12:
                continue
            scale = float(10 ** int(k))
            ints = np.rint(beta_ls * scale).astype(np.int64)
            beta_g = ints.astype(np.float32) / scale
            y_hat = As @ beta_g
            rel = float(np.linalg.norm(y_full - y_hat) / denom_full)
            if rel <= float(rel_l2_max):
                best_global = (int(k), ints, rel)
                break  # choose the smallest k that meets the constraint

        if best_global is not None:
            k, ints, rel_g = best_global

            def cos1(k_: int, var: str) -> str:
                return f"cos(pi*{var})" if int(k_) == 1 else f"cos({int(k_)}*pi*{var})"

            # plain expression (ascii, figure-friendly)
            pieces_plain: List[str] = []
            for (m, n), p in zip([terms[i] for i in sel], ints.tolist()):
                m = int(m)
                n = int(n)
                p = int(p)
                if p == 0:
                    continue

                if m == 0 and n == 0:
                    pieces_plain.append(f"{p}")
                    continue

                if m > 0 and n > 0:
                    basis = f"{cos1(m,'u')}*{cos1(n,'v')}"
                elif m > 0:
                    basis = f"{cos1(m,'u')}"
                else:
                    basis = f"{cos1(n,'v')}"

                if not pieces_plain:
                    pieces_plain.append(f"{p}*{basis}")
                else:
                    if p < 0:
                        pieces_plain.append(f"- {abs(p)}*{basis}")
                    else:
                        pieces_plain.append(f"+ {p}*{basis}")

            inner_plain = " ".join(pieces_plain) if pieces_plain else "0"
            if int(k) == 0:
                expr_plain = inner_plain
            else:
                expr_plain = f"10^-{int(k)}*({inner_plain})"

            # latex expression (for markdown/article)
            def cos1_l(k_: int, var: str) -> str:
                if int(k_) == 1:
                    return f"\\\\cos(\\\\pi {var})"
                return f"\\\\cos({int(k_)}\\\\pi {var})"

            pieces_latex: List[str] = []
            for (m, n), p in zip([terms[i] for i in sel], ints.tolist()):
                m = int(m)
                n = int(n)
                p = int(p)
                if p == 0:
                    continue
                if m == 0 and n == 0:
                    pieces_latex.append(f"{p}")
                    continue

                if m > 0 and n > 0:
                    basis = cos1_l(m, "u") + cos1_l(n, "v")
                elif m > 0:
                    basis = cos1_l(m, "u")
                else:
                    basis = cos1_l(n, "v")

                if not pieces_latex:
                    pieces_latex.append(f"{p}{basis}")
                else:
                    if p < 0:
                        pieces_latex.append(f" - {abs(p)}{basis}")
                    else:
                        pieces_latex.append(f" + {p}{basis}")

            inner_latex = "".join(pieces_latex) if pieces_latex else "0"
            if int(k) == 0:
                expr_latex = inner_latex
            else:
                expr_latex = f"10^{{-{int(k)}}}\\\\left({inner_latex}\\\\right)"

            txt = f"Trig fit (R2={float(r2):.4f}):\n" + "z(u,v) ~= " + expr_plain
            meta = {
                "fit_kind": "cosine",
                "fit_r2": float(r2),
                "cosine_rel_l2_max": float(rel_l2_max),
                "cosine_rel_l2_trunc_only": float(rel_l2_trunc),
                "cosine_rel_l2_total": float(rel_g),
                "cosine_simplify_global_power10": int(k),
                "cosine_simplify_integer_coeffs": [int(x) for x in ints.tolist()],
                "cosine_terms_symbolic": [(int(terms[i][0]), int(terms[i][1]), str(int(p))) for (i, p) in zip(sel, ints.tolist())],
                "cosine_expr_latex": str(expr_latex),
                "text": str(txt),
            }
            return txt, meta

    # baseline: fraction-only approximations (avoid decimals, high fidelity)
    chosen_kind: List[str] = []
    chosen_num: List[int] = []
    chosen_den: List[int] = []
    chosen_val: List[float] = []
    den_try = int(max_den)

    def build_fraction_only(den_lim: int) -> None:
        chosen_kind.clear()
        chosen_num.clear()
        chosen_den.clear()
        chosen_val.clear()
        for a in beta_ls.tolist():
            a = float(a)
            f = Fraction(a).limit_denominator(int(den_lim))
            chosen_kind.append("frac")
            chosen_num.append(int(f.numerator))
            chosen_den.append(int(f.denominator))
            chosen_val.append(float(f.numerator) / float(f.denominator))

    build_fraction_only(den_try)
    denom = float(np.linalg.norm(y_full) + 1e-12)
    y_base = _reconstruct_from_selected_terms(A, sel, chosen_val)
    rel_l2_total = float(np.linalg.norm(y_full - y_base) / denom)
    while rel_l2_total > float(rel_l2_max) and den_try < 10000:
        den_try = int(den_try * 2)
        build_fraction_only(den_try)
        y_base = _reconstruct_from_selected_terms(A, sel, chosen_val)
        rel_l2_total = float(np.linalg.norm(y_full - y_base) / denom)

    # optional: replace some fractions with ln/lg/pi forms if shorter and still within error budget
    def plain_len(kind: str, num: int, den: int) -> int:
        return len(_format_coeff_symbolic_plain(num=num, den=den, kind=kind))

    for j, a_true in enumerate(beta_ls.tolist()):
        a_true = float(a_true)
        base_len = plain_len(chosen_kind[j], chosen_num[j], chosen_den[j])
        cands = _approx_coeff_candidates(a_true, max_den=max_den, kinds=kinds)
        cands = sorted(cands, key=lambda t: (plain_len(t[1], t[2], t[3]), abs(float(t[0]) - a_true)))
        for v, kind, num, den in cands:
            if plain_len(kind, num, den) >= base_len:
                continue
            vals_try = list(chosen_val)
            vals_try[j] = float(v)
            y_try = _reconstruct_from_selected_terms(A, sel, vals_try)
            rel_try = float(np.linalg.norm(y_full - y_try) / denom)
            if rel_try <= float(rel_l2_max):
                chosen_val = vals_try
                chosen_kind[j] = str(kind)
                chosen_num[j] = int(num)
                chosen_den[j] = int(den)
                rel_l2_total = rel_try
                break

    # build compact plain text for figure overlay
    pieces: List[str] = []
    for kind, num, den, idx in zip(chosen_kind, chosen_num, chosen_den, sel):
        m, n = terms[int(idx)]
        a_str = _format_coeff_symbolic_plain(num=num, den=den, kind=kind)
        if m == 0 and n == 0:
            pieces.append(f"{a_str}")
            continue

        if m > 0 and n > 0:
            basis = f"cos({m}*pi*u)*cos({n}*pi*v)"
        elif m > 0:
            basis = f"cos({m}*pi*u)"
        else:
            basis = f"cos({n}*pi*v)"

        if a_str.startswith("-"):
            pieces.append(f"- {a_str[1:]}*{basis}")
        else:
            pieces.append(f"+ {a_str}*{basis}")

    if pieces and pieces[0].startswith("+ "):
        pieces[0] = pieces[0][2:]
    expr_plain = " ".join(pieces) if pieces else "0"

    txt = f"Trig fit (R2={float(r2):.4f}):\\n" + "z(u,v) ~= " + expr_plain

    terms_symbolic: List[Tuple[int, int, str]] = []
    terms_symbolic_value: List[Tuple[int, int, float]] = []
    for kind, num, den, idx, vv in zip(chosen_kind, chosen_num, chosen_den, sel, chosen_val):
        m, n = terms[int(idx)]
        terms_symbolic.append((int(m), int(n), _format_coeff_symbolic_latex(num=num, den=den, kind=kind)))
        terms_symbolic_value.append((int(m), int(n), float(vv)))

    meta = {
        "fit_kind": "cosine",
        "fit_r2": float(r2),
        "cosine_rel_l2_max": float(rel_l2_max),
        "cosine_rel_l2_trunc_only": float(rel_l2_trunc),
        "cosine_rel_l2_total": float(rel_l2_total),
        "cosine_terms_selected": [(int(terms[int(sel[i])][0]), int(terms[int(sel[i])][1]), float(beta_ls[i])) for i in range(len(sel))],
        "cosine_terms_symbolic": terms_symbolic,
        "cosine_terms_symbolic_value": terms_symbolic_value,
        "cosine_expr_latex": _format_cosine_markdown_expr_symbolic(terms_symbolic),
        "text": txt,
    }
    return txt, meta

    """


def _predict_quadratic_16x16(fit: QuadFit) -> np.ndarray:
    xs = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    ys = np.linspace(-1.0, 1.0, 16, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys, indexing="xy")
    Z = (
        fit.a * X * X +
        fit.b * Y * Y +
        fit.c * X * Y +
        fit.d * X +
        fit.e * Y +
        fit.f
    )
    return Z.astype(np.float32)


def _choose_formula_text_for_sample(
    z_img: np.ndarray,
    quad: QuadFit,
    cfg: Dict,
    cosine_cache: Dict[int, Tuple[np.ndarray, List[Tuple[int, int]]]],
) -> Tuple[str, Dict]:
    """
    Decide whether to display a cosine-series (trig) fit or quadratic fit.
    Returns: (text_for_figure, meta)
    """
    z0 = np.asarray(z_img, dtype=np.float32)
    zq = _predict_quadratic_16x16(quad)
    r2_quad = _r2_score(z0, zq)

    fit_model = str(cfg.get("fit_model", "auto")).strip().lower()
    min_r2 = float(cfg.get("fit_min_r2_for_trig", 0.995))
    max_terms = int(cfg.get("fit_show_max_terms", 8))
    digits = int(cfg.get("formula_digits", 4))

    if fit_model in ("cos", "cosine", "trig", "fourier"):
        want_trig = True
    elif fit_model in ("quad", "quadratic"):
        want_trig = False
    else:
        want_trig = True  # auto: prefer trig if good enough

    best_cos = None  # (mode, coef, r2, terms)
    if want_trig:
        try_modes = cfg.get("cosine_try_modes", [1, 2, 3])
        try_modes = [int(m) for m in try_modes]
        max_mode = int(cfg.get("cosine_max_mode", 3))
        hard_max_mode = int(cfg.get("cosine_max_mode_hard", max_mode))
        hard_max_mode = max(int(max_mode), int(hard_max_mode))
        hard_max_mode = min(int(hard_max_mode), 15)
        enforce_fit_min_r2 = bool(cfg.get("fit_enforce_min_r2", True))

        mode_candidates = sorted({m for m in try_modes if 0 <= m <= hard_max_mode})
        if not mode_candidates:
            mode_candidates = list(range(0, max(0, min(max_mode, hard_max_mode)) + 1))
        if enforce_fit_min_r2 and mode_candidates and mode_candidates[-1] < hard_max_mode:
            mode_candidates.extend(list(range(int(mode_candidates[-1]) + 1, int(hard_max_mode) + 1)))

        for K in mode_candidates:
            coef, r2, terms = _fit_cosine_series(z0, max_mode=K, cache=cosine_cache)
            if best_cos is None or r2 > float(best_cos[2]):
                best_cos = (K, coef, r2, terms)
            if r2 >= min_r2:
                # choose smallest K that meets threshold (prettier)
                best_cos = (K, coef, r2, terms)
                break

    if want_trig and best_cos is not None and float(best_cos[2]) >= min_r2:
        _K, coef, r2, terms = best_cos
        if bool(cfg.get("cosine_simplify_enabled", True)):
            A, terms_full = cosine_cache[int(_K)]
            txt, meta = _format_cosine_terms_simplified(
                coef=coef,
                terms=terms_full,
                A=A,
                r2=float(r2),
                cfg=cfg,
                y_true=z0,
            )
            meta["cosine_mode"] = int(_K)
            meta["quad_r2"] = float(r2_quad)
            return txt, meta

        txt = _format_cosine_terms_multiline(coef, terms, r2=float(r2), max_terms=max_terms, digits=digits)
        return txt, {
            "fit_kind": "cosine",
            "fit_r2": float(r2),
            "cosine_mode": int(_K),
            "quad_r2": float(r2_quad),
            "text": txt,
            "cosine_top_terms": _top_terms_by_abs_coef(coef, terms, max_terms=max_terms),
        }

    # fallback to quadratic (either requested, or trig fit not good enough)
    txt = _format_quadratic_multiline_text(quad.a, quad.b, quad.c, quad.d, quad.e, quad.f, digits=digits) + f"\nR2={r2_quad:.4f}"
    return txt, {"fit_kind": "quadratic", "fit_r2": float(r2_quad), "text": txt}


def _save_surface_figure_with_formula(
    out_path: Path,
    X: np.ndarray,
    Y: np.ndarray,
    Z: np.ndarray,
    cmap: str,
    clip_percentile: float,
    view: Tuple[float, float],
    figsize: Tuple[float, float],
    formula_text: str,
    font_size: int,
    dpi: Optional[int] = None,
) -> None:
    fig = plt.figure(figsize=figsize)
    ax = fig.add_subplot(111, projection="3d")

    z_abs = np.abs(Z.reshape(-1))
    z_q = float(np.percentile(z_abs, float(clip_percentile)))
    if not np.isfinite(z_q) or z_q <= 1e-12:
        z_q = float(np.max(z_abs) + 1e-6)
    znorm = plt.Normalize(vmin=-z_q, vmax=z_q)
    cmap_obj = plt.get_cmap(cmap)
    facecolors = cmap_obj(znorm(Z))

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
    )
    ax.view_init(elev=float(view[0]), azim=float(view[1]))
    ax.set_axis_off()
    ax.grid(False)
    try:
        ax.xaxis.pane.fill = False
        ax.yaxis.pane.fill = False
        ax.zaxis.pane.fill = False
    except Exception:
        pass

    ax.text2D(
        0.02,
        0.98,
        formula_text,
        transform=ax.transAxes,
        fontsize=int(font_size),
        va="top",
        ha="left",
        bbox=dict(boxstyle="round", facecolor="white", alpha=0.80, linewidth=0.0),
    )

    if out_path.suffix.lower() == ".png":
        fig.savefig(out_path, dpi=int(dpi) if dpi is not None else 300, bbox_inches="tight", pad_inches=0.0, transparent=True)
    else:
        fig.savefig(out_path, format="svg", bbox_inches="tight", pad_inches=0.0, transparent=True)
    plt.close(fig)


def _to_material_2x15x15(field: np.ndarray) -> np.ndarray:
    """
    Normalize material grids to (N,2,15,15).

    Supports common layouts:
      - (N,2,15,15)
      - (2,15,15,N)
      - (15,15,2,N)
      - (N,15,15,2)
    """
    arr = np.asarray(field)

    if arr.ndim != 4:
        raise ValueError(f"Expected 4D material array, got shape={arr.shape}")

    if arr.shape[1:] == (2, 15, 15):
        out = arr
    elif arr.shape[:3] == (2, 15, 15):
        out = np.transpose(arr, (3, 0, 1, 2))
    elif arr.shape[:3] == (15, 15, 2):
        out = np.transpose(arr, (3, 2, 0, 1))
    elif arr.shape[1:4] == (15, 15, 2):
        out = np.transpose(arr, (0, 3, 1, 2))
    else:
        raise ValueError(f"Unsupported material layout: shape={arr.shape}")

    if out.shape[1:] != (2, 15, 15):
        raise ValueError(f"Failed to normalize to (N,2,15,15), got shape={out.shape}")

    return out.astype(np.float32)


def _select_typical_indices_by_bins(
    label: str,
    labels: Sequence[str],
    amp: np.ndarray,
    rough: np.ndarray,
    bins_amp: int,
    bins_rough: int,
    per_class_max: int,
    allow_fallback: bool,
) -> List[int]:
    """
    Select representative indices for a shape class by stratifying the (amp, rough) plane.

    Strategy:
      - Within the class, build quantile bins for amp and rough.
      - For each bin cell, pick the sample closest to the cell center (normalized distance).
      - If a cell is empty and allow_fallback=True, relax constraints progressively.
    """
    idxs = np.where(np.asarray([l == label for l in labels], dtype=bool))[0]
    if idxs.size == 0:
        return []

    A = np.asarray(amp[idxs], dtype=np.float32)
    R = np.asarray(rough[idxs], dtype=np.float32)

    qa = np.quantile(A, np.linspace(0.0, 1.0, int(bins_amp) + 1))
    qr = np.quantile(R, np.linspace(0.0, 1.0, int(bins_rough) + 1))
    qa[0], qa[-1] = float(A.min()), float(A.max())
    qr[0], qr[-1] = float(R.min()), float(R.max())

    selected: List[int] = []
    used: set[int] = set()

    def _pick_in_mask(mask_in_class: np.ndarray, a_mid: float, r_mid: float) -> Optional[int]:
        cand = idxs[mask_in_class]
        if cand.size == 0:
            return None
        a = np.asarray(amp[cand], dtype=np.float32)
        r = np.asarray(rough[cand], dtype=np.float32)
        X = np.stack([a, r], axis=1)
        center = np.array([a_mid, r_mid], dtype=np.float32)[None, :]
        std = np.std(X, axis=0) + 1e-12
        d = np.linalg.norm((X - center) / std, axis=1)
        for k in np.argsort(d):
            ii = int(cand[int(k)])
            if ii not in used:
                return ii
        return None

    for ia in range(int(bins_amp)):
        for ir in range(int(bins_rough)):
            if len(selected) >= int(per_class_max):
                break

            a0, a1 = float(qa[ia]), float(qa[ia + 1])
            r0, r1 = float(qr[ir]), float(qr[ir + 1])
            a_mid = 0.5 * (a0 + a1)
            r_mid = 0.5 * (r0 + r1)

            in_bin = (A >= a0) & (A <= a1) & (R >= r0) & (R <= r1)
            pick = _pick_in_mask(in_bin, a_mid=a_mid, r_mid=r_mid)
            if pick is None and allow_fallback:
                pick = _pick_in_mask((A >= a0) & (A <= a1), a_mid=a_mid, r_mid=r_mid)
                if pick is None:
                    pick = _pick_in_mask((R >= r0) & (R <= r1), a_mid=a_mid, r_mid=r_mid)
                if pick is None:
                    pick = _pick_in_mask(np.ones_like(A, dtype=bool), a_mid=a_mid, r_mid=r_mid)

            if pick is not None:
                used.add(int(pick))
                selected.append(int(pick))

        if len(selected) >= int(per_class_max):
            break

    return selected[: int(per_class_max)]


def _kabsch_rigid_transform(X: np.ndarray, Y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Kabsch: find R,t such that X @ R.T + t best matches Y (row vectors).
    Returns:
      R: (3,3), t: (1,3)
    """
    X = np.asarray(X, dtype=np.float32)
    Y = np.asarray(Y, dtype=np.float32)
    if X.shape != Y.shape or X.ndim != 2 or X.shape[1] != 3:
        raise ValueError(f"Kabsch expects (N,3) same-shaped inputs, got X={X.shape}, Y={Y.shape}")

    x_mean = X.mean(axis=0, keepdims=True)
    y_mean = Y.mean(axis=0, keepdims=True)
    Xc = X - x_mean
    Yc = Y - y_mean

    H = Xc.T @ Yc
    U, _, Vt = np.linalg.svd(H)
    R = (Vt.T @ U.T).astype(np.float32)
    if np.linalg.det(R) < 0:
        Vt[-1, :] *= -1.0
        R = (Vt.T @ U.T).astype(np.float32)

    t = (y_mean - x_mean @ R.T).astype(np.float32)  # (1,3)
    return R, t


def _kabsch_corot_rigid_z_from_abs_xyz(
    abs_x_16: np.ndarray,
    abs_y_16: np.ndarray,
    abs_z_16: np.ndarray,
    size_xy: Tuple[float, float],
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Split abs_z into corot_z + rigid_z using Kabsch on full abs_xyz (16×16 grid).
    Returns:
      corot_z_16, rigid_z_16: both (16,16)
    """
    corot_xyz, rigid_xyz = _kabsch_corot_rigid_xyz_from_abs_xyz(
        abs_x_16=abs_x_16,
        abs_y_16=abs_y_16,
        abs_z_16=abs_z_16,
        size_xy=size_xy,
    )
    rigid_z = rigid_xyz[..., 2].astype(np.float32)
    corot_z = corot_xyz[..., 2].astype(np.float32)
    return corot_z, rigid_z


def _kabsch_corot_rigid_xyz_from_abs_xyz(
    abs_x_16: np.ndarray,
    abs_y_16: np.ndarray,
    abs_z_16: np.ndarray,
    size_xy: Tuple[float, float],
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Split abs displacement into corot + rigid (all xyz components), using Kabsch
    on full abs_xyz over the 16x16 grid.
    Returns:
      corot_xyz_16, rigid_xyz_16: both (16,16,3)
    """
    ax = np.asarray(abs_x_16, dtype=np.float32)
    ay = np.asarray(abs_y_16, dtype=np.float32)
    az = np.asarray(abs_z_16, dtype=np.float32)
    if ax.shape != (16, 16) or ay.shape != (16, 16) or az.shape != (16, 16):
        raise ValueError(f"Kabsch split expects (16,16) fields, got {ax.shape}, {ay.shape}, {az.shape}")

    sx, sy = float(size_xy[0]), float(size_xy[1])
    x = np.linspace(0.0, sx, 16, dtype=np.float32)
    y = np.linspace(0.0, sy, 16, dtype=np.float32)
    Xg, Yg = np.meshgrid(x, y, indexing="xy")
    init = np.stack([Xg, Yg, np.zeros_like(Xg)], axis=-1).reshape(-1, 3)

    disp = np.stack([ax, ay, az], axis=-1).reshape(-1, 3)
    deformed = init + disp

    R, t = _kabsch_rigid_transform(init, deformed)
    rigid_pos = init @ R.T + t
    rigid_disp = rigid_pos - init
    corot_disp = disp - rigid_disp

    rigid_xyz = rigid_disp.reshape(16, 16, 3).astype(np.float32)
    corot_xyz = corot_disp.reshape(16, 16, 3).astype(np.float32)
    return corot_xyz, rigid_xyz


def run(cfg: Dict) -> Path:
    cfg = dict(cfg)
    out_dir = Path(cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = str(cfg.get("output_prefix", "reach")).strip()

    # ------------------------------------------------------------
    # Demo-only mode: generate smooth analytic targets and return.
    # ------------------------------------------------------------
    if bool(cfg.get("generate_demo_targets_only", False)):
        out_npz, out_json = _generate_demo_targets(cfg)
        print(f"[OK] wrote demo targets: {out_npz}")
        print(f"[OK] wrote demo meta: {out_json}")
        return out_json

    ds_paths_cfg = cfg.get("dataset_npz_paths", [])
    if isinstance(ds_paths_cfg, (list, tuple)) and len(ds_paths_cfg) > 0:
        ds_paths = [Path(str(p)) for p in ds_paths_cfg]
    else:
        ds_paths = [Path(str(cfg["dataset_npz_path"]))]
    for p in ds_paths:
        if not p.exists():
            raise FileNotFoundError(f"dataset_npz_path not found: {p}")

    z_space = str(cfg.get("analysis_z_space", "corot")).strip().lower()
    z_candidates = dict(cfg.get("z_key_candidates", {})).get(z_space, [])
    if not z_candidates:
        raise ValueError(f"z_key_candidates missing for analysis_z_space='{z_space}'")
    export_mode = str(cfg.get("export_mode", "none")).strip().lower()
    export_indices_cfg = list(cfg.get("export_indices", []))
    need_optional_arrays = export_mode in ("typical", "indices")

    abs_keys = dict(cfg.get("abs_keys", {}))
    z_list: List[np.ndarray] = []
    abs_x_list: List[np.ndarray] = []
    abs_y_list: List[np.ndarray] = []
    abs_z_list: List[np.ndarray] = []
    corot_x_list: List[np.ndarray] = []
    corot_y_list: List[np.ndarray] = []

    corot_z_list: List[np.ndarray] = []
    rigid_z_list: List[np.ndarray] = []
    material_list: List[np.ndarray] = []
    has_corot_x_all = True
    has_corot_y_all = True
    has_corot_all = True
    has_rigid_all = True
    has_mat_all = True

    keys_used_per_file: List[Dict[str, Optional[str]]] = []

    for ds_path in ds_paths:
        with np.load(ds_path, allow_pickle=True) as npz:
            files = list(npz.files)
            # z for analysis/classification
            kz = _pick_existing_key(files, z_candidates)
            z_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kz, cfg=cfg)  # (N,16,16)

            # abs_xyz for 3D surface
            kx = _pick_existing_key(files, abs_keys.get("x", ["disp_abs_x_16x16", "disp_abs_x"]))
            ky = _pick_existing_key(files, abs_keys.get("y", ["disp_abs_y_16x16", "disp_abs_y"]))
            kaz = _pick_existing_key(files, abs_keys.get("z", ["disp_abs_z_16x16", "disp_abs_z"]))
            abs_x_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kx, cfg=cfg)
            abs_y_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=ky, cfg=cfg)
            abs_z_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kaz, cfg=cfg)

            # optional: corot_z / rigid_z / materials (for typical subset export + accuracy)
            if need_optional_arrays:
                kcx = _pick_existing_key_optional(files, list(cfg.get("typical_corot_x_key_candidates", [])))
                kcy = _pick_existing_key_optional(files, list(cfg.get("typical_corot_y_key_candidates", [])))
                kcz = _pick_existing_key_optional(files, list(cfg.get("typical_corot_z_key_candidates", [])))
                krz = _pick_existing_key_optional(files, list(cfg.get("typical_rigid_z_key_candidates", [])))
                kmat = _pick_existing_key_optional(files, list(cfg.get("typical_material_key_candidates", [])))
                corot_x_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kcx, cfg=cfg) if kcx is not None else None
                corot_y_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kcy, cfg=cfg) if kcy is not None else None
                corot_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=kcz, cfg=cfg) if kcz is not None else None
                rigid_f = _load_npz_key_to_n16(npz=npz, npz_path=ds_path, key=krz, cfg=cfg) if krz is not None else None
                mat_f = _load_npz_key_to_material_2x15x15(npz=npz, npz_path=ds_path, key=kmat, cfg=cfg) if kmat is not None else None
            else:
                kcx = None
                kcy = None
                kcz = None
                krz = None
                kmat = None
                corot_x_f = None
                corot_y_f = None
                corot_f = None
                rigid_f = None
                mat_f = None

        z_list.append(z_f)
        abs_x_list.append(abs_x_f)
        abs_y_list.append(abs_y_f)
        abs_z_list.append(abs_z_f)

        if corot_x_f is None:
            has_corot_x_all = False
        else:
            corot_x_list.append(corot_x_f)

        if corot_y_f is None:
            has_corot_y_all = False
        else:
            corot_y_list.append(corot_y_f)

        if corot_f is None:
            has_corot_all = False
        else:
            corot_z_list.append(corot_f)

        if rigid_f is None:
            has_rigid_all = False
        else:
            rigid_z_list.append(rigid_f)

        if mat_f is None:
            has_mat_all = False
        else:
            material_list.append(mat_f)

        keys_used_per_file.append({
            "dataset_npz_path": str(ds_path),
            "z_key_used": str(kz),
            "abs_x_key_used": str(kx),
            "abs_y_key_used": str(ky),
            "abs_z_key_used": str(kaz),
            "corot_x_key_used": (str(kcx) if kcx is not None else None),
            "corot_y_key_used": (str(kcy) if kcy is not None else None),
            "corot_z_key_used": (str(kcz) if kcz is not None else None),
            "rigid_z_key_used": (str(krz) if krz is not None else None),
            "material_key_used": (str(kmat) if kmat is not None else None),
        })

    z_all = np.concatenate(z_list, axis=0)
    abs_x_all = np.concatenate(abs_x_list, axis=0)
    abs_y_all = np.concatenate(abs_y_list, axis=0)
    abs_z_all = np.concatenate(abs_z_list, axis=0)

    corot_x_all = np.concatenate(corot_x_list, axis=0) if (has_corot_x_all and corot_x_list) else None
    corot_y_all = np.concatenate(corot_y_list, axis=0) if (has_corot_y_all and corot_y_list) else None
    corot_z_all = np.concatenate(corot_z_list, axis=0) if (has_corot_all and corot_z_list) else None
    rigid_z_all = np.concatenate(rigid_z_list, axis=0) if (has_rigid_all and rigid_z_list) else None
    material_all = np.concatenate(material_list, axis=0) if (has_mat_all and material_list) else None

    N = int(z_all.shape[0])
    sx, sy = tuple(cfg.get("physical_size_xy", (45.0, 45.0)))

    def _export_indices_fast(
        abs_x_src: np.ndarray,
        abs_y_src: np.ndarray,
        abs_z_src: np.ndarray,
        corot_x_src: Optional[np.ndarray],
        corot_y_src: Optional[np.ndarray],
        corot_z_src: Optional[np.ndarray],
        rigid_z_src: Optional[np.ndarray],
        material_src: Optional[np.ndarray],
        total_n: int,
    ) -> Optional[Path]:
        requested = [int(x) for x in export_indices_cfg]
        if len(requested) == 0:
            print("[WARN] export_indices is empty; nothing to export.")
            return None

        missing = [g for g in requested if (g < 0 or g >= int(total_n))]
        if missing:
            print(f"[WARN] export_indices: {len(missing)} indices out of range [0,{int(total_n)-1}]: {missing[:10]}")

        valid_globals = [g for g in requested if (0 <= g < int(total_n))]
        if len(valid_globals) == 0:
            print("[WARN] export_indices: no valid indices after range check.")
            return None

        local_indices = [int(g) for g in valid_globals]

        ei_out_npz = Path(str(cfg["export_indices_output_npz"]))
        ei_out_json = Path(str(cfg["export_indices_output_json"]))
        ei_out_npz.parent.mkdir(parents=True, exist_ok=True)
        ei_out_json.parent.mkdir(parents=True, exist_ok=True)

        abs_x_ei = abs_x_src[local_indices].astype(np.float32)
        abs_y_ei = abs_y_src[local_indices].astype(np.float32)
        abs_z_ei = abs_z_src[local_indices].astype(np.float32)
        corot_x_ei = corot_x_src[local_indices].astype(np.float32) if corot_x_src is not None else None
        corot_y_ei = corot_y_src[local_indices].astype(np.float32) if corot_y_src is not None else None

        # corot_z / rigid_z: from dataset or Kabsch fallback
        if corot_z_src is not None:
            corot_z_ei = corot_z_src[local_indices].astype(np.float32)
        elif z_space == "corot":
            corot_z_ei = z_all[local_indices].astype(np.float32)
        else:
            corot_z_ei = None

        rigid_z_ei = rigid_z_src[local_indices].astype(np.float32) if rigid_z_src is not None else None

        if corot_x_ei is None or corot_y_ei is None or corot_z_ei is None or rigid_z_ei is None:
            cx_list, cy_list, cz_list, rz_list = [], [], [], []
            for ii in local_indices:
                cxyz_i, rxyz_i = _kabsch_corot_rigid_xyz_from_abs_xyz(
                    abs_x_16=abs_x_src[ii],
                    abs_y_16=abs_y_src[ii],
                    abs_z_16=abs_z_src[ii],
                    size_xy=(sx, sy),
                )
                if corot_x_ei is None:
                    cx_list.append(cxyz_i[..., 0].astype(np.float32))
                if corot_y_ei is None:
                    cy_list.append(cxyz_i[..., 1].astype(np.float32))
                if corot_z_ei is None:
                    cz_list.append(cxyz_i[..., 2].astype(np.float32))
                if rigid_z_ei is None:
                    rz_list.append(rxyz_i[..., 2].astype(np.float32))
            if corot_x_ei is None:
                corot_x_ei = np.stack(cx_list, axis=0).astype(np.float32)
            if corot_y_ei is None:
                corot_y_ei = np.stack(cy_list, axis=0).astype(np.float32)
            if corot_z_ei is None:
                corot_z_ei = np.stack(cz_list, axis=0).astype(np.float32)
            if rigid_z_ei is None:
                rigid_z_ei = np.stack(rz_list, axis=0).astype(np.float32)

        if rigid_z_ei is None and corot_z_ei is not None:
            rigid_z_ei = (abs_z_ei - corot_z_ei).astype(np.float32)

        npz_ei: Dict[str, np.ndarray] = {
            "indices": np.array(valid_globals, dtype=np.int64),
            "disp_abs_x": abs_x_ei,
            "disp_abs_y": abs_y_ei,
            "disp_abs_z": abs_z_ei,
            "disp_abs_x_16x16": abs_x_ei,
            "disp_abs_y_16x16": abs_y_ei,
            "disp_abs_z_16x16": abs_z_ei,
            "disp_corot_x": np.asarray(corot_x_ei, dtype=np.float32),
            "disp_corot_y": np.asarray(corot_y_ei, dtype=np.float32),
            "disp_corot_x_16x16": np.asarray(corot_x_ei, dtype=np.float32),
            "disp_corot_y_16x16": np.asarray(corot_y_ei, dtype=np.float32),
            "disp_corot_z": np.asarray(corot_z_ei, dtype=np.float32),
            "disp_corot_z_16x16": np.asarray(corot_z_ei, dtype=np.float32),
            "disp_rigid_z": np.asarray(rigid_z_ei, dtype=np.float32),
            "disp_rigid_z_16x16": np.asarray(rigid_z_ei, dtype=np.float32),
        }
        if material_src is not None:
            npz_ei["materials"] = material_src[local_indices].astype(np.float32)

        np.savez_compressed(str(ei_out_npz), **npz_ei)

        ei_out_json.write_text(
            json.dumps(
                {
                    "dataset_npz_path": str(ds_paths[0]) if ds_paths else "",
                    "dataset_npz_paths": [str(p) for p in ds_paths],
                    "keys_used_per_file": keys_used_per_file,
                    "analysis_z_space": z_space,
                    "n_total_loaded": int(total_n),
                    "export_indices": [int(x) for x in valid_globals],
                    "n_exported": int(len(valid_globals)),
                    "notes": "Fast export by global indices; no shape analysis/classification performed.",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"[OK] export_indices_fast: wrote {len(valid_globals)} samples -> {ei_out_npz}")
        print(f"[OK] export_indices_fast: meta  -> {ei_out_json}")
        return ei_out_json

    # Fast path: export by global indices only, skip full analysis and plotting.
    if export_mode == "indices" and bool(cfg.get("indices_fast_export_only", True)):
        fast_json = _export_indices_fast(
            abs_x_src=abs_x_all,
            abs_y_src=abs_y_all,
            abs_z_src=abs_z_all,
            corot_x_src=corot_x_all,
            corot_y_src=corot_y_all,
            corot_z_src=corot_z_all,
            rigid_z_src=rigid_z_all,
            material_src=material_all,
            total_n=N,
        )
        if fast_json is not None:
            return fast_json

    max_samples_cfg = cfg.get("max_samples", N)
    if max_samples_cfg is None:
        max_samples = int(N)
    else:
        max_samples = int(max_samples_cfg)
    rng = np.random.default_rng(int(cfg.get("random_seed", 0)))
    if max_samples < N:
        sel = rng.choice(N, size=max_samples, replace=False)
        z = z_all[sel]
        abs_x = abs_x_all[sel]
        abs_y = abs_y_all[sel]
        abs_z = abs_z_all[sel]
        corot_x = corot_x_all[sel] if corot_x_all is not None else None
        corot_y = corot_y_all[sel] if corot_y_all is not None else None
        corot_z = corot_z_all[sel] if corot_z_all is not None else None
        rigid_z = rigid_z_all[sel] if rigid_z_all is not None else None
        material = material_all[sel] if material_all is not None else None
        sel_idx = sel.astype(int).tolist()
    else:
        z = z_all
        abs_x = abs_x_all
        abs_y = abs_y_all
        abs_z = abs_z_all
        corot_x = corot_x_all
        corot_y = corot_y_all
        corot_z = corot_z_all
        rigid_z = rigid_z_all
        material = material_all
        sel_idx = list(range(N))

    amp_p95 = np.percentile(np.abs(z).reshape(z.shape[0], -1), 95, axis=1).astype(np.float32)
    rough = _finite_diff_grad_energy_batch(z)
    amp_p95_x = np.percentile(np.abs(abs_x).reshape(abs_x.shape[0], -1), 95, axis=1).astype(np.float32)
    amp_p95_y = np.percentile(np.abs(abs_y).reshape(abs_y.shape[0], -1), 95, axis=1).astype(np.float32)
    amp_p95_z = np.percentile(np.abs(abs_z).reshape(abs_z.shape[0], -1), 95, axis=1).astype(np.float32)
    inplane_p95 = np.percentile(
        np.sqrt(abs_x * abs_x + abs_y * abs_y).reshape(abs_x.shape[0], -1),
        95,
        axis=1,
    ).astype(np.float32)

    labels: List[str] = []
    feats: List[Dict] = []
    cosine_cache: Dict[int, Tuple[np.ndarray, List[Tuple[int, int]]]] = {}
    xs = np.linspace(0.0, float(sx), 16, dtype=np.float32)
    ys = np.linspace(0.0, float(sy), 16, dtype=np.float32)
    X0, Y0 = np.meshgrid(xs, ys, indexing="xy")
    planar_area = float(float(sx) * float(sy))

    for i in range(z.shape[0]):
        fit = _fit_quadratic_surface(z[i])
        zq = _predict_quadratic_16x16(fit)
        r2_quad = _r2_score(z[i], zq)
        fft_f = _fft_shape_features_16x16(z[i])
        label, info = _classify_shape(
            fit,
            float(amp_p95[i]),
            float(rough[i]),
            float(r2_quad),
            float(fft_f["top_kx"]),
            float(fft_f["top_ky"]),
            float(fft_f["axis_energy_ratio"]),
            float(fft_f["high_energy_ratio"]),
            cfg,
        )
        labels.append(label)
        Xd = X0 + abs_x[i].astype(np.float32)
        Yd = Y0 + abs_y[i].astype(np.float32)
        Zd = abs_z[i].astype(np.float32)
        area_ratio = float(_surface_area_from_grid(Xd, Yd, Zd) / (planar_area + 1e-12))
        feats.append({
            "index": int(sel_idx[i]),
            "label": label,
            "amp_p95": float(amp_p95[i]),
            "rough": float(rough[i]),
            "abs_p95": {"x": float(amp_p95_x[i]), "y": float(amp_p95_y[i]), "z": float(amp_p95_z[i])},
            "inplane_p95": float(inplane_p95[i]),
            "surface_area_ratio": float(area_ratio),
            "quad": {"a": fit.a, "b": fit.b, "c": fit.c, "d": fit.d, "e": fit.e, "f": fit.f},
            "quad_r2": float(r2_quad),
            "fft": fft_f,
            "info": info,
        })

    # stats
    from collections import Counter

    cnt = Counter(labels)
    stats = {
        "dataset_npz_path": str(ds_paths[0]) if ds_paths else "",
        "dataset_npz_paths": [str(p) for p in ds_paths],
        "keys_used_per_file": keys_used_per_file,
        "analysis_z_space": z_space,
        "physical_size_xy": [float(sx), float(sy)],
        "n_total_in_file": int(N),
        "n_analyzed": int(z.shape[0]),
        "label_counts": dict(cnt),
    }

    # save per-sample table
    csv_path = out_dir / f"{prefix}_{z_space}_shape_features.csv"
    header = [
        "index", "label",
        "amp_p95", "rough",
        "fft_top_kx", "fft_top_ky", "fft_axis_energy_ratio", "fft_high_energy_ratio",
        "abs_p95_x", "abs_p95_y", "abs_p95_z", "inplane_p95",
        "surface_area_ratio",
        "quad_r2",
        "a", "b", "c", "d", "e", "f",
    ]
    rows = []
    for r in feats:
        q = r["quad"]
        ap = r["abs_p95"]
        ff = r.get("fft", {}) if isinstance(r.get("fft", {}), dict) else {}
        rows.append([
            r["index"],
            r["label"],
            f"{r['amp_p95']:.8e}",
            f"{r['rough']:.8e}",
            f"{float(ff.get('top_kx', 0.0)):.8e}",
            f"{float(ff.get('top_ky', 0.0)):.8e}",
            f"{float(ff.get('axis_energy_ratio', 0.0)):.8e}",
            f"{float(ff.get('high_energy_ratio', 0.0)):.8e}",
            f"{ap['x']:.8e}",
            f"{ap['y']:.8e}",
            f"{ap['z']:.8e}",
            f"{r['inplane_p95']:.8e}",
            f"{r['surface_area_ratio']:.8e}",
            f"{float(r.get('quad_r2', 0.0)):.8e}",
            f"{q['a']:.8e}",
            f"{q['b']:.8e}",
            f"{q['c']:.8e}",
            f"{q['d']:.8e}",
            f"{q['e']:.8e}",
            f"{q['f']:.8e}",
        ])
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    csv_path.write_text(",".join(header) + "\n" + "\n".join([",".join(map(str, rr)) for rr in rows]) + "\n", encoding="utf-8")

    json_path = out_dir / f"{prefix}_{z_space}_shape_summary.json"
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps({"stats": stats, "samples": feats}, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------
    # Export a rule-based "typical" subset (paper/demo friendly)
    # Only runs when export_mode == "typical"
    # ------------------------------------------------------------
    typical_selected_local: List[int] = []
    if export_mode == "typical":
        classes_cfg = cfg.get(
            "typical_classes",
            ["bending_x", "bending_y", "bending_diag", "saddle", "twist", "bowl", "dome", "wavy", "complex", "low_curvature", "flat"],
        )
        if isinstance(classes_cfg, str) and classes_cfg.strip().lower() == "auto":
            classes = sorted(set(str(x) for x in labels))
        else:
            classes = list(classes_cfg)
        bins_amp = int(cfg.get("typical_bins_amp", 3))
        bins_rough = int(cfg.get("typical_bins_rough", 3))
        per_class_max = int(cfg.get("typical_per_class_max", 9))
        allow_fallback = bool(cfg.get("typical_allow_fallback", True))

        per_class_global: Dict[str, List[int]] = {}
        for lab in classes:
            loc = _select_typical_indices_by_bins(
                label=str(lab),
                labels=labels,
                amp=amp_p95,
                rough=rough,
                bins_amp=bins_amp,
                bins_rough=bins_rough,
                per_class_max=per_class_max,
                allow_fallback=allow_fallback,
            )
            typical_selected_local.extend(loc)
            per_class_global[str(lab)] = [int(sel_idx[ii]) for ii in loc]

        typical_selected_local = sorted(set(int(i) for i in typical_selected_local))

        if typical_selected_local:
            out_npz = Path(str(cfg.get("typical_output_npz")))
            out_json = Path(str(cfg.get("typical_output_json")))
            out_npz.parent.mkdir(parents=True, exist_ok=True)
            out_json.parent.mkdir(parents=True, exist_ok=True)

            abs_x_sel = abs_x[typical_selected_local].astype(np.float32)
            abs_y_sel = abs_y[typical_selected_local].astype(np.float32)
            abs_z_sel = abs_z[typical_selected_local].astype(np.float32)
            corot_x_sel: Optional[np.ndarray] = np.asarray(corot_x[typical_selected_local], dtype=np.float32) if corot_x is not None else None
            corot_y_sel: Optional[np.ndarray] = np.asarray(corot_y[typical_selected_local], dtype=np.float32) if corot_y is not None else None

            # corot_z / rigid_z: prefer dataset keys; otherwise fallback to Kabsch on selected samples.
            corot_z_sel: Optional[np.ndarray] = None
            rigid_z_sel: Optional[np.ndarray] = None
            if corot_z is not None:
                corot_z_sel = np.asarray(corot_z[typical_selected_local], dtype=np.float32)
            elif z_space == "corot":
                corot_z_sel = np.asarray(z[typical_selected_local], dtype=np.float32)

            if rigid_z is not None:
                rigid_z_sel = np.asarray(rigid_z[typical_selected_local], dtype=np.float32)

            if corot_x_sel is None or corot_y_sel is None or corot_z_sel is None or rigid_z_sel is None:
                cx_list = []
                cy_list = []
                cz_list = []
                rz_list = []
                for ii in typical_selected_local:
                    cxyz_i, rxyz_i = _kabsch_corot_rigid_xyz_from_abs_xyz(
                        abs_x_16=abs_x[ii],
                        abs_y_16=abs_y[ii],
                        abs_z_16=abs_z[ii],
                        size_xy=(sx, sy),
                    )
                    if corot_x_sel is None:
                        cx_list.append(cxyz_i[..., 0].astype(np.float32))
                    if corot_y_sel is None:
                        cy_list.append(cxyz_i[..., 1].astype(np.float32))
                    if corot_z_sel is None:
                        cz_list.append(cxyz_i[..., 2].astype(np.float32))
                    if rigid_z_sel is None:
                        rz_list.append(rxyz_i[..., 2].astype(np.float32))
                if corot_x_sel is None:
                    corot_x_sel = np.stack(cx_list, axis=0).astype(np.float32)
                if corot_y_sel is None:
                    corot_y_sel = np.stack(cy_list, axis=0).astype(np.float32)
                if corot_z_sel is None:
                    corot_z_sel = np.stack(cz_list, axis=0).astype(np.float32)
                if rigid_z_sel is None:
                    rigid_z_sel = np.stack(rz_list, axis=0).astype(np.float32)

            if rigid_z_sel is None and corot_z_sel is not None:
                rigid_z_sel = (abs_z_sel - corot_z_sel).astype(np.float32)

            material_sel: Optional[np.ndarray] = None
            if material is not None:
                material_sel = np.asarray(material[typical_selected_local], dtype=np.float32)

            selected_global = np.array([int(sel_idx[ii]) for ii in typical_selected_local], dtype=np.int64)

            npz_payload: Dict[str, np.ndarray] = {
                "indices": selected_global,
                # abs xyz (16×16)
                "disp_abs_x": abs_x_sel,
                "disp_abs_y": abs_y_sel,
                "disp_abs_z": abs_z_sel,
                "disp_abs_x_16x16": abs_x_sel,
                "disp_abs_y_16x16": abs_y_sel,
                "disp_abs_z_16x16": abs_z_sel,
                "disp_corot_x": np.asarray(corot_x_sel, dtype=np.float32),
                "disp_corot_y": np.asarray(corot_y_sel, dtype=np.float32),
                "disp_corot_x_16x16": np.asarray(corot_x_sel, dtype=np.float32),
                "disp_corot_y_16x16": np.asarray(corot_y_sel, dtype=np.float32),
                # corot/rigid z (16×16)
                "disp_corot_z": np.asarray(corot_z_sel, dtype=np.float32),
                "disp_corot_z_16x16": np.asarray(corot_z_sel, dtype=np.float32),
                "disp_rigid_z": np.asarray(rigid_z_sel, dtype=np.float32),
                "disp_rigid_z_16x16": np.asarray(rigid_z_sel, dtype=np.float32),
            }
            if material_sel is not None:
                npz_payload["materials"] = material_sel.astype(np.float32)

            np.savez_compressed(str(out_npz), **npz_payload)

            selected_samples: List[Dict] = []
            feat_by_global = {int(r["index"]): r for r in feats}
            for g in selected_global.tolist():
                if int(g) in feat_by_global:
                    selected_samples.append(feat_by_global[int(g)])

            out_json.write_text(
                json.dumps(
                    {
                        "dataset_npz_path": str(ds_paths[0]) if ds_paths else "",
                        "dataset_npz_paths": [str(p) for p in ds_paths],
                        "keys_used_per_file": keys_used_per_file,
                        "analysis_z_space": z_space,
                        "max_samples": int(max_samples),
                        "random_seed": int(cfg.get("random_seed", 0)),
                        "selection_rule": {
                            "classes": classes,
                            "bins_amp": bins_amp,
                            "bins_rough": bins_rough,
                            "per_class_max": per_class_max,
                            "allow_fallback": allow_fallback,
                            "feature_amp": "p95(|z|) on analysis_z_space",
                            "feature_rough": "mean sqrt((dx z)^2 + (dy z)^2) on analysis_z_space",
                        },
                        "selected_global_indices": selected_global.tolist(),
                        "selected_per_class_global_indices": per_class_global,
                        "selected_samples": selected_samples,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            # ------------------------------------------------------------
            # Typical subset visualization (for paper/demo)
            # ------------------------------------------------------------
            if bool(cfg.get("typical_visualize", True)):
                viz_dirname = str(cfg.get("typical_visualize_dirname", "typical_subset_viz"))
                viz_dir = out_dir / viz_dirname
                viz_dir.mkdir(parents=True, exist_ok=True)

                clip_p_typical = float(cfg.get("clip_percentile", 99.5))
                cmap_typical = str(cfg.get("cmap", "RdBu_r"))
                dpi_typical = int(cfg.get("dpi", 300))

                selected_global_list = [int(x) for x in selected_global.tolist()]
                pos_by_global = {g: i for i, g in enumerate(selected_global_list)}

                # Per-sample exports (no annotation; filename carries label/index)
                for p, (gidx, local_i) in enumerate(zip(selected_global_list, typical_selected_local)):
                    lab = str(labels[int(local_i)])
                    base = viz_dir / f"{prefix}_typical_{lab}_idx{int(gidx)}"

                    vlim_abs = _robust_vlim(abs_z[int(local_i)], clip_percentile=clip_p_typical, symmetric=True)
                    if bool(cfg.get("save_svg", True)):
                        _save_field_svg(base.with_name(base.name + "_abs_z.svg"), abs_z[int(local_i)], cmap=cmap_typical, vlim=vlim_abs)
                    if bool(cfg.get("save_png", True)):
                        _save_field_png(base.with_name(base.name + "_abs_z.png"), abs_z[int(local_i)], cmap=cmap_typical, vlim=vlim_abs, dpi=dpi_typical)

                    if corot_z_sel is not None:
                        cor = np.asarray(corot_z_sel[p], dtype=np.float32)
                        vlim_cor = _robust_vlim(cor, clip_percentile=clip_p_typical, symmetric=True)
                        if bool(cfg.get("save_svg", True)):
                            _save_field_svg(base.with_name(base.name + "_corot_z.svg"), cor, cmap=cmap_typical, vlim=vlim_cor)
                        if bool(cfg.get("save_png", True)):
                            _save_field_png(base.with_name(base.name + "_corot_z.png"), cor, cmap=cmap_typical, vlim=vlim_cor, dpi=dpi_typical)

                    if material_sel is not None:
                        mat = np.asarray(material_sel[p], dtype=np.float32)
                        if mat.ndim == 3 and mat.shape[0] == 2 and mat.shape[-2:] == (16, 16):
                            mat = mat[:, :15, :15]
                        if mat.ndim == 3 and mat.shape[0] == 2 and mat.shape[-2:] == (15, 15):
                            l0 = (mat[0] > 0.5).astype(np.float32)
                            l1_raw = mat[1]
                            # layer1 可能为 {0,2} 或 {0,1}
                            l1 = ((l1_raw / 2.0) > 0.5).astype(np.float32) if float(np.max(l1_raw)) > 1.5 else (l1_raw > 0.5).astype(np.float32)
                            if bool(cfg.get("save_svg", True)):
                                _save_material_field(base.with_name(base.name + "_mat_L0.svg"), l0, passive_color="#D6DADF", active_color="#7FA6A0", fmt="svg")
                                _save_material_field(base.with_name(base.name + "_mat_L1.svg"), l1, passive_color="#D6DADF", active_color="#B89B73", fmt="svg")
                            if bool(cfg.get("save_png", True)):
                                _save_material_field(base.with_name(base.name + "_mat_L0.png"), l0, passive_color="#D6DADF", active_color="#7FA6A0", fmt="png", dpi=dpi_typical)
                                _save_material_field(base.with_name(base.name + "_mat_L1.png"), l1, passive_color="#D6DADF", active_color="#B89B73", fmt="png", dpi=dpi_typical)

                # Per-class montage (rule-based typical selection visualization)
                for lab, g_list in per_class_global.items():
                    ps = [pos_by_global.get(int(g)) for g in g_list]
                    ps = [int(x) for x in ps if x is not None]
                    if not ps:
                        continue

                    rows: List[Dict[str, Optional[np.ndarray]]] = []
                    for p in ps:
                        row: Dict[str, Optional[np.ndarray]] = {
                            "abs_z": np.asarray(abs_z_sel[p], dtype=np.float32),
                            "corot_z": np.asarray(corot_z_sel[p], dtype=np.float32) if corot_z_sel is not None else None,
                            "mat0": None,
                            "mat1": None,
                        }
                        if material_sel is not None:
                            mat = np.asarray(material_sel[p], dtype=np.float32)
                            if mat.ndim == 3 and mat.shape[0] == 2 and mat.shape[-2:] == (16, 16):
                                mat = mat[:, :15, :15]
                            if mat.ndim == 3 and mat.shape[0] == 2 and mat.shape[-2:] == (15, 15):
                                row["mat0"] = (mat[0] > 0.5).astype(np.float32)
                                l1_raw = mat[1]
                                row["mat1"] = ((l1_raw / 2.0) > 0.5).astype(np.float32) if float(np.max(l1_raw)) > 1.5 else (l1_raw > 0.5).astype(np.float32)
                        rows.append(row)

                    out_base = viz_dir / f"{prefix}_typical_montage_{lab}"
                    _save_typical_subset_montage(
                        out_base,
                        rows=rows,
                        cmap_z=cmap_typical,
                        clip_percentile=clip_p_typical,
                        dpi=dpi_typical,
                        save_svg=bool(cfg.get("save_svg", True)),
                        save_png=bool(cfg.get("save_png", True)),
                    )

    # ------------------------------------------------------------
    # Export by user-specified indices (paper cases)
    # Only runs when export_mode == "indices"
    # ------------------------------------------------------------
    if export_mode == "indices":
        requested = [int(x) for x in export_indices_cfg]
        # build global->local mapping from sel_idx
        global_to_local = {int(g): i for i, g in enumerate(sel_idx)}
        missing = [g for g in requested if g not in global_to_local]
        if missing:
            print(f"[WARN] export_indices: {len(missing)} indices not found in loaded data: {missing[:10]}")
        local_indices = [global_to_local[g] for g in requested if g in global_to_local]
        valid_globals = [g for g in requested if g in global_to_local]

        if local_indices:
            ei_out_npz = Path(str(cfg["export_indices_output_npz"]))
            ei_out_json = Path(str(cfg["export_indices_output_json"]))
            ei_out_npz.parent.mkdir(parents=True, exist_ok=True)
            ei_out_json.parent.mkdir(parents=True, exist_ok=True)

            abs_x_ei = abs_x[local_indices].astype(np.float32)
            abs_y_ei = abs_y[local_indices].astype(np.float32)
            abs_z_ei = abs_z[local_indices].astype(np.float32)
            corot_x_ei = corot_x[local_indices].astype(np.float32) if corot_x is not None else None
            corot_y_ei = corot_y[local_indices].astype(np.float32) if corot_y is not None else None

            # corot_z / rigid_z: from dataset or Kabsch fallback
            if corot_z is not None:
                corot_z_ei = corot_z[local_indices].astype(np.float32)
            elif z_space == "corot":
                corot_z_ei = z[local_indices].astype(np.float32)
            else:
                corot_z_ei = None

            rigid_z_ei = rigid_z[local_indices].astype(np.float32) if rigid_z is not None else None

            if corot_x_ei is None or corot_y_ei is None or corot_z_ei is None or rigid_z_ei is None:
                cx_list, cy_list, cz_list, rz_list = [], [], [], []
                for ii in local_indices:
                    cxyz_i, rxyz_i = _kabsch_corot_rigid_xyz_from_abs_xyz(
                        abs_x_16=abs_x[ii], abs_y_16=abs_y[ii], abs_z_16=abs_z[ii],
                        size_xy=(sx, sy),
                    )
                    if corot_x_ei is None:
                        cx_list.append(cxyz_i[..., 0].astype(np.float32))
                    if corot_y_ei is None:
                        cy_list.append(cxyz_i[..., 1].astype(np.float32))
                    if corot_z_ei is None:
                        cz_list.append(cxyz_i[..., 2].astype(np.float32))
                    if rigid_z_ei is None:
                        rz_list.append(rxyz_i[..., 2].astype(np.float32))
                if corot_x_ei is None:
                    corot_x_ei = np.stack(cx_list, axis=0).astype(np.float32)
                if corot_y_ei is None:
                    corot_y_ei = np.stack(cy_list, axis=0).astype(np.float32)
                if corot_z_ei is None:
                    corot_z_ei = np.stack(cz_list, axis=0).astype(np.float32)
                if rigid_z_ei is None:
                    rigid_z_ei = np.stack(rz_list, axis=0).astype(np.float32)

            if rigid_z_ei is None and corot_z_ei is not None:
                rigid_z_ei = (abs_z_ei - corot_z_ei).astype(np.float32)

            npz_ei: Dict[str, np.ndarray] = {
                "indices": np.array(valid_globals, dtype=np.int64),
                "disp_abs_x":       abs_x_ei,
                "disp_abs_y":       abs_y_ei,
                "disp_abs_z":       abs_z_ei,
                "disp_abs_x_16x16": abs_x_ei,
                "disp_abs_y_16x16": abs_y_ei,
                "disp_abs_z_16x16": abs_z_ei,
                "disp_corot_x":       np.asarray(corot_x_ei, dtype=np.float32),
                "disp_corot_y":       np.asarray(corot_y_ei, dtype=np.float32),
                "disp_corot_x_16x16": np.asarray(corot_x_ei, dtype=np.float32),
                "disp_corot_y_16x16": np.asarray(corot_y_ei, dtype=np.float32),
                "disp_corot_z":       np.asarray(corot_z_ei, dtype=np.float32),
                "disp_corot_z_16x16": np.asarray(corot_z_ei, dtype=np.float32),
                "disp_rigid_z":       np.asarray(rigid_z_ei, dtype=np.float32),
                "disp_rigid_z_16x16": np.asarray(rigid_z_ei, dtype=np.float32),
            }
            if material is not None:
                npz_ei["materials"] = material[local_indices].astype(np.float32)

            np.savez_compressed(str(ei_out_npz), **npz_ei)

            feat_by_global = {int(r["index"]): r for r in feats}
            ei_samples = [feat_by_global[g] for g in valid_globals if g in feat_by_global]
            ei_out_json.write_text(
                json.dumps({
                    "dataset_npz_path": str(ds_paths[0]) if ds_paths else "",
                    "export_indices": valid_globals,
                    "n_exported": len(valid_globals),
                    "selected_samples": ei_samples,
                }, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(f"[OK] export_indices: wrote {len(valid_globals)} samples → {ei_out_npz}")
            print(f"[OK] export_indices: meta  → {ei_out_json}")

    # scatter: amplitude vs roughness
    fig, ax = plt.subplots(figsize=(6.2, 5.2))
    uniq_all = sorted(cnt.keys())
    display_cfg = cfg.get("display_classes", "auto")
    if isinstance(display_cfg, str) and display_cfg.strip().lower() == "auto":
        uniq_display = list(uniq_all)
    elif isinstance(display_cfg, (list, tuple)):
        uniq_display = [str(x) for x in display_cfg if str(x) in cnt]
        if not uniq_display:
            uniq_display = list(uniq_all)
    else:
        uniq_display = list(uniq_all)
    palette = {
        "bending_x": "#4E79A7",
        "bending_y": "#76B7B2",
        "bending_diag": "#9C755F",
        "bending_x_ripple": "#1F77B4",
        "bending_y_ripple": "#17BECF",
        "saddle": "#F28E2B",
        "twist": "#B07AA1",
        "checker_ripple": "#9467BD",
        "bowl": "#59A14F",
        "dome": "#2F7F5F",
        "wavy": "#EDC948",
        "complex": "#E15759",
        "low_curvature": "#A0A0A0",
        "flat": "#C7C7C7",
        "other": "#BAB0AC",
    }
    for lab in uniq_all:
        m = np.array([l == lab for l in labels], dtype=bool)
        if not np.any(m):
            continue
        ax.scatter(
            amp_p95[m],
            rough[m],
            s=8,
            alpha=0.55,
            c=palette.get(lab, "#666666"),
            edgecolors="none",
            label=f"{lab} (n={int(np.sum(m))})",
            rasterized=True,
        )

    if typical_selected_local:
        ax.scatter(
            amp_p95[np.array(typical_selected_local, dtype=int)],
            rough[np.array(typical_selected_local, dtype=int)],
            s=42,
            facecolors="none",
            edgecolors="#1F1F1F",
            linewidths=1.1,
            label=f"typical subset (n={len(typical_selected_local)})",
            zorder=10,
        )
    ax.set_xlabel("p95(|z|)")
    ax.set_ylabel("grad_energy(z)")
    ax.set_title(f"Reachability map (z_space={z_space})")
    ax.grid(True, linestyle="--", alpha=0.25)
    ax.legend(loc="best", fontsize=8, frameon=True)
    plt.tight_layout()
    if bool(cfg.get("save_png", False)):
        fig.savefig(out_dir / f"{prefix}_{z_space}_reachability_scatter.png", dpi=int(cfg.get("dpi", 300)), bbox_inches="tight")
    if bool(cfg.get("save_svg", True)):
        fig.savefig(out_dir / f"{prefix}_{z_space}_reachability_scatter.svg", format="svg", bbox_inches="tight", transparent=True)
    plt.close(fig)

    # representative exports
    reps_per_class = int(cfg.get("representatives_per_class", 6))
    clip_p = float(cfg.get("clip_percentile", 99.5))
    cmap = str(cfg.get("cmap", "RdBu_r"))
    stride = int(max(1, cfg.get("surface_stride", 1)))
    view = tuple(cfg.get("surface_view", (25, -60)))
    surf_figsize = tuple(cfg.get("surface_figsize", (4.6, 3.4)))
    surf_png_dpi = int(cfg.get("surface_png_dpi", cfg.get("dpi", 300)))
    formula_digits = int(cfg.get("formula_digits", 4))
    formula_fontsize = int(cfg.get("formula_fontsize", 9))

    def _simplicity_score(local_i: int) -> float:
        """
        Lower is simpler.
        We mainly rank by: quantized-scale preference (0.2 > 0.1 > 0.05),
        fewer non-zero terms, fewer cross terms, lower frequency, smaller integer magnitudes.
        Quadratic fallback is ranked after quantized cosine-series (it often has many decimals).
        """
        try:
            fit_info = (feats[local_i] or {}).get("fit", {}) if isinstance(feats[local_i], dict) else {}
        except Exception:
            fit_info = {}
        kind = str(fit_info.get("fit_kind", "")).strip().lower()

        # Default: push unknowns to the end.
        base = 9e9
        if "cosine" in kind:
            base = 0.0
            scale = fit_info.get("cosine_simplify_coeff_scale", None)
            ints = fit_info.get("cosine_simplify_coeff_ints", None)
            terms = fit_info.get("cosine_terms_simplified", None) or fit_info.get("cosine_top_terms", None) or []
            # Scale preference: larger scale => smaller integers => cleaner expression.
            scale_rank = 9
            if isinstance(scale, (int, float)):
                s = float(scale)
                if abs(s - 0.2) < 1e-12:
                    scale_rank = 0
                elif abs(s - 0.1) < 1e-12:
                    scale_rank = 1
                elif abs(s - 0.05) < 1e-12:
                    scale_rank = 2
                else:
                    scale_rank = 3

            # Parse ints/terms.
            nonzero = 0
            sum_abs = 0
            max_abs = 0
            cross = 0
            max_mode = 0
            if isinstance(ints, list) and isinstance(terms, list) and len(ints) == len(terms):
                for p, t in zip(ints, terms):
                    try:
                        pi = int(p)
                        m = int(t[0])
                        n = int(t[1])
                    except Exception:
                        continue
                    if pi == 0:
                        continue
                    nonzero += 1
                    ap = abs(pi)
                    sum_abs += ap
                    max_abs = max(max_abs, ap)
                    if m > 0 and n > 0:
                        cross += 1
                    max_mode = max(max_mode, m, n)
            else:
                # If we can't read quantized ints, treat as more complex.
                scale_rank = max(scale_rank, 8)
                nonzero = len(terms) if isinstance(terms, list) else 99
                base += 5e8

            # Weighted score (lexicographic-like via large multipliers).
            return (
                base
                + scale_rank * 1e7
                + nonzero * 1e5
                + cross * 5e4
                + max_mode * 1e3
                + sum_abs * 10.0
                + max_abs * 1.0
            )

        if "quad" in kind:
            # Quadratic is short, but coefficients are typically dense decimals.
            return 5e9

        return base

    def _pick_reps_for_label(label: str) -> List[int]:
        idxs = [i for i, l in enumerate(labels) if l == label]
        if len(idxs) == 0:
            return []
        pick_mode = str(cfg.get("representative_pick_mode", "simple")).strip().lower()
        rep_min_r2 = float(cfg.get("representative_min_r2", 0.99))
        cand_max = int(cfg.get("representative_candidate_pool", 120))

        # Candidate pool: keep typical region if too many samples
        if len(idxs) > cand_max:
            A = np.asarray([amp_p95[i] for i in idxs], dtype=np.float32)
            R = np.asarray([rough[i] for i in idxs], dtype=np.float32)
            med = np.array([np.median(A), np.median(R)], dtype=np.float32)
            X = np.stack([A, R], axis=1)
            std = np.std(X, axis=0) + 1e-12
            d = np.linalg.norm((X - med) / std, axis=1)
            order = np.argsort(d)
            cand = [idxs[int(k)] for k in order[:cand_max]]
        else:
            cand = list(idxs)

        # For smooth representative mode, completely skip fit-based filtering.
        if pick_mode == "median_then_smooth":
            cand_pool = list(cand)
        else:
            # Pre-compute fits for candidates so we can rank by simplicity
            hard_min_r2 = float(cfg.get("cosine_simplify_min_r2", 0.99))
            cand_ok: List[int] = []  # >= representative_min_r2
            cand_ok_hard: List[int] = []  # >= hard_min_r2
            for ii in cand:
                try:
                    if "fit" not in feats[ii]:
                        qfit_abs = _fit_quadratic_surface(abs_z[ii])
                        _txt, fit_meta = _choose_formula_text_for_sample(
                            z_img=abs_z[ii],
                            quad=qfit_abs,
                            cfg=cfg,
                            cosine_cache=cosine_cache,
                        )
                        fit_meta["fit_z_space"] = "abs"
                        feats[ii]["fit"] = fit_meta
                    r2_i = float(feats[ii].get("fit", {}).get("fit_r2", 0.0))
                    if r2_i >= hard_min_r2:
                        cand_ok_hard.append(int(ii))
                    if r2_i >= rep_min_r2:
                        cand_ok.append(int(ii))
                except Exception:
                    continue

            strict_rep_r2 = bool(cfg.get("representative_require_min_r2", True))
            if cand_ok:
                cand_pool = cand_ok
            elif cand_ok_hard:
                cand_pool = cand_ok_hard
            else:
                if strict_rep_r2:
                    return []
                cand_pool = cand
            cand_pool = sorted(cand_pool, key=_simplicity_score)

        if pick_mode == "median_then_simple":
            # keep median-ish subset, then sort by simplicity
            A = np.asarray([amp_p95[i] for i in cand_pool], dtype=np.float32)
            R = np.asarray([rough[i] for i in cand_pool], dtype=np.float32)
            med = np.array([np.median(A), np.median(R)], dtype=np.float32)
            X = np.stack([A, R], axis=1)
            std = np.std(X, axis=0) + 1e-12
            d = np.linalg.norm((X - med) / std, axis=1)
            order = np.argsort(d)
            cand_pool = [cand_pool[int(k)] for k in order[: min(len(order), reps_per_class * 2)]]
            cand_pool = sorted(cand_pool, key=_simplicity_score)

        elif pick_mode == "median_then_smooth":
            # keep median-ish subset, then sort by visual smoothness (rough + fft_high_energy_ratio)
            smooth_w = cfg.get("smooth_pick_weights", [0.7, 0.3])
            w_r, w_f = float(smooth_w[0]), float(smooth_w[1])

            A = np.asarray([amp_p95[i] for i in cand_pool], dtype=np.float32)
            R = np.asarray([rough[i] for i in cand_pool], dtype=np.float32)
            med = np.array([np.median(A), np.median(R)], dtype=np.float32)
            X = np.stack([A, R], axis=1)
            std = np.std(X, axis=0) + 1e-12
            d = np.linalg.norm((X - med) / std, axis=1)
            order = np.argsort(d)
            # take a wider pool before smoothness sort
            pool_size = min(len(order), reps_per_class * 4)
            cand_pool = [cand_pool[int(k)] for k in order[:pool_size]]

            # compute smooth_score = w_r * norm(rough) + w_f * norm(fft_high_energy_ratio)
            R2 = np.asarray([rough[i] for i in cand_pool], dtype=np.float32)
            F2 = np.asarray([feats[i].get("fft_high_energy_ratio", 0.0) for i in cand_pool], dtype=np.float32)
            r_min, r_max = R2.min(), R2.max()
            f_min, f_max = F2.min(), F2.max()
            R2n = (R2 - r_min) / (r_max - r_min + 1e-12)
            F2n = (F2 - f_min) / (f_max - f_min + 1e-12)
            scores = w_r * R2n + w_f * F2n  # lower = smoother

            smooth_order = np.argsort(scores)
            # attach smooth metadata before reordering cand_pool
            for rank, k in enumerate(smooth_order):
                ii = cand_pool[int(k)]
                feats[ii]["smooth_score"] = float(scores[int(k)])
                feats[ii]["smooth_rank"] = int(rank)
            cand_pool = [cand_pool[int(k)] for k in smooth_order]

        return cand_pool[: min(reps_per_class, len(cand_pool))]

    for lab in uniq_display:
        rep_idx = _pick_reps_for_label(lab)
        if not rep_idx:
            continue
        if "rep_records" not in locals():
            rep_records = []
            rep_indices_by_class = {}
        for j, ii in enumerate(rep_idx):
            z_img = z[ii]
            vlim = _robust_vlim(z_img, clip_percentile=clip_p, symmetric=True)
            base = out_dir / f"{prefix}_{z_space}_{lab}_rep{j+1}_idx{sel_idx[ii]}"
            field_svg = base.with_suffix(".svg")
            field_png = base.with_suffix(".png")
            surf_svg = base.with_name(base.name + "_surface.svg")
            surf_png = base.with_name(base.name + "_surface.png")
            if bool(cfg.get("save_svg", True)):
                _save_field_svg(field_svg, z_img, cmap=cmap, vlim=vlim)
            if bool(cfg.get("save_png", True)):
                _save_field_png(field_png, z_img, cmap=cmap, vlim=vlim, dpi=int(cfg.get("dpi", 300)))

            # Static 3D surface figure only (no analytic formula overlay).
            formula_text = ""

            Xd = X0 + abs_x[ii].astype(np.float32)
            Yd = Y0 + abs_y[ii].astype(np.float32)
            Zd = abs_z[ii].astype(np.float32)
            Xs = Xd[::stride, ::stride]
            Ys = Yd[::stride, ::stride]
            Zs = Zd[::stride, ::stride]

            if bool(cfg.get("save_svg", True)):
                _save_surface_figure_with_formula(
                    surf_svg,
                    Xs,
                    Ys,
                    Zs,
                    cmap=cmap,
                    clip_percentile=clip_p,
                    view=(float(view[0]), float(view[1])),
                    figsize=(float(surf_figsize[0]), float(surf_figsize[1])),
                    formula_text=formula_text,
                    font_size=formula_fontsize,
                    dpi=None,
                )
            if bool(cfg.get("save_png", True)):
                _save_surface_figure_with_formula(
                    surf_png,
                    Xs,
                    Ys,
                    Zs,
                    cmap=cmap,
                    clip_percentile=clip_p,
                    view=(float(view[0]), float(view[1])),
                    figsize=(float(surf_figsize[0]), float(surf_figsize[1])),
                    formula_text=formula_text,
                    font_size=formula_fontsize,
                    dpi=surf_png_dpi,
                )

            # Record representative indices and feature-plane locations for easy export_mode="indices" use.
            rep_indices_by_class.setdefault(str(lab), []).append(int(sel_idx[ii]))
            rep_records.append(
                {
                    "label": str(lab),
                    "rep_rank": int(j + 1),
                    "global_index": int(sel_idx[ii]),
                    "local_index": int(ii),
                    "amp_p95": float(amp_p95[ii]),
                    "rough": float(rough[ii]),
                    "smooth_score": float(feats[ii].get("smooth_score", float("nan"))),
                    "smooth_rank": int(feats[ii].get("smooth_rank", -1)),
                    "field_svg": str(field_svg.name),
                    "field_png": str(field_png.name),
                    "surface_svg": str(surf_svg.name),
                    "surface_png": str(surf_png.name),
                }
            )

    # Export representative index manifest for quick re-export with export_mode="indices".
    if "rep_records" in locals() and rep_records:
        rep_csv_path = out_dir / f"{prefix}_{z_space}_representatives.csv"
        rep_json_path = out_dir / f"{prefix}_{z_space}_representative_indices.json"
        rep_header = [
            "label",
            "rep_rank",
            "global_index",
            "local_index",
            "amp_p95",
            "rough",
            "smooth_score",
            "smooth_rank",
            "field_svg",
            "field_png",
            "surface_svg",
            "surface_png",
        ]
        rep_rows = []
        for r in rep_records:
            rep_rows.append(
                [
                    r["label"],
                    r["rep_rank"],
                    r["global_index"],
                    r["local_index"],
                    f"{float(r['amp_p95']):.8e}",
                    f"{float(r['rough']):.8e}",
                    f"{float(r['smooth_score']):.8e}" if np.isfinite(float(r["smooth_score"])) else "",
                    r["smooth_rank"],
                    r["field_svg"],
                    r["field_png"],
                    r["surface_svg"],
                    r["surface_png"],
                ]
            )
        rep_csv_path.write_text(
            ",".join(rep_header) + "\n" + "\n".join([",".join(map(str, rr)) for rr in rep_rows]) + "\n",
            encoding="utf-8",
        )

        flat_indices = []
        for _lab in sorted(rep_indices_by_class.keys()):
            flat_indices.extend([int(x) for x in rep_indices_by_class[_lab]])
        rep_json = {
            "analysis_z_space": str(z_space),
            "export_mode": "indices",
            "export_indices_by_class": {str(k): [int(x) for x in v] for k, v in rep_indices_by_class.items()},
            "export_indices_flat": [int(x) for x in flat_indices],
            "config_snippet": {
                "export_mode": "indices",
                "export_indices": [int(x) for x in flat_indices],
            },
        }
        rep_json_path.write_text(json.dumps(rep_json, ensure_ascii=False, indent=2), encoding="utf-8")

    # analytic-form markdown (representatives only)
    if bool(cfg.get("export_analytic_markdown", False)):
        md_path = out_dir / f"{prefix}_{z_space}_analytic_forms.md"
        lines: List[str] = []
        simp_max_terms = int(cfg.get("cosine_simplify_max_terms", 5))
        simp_rel_l2_max = float(cfg.get("cosine_simplify_rel_l2_max", 0.005))
        simp_method = str(cfg.get("cosine_simplify_method", "omp"))
        simp_candidate_top_n = int(cfg.get("cosine_simplify_candidate_top_n", 0))
        simp_exact_terms = bool(cfg.get("cosine_simplify_exact_terms", False))
        simp_coeff_scales = cfg.get("cosine_simplify_coeff_scales", [0.1, 0.05])
        lines.append("# Algorithmic shape description (analytic fit)")
        lines.append("")
        lines.append("- dataset_npz_paths: " + ", ".join([f"`{p}`" for p in ds_paths]))
        try:
            lines.append("- labels_observed: " + ", ".join([f"{lab}(n={int(cnt[lab])})" for lab in sorted(cnt.keys())]))
        except Exception:
            pass
        lines.append(f"- analysis_z_space: `{z_space}` (classification on 16×16 grid)")
        lines.append("- displayed analytic fit: fitted on `abs_z` (16×16 grid)")
        lines.append(f"- trig is used only when `R2 >= {float(cfg.get('fit_min_r2_for_trig', 0.999)):.6f}`; otherwise quadratic is reported")
        lines.append("")
        lines.append("We approximate each target surface by either:")
        lines.append("")
        lines.append("1) A truncated 2D cosine series (preferred when it fits extremely well):")
        lines.append("$$z(u,v)\\approx \\sum_{m=0}^{K}\\sum_{n=0}^{K} a_{mn}\\cos(m\\pi u)\\cos(n\\pi v),\\quad (u,v)\\in[0,1]^2.$$")
        if simp_exact_terms:
            extra = f" (method={simp_method}"
            if simp_method.strip().lower() in ("exact", "bruteforce", "bestk", "best_k") and simp_candidate_top_n > 0:
                extra += f", candidate_top_n={simp_candidate_top_n}"
            extra += ")"
            lines.append(f"For readability we report a simplified series with exactly {simp_max_terms} terms{extra}.")
            lines.append("We report the simplified cosine series and its R2 against the original surface.")
        else:
            simp_min_r2 = float(cfg.get("cosine_simplify_min_r2", 0.99))
            simp_hard = int(cfg.get("cosine_simplify_max_terms_hard", 6))
            lines.append(f"For readability we first try a simplified series with <= {simp_hard} terms (prefer <= {simp_max_terms}).")
            lines.append(
                f"The reported R2 is **against the original shape** (not the full cosine fit). "
                f"We require R2 >= {simp_min_r2:.2f} as a hard constraint. "
                f"If quantized <= {simp_hard} terms cannot meet it, the script automatically relaxes term count and coefficient quantization."
            )
        try:
            simp_coeff_mult = cfg.get("cosine_simplify_coeff_multiples", [10, 5])
            simp_cross = cfg.get("cosine_simplify_max_cross_terms", None)
            extra = f"; preferred multiples: {list(simp_coeff_mult)}"
            if simp_cross is not None:
                extra += f"; max cross terms: {int(simp_cross)}"
            lines.append(
                f"By default coefficients are quantized as $$a= s\\cdot k$$ with integer $$k$$; "
                f"candidate scales: {list(simp_coeff_scales)}{extra}. "
                f"When needed for R2 >= {simp_min_r2:.2f}, decimal coefficients are allowed automatically."
            )
        except Exception:
            pass
        lines.append("")
        lines.append("2) A quadratic polynomial on normalized coordinates $x=2u-1,\\,y=2v-1$:")
        lines.append("$$z(u,v)\\approx a x^2 + b y^2 + c x y + d x + e y + f.$$")
        lines.append("")
        lines.append("## Representative samples")
        lines.append("")
        for lab in uniq_display:
            rep_idx = _pick_reps_for_label(lab)
            if not rep_idx:
                continue
            lines.append(f"### {lab}")
            for j, ii in enumerate(rep_idx):
                fit_info = feats[ii].get("fit", {})
                kind = str(fit_info.get("fit_kind", "quadratic"))
                r2 = float(fit_info.get("fit_r2", 0.0))
                if kind == "cosine":
                    K = int(fit_info.get("cosine_mode", 0))
                    lines.append(f"- idx={sel_idx[ii]} rep={j+1}: cosine-series (mode={K}, R2_vs_orig={r2:.6f})")

                    simp_terms = fit_info.get("cosine_terms_simplified", None)
                    if isinstance(simp_terms, list) and simp_terms:
                        parsed_s: List[Tuple[int, int, float]] = []
                        for item in simp_terms:
                            try:
                                parsed_s.append((int(item[0]), int(item[1]), float(item[2])))
                            except Exception:
                                continue
                        scale = fit_info.get("cosine_simplify_coeff_scale", None)
                        ints = fit_info.get("cosine_simplify_coeff_ints", None)
                        if scale is not None and isinstance(ints, list) and len(ints) == len(parsed_s):
                            def cos1_l(k_: int, var: str) -> str:
                                if int(k_) == 1:
                                    return f"\\\\cos(\\\\pi {var})"
                                return f"\\\\cos({int(k_)}\\\\pi {var})"

                            pieces_l: List[str] = []
                            # Sort terms for cleaner presentation: constant -> low-freq single-axis -> cross terms.
                            trip: List[Tuple[int, int, int]] = []
                            for (m, n, _a), p in zip(parsed_s, ints):
                                try:
                                    pi = int(p)
                                except Exception:
                                    continue
                                if pi == 0:
                                    continue
                                trip.append((int(m), int(n), int(pi)))

                            def _term_rank(t: Tuple[int, int, int]) -> Tuple[int, int, int, int, int]:
                                m, n, p = t
                                if m == 0 and n == 0:
                                    kind_rank = 0
                                elif m > 0 and n > 0:
                                    kind_rank = 2
                                else:
                                    kind_rank = 1
                                mode = max(m, n)
                                return (kind_rank, mode, m + n, m, n)

                            for m, n, p in sorted(trip, key=_term_rank):
                                if m == 0 and n == 0:
                                    term = f"{abs(p)}"
                                elif m > 0 and n > 0:
                                    term = f"{abs(p)}{cos1_l(m, 'u')}{cos1_l(n, 'v')}"
                                elif m > 0:
                                    term = f"{abs(p)}{cos1_l(m, 'u')}"
                                else:
                                    term = f"{abs(p)}{cos1_l(n, 'v')}"

                                if not pieces_l:
                                    sign = "-" if p < 0 else ""
                                    pieces_l.append(f"{sign}{term}")
                                else:
                                    sign = "-" if p < 0 else "+"
                                    pieces_l.append(f" {sign} {term}")

                            inner = "".join(pieces_l) if pieces_l else "0"
                            scale_str = f"{float(scale):g}"
                            expr = f"{scale_str}\\\\left({inner}\\\\right)"
                            lines.append(f"  - $$z(u,v)\\approx {expr}$$")
                        else:
                            expr = _format_cosine_markdown_expr(parsed_s, digits=int(formula_digits))
                            if expr:
                                lines.append(f"  - $$z(u,v)\\approx {expr}$$")
                    else:
                        top_terms = fit_info.get("cosine_top_terms", [])
                        if isinstance(top_terms, list) and top_terms:
                            parsed: List[Tuple[int, int, float]] = []
                            for item in top_terms:
                                try:
                                    parsed.append((int(item[0]), int(item[1]), float(item[2])))
                                except Exception:
                                    continue
                            expr = _format_cosine_markdown_expr(parsed, digits=int(formula_digits))
                            if expr:
                                lines.append(f"  - $$z(u,v)\\approx {expr}$$")
                else:
                    q = _fit_quadratic_surface(abs_z[ii])
                    lines.append(
                        f"- idx={sel_idx[ii]} rep={j+1}: quadratic (R2_vs_orig={r2:.6f}) "
                        f"{_format_quadratic_markdown(q.a, q.b, q.c, q.d, q.e, q.f, digits=formula_digits)}"
                    )
            lines.append("")
        md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    print(f"[OK] wrote: {json_path}")
    return json_path


def main() -> None:
    run(SHAPE_ANALYSIS_CONFIG)


if __name__ == "__main__":
    main()
