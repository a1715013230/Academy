#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
XYZ 联合优化 Pipeline - 利用 Inverse Ensemble 不确定性的三维曲面逆向设计

目标：
    输入：目标位移 (abs_x, abs_y, abs_z)
    输出：材料 (2, 15, 15)，使得预测的三维曲面与目标一致

核心思路：
    1. 使用 Inverse Ensemble 生成候选材料 + 不确定性图
    2. 用 XY+Z 两个前向模型进行三维评分筛选 topK
    3. 对 topK 起点进行联合梯度优化（abs_z 空间）
    4. 最终展示用 abs_z = corot_z + rigid_z_gt

复用的模块：
    - forward_wrapper.py: ForwardModelWrapper
    - inverse_wrapper_16x16.py: InverseEnsembleWrapper
    - optimizer_grad.py: GradConfig, refine_with_grad_from_config
    - data_utils.py: downsample_61_to_16
    - ensemble_robust_predict_16x16.py: conservative_fusion 思想

使用方法：
    python run_demo_xyz.py
"""

from __future__ import annotations

import json
import math
import sys
import time
import csv
import traceback
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# 添加项目路径
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(current_dir))

from forward_wrapper import ForwardModelWrapper
from inverse_wrapper_16x16 import InverseEnsembleWrapper
from optimizer_grad import GradConfig, refine_with_grad_from_config, refine_with_grad_from_config_detailed
from optimizer_discrete import DiscreteRefineConfig, greedy_discrete_refine
from optimizer_ga import GAConfig, GeneticOptimizer
from data_utils import downsample_61_to_16


# ============================================================
# 配置区（不使用 CLI，全部字典配置）
# ============================================================

RUN_XYZ_CONFIG: Dict = {
    # -------------------- 数据配置 --------------------
    "dataset_npz_path": r"E:\data\deduplicate\deduped_test_materials_abs&corot_1210_160k.npz",

    # 数据键名（按优先级列表，自动匹配第一个存在的键）
    "abs_x_keys": ["disp_abs_x", "disp_abs_x_16x16"],
    "abs_y_keys": ["disp_abs_y", "disp_abs_y_16x16"],
    "abs_z_keys": ["disp_abs_z", "disp_abs_z_16x16"],
    "corot_z_keys": ["disp_corot_z", "disp_corot_z_16x16"],
    "rigid_z_keys": ["disp_rigid_z", "disp_rigid_z_16x16"],  # 可选：若不存在则用 abs_z - corot_z
    "material_keys": ["inBinary", "materials"],  # 可选，找不到则跳过 accuracy

    # 若缺少 corot/rigid 键，可仅用 abs_xyz 通过 Kabsch 分解得到 corot/rigid
    # - "auto": 优先用数据中的 corot_z/rigid_z（若存在），否则用 Kabsch 从 abs_xyz 分解
    # - "from_dataset": 必须从数据键读取（缺少则报错）
    # - "from_abs_kabsch": 忽略数据中的 corot/rigid，强制从 abs_xyz 分解（仅用位移即可）
    "corot_rigid_source": "auto",

    # 样本选择（支持 eval_indices 或 n_samples + seed）
    "eval_indices": None,  # 指定索引列表，如 [0, 10, 20]；None 则用 n_samples
    # Optional: select by raw NPZ ids from dataset["indices"] (e.g. [133513, 120446]).
    # When set, it overrides random sampling and cannot be used together with eval_indices.
    "eval_npz_ids": None,
    "n_samples": 100,
    "random_seed": 46,

    # -------------------- Torch 后端开关（兼容部分 cuDNN engine 选择失败） --------------------
    # 若遇到: "GET was unable to find an engine to execute this computation"
    # 可尝试：cudnn_deterministic=False, cudnn_benchmark=True
    "cudnn_enabled": True,
    "cudnn_deterministic": False,
    "cudnn_benchmark": True,
    "use_deterministic_algorithms": False,

    # -------------------- 前向模型配置 --------------------
    # XY 前向模型（预测 ux, uy）
    "forward_xy_ckpt": r"E:\results\model_results\xy\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1228\best_model.pth",
    "forward_xy_config": r"E:\results\model_results\xy\1158.-3in-uxy-enc3c-mse-unet16_resse_attn_medium-1e5-wd3e3-bc0-bs256-s42-1228\config.json",

    # Z 前向模型（预测 corot_z）
    "forward_z_ckpt": r"E:\results\checkpoints\1188.-3in-uz-3channel_amp-amp_shape_z-unet16_z_light-1e3-wd10e3-bc0-bs512-s42-1217\best_model.pth",
    "forward_z_config": r"E:\results\checkpoints\1188.-3in-uz-3channel_amp-amp_shape_z-unet16_z_light-1e3-wd10e3-bc0-bs512-s42-1217\config.json",

    # -------------------- 推理阶段：前向输出边界条件约束（物理一致性） --------------------
    # 目的：在 run_demo_xyz 的前向预测/评估/可视化中，让预测位移满足 Abaqus 角点约束。
    # diagonal_2point 来自 LCE_3D_Plate_Simulation_3point_middle_contact_2020.py：
    # - 点(0,0): u1=u2=u3=0
    # - 点(15,15): u3=0 且 u1=u2
    # - 点(0,15) 与 点(15,0): u3 相等
    "forward_xy_enforce_bc": True,          # True: 对 XY 前向输出 (ux,uy) 做硬投影
    "forward_xy_bc_type": "diagonal_2point",
    "forward_abs_z_enforce_bc": True,       # True: 对 abs_z_pred 做硬投影（corot_z_pred+rigid_z_gt 后）
    "forward_z_bc_type": "diagonal_2point",

    # -------------------- 逆向模型配置 --------------------
    "inverse_ensemble_dir": r"E:\results\inverse_design\ensemble_16x16_3channels",
    "num_samples_per_model": 50,  # 每个逆向模型的 MC 采样次数

    # 逆向模型的输入通道键（按通道顺序）
    # 例子：
    #   2通道 (XY): ["disp_abs_x", "disp_abs_y"]
    #   3通道 (Z+corotXY): ["disp_abs_z", "disp_corot_x", "disp_corot_y"]
    #   1通道 (Z): ["disp_corot_z"]
    # 注意：这里是"逆向模型训练用的输入"，与三维评估目标（abs_xy + abs_z）无关
    "inverse_displacement_keys": ["disp_abs_z", "disp_corot_x", "disp_corot_y" ],

    # -------------------- 候选筛选配置 --------------------
    "topk_candidates": 5,  # 取前 K 个候选进行梯度优化

    # -------------------- 梯度优化配置 --------------------
    "grad_steps": 80,
    "grad_lr": 0.1,
    "lambda_trust": 0.25,
    "lambda_tv": 0.15,
    # 优化策略（可选）：
    #   - "none": 不做后处理优化，直接使用打分 Top-1
    #   - "grad": 多起点梯度精修（连续放宽 + Adam）
    #   - "discrete": 仅做离散局部搜索（贪心翻转）
    #   - "grad+discrete": 先梯度精修，再离散局部搜索（推荐）
    "refine_strategy": "grad+discrete",
    # 最终选取“最优材料”的准则：
    #   - "unscaled": 以未加权 err_xyz 作为最终排序/报告的主指标（便于物理解释）
    #   - "scaled": 以加权 err_xyz_scaled 作为最终排序/报告主指标（abs_z 评估；优化目标看 objective_err_scaled）
    "select_best_by": "unscaled",
    # 退火与离散化（可选增强；不启用则与旧版一致）
    "grad_temp_start": 1.0,
    "grad_temp_end": 0.6,
    "grad_lambda_binarize": 0.02,

    # 离散局部搜索（可选增强）
    "discrete_refine": {
        "enabled": True,
        "n_steps": 60,
        "candidates_per_step": 48,
        "max_flips_per_candidate": 2,
        "min_gain": 1e-3,
        "seed": 0,
    },

    # 遗传算法（GA）全局优化（可选增强；计算更慢但可能更强）
    # - 建议只在 demo / 少量样本时启用
    "ga_refine": {
        "enabled": True,
        "population_size": 60,
        "n_generations": 400,
        "mutation_rate": 0.02,
        "crossover_rate": 0.7,
        "elite_ratio": 0.1,
        "tournament_size": 3,
        "target_error": 0.001,
        "init_noise_ratio": 0.10,
        "lambda_trust": 0.0,
        "lambda_tv": 0.0,
        "use_spatial_weight": True,
        "fixed_corner": "bottom_left",
        "spatial_weight_decay": 1.0,
        "spatial_weight_mode": "distance",
        "seed": 0,
        "verbose": True,
    },

    # -------------------- 通道权重 --------------------
    "weight_xy": 1.0,
    "weight_z": 1.0,

    # -------------------- 保守融合参数（复用 ensemble_robust_predict_16x16 思想）--------------------
    "t_low": 0.35,      # 置信度下界
    "t_high": 0.65,     # 置信度上界
    "k_uncertain_ratio": 0.5,  # 不确定模型占比阈值
    "margin": 1,        # 翻转所需的票数优势

    # -------------------- 输出配置 --------------------
    "output_dir": str(project_root / "inverse_design" / "results" / "pipeline_xyz_single_random"),
    "save_arrays": True,
    "save_visualizations": True,
    # Optional export filter by sample_index (supports list or "1,3,8-10").
    # This only controls exported arrays/figures, not optimization itself.
    "export_indices": None,
    # 为避免样本数很大时输出过多图片，可限制保存数量；None 表示保存全部
    "max_visualizations": 30,
    # 图像保存格式：本脚本默认只输出 svg（便于论文矢量图）
    "figure_format": "svg",  # "svg" | "png" | 其它 matplotlib 支持的后缀
    # 控制单样本可视化（visualizations/）
    "save_disp_visualization": True,
    "save_tolerance_visualization": True,
    # 论文风格的 5 列 summary 图（Target | Init Mat | Opt Mat | Pred | Error），包含 XY + abs_z
    "save_summary_grid_xyz": True,
    # 自动生成消融图（plots/ + plot_data/，无额外脚本）
    "auto_plot_results": True,  # 兼容旧字段：True 表示自动绘图
    "ablation_plots_enabled": True,
    # 运行模式：
    # - "ablation_main": 输出主文 2 张图 + Supplement GA-only
    # - "topk_gd_only": 只跑 single_model + topK + (grad+discrete)（不做消融/不出消融图）
    "run_mode": "random_only",
    # 图输出类型（主文只保留“方法级”两张；Supplement 额外一张 GA-only）
    "ablation_plot_kinds": ["main_methods", "main_efficiency", "supp_ga_only"],
    # 主文“方法级”消融：单模型多次采样 vs random-init（不比较 multi-model ensemble）
    "ablation_methods_main": [
        {"key": "single_top1", "label": "Init(top1)", "pool": "single_model", "strategy": "init_best_top1"},
        {"key": "single_top1_g", "label": "Single(top1)+G", "pool": "single_model", "strategy": "grad_top1_no_tol"},
        {"key": "single_top1_d", "label": "Single(top1)+DGA", "pool": "single_model", "strategy": "discrete_top1_no_tol"},
        {"key": "single_top1_refine", "label": "Single(top1)+G+DGA", "pool": "single_model", "strategy": "grad+discrete_top1_no_tol"},
    ],
    "ablation_method_baseline_key": "single_top1",
    # 仅做 G+D / GA / topK / random 消融时的默认方法（可直接改 label）
    "ablation_only_g_d_ga_methods": [
        {"key": "gd_top1", "label": "G+D (top1)", "pool": "single_model", "strategy": "grad+discrete_top1_no_tol"},
        {"key": "g_only", "label": "G-only (top1)", "pool": "single_model", "strategy": "grad_top1_no_tol"},
        {"key": "d_only", "label": "DGA-only (top1)", "pool": "single_model", "strategy": "discrete_top1_no_tol"},
        {"key": "ga_top1", "label": "GA (top1)", "pool": "single_model", "strategy": "ga_only_top1"},
        {"key": "gd_top5", "label": "G+D (top5)", "pool": "single_model", "strategy": "grad+discrete_topk_no_tol"},
        {"key": "rand_gd_top1", "label": "Rand+G+D (top1)", "pool": "random", "strategy": "grad+discrete_top1_no_tol"},
    ],
    # Supplement：GA 相关对照（random-init + single-model-init）
    "ablation_methods_supp_ga": [
        {"key": "single_top1", "label": "Init(top1)", "pool": "single_model", "strategy": "init_best_top1"},
        {"key": "single_top1_gd", "label": "Single(top1)+G+DGA", "pool": "single_model", "strategy": "grad+discrete_top1_no_tol"},
        {"key": "single_top1_ga", "label": "Single(top1)+GA-only", "pool": "single_model", "strategy": "ga_only_top1"},
        {"key": "single_top1_ga_then_gd", "label": "Single(top1)+GA→G+DGA", "pool": "single_model", "strategy": "ga_then_grad+discrete_top1_no_tol"},
    ],
    # Component ablation (G-only / D-only) for both top1 and topK (export CSV only)
    "ablation_methods_components": [
        {"key": "single_top1_g", "label": "Single(top1)+G", "pool": "single_model", "strategy": "grad_top1_no_tol"},
        {"key": "single_top1_d", "label": "Single(top1)+DGA", "pool": "single_model", "strategy": "discrete_top1_no_tol"},
    ],
    # GA-only：时间预算（秒），用于 Supplement（尽量与 G+D 同量级）
    "ga_only_time_limit_sec": 1200.0,
    # ablation 图指标：默认使用论文里 err_xyz_scaled（越小越好）
    "ablation_metric_col": "err_xyz_scaled",
    "ablation_metric_label": "err_xyz_scaled (lower is better)",
    # 绘图美化（论文风格）
    "plot_style": "nc",  # "nc" | "paper" | "default"
    "plot_theme": "",  # matplotlib style name (optional)
    "plot_font_family": ["Arial", "DejaVu Sans"],
    "plot_palette": {
        "single_model": "#1F77B4",  # blue
        "random": "#7F7F7F",       # gray
        "line": "#A0A0A0",
        "mean": "#222222",
    },
    "plot_point_alpha": 0.35,
    "plot_point_size": 10,
    "plot_show_fliers": False,
    "plot_show_titles": False,
    # overview 图太拥挤时只画最优的前 N 个（按 mean metric 排序）
    "overview_max_keys": 18,
    "time_log_scale": False,
    # summary_error_time 图：是否显示每个样本点（NC 默认不显示，只画 mean±CI）
    "summary_show_points": False,
    "summary_ci_z": 1.96,  # 95% CI ~ 1.96 * std/sqrt(n)
    # 额外导出 csv（除 strategy_comparison.csv 之外）
    "export_summary_csv": True,

    # -------------------- 误差统计/可视化配置 --------------------
    # 相对误差定义：|pred-gt|/(|gt|+eps)，其中 eps 由数据尺度自适应（避免 gt≈0 时爆炸）
    "rel_eps_frac_p95": 0.01,        # eps = rel_eps_frac_p95 * percentile(|gt|,95)
    "rel_eps_min": 1e-6,             # eps 下界
    "rel_clip_percent": 500.0,       # relative-error heatmap clip upper (% )
    "save_error_maps": True,         # save error-map visualizations
    "save_3d_surfaces": True,        # save 3D surface visualizations
    "physical_size_xy": (1.0, 1.0),  # XY physical size used in 3D coordinates
    # 3D surface style (aligned with analyze_reachable_shapes-like aesthetics)
    "surface_render_mode": "pred_only",       # "compare" | "pred_only" | "target_only"
    "surface_cmap": "RdBu_r",
    "surface_clip_percentile": 99.5,
    "surface_view": (35.0, 45.0),             # (elev, azim)
    "surface_single_figsize": (4.6, 3.4),
    "surface_compare_figsize": (9.2, 3.4),
    "surface_show_axes": False,
    "surface_show_titles": False,
    "surface_show_suptitle": False,
    "surface_use_xy_deformation": True,        # True: use X+ux,Y+uy; False: use fixed XY grid + Z only
    "surface_transparent": True,
    "surface_add_colorbar": False,
    "surface_mesh_linewidth": 0.0,
    "surface_dpi": 300,
    # Overlay comparison (target vs inverse prediction) on one 3D axes.
    "save_surface_overlay_compare": True,
    "surface_overlay_figsize": (4.8, 3.6),
    "surface_overlay_target_color": "#1f77b4",
    "surface_overlay_pred_color": "#d62728",
    "surface_overlay_target_linestyle": "-",
    "surface_overlay_pred_linestyle": "--",
    "surface_overlay_linewidth": 0.9,
    "surface_overlay_show_legend": True,
    "surface_overlay_show_r2": True,
    # R2 annotation style/position on overlay figure (axes fraction coordinates).
    "surface_overlay_r2_anchor": (0.02, 0.98),
    "surface_overlay_r2_ha": "left",
    "surface_overlay_r2_va": "top",
    "surface_overlay_r2_fontsize": 8.2,
    "surface_overlay_r2_digits": 3,
    "surface_overlay_r2_box_alpha": 0.82,
    "surface_overlay_r2_box_pad": 0.22,
    "surface_overlay_r2_use_unicode": True,  # True: "R²=...", False: "R$^2$=..."
    "surface_overlay_transparent": True,
    "surface_overlay_dpi": 300,
    # If True, lock overlay axes scale to predicted surface (match surface3d.svg amplitude).
    "surface_overlay_lock_scale_to_pred": True,
    # -------------------- 策略对比输出（论文/消融用） --------------------
    # 目的：既然文章中提到多种逆向/优化策略（梯度、离散贪心、GA、tolerance_map 等），
    # demo 也应能输出对比表，验证“这些机制是否真的有效”。
    #
    # compare_strategies=False 时：保持原有逻辑（只跑一套 cfg 里的 refine_strategy）。
    # compare_strategies=True 时：在“主策略”之外，额外跑 strategies 列表并导出对比表。
    "compare_strategies": True,
    # 额外对比策略（建议控制计算预算：topk_candidates/grad_steps/是否启用 GA）
    # 字段：
    # - name: 策略名称（用于文件名与表格）
    # - start: "topk" | "top1" | "anchor_refined"（从哪里开始优化）
    # - use_tolerance_map: 是否启用不确定性图指导（False 表示等权/不引导）
    # - overrides: 覆盖 cfg 的参数（例如 refine_strategy/grad_steps/ga_refine/discrete_refine 等）
    # strategies:
    # - "auto": 自动生成一套“可直接运行”的消融策略（一次运行输出全套对比表）
    # - list[dict]: 手写策略列表（可选）
    # 默认只跑“看得出贡献”的最小策略集（减少无关对比/加速）
    "strategies": [
        # 主表：Init / G-only / D-only / G+D（top1）
        {
            "name": "grad+discrete_top1_no_tol",
            "start": "top1",
            "use_tolerance_map": False,
            "pools": ["single_model"],
            "overrides": {
                "refine_strategy": "grad+discrete",
                "topk_candidates": 1,
                "ga_refine": {"enabled": False},
                "discrete_refine": {"enabled": True},
            },
        },
        {
            "name": "grad_top1_no_tol",
            "start": "top1",
            "use_tolerance_map": False,
            "pools": ["single_model"],
            "overrides": {
                "refine_strategy": "grad",
                "topk_candidates": 1,
                "ga_refine": {"enabled": False},
                "discrete_refine": {"enabled": False},
            },
        },
        {
            "name": "discrete_top1_no_tol",
            "start": "top1",
            "use_tolerance_map": False,
            "pools": ["single_model"],
            "overrides": {
                "refine_strategy": "discrete",
                "topk_candidates": 1,
                "grad_steps": 0,
                "ga_refine": {"enabled": False},
                "discrete_refine": {"enabled": True},
            },
        },
        # 附录：GA-only 与 GA→G+D（top1）
        {
            "name": "ga_only_top1",
            "start": "top1",
            "use_tolerance_map": False,
            "pools": ["single_model"],
            "overrides": {
                "refine_strategy": "ga",
                "topk_candidates": 1,
                "grad_steps": 0,
                "discrete_refine": {"enabled": False},
                "ga_refine": {
                    "enabled": True,
                    "verbose": False,
                    "seed": 0,
                    "population_size": 20,
                    "n_generations": 999999,
                    "max_time_sec": 30.0,
                },
            },
        },
        {
            "name": "ga_then_grad+discrete_top1_no_tol",
            "start": "top1",
            "use_tolerance_map": False,
            "pools": ["single_model"],
            "overrides": {
                "refine_strategy": "ga_then_grad+discrete",
                "topk_candidates": 1,
                "discrete_refine": {"enabled": True},
                "ga_refine": {
                    "enabled": True,
                    "verbose": False,
                    "seed": 0,
                    "population_size": 20,
                    "n_generations": 999999,
                    "max_time_sec": 30.0,
                },
            },
        },
    ],

    # -------------------- 候选池消融（单模型采样 vs 多模型集成采样） --------------------
    # 目的：回答“topK 的收益来自哪里？”——是单个扩散模型多次采样就够了，还是需要多模型共同采样。
    #
    # primary_candidate_pool_mode: 主流程（summary.json / 可视化）使用哪个候选池
    # compare_candidate_pools=True 时：在策略对比表里额外跑其它候选池，并在 strategy_comparison.csv 中区分。
    "primary_candidate_pool_mode": "single_model",  # "ensemble" | "single_model" | "random"
    "compare_candidate_pools": False,
    # 对比的候选池模式列表（建议保持包含 "ensemble"）
    # - "ensemble": 多模型共同采样（diffusion-init, 推荐）
    # - "single_model": 单模型多次采样（diffusion-init）
    # - "random": 随机材料候选池（random-init，对比“生成式初值”的价值）
    # 候选总预算 B=50；单模型与集成都用同一预算（保证公平）
    "candidate_pool_modes": ["single_model"],
    # 单模型模式下使用哪个模型（0-based）
    "candidate_pool_single_model_id": 0,
    # 固定候选总数（公平对比用）。None 表示使用 ensemble 的默认候选数: num_models * num_samples_per_model
    "candidate_pool_total_candidates": 50,
    # 默认不再做 tol/no-tol 的消融（如需可手动改为 True）
    "ablation_include_tolerance_map": False,
}


# ============================================================
# 数据结构
# ============================================================

@dataclass
class SampleTarget:
    """单个样本的目标数据"""
    index: int
    abs_x_16: np.ndarray      # (16, 16)
    abs_y_16: np.ndarray      # (16, 16)
    abs_z_16: np.ndarray      # (16, 16)
    corot_z_16: np.ndarray    # (16, 16)
    rigid_z_16: np.ndarray    # (16, 16) = abs_z - corot_z
    material_gt: Optional[np.ndarray] = None  # (2, 15, 15) 真值材料（可选，None 时跳过 accuracy）


@dataclass
class CandidateResult:
    """单个候选材料的评估结果"""
    material: np.ndarray      # (2, 15, 15)
    err_xy: float             # XY 误差
    err_z: float              # Z 误差（corot_z 空间）
    err_xyz: float            # 综合误差（默认=加权版本，用于排序）
    err_xyz_unscaled: float   # 综合误差（未加权，仅用于对照/解释）
    source: str               # 来源：'ensemble_sample' / 'anchor_refined'


@dataclass
class OptimizationResult:
    """单个样本的优化结果"""
    sample_index: int
    best_material: np.ndarray           # (2, 15, 15)
    pred_xy: np.ndarray                 # (2, 16, 16)
    pred_corot_z: np.ndarray            # (16, 16)
    pred_abs_z: np.ndarray              # (16, 16) = pred_corot_z + rigid_z_gt
    err_xy: float
    err_z_corot: float
    err_z_abs: float
    err_xyz: float
    tolerance_map: np.ndarray           # (2, 15, 15) 不确定性图
    anchor_refined: np.ndarray          # (2, 15, 15) 保守融合的 anchor
    err_xyz_scaled: Optional[float] = None  # 与打分/优化目标一致的加权 err_xyz（便于对照）
    material_accuracy: Optional[float] = None  # 与真值的匹配率（无真值时为 None）


# ============================================================
# 工具函数
# ============================================================

def _safe_mkdir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _safe_strategy_name(name: str) -> str:
    s = str(name).strip().replace(" ", "_")
    out = []
    for ch in s:
        if ch.isalnum() or ch in ("_", "-", "+", "."):
            out.append(ch)
        else:
            out.append("_")
    return "".join(out)[:80] or "strategy"


def _parse_index_selection(spec: object, *, name: str = "indices") -> Optional[List[int]]:
    """
    Parse index selections from:
    - list/tuple/set/ndarray of ints
    - comma separated string: "1,3,8-10,15:18"
    Returns unique indices preserving order.
    """
    if spec is None:
        return None

    vals: List[int] = []

    def _append_one(x: object) -> None:
        vals.append(int(x))

    if isinstance(spec, str):
        text = spec.strip()
        if not text:
            return None
        for tok in text.replace(";", ",").split(","):
            tok = tok.strip()
            if not tok:
                continue
            if "-" in tok or ":" in tok:
                sep = "-" if "-" in tok else ":"
                a_str, b_str = tok.split(sep, 1)
                a = int(a_str.strip())
                b = int(b_str.strip())
                step = 1 if b >= a else -1
                vals.extend(list(range(a, b + step, step)))
            else:
                _append_one(tok)
    elif isinstance(spec, np.ndarray):
        for x in spec.reshape(-1).tolist():
            _append_one(x)
    elif isinstance(spec, (list, tuple, set)):
        for x in spec:
            _append_one(x)
    else:
        raise TypeError(f"{name} must be None/list/tuple/set/ndarray/str, got {type(spec)}")

    uniq: List[int] = []
    seen = set()
    for v in vals:
        iv = int(v)
        if iv not in seen:
            seen.add(iv)
            uniq.append(iv)
    return uniq


def _merge_cfg(base: Dict, overrides: Optional[Dict]) -> Dict:
    """Shallow merge + one-level deep merge for nested dict fields."""
    out = dict(base)
    if not overrides:
        return out
    for k, v in overrides.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out[k])
            merged.update(v)
            out[k] = merged
        else:
            out[k] = v
    return out


def _build_default_ablation_strategies(base_cfg: Dict) -> List[Dict]:
    """
    自动生成默认消融策略列表：你无需改参数，直接运行脚本即可一次产出完整对比表。

    公平性规则（关键）：
    - 当做“grad tol vs no-tol”的严格对照时，必须显式关闭 discrete_refine 与 GA，
      否则即便 refine_strategy="grad"，也可能混入离散后处理/GA，导致消融不可解释。
    """
    topk = int(base_cfg.get("topk_candidates", 5))
    grad_steps = int(base_cfg.get("grad_steps", 100))

    def mk(name: str, start: str, use_tol: bool, overrides: Dict) -> Dict:
        return {
            "name": name,
            "start": start,
            "use_tolerance_map": bool(use_tol),
            "overrides": dict(overrides),
        }

    disable_discrete = {"discrete_refine": {"enabled": False}}
    disable_ga = {"ga_refine": {"enabled": False}}
    enable_discrete = {"discrete_refine": {"enabled": True}}
    enable_ga = {"ga_refine": {"enabled": True}}

    strategies: List[Dict] = []

    # (0) no refinement baselines
    strategies.append(
        mk(
            name="top1_none",
            start="top1",
            use_tol=False,
            overrides={
                "refine_strategy": "none",
                "topk_candidates": 1,
                "grad_steps": 0,
                **disable_discrete,
                **disable_ga,
            },
        )
    )
    strategies.append(
        mk(
            name="topk_none",
            start="topk",
            use_tol=False,
            overrides={
                "refine_strategy": "none",
                "topk_candidates": max(1, topk),
                "grad_steps": 0,
                **disable_discrete,
                **disable_ga,
            },
        )
    )

    include_tol = bool(base_cfg.get("ablation_include_tolerance_map", False))
    tol_pairs = [(False, "no_tol")] + ([(True, "tol")] if include_tol else [])

    # (1) gradient-only (strict tol/no-tol ablation)
    for use_tol, suffix in tol_pairs:
        strategies.append(
            mk(
                name=f"grad_top1_{suffix}",
                start="top1",
                use_tol=use_tol,
                overrides={
                    "refine_strategy": "grad",
                    "topk_candidates": 1,
                    "grad_steps": grad_steps,
                    **disable_discrete,
                    **disable_ga,
                },
            )
        )
        strategies.append(
            mk(
                name=f"grad_topk_{suffix}",
                start="topk",
                use_tol=use_tol,
                overrides={
                    "refine_strategy": "grad",
                    "topk_candidates": max(1, topk),
                    "grad_steps": grad_steps,
                    **disable_discrete,
                    **disable_ga,
                },
            )
        )

    # (2) grad + discrete (compare discrete benefit + tol/no-tol)
    for use_tol, suffix in tol_pairs:
        strategies.append(
            mk(
                name=f"grad+discrete_topk_{suffix}",
                start="topk",
                use_tol=use_tol,
                overrides={
                    "refine_strategy": "grad+discrete",
                    "topk_candidates": max(1, topk),
                    "grad_steps": grad_steps,
                    **enable_discrete,
                    **disable_ga,
                },
            )
        )

    # (3) GA ablation (always include): compare "grad+discrete" vs "grad+discrete+GA"
    ga_suffix = "tol" if include_tol else "no_tol"
    strategies.append(
        mk(
            name=f"grad+discrete+ga_topk_{ga_suffix}",
            start="topk",
            use_tol=bool(include_tol),
            overrides={
                "refine_strategy": "grad+discrete",
                "topk_candidates": max(1, topk),
                "grad_steps": grad_steps,
                **enable_discrete,
                **enable_ga,
            },
        )
    )

    # de-dup by name (keep first)
    seen = set()
    uniq: List[Dict] = []
    for s in strategies:
        n = str(s.get("name", ""))
        if n in seen:
            continue
        seen.add(n)
        uniq.append(s)
    return uniq


def _normalize_candidate_pool_mode(mode: str) -> str:
    m = str(mode).strip().lower()
    if m in {"ensemble", "ens"}:
        return "ensemble"
    if m in {"single_model", "single", "one"}:
        return "single_model"
    if m in {"random", "rand"}:
        return "random"
    raise ValueError(f"candidate pool mode must be 'ensemble' or 'single_model' or 'random', got {mode!r}")


def _build_candidate_pool_specs(cfg: Dict, *, num_models: int) -> List[Dict]:
    """
    Build candidate-pool specs for ablation.

    Each spec contains:
      - mode: "ensemble" | "single_model" | "random"
      - model_id: int | None
      - total_candidates: int
      - num_models: int
    """
    modes = cfg.get("candidate_pool_modes", ["ensemble", "single_model"])
    if not isinstance(modes, list) or len(modes) == 0:
        modes = ["ensemble"]

    n_per_model = int(cfg.get("num_samples_per_model", 1))
    default_total = max(1, int(num_models) * max(1, n_per_model))
    total = cfg.get("candidate_pool_total_candidates", None)
    total_candidates = default_total if total is None else max(1, int(total))

    single_id = int(cfg.get("candidate_pool_single_model_id", 0))

    specs: List[Dict] = []
    for m in modes:
        mode = _normalize_candidate_pool_mode(str(m))
        if mode == "ensemble":
            specs.append(
                {
                    "mode": "ensemble",
                    "model_id": None,
                    "total_candidates": int(total_candidates),
                    "num_models": int(num_models),
                }
            )
        elif mode == "single_model":
            specs.append(
                {
                    "mode": "single_model",
                    "model_id": int(single_id),
                    "total_candidates": int(total_candidates),
                    "num_models": int(num_models),
                }
            )
        else:
            specs.append(
                {
                    "mode": "random",
                    "model_id": None,
                    "total_candidates": int(total_candidates),
                    "num_models": int(num_models),
                }
            )
    return specs


def _candidate_pool_tag(spec: Dict) -> str:
    mode = str(spec.get("mode", "ensemble"))
    total = int(spec.get("total_candidates", 0))
    n_models = int(spec.get("num_models", 0))
    if mode == "ensemble":
        return f"ensemble(M={n_models},K={total})"
    if mode == "random":
        return f"random(K={total})"
    mid = spec.get("model_id", 0)
    return f"single#{int(mid)}(K={total})"


@torch.no_grad()
def _sample_packet_single_model(
    *,
    inverse_ensemble: InverseEnsembleWrapper,
    model_id: int,
    disp: np.ndarray,
    total_candidates: int,
) -> Dict[str, np.ndarray]:
    """
    Sample candidates from ONE inverse model only, repeated total_candidates times.
    Returns a packet compatible with generate_inverse_candidates().
    """
    if len(inverse_ensemble.models) == 0:
        raise RuntimeError("没有可用的逆向模型")
    if model_id < 0 or model_id >= len(inverse_ensemble.models):
        raise ValueError(f"single_model_id 越界: {model_id} (num_models={len(inverse_ensemble.models)})")

    model = inverse_ensemble.models[model_id]
    candidates_prob: List[np.ndarray] = []
    candidates_output: List[np.ndarray] = []

    total_candidates = max(1, int(total_candidates))
    for _ in range(total_candidates):
        pred_prob_16 = model._sample_pred_prob_tensor(disp)  # (1,2,16,16) in [0,1]
        prob_15 = model._decode_output_prob(pred_prob_16)  # (2,15,15) in [0,1], layer {0,1}

        thr = float(getattr(model, "config", {}).get("threshold", 0.5))
        pred_bin_16 = (pred_prob_16 >= thr).float()
        mat_15 = model._decode_output(pred_bin_16)  # (2,15,15), layer1 {0,2}

        candidates_prob.append(prob_15)
        candidates_output.append(mat_15)

    cand_prob = np.stack(candidates_prob, axis=0).astype(np.float32)  # (K,2,15,15)
    cand_out = np.stack(candidates_output, axis=0).astype(np.float32)  # (K,2,15,15) layer1 {0,2}

    return {
        "candidates": cand_out,
        "candidates_prob": cand_prob,
    }


def _summarize_numeric(values: List[float]) -> Dict[str, float]:
    arr = np.asarray([v for v in values if v is not None and np.isfinite(v)], dtype=np.float64)
    if arr.size == 0:
        return {"n": 0}
    return {
        "n": int(arr.size),
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr)),
        "p50": float(np.percentile(arr, 50)),
        "p90": float(np.percentile(arr, 90)),
        "p95": float(np.percentile(arr, 95)),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
    }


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
    Use Kabsch to separate abs_z into corot_z + rigid_z using full abs_xyz displacements.
    Returns:
      corot_z_16, rigid_z_16: both (16,16)
    """
    ax = np.asarray(abs_x_16, dtype=np.float32)
    ay = np.asarray(abs_y_16, dtype=np.float32)
    az = np.asarray(abs_z_16, dtype=np.float32)
    if ax.shape != (16, 16) or ay.shape != (16, 16) or az.shape != (16, 16):
        raise ValueError(f"Kabsch split expects (16,16) fields, got {ax.shape}, {ay.shape}, {az.shape}")

    sx, sy = float(size_xy[0]), float(size_xy[1])
    x = np.linspace(0.0, sx, 16, dtype=np.float32)
    y = np.linspace(0.0, sy, 16, dtype=np.float32)
    Xg, Yg = np.meshgrid(x, y)
    init = np.stack([Xg, Yg, np.zeros_like(Xg)], axis=-1).reshape(-1, 3)

    disp = np.stack([ax, ay, az], axis=-1).reshape(-1, 3)
    deformed = init + disp

    R, t = _kabsch_rigid_transform(init, deformed)
    rigid_pos = init @ R.T + t
    rigid_disp = rigid_pos - init
    corot_disp = disp - rigid_disp

    rigid_z = rigid_disp.reshape(16, 16, 3)[..., 2].astype(np.float32)
    corot_z = corot_disp.reshape(16, 16, 3)[..., 2].astype(np.float32)
    return corot_z, rigid_z

def _normalize_field_to_N16(field: np.ndarray, n_samples: int) -> np.ndarray:
    """将各种位移数据统一成 (N, 16, 16) 格式"""
    arr = np.asarray(field)

    # 处理 4D -> 3D
    if arr.ndim == 4:
        arr = np.squeeze(arr)

    if arr.ndim == 2:
        arr = arr[:, :, None]

    if arr.ndim != 3:
        raise ValueError(f"期望 2D/3D/4D 数组，实际 {arr.ndim}D, shape={field.shape}")

    H, W = arr.shape[0], arr.shape[1]

    # 判断样本维度并统一为 (H, W, N)
    if arr.shape[-1] == n_samples:
        pass
    elif arr.shape[0] == n_samples:
        arr = np.transpose(arr, (1, 2, 0))
        H, W = arr.shape[0], arr.shape[1]
    else:
        raise ValueError(f"无法识别样本维度: shape={arr.shape}, n_samples={n_samples}")

    # 下采样
    if (H, W) == (61, 61):
        arr = downsample_61_to_16(arr)
    elif (H, W) != (16, 16):
        raise ValueError(f"不支持的尺寸: ({H}, {W})")

    # (H, W, N) -> (N, H, W)
    return np.transpose(arr, (2, 0, 1)).astype(np.float32)


def _normalize_materials(inBinary: np.ndarray) -> np.ndarray:
    """将 inBinary 统一成 (N, 2, 15, 15) 形状"""
    arr = np.asarray(inBinary)
    if arr.ndim == 4 and arr.shape[2] == 2:
        materials = np.transpose(arr, (3, 2, 0, 1))
    elif arr.ndim == 4 and arr.shape[1] == 2:
        materials = arr
    else:
        raise ValueError(f"无法识别的材料形状: {arr.shape}")
    return materials.astype(np.float32)


def compute_l2_norm_error(pred: np.ndarray, target: np.ndarray) -> float:
    """计算 L2 归一化误差"""
    diff = pred.astype(np.float32) - target.astype(np.float32)
    return float(np.linalg.norm(diff) / (np.linalg.norm(target) + 1e-8))


def compute_l2_norm_error_details(pred: np.ndarray, target: np.ndarray) -> Dict[str, float]:
    """
    返回归一化 L2 误差的分子/分母细节，便于解释 err_xyz 与 err_xy/err_z 的关系。
    err = ||pred-target||_2 / (||target||_2 + eps)
    """
    diff = pred.astype(np.float32) - target.astype(np.float32)
    num = float(np.linalg.norm(diff))
    den = float(np.linalg.norm(target.astype(np.float32)) + 1e-8)
    return {"err": float(num / den), "num": num, "den": den}


def get_error_metric_definitions(w_xy: float, w_z: float) -> Dict[str, str]:
    """
    返回本脚本使用的误差定义（字符串），用于日志与 summary.json，避免“err_xyz 为何不等于 err_xy+err_z”的困惑。
    """
    return {
        "base": "err = ||pred - target||_2 / (||target||_2 + 1e-8)  （对展平后的张量做 L2 范数）",
        "err_xy": "pred/target 形状为 (2,16,16)，直接按上式计算（XY 两通道一起归一化）",
        "err_z": "pred/target 形状为 (16,16)，在 corot_z 空间按上式计算（单通道归一化）",
        "err_xyz_scaled": (
            f"将 XY 与 abs_z 拼为 (3,16,16) 后计算，但先做通道权重缩放："
            f"[w_xy*ux, w_xy*uy, w_z*uz_abs]，其中 w_xy={w_xy}, w_z={w_z}"
        ),
        "objective_err_scaled": (
            f"优化目标的加权误差，与 err_xyz_scaled 一致："
            f"[w_xy*ux, w_xy*uy, w_z*uz_abs]，其中 w_xy={w_xy}, w_z={w_z}"
        ),
        "note": (
            "注意：err_xy、err_z、err_xyz 的分母不同（分别用各自 target 的 L2 范数归一化），"
            "且 err_xyz 的 z 分量使用 abs_z、err_z 使用 corot_z；优化目标与 err_xyz_scaled 一致。"
        ),
    }


def compute_regression_metrics(pred: np.ndarray, target: np.ndarray) -> Dict[str, float]:
    """计算 RMSE/MAE/R2（展平后全局统计）"""
    p = np.asarray(pred, dtype=np.float32).ravel()
    t = np.asarray(target, dtype=np.float32).ravel()
    diff = p - t
    rmse = float(np.sqrt(np.mean(diff ** 2)))
    mae = float(np.mean(np.abs(diff)))

    # R2 = 1 - SS_res / SS_tot
    ss_res = float(np.sum(diff ** 2))
    t_mean = float(np.mean(t))
    ss_tot = float(np.sum((t - t_mean) ** 2))
    r2 = float(1.0 - ss_res / (ss_tot + 1e-12))

    return {"rmse": rmse, "mae": mae, "r2": r2}


def compute_relative_error_map(
    pred: np.ndarray,
    target: np.ndarray,
    eps: float,
) -> np.ndarray:
    """计算相对误差百分比图：100*|pred-gt|/(|gt|+eps)"""
    p = np.asarray(pred, dtype=np.float32)
    t = np.asarray(target, dtype=np.float32)
    rel = np.abs(p - t) / (np.abs(t) + float(eps))
    return (rel * 100.0).astype(np.float32)


def compute_rel_eps_from_target(target: np.ndarray, cfg: Dict) -> float:
    """根据目标幅值自适应计算相对误差 eps（避免 gt≈0 时爆炸）"""
    t = np.asarray(target, dtype=np.float32)
    p95 = float(np.percentile(np.abs(t), 95))
    eps = float(cfg.get("rel_eps_frac_p95", 0.01)) * p95
    eps = max(float(cfg.get("rel_eps_min", 1e-6)), eps)
    return eps


def _maybe_to_2ch_16x16(xy: np.ndarray) -> np.ndarray:
    """确保 XY 输出为 (2,16,16)"""
    arr = np.asarray(xy, dtype=np.float32)
    if arr.ndim == 2:
        return np.stack([arr, np.zeros_like(arr)], axis=0)
    if arr.ndim == 3 and arr.shape[0] == 2:
        return arr
    raise ValueError(f"期望 (2,16,16)，实际 shape={arr.shape}")


def _maybe_to_16x16(z: np.ndarray) -> np.ndarray:
    """确保 Z 输出为 (16,16)"""
    arr = np.asarray(z, dtype=np.float32)
    if arr.ndim == 3:
        arr = arr[0]
    if arr.shape != (16, 16):
        raise ValueError(f"期望 (16,16)，实际 shape={arr.shape}")
    return arr


def enforce_diagonal_2point_bc_xy_16(xy_2hw: np.ndarray) -> np.ndarray:
    """
    对 XY 位移 (2,16,16) 施加 diagonal_2point 边界条件（硬投影）。
    - 点(0,0): ux=uy=0
    - 点(15,15): ux=uy（取平均）
    """
    xy = np.asarray(xy_2hw, dtype=np.float32)
    if xy.shape != (2, 16, 16):
        raise ValueError(f"XY BC 期望 (2,16,16)，实际 shape={xy.shape}")
    out = xy.copy()
    out[:, 0, 0] = 0.0
    m = 0.5 * (out[0, 15, 15] + out[1, 15, 15])
    out[0, 15, 15] = m
    out[1, 15, 15] = m
    return out


def enforce_diagonal_2point_bc_abs_z_16(z_hw: np.ndarray) -> np.ndarray:
    """
    对 abs_z (16,16) 施加 diagonal_2point 边界条件（硬投影）。
    - 点(0,0): uz=0
    - 点(15,15): uz=0
    - 点(0,15) 与 点(15,0): uz 相等（取平均）
    """
    z = np.asarray(z_hw, dtype=np.float32)
    if z.shape != (16, 16):
        raise ValueError(f"Z BC 期望 (16,16)，实际 shape={z.shape}")
    out = z.copy()
    out[0, 0] = 0.0
    out[15, 15] = 0.0
    m = 0.5 * (out[0, 15] + out[15, 0])
    out[0, 15] = m
    out[15, 0] = m
    return out


def _apply_forward_xy_bc(xy_2hw: np.ndarray, cfg: Dict) -> np.ndarray:
    if not bool(cfg.get("forward_xy_enforce_bc", False)):
        return np.asarray(xy_2hw, dtype=np.float32)
    bc_type = str(cfg.get("forward_xy_bc_type", "diagonal_2point")).strip().lower()
    if bc_type != "diagonal_2point":
        return np.asarray(xy_2hw, dtype=np.float32)
    return enforce_diagonal_2point_bc_xy_16(np.asarray(xy_2hw, dtype=np.float32))


def _recompose_abs_z_pred(z_pred_corot_hw: np.ndarray, rigid_z_hw: np.ndarray, cfg: Dict) -> np.ndarray:
    zc = np.asarray(z_pred_corot_hw, dtype=np.float32)
    rz = np.asarray(rigid_z_hw, dtype=np.float32)
    if zc.shape != (16, 16) or rz.shape != (16, 16):
        raise ValueError(f"recompose_abs_z 期望 (16,16)+(16,16)，实际 {zc.shape}+{rz.shape}")
    abs_z = (zc + rz).astype(np.float32)
    if not bool(cfg.get("forward_abs_z_enforce_bc", False)):
        return abs_z
    bc_type = str(cfg.get("forward_z_bc_type", "diagonal_2point")).strip().lower()
    if bc_type != "diagonal_2point":
        return abs_z
    return enforce_diagonal_2point_bc_abs_z_16(abs_z)

# ============================================================
# 保守融合（复用 ensemble_robust_predict_16x16.py 的思想）
# ============================================================

def conservative_fusion_from_candidates(
    candidates: np.ndarray,  # (K, 2, 15, 15) in [0,1] 概率图（也兼容 binary {0,1}）
    t_low: float = 0.35,
    t_high: float = 0.65,
    k_uncertain_ratio: float = 0.5,
    margin: int = 1,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict[str, np.ndarray]]:
    """
    从候选材料中进行保守融合，生成 anchor_refined 和 tolerance_map

    复用 ensemble_robust_predict_16x16.py 中 conservative_fusion 的核心思想：
    - mean_prob >= 0.5 -> base prediction
    - 只有当"不确定模型足够多"且"另一边票数占优"时才翻转

    Args:
        candidates: (K, 2, 15, 15) 候选材料概率图，layer 编码为 {0,1} 的连续值
            - 若传入二值 {0,1}，则 uncertain 会趋近 0，flip/vote 基本不会触发

    Returns:
        anchor_refined: (2, 15, 15) 保守融合结果，layer1 已转为 {0,2}
        tolerance_map: (2, 15, 15) 归一化不确定性 [0,1]
        mean_prob: (2, 15, 15) 平均概率
        debug: 额外调试信息（flip/base/var 等），用于论文可视化
    """
    K, C, H, W = candidates.shape
    if C != 2 or (H, W) != (15, 15):
        raise ValueError(f"期望 (K, 2, 15, 15)，实际 {candidates.shape}")

    # 计算每个像素的平均概率
    mean_prob = candidates.mean(axis=0)  # (2, 15, 15)
    var_prob = candidates.var(axis=0)    # (2, 15, 15)

    # base prediction: 简单阈值
    base = (mean_prob >= 0.5).astype(np.float32)

    # 计算置信度投票
    conf_pos = (candidates >= t_high).sum(axis=0)  # (2, 15, 15) 置信为 1 的模型数
    conf_neg = (candidates <= t_low).sum(axis=0)   # (2, 15, 15) 置信为 0 的模型数
    uncertain = (K - conf_pos - conf_neg).astype(np.int32)

    k_uncertain = int(math.ceil(K * k_uncertain_ratio))

    # 保守翻转规则
    flip = np.zeros((2, 15, 15), dtype=bool)
    # base==1 但负面票数占优
    cond1 = (base == 1.0) & (uncertain >= k_uncertain) & (conf_neg >= (conf_pos + margin))
    # base==0 但正面票数占优
    cond2 = (base == 0.0) & (uncertain >= k_uncertain) & (conf_pos >= (conf_neg + margin))
    flip = cond1 | cond2

    refined = base.copy()
    refined[flip] = 1.0 - refined[flip]

    # 转换 layer1: {0,1} -> {0,2}
    anchor_base = base.copy()
    anchor_base[1] = anchor_base[1] * 2.0
    anchor_refined = refined.copy()
    anchor_refined[1] = anchor_refined[1] * 2.0

    # 归一化不确定性（二值变量最大方差 0.25）
    tolerance_map = np.clip(var_prob / 0.25, 0.0, 1.0)

    debug = {
        "anchor_base": anchor_base.astype(np.float32),
        "flip_mask": flip.astype(np.uint8),
        "mean_prob": mean_prob.astype(np.float32),
        "var_prob": var_prob.astype(np.float32),
        "conf_pos": conf_pos.astype(np.int32),
        "conf_neg": conf_neg.astype(np.int32),
        "uncertain": uncertain.astype(np.int32),
        "t_low": np.asarray([float(t_low)], dtype=np.float32),
        "t_high": np.asarray([float(t_high)], dtype=np.float32),
        "k_uncertain": np.asarray([int(k_uncertain)], dtype=np.int32),
        "margin": np.asarray([int(margin)], dtype=np.int32),
    }

    return (
        anchor_refined.astype(np.float32),
        tolerance_map.astype(np.float32),
        mean_prob.astype(np.float32),
        debug,
    )


# ============================================================
# XYZ 联合前向模型（用于梯度优化）
# ============================================================

class _XYZConcatModel(nn.Module):
    """将 XY 和 Z 模型输出拼接"""
    def __init__(
        self,
        xy_model: nn.Module,
        z_model: nn.Module,
        *,
        enforce_xy_bc: bool = False,
        xy_bc_type: str = "diagonal_2point",
    ) -> None:
        super().__init__()
        self.xy_model = xy_model
        self.z_model = z_model
        self.enforce_xy_bc = bool(enforce_xy_bc)
        self.xy_bc_type = str(xy_bc_type)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y_xy = self.xy_model(x)  # (B, 2, H, W)
        y_z = self.z_model(x)    # (B, 1, H, W)
        if self.enforce_xy_bc and str(self.xy_bc_type).strip().lower() == "diagonal_2point":
            if y_xy.ndim == 4 and y_xy.shape[1] >= 2 and y_xy.shape[-2:] == (16, 16):
                y_xy = y_xy.clone()
                y_xy[:, :2, 0, 0] = 0.0
                m = 0.5 * (y_xy[:, 0, 15, 15] + y_xy[:, 1, 15, 15])
                y_xy[:, 0, 15, 15] = m
                y_xy[:, 1, 15, 15] = m
        return torch.cat([y_xy, y_z], dim=1)  # (B, 3, H, W)


class XYZForwardWrapper:
    """XYZ 联合前向模型封装，用于梯度优化"""

    def __init__(
        self,
        xy_fw: ForwardModelWrapper,
        z_fw: ForwardModelWrapper,
        w_xy: float = 1.0,
        w_z: float = 1.0,
        *,
        enforce_xy_bc: bool = False,
        xy_bc_type: str = "diagonal_2point",
    ) -> None:
        self.device = xy_fw.device
        self.DISP_GRID = xy_fw.DISP_GRID
        self.use_deformed_coords = bool(getattr(xy_fw, "use_deformed_coords", False))
        if self.use_deformed_coords and hasattr(xy_fw, "initial_coords"):
            self.initial_coords = xy_fw.initial_coords

        self._w_xy = float(w_xy)
        self._w_z = float(w_z)
        self._xy_fw = xy_fw
        self._z_fw = z_fw
        self._enforce_xy_bc = bool(enforce_xy_bc)
        self._xy_bc_type = str(xy_bc_type)

        # 组合模型
        self.model = _XYZConcatModel(
            xy_fw.model,
            z_fw.model,
            enforce_xy_bc=self._enforce_xy_bc,
            xy_bc_type=self._xy_bc_type,
        ).to(self.device).eval()

        # 组合归一化参数（应用权重）
        self.disp_mean = torch.cat([
            xy_fw.disp_mean * self._w_xy,
            z_fw.disp_mean * self._w_z
        ], dim=1)
        self.disp_std = torch.cat([
            xy_fw.disp_std * self._w_xy,
            z_fw.disp_std * self._w_z
        ], dim=1)

    def predict(self, material: np.ndarray, denormalize: bool = None) -> np.ndarray:
        """预测并返回加权后的 (3, 16, 16) 位移"""
        xy = np.asarray(self._xy_fw.predict(material, denormalize=denormalize), dtype=np.float32)
        if self._enforce_xy_bc and str(self._xy_bc_type).strip().lower() == "diagonal_2point":
            xy = enforce_diagonal_2point_bc_xy_16(_maybe_to_2ch_16x16(xy))
        z = np.asarray(self._z_fw.predict(material, denormalize=denormalize), dtype=np.float32)
        if z.ndim == 2:
            z = z[None, ...]
        return np.concatenate([xy * self._w_xy, z * self._w_z], axis=0)


class _XYZAbsZOffsetModel(torch.nn.Module):
    """在归一化输出上对 z 通道加 offset（用于 abs_z 目标）"""

    def __init__(self, base_model: torch.nn.Module, z_offset_norm: torch.Tensor) -> None:
        super().__init__()
        self.base_model = base_model
        self.register_buffer("z_offset_norm", z_offset_norm)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        y = self.base_model(x)
        if y.ndim != 4 or y.shape[1] < 3:
            return y
        z_off = self.z_offset_norm
        if z_off.shape[-2:] != y.shape[-2:]:
            z_off = F.interpolate(z_off, size=y.shape[-2:], mode="bilinear", align_corners=False)
        y = y.clone()
        y[:, 2:3, :, :] = y[:, 2:3, :, :] + z_off
        return y


class XYZAbsZObjectiveWrapper:
    """将 corot_z 前向输出转换为 abs_z 输出（用于优化目标）"""

    def __init__(self, base: XYZForwardWrapper, rigid_z_16: np.ndarray) -> None:
        self._base = base
        self.device = base.device
        self.DISP_GRID = base.DISP_GRID
        self.use_deformed_coords = bool(getattr(base, "use_deformed_coords", False))
        if self.use_deformed_coords and hasattr(base, "initial_coords"):
            self.initial_coords = base.initial_coords

        self.disp_mean = base.disp_mean
        self.disp_std = base.disp_std
        self._w_z = float(getattr(base, "_w_z", 1.0))
        self._rigid_z = np.asarray(rigid_z_16, dtype=np.float32)

        std_z = float(self.disp_std[0, 2, 0, 0])
        z_offset_norm = (self._rigid_z * self._w_z) / float(max(1e-12, std_z))
        z_offset_norm_t = torch.from_numpy(z_offset_norm[None, None, ...]).to(self.device)
        self.model = _XYZAbsZOffsetModel(base.model, z_offset_norm_t).to(self.device).eval()

    def predict(self, material: np.ndarray, denormalize: bool = None) -> np.ndarray:
        pred = np.asarray(self._base.predict(material, denormalize=denormalize), dtype=np.float32)
        if pred.ndim == 2:
            pred = pred[None, ...]
        if pred.shape[0] >= 3:
            pred[2] = pred[2] + self._rigid_z * self._w_z
        return pred


# ============================================================
# 主流程函数
# ============================================================

def _build_inverse_input_from_keys(
    data: Dict,
    displacement_keys: List[str],
    indices: np.ndarray,
) -> Tuple[np.ndarray, Dict[str, np.ndarray]]:
    """
    根据 inverse_displacement_keys 从数据中提取多通道逆向输入

    Args:
        data: NPZ 数据字典
        displacement_keys: 要提取的键列表（按通道顺序），例如 ["disp_abs_z", "disp_corot_x", "disp_corot_y"]
        indices: 需要提取的样本索引（全局 index）

    Returns:
        inverse_input: (N_sel, C, 16, 16) 逆向模型输入，C=len(displacement_keys)
        raw_channels: 字典，存储每个通道的原始 (N_sel, 16, 16) 数据（用于验证）
    """
    available_keys = list(data.keys())
    channels = []
    raw_channels = {}
    indices = np.asarray(indices, dtype=np.int64)
    if indices.ndim != 1:
        raise ValueError(f"[InverseInput] indices 期望为 1D，实际 shape={indices.shape}")

    def _to_N16(field: np.ndarray, key_name: str) -> np.ndarray:
        arr = np.asarray(field, dtype=np.float32)
        if arr.ndim == 4:
            arr = np.squeeze(arr)
        if arr.ndim == 2:
            arr = arr[:, :, None]
        if arr.ndim != 3:
            raise ValueError(f"[InverseInput] '{key_name}' 期望 2D/3D/4D，实际 {arr.ndim}D，shape={arr.shape}")

        # 识别样本维度（尽量不依赖 n_samples）
        if arr.shape[0] in (61, 16) and arr.shape[1] in (61, 16):
            # (H, W, N)
            arr_hwn = arr
            arr_nhw = np.transpose(arr_hwn, (2, 0, 1))
        elif arr.shape[1] in (61, 16) and arr.shape[2] in (61, 16):
            # (N, H, W)
            arr_nhw = arr
        else:
            raise ValueError(f"[InverseInput] '{key_name}' 无法识别样本维度: shape={arr.shape}")

        H, W = int(arr_nhw.shape[1]), int(arr_nhw.shape[2])
        if (H, W) == (61, 61):
            arr_nhw = downsample_61_to_16(arr_nhw)
        elif (H, W) != (16, 16):
            raise ValueError(f"[InverseInput] '{key_name}' 不支持的尺寸: ({H}, {W})")

        if int(indices.max()) >= arr_nhw.shape[0]:
            raise ValueError(
                f"[InverseInput] '{key_name}' indices 超界: max={int(indices.max())}, N={arr_nhw.shape[0]}"
            )
        return arr_nhw[indices].astype(np.float32)

    def _resolve_key(k: str) -> str:
        if k in data:
            return k
        if k.endswith("_16x16"):
            k0 = k[:-6]
            if k0 in data:
                return k0
        k1 = f"{k}_16x16"
        if k1 in data:
            return k1
        raise ValueError(f"[InverseInput] 找不到键 '{k}'（也未找到 '{k1}'），可用键: {available_keys}")

    for key in displacement_keys:
        resolved = _resolve_key(str(key))
        field_sel = _to_N16(data[resolved], resolved)
        channels.append(field_sel)
        raw_channels[resolved] = field_sel

    # 沿通道轴堆叠: (N, C, 16, 16)
    inverse_input = np.stack(channels, axis=1)

    return inverse_input.astype(np.float32), raw_channels


def load_all_targets(config: Dict) -> Tuple[List[SampleTarget], np.ndarray, Dict]:
    """
    步骤 1: 加载目标数据

    返回选定样本的 abs_x, abs_y, abs_z, corot_z, rigid_z, material_gt 以及原始 NPZ 数据
    """
    print("=" * 70)
    print("[1] 加载目标数据")
    print("=" * 70)

    data_path = Path(config["dataset_npz_path"])
    print(f"  数据路径: {data_path}")

    data = np.load(str(data_path), allow_pickle=True)
    keys = list(data.keys())
    print(f"  可用键: {keys}")

    # 自动检测键名
    def find_key(candidates):
        for k in candidates:
            if k in keys:
                return k
        return None

    abs_x_key = find_key(config.get("abs_x_keys", ["disp_abs_x", "disp_abs_x_16x16"]))
    abs_y_key = find_key(config.get("abs_y_keys", ["disp_abs_y", "disp_abs_y_16x16"]))
    abs_z_key = find_key(config.get("abs_z_keys", ["disp_abs_z", "disp_abs_z_16x16"]))
    corot_z_key = find_key(config.get("corot_z_keys", ["disp_corot_z", "disp_corot_z_16x16"]))
    rigid_z_key = find_key(config.get("rigid_z_keys", ["disp_rigid_z", "disp_rigid_z_16x16"]))
    material_key = find_key(config.get("material_keys", ["inBinary", "materials"]))

    if not all([abs_x_key, abs_y_key, abs_z_key]):
        raise ValueError(f"缺少必要的位移数据键(abs_x/abs_y/abs_z)，可用: {keys}")

    # 从位移确定样本数 N
    abs_x_raw = np.asarray(data[abs_x_key])
    if abs_x_raw.ndim == 4:
        abs_x_raw = np.squeeze(abs_x_raw)
    N = abs_x_raw.shape[-1] if abs_x_raw.shape[0] in (61, 16) else abs_x_raw.shape[0]
    print(f"  总样本数: {N}")

    # 加载材料（可选）
    materials = None
    if material_key:
        materials = _normalize_materials(data[material_key])
        print(f"  材料形状: {materials.shape}")
    else:
        print(f"  [注意] 无真值材料，跳过 accuracy 计算")

    # 加载位移（abs）
    abs_x_all = _normalize_field_to_N16(data[abs_x_key], N)
    abs_y_all = _normalize_field_to_N16(data[abs_y_key], N)
    abs_z_all = _normalize_field_to_N16(data[abs_z_key], N)

    src_mode = str(config.get("corot_rigid_source", "auto")).strip().lower()

    def _kabsch_corot_rigid_from_abs_xyz(
        ax: np.ndarray, ay: np.ndarray, az: np.ndarray, size_xy: Tuple[float, float]
    ) -> Tuple[np.ndarray, np.ndarray]:
        # ax/ay/az: (N,16,16)
        sx, sy = float(size_xy[0]), float(size_xy[1])
        x = np.linspace(0.0, sx, 16, dtype=np.float32)
        y = np.linspace(0.0, sy, 16, dtype=np.float32)
        Xg, Yg = np.meshgrid(x, y)
        init = np.stack([Xg, Yg, np.zeros_like(Xg)], axis=-1).reshape(-1, 3)  # (256,3)

        corot = np.zeros_like(az, dtype=np.float32)
        rigid = np.zeros_like(az, dtype=np.float32)
        for i in range(ax.shape[0]):
            disp = np.stack([ax[i], ay[i], az[i]], axis=-1).reshape(-1, 3).astype(np.float32)
            deformed = init + disp
            R, t = _kabsch_rigid_transform(init, deformed)
            rigid_pos = init @ R.T + t
            rigid_disp = rigid_pos - init
            corot_disp = disp - rigid_disp
            rigid[i] = rigid_disp.reshape(16, 16, 3)[..., 2].astype(np.float32)
            corot[i] = corot_disp.reshape(16, 16, 3)[..., 2].astype(np.float32)
        return corot, rigid

    if src_mode == "from_abs_kabsch":
        size_xy = tuple(config.get("physical_size_xy", (1.0, 1.0)))
        corot_z_all, rigid_z_all = _kabsch_corot_rigid_from_abs_xyz(abs_x_all, abs_y_all, abs_z_all, size_xy=size_xy)
        corot_z_key = None
        rigid_z_key = None
    elif src_mode == "from_dataset":
        if corot_z_key is None:
            raise ValueError(f"corot_rigid_source='from_dataset' 但未找到 corot_z_keys={config.get('corot_z_keys')}")
        corot_z_all = _normalize_field_to_N16(data[corot_z_key], N)
        if rigid_z_key is not None:
            rigid_z_all = _normalize_field_to_N16(data[rigid_z_key], N)
        else:
            rigid_z_all = abs_z_all - corot_z_all
    else:
        # auto: prefer dataset corot_z (if exists), else compute from abs_xyz
        if corot_z_key is not None:
            corot_z_all = _normalize_field_to_N16(data[corot_z_key], N)
            if rigid_z_key is not None:
                rigid_z_all = _normalize_field_to_N16(data[rigid_z_key], N)
            else:
                rigid_z_all = abs_z_all - corot_z_all
        else:
            size_xy = tuple(config.get("physical_size_xy", (1.0, 1.0)))
            corot_z_all, rigid_z_all = _kabsch_corot_rigid_from_abs_xyz(abs_x_all, abs_y_all, abs_z_all, size_xy=size_xy)


    print(f"  abs_x 形状: {abs_x_all.shape}, 范围: [{abs_x_all.min():.4f}, {abs_x_all.max():.4f}]")
    print(f"  abs_y 形状: {abs_y_all.shape}, 范围: [{abs_y_all.min():.4f}, {abs_y_all.max():.4f}]")
    print(f"  abs_z 形状: {abs_z_all.shape}, 范围: [{abs_z_all.min():.4f}, {abs_z_all.max():.4f}]")
    print(f"  corot_z 形状: {corot_z_all.shape}, 范围: [{corot_z_all.min():.4f}, {corot_z_all.max():.4f}]")
    print(f"  rigid_z 形状: {rigid_z_all.shape}, 范围: [{rigid_z_all.min():.4f}, {rigid_z_all.max():.4f}]")

    # 选择样本
    eval_indices = _parse_index_selection(config.get("eval_indices"), name="eval_indices")
    eval_npz_ids = _parse_index_selection(config.get("eval_npz_ids"), name="eval_npz_ids")
    if (eval_indices is not None) and (eval_npz_ids is not None):
        raise ValueError("eval_indices and eval_npz_ids cannot be set at the same time.")

    if eval_indices is not None:
        indices = np.asarray(eval_indices, dtype=int)
        select_mode = "eval_indices"
    elif eval_npz_ids is not None:
        if "indices" not in keys:
            raise ValueError("eval_npz_ids is set, but dataset does not contain key 'indices'.")
        raw_ids = np.asarray(data["indices"]).reshape(-1)
        if raw_ids.size < N:
            raise ValueError(f"dataset['indices'] size={raw_ids.size} is smaller than N={N}.")
        id_to_local: Dict[int, List[int]] = {}
        for local_i, raw_id in enumerate(raw_ids[:N].tolist()):
            id_to_local.setdefault(int(raw_id), []).append(int(local_i))

        local_indices: List[int] = []
        missing_ids: List[int] = []
        for rid in eval_npz_ids:
            hits = id_to_local.get(int(rid), [])
            if len(hits) == 0:
                missing_ids.append(int(rid))
                continue
            local_indices.extend(hits)

        if missing_ids:
            print(f"  [警告] 以下 eval_npz_ids 未找到: {missing_ids}")
        if len(local_indices) == 0:
            raise ValueError("No valid samples matched eval_npz_ids.")
        indices = np.asarray(local_indices, dtype=int)
        select_mode = "eval_npz_ids"
    else:
        np.random.seed(config["random_seed"])
        n_samples = min(config["n_samples"], N)
        indices = np.random.choice(N, n_samples, replace=False)
        select_mode = f"random(n_samples={n_samples}, seed={int(config['random_seed'])})"

    # unique + range check
    uniq_indices: List[int] = []
    seen = set()
    for v in np.asarray(indices).reshape(-1).tolist():
        iv = int(v)
        if iv not in seen:
            seen.add(iv)
            uniq_indices.append(iv)
    indices = np.asarray(uniq_indices, dtype=int)

    bad = indices[(indices < 0) | (indices >= N)]
    if bad.size > 0:
        raise ValueError(f"Selected indices out of range [0, {N-1}]: {bad.tolist()}")

    print(f"  选样模式: {select_mode}")
    print(f"  选取样本索引({len(indices)}): {indices.tolist()}")

    # 构建样本列表
    targets: List[SampleTarget] = []
    for idx in indices:
        target = SampleTarget(
            index=int(idx),
            abs_x_16=abs_x_all[idx],
            abs_y_16=abs_y_all[idx],
            abs_z_16=abs_z_all[idx],
            corot_z_16=corot_z_all[idx],
            rigid_z_16=rigid_z_all[idx],
            material_gt=materials[idx] if materials is not None else None,
        )
        targets.append(target)

    return targets, indices, data


def generate_inverse_candidates(
    target: SampleTarget,
    inverse_ensemble: InverseEnsembleWrapper,
    config: Dict,
    inverse_input: Optional[np.ndarray] = None,  # (C, 16, 16) 逆向模型输入
    *,
    candidate_pool_mode: str = "ensemble",
    candidate_pool_model_id: Optional[int] = None,
    candidate_pool_total_candidates: Optional[int] = None,
    candidate_pool_seed: Optional[int] = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, Dict[str, np.ndarray]]:
    """
    步骤 2: 使用 Inverse Ensemble 生成候选材料

    根据 inverse_displacement_keys 从 inverse_input 中提取对应通道，调用 sample_packet 生成候选

    返回:
        candidates: (K, 2, 15, 15) 候选材料，layer1 为 {0,2}
        anchor_refined: (2, 15, 15) 保守融合结果
        tolerance_map: (2, 15, 15) 不确定性图
        candidates_binary: (K, 2, 15, 15) 候选材料，layer 为 {0,1} 形式
        meta: 额外信息（flip/base/var 以及 candidate->(model_id,sample_id) 映射）
    """
    # 如果没有提供逆向输入，使用默认的 XY 目标位移 (2, 16, 16)
    if inverse_input is None:
        disp_inv_target = np.stack([target.abs_x_16, target.abs_y_16], axis=0).astype(np.float32)
        input_mode = "default_xy"
    else:
        # 使用配置指定的通道组成逆向输入
        disp_inv_target = inverse_input.astype(np.float32)
        input_mode = f"{inverse_input.shape[0]}ch"

    # 候选池：ensemble vs single_model
    pool_mode = _normalize_candidate_pool_mode(candidate_pool_mode)
    n_models = int(len(inverse_ensemble.models))
    n_per_model_call: Optional[int] = None

    if pool_mode == "random":
        # 随机候选池：与 diffusion 候选池做“同预算”对比（diffusion-init vs random-init）
        desired = candidate_pool_total_candidates
        if desired is None:
            desired = max(1, n_models) * max(1, int(config.get("num_samples_per_model", 1)))
        K = max(1, int(desired))

        seed = int(candidate_pool_seed) if candidate_pool_seed is not None else int(config.get("random_seed", 0))
        rng = np.random.RandomState(seed)

        # Layer0: {0,1}, Layer1: {0,2}（保持与 forward / optimizer 的编码一致）
        cand_bin = rng.randint(0, 2, size=(K, 2, 15, 15)).astype(np.float32)  # {0,1}
        cand_out = cand_bin.copy()
        cand_out[:, 1, :, :] = cand_out[:, 1, :, :] * 2.0  # {0,2}

        packet = {
            "candidates": cand_out.astype(np.float32),
            "candidates_prob": cand_bin.astype(np.float32),  # {0,1} in [0,1]
        }

    elif pool_mode == "ensemble":
        # 如果要求固定 total_candidates，调整每模型采样次数后再截断到 total_candidates
        n_models_safe = max(1, n_models)
        n_per_model = int(config.get("num_samples_per_model", 1))
        if candidate_pool_total_candidates is not None:
            desired = max(1, int(candidate_pool_total_candidates))
            n_per_model = max(1, int(math.ceil(desired / n_models_safe)))
        n_per_model_call = int(n_per_model)

        packet = inverse_ensemble.sample_packet(
            disp=disp_inv_target,
            num_samples_per_model=int(n_per_model_call),
        )
    else:
        # 单模型多次采样：固定总候选数，与 ensemble 模式的候选预算对齐
        if candidate_pool_model_id is None:
            candidate_pool_model_id = int(config.get("candidate_pool_single_model_id", 0))
        desired = candidate_pool_total_candidates
        if desired is None:
            desired = max(1, len(inverse_ensemble.models)) * max(1, int(config.get("num_samples_per_model", 1)))
        packet = _sample_packet_single_model(
            inverse_ensemble=inverse_ensemble,
            model_id=int(candidate_pool_model_id),
            disp=disp_inv_target,
            total_candidates=int(desired),
        )

    candidates = packet["candidates"]  # (K, 2, 15, 15), layer1 为 {0,2}
    K = int(candidates.shape[0])

    # 概率候选（用于保守融合 / 不确定性翻转）
    # 期望 candidates_prob 为 (K,2,15,15) 且位于 [0,1]，layer 为 {0,1} 连续值
    if "candidates_prob" in packet and packet["candidates_prob"] is not None:
        candidates_prob = np.asarray(packet["candidates_prob"], dtype=np.float32)
        if candidates_prob.shape != (K, 2, 15, 15):
            raise ValueError(f"candidates_prob 形状错误: 期望 {(K,2,15,15)}，实际 {candidates_prob.shape}")
    else:
        # 兼容旧版本（无概率输出时退化为二值，不会触发 flip/vote）
        candidates_prob = candidates.copy().astype(np.float32)
        candidates_prob[:, 1, :, :] = candidates_prob[:, 1, :, :] / 2.0

    # candidate -> (model_id, sample_id) 映射（用于调试/可视化）
    if pool_mode == "ensemble":
        n_per = int(n_per_model_call or max(1, int(config.get("num_samples_per_model", 1))))
        model_id_full = np.asarray([i // max(1, n_per) for i in range(K)], dtype=np.int32)
        sample_id_full = np.asarray([i % max(1, n_per) for i in range(K)], dtype=np.int32)
        num_samples_per_model = int(n_per)
    elif pool_mode == "single_model":
        mid = int(candidate_pool_model_id) if candidate_pool_model_id is not None else 0
        model_id_full = np.full((K,), mid, dtype=np.int32)
        sample_id_full = np.arange(K, dtype=np.int32)
        num_samples_per_model = int(K)
    else:
        model_id_full = np.full((K,), -2, dtype=np.int32)
        sample_id_full = np.arange(K, dtype=np.int32)
        num_samples_per_model = int(K)

    # 固定总候选数：必要时对 packet 进行截断（用于公平对比）
    if candidate_pool_total_candidates is not None:
        desired = max(1, int(candidate_pool_total_candidates))
        if K > desired:
            if candidate_pool_seed is not None:
                rng = np.random.RandomState(int(candidate_pool_seed))
                sel = rng.choice(K, desired, replace=False)
            else:
                sel = np.arange(desired, dtype=np.int64)
            sel = np.asarray(sel, dtype=np.int64)
            candidates = candidates[sel]
            candidates_prob = candidates_prob[sel]
            model_id_full = model_id_full[sel]
            sample_id_full = sample_id_full[sel]
            K = int(desired)

    # 二值候选（用于可视化/导出；不参与 fusion 逻辑）
    candidates_binary = (candidates_prob >= 0.5).astype(np.float32)

    # 保守融合
    anchor_refined, tolerance_map, mean_prob, fusion_debug = conservative_fusion_from_candidates(
        candidates_prob,
        t_low=config["t_low"],
        t_high=config["t_high"],
        k_uncertain_ratio=config["k_uncertain_ratio"],
        margin=config["margin"],
    )

    pool_spec = {
        "mode": pool_mode,
        "model_id": int(candidate_pool_model_id) if pool_mode == "single_model" else None,
        "total_candidates": int(K),
        "num_models": int(len(inverse_ensemble.models)),
    }
    print(f"    候选池: {_candidate_pool_tag(pool_spec)} | 逆向输入模式: {input_mode}")
    print(f"    生成 {K} 个候选材料")
    print(f"    tolerance_map 范围: [{tolerance_map.min():.3f}, {tolerance_map.max():.3f}]")
    print(f"    高不确定性像素比例: {(tolerance_map > 0.5).mean():.2%}")
    try:
        flip_mask = np.asarray(fusion_debug.get("flip_mask"), dtype=np.float32)
        print(f"    flip/vote 翻转比例: {flip_mask.mean():.2%}")
    except Exception:
        pass

    model_id = np.asarray(model_id_full, dtype=np.int32)
    sample_id = np.asarray(sample_id_full, dtype=np.int32)

    meta = dict(fusion_debug)
    meta.update(
        {
            "candidate_pool_mode": np.asarray([pool_mode], dtype=np.str_),
            "candidate_pool_model_id": np.asarray(
                [(-1 if pool_mode == "ensemble" else (-2 if pool_mode == "random" else int(candidate_pool_model_id or 0)))],
                dtype=np.int32,
            ),
            "candidate_pool_total_candidates": np.asarray([int(K)], dtype=np.int32),
            "candidate_pool_num_models": np.asarray([int(n_models)], dtype=np.int32),
            "model_id": model_id,
            "sample_id": sample_id,
            "num_samples_per_model": np.asarray([num_samples_per_model], dtype=np.int32),
            "K": np.asarray([int(K)], dtype=np.int32),
        }
    )
    meta.setdefault("mean_prob", np.asarray(mean_prob, dtype=np.float32))

    return candidates, anchor_refined, tolerance_map, candidates_binary, meta


def score_candidates_xyz(
    candidates: np.ndarray,  # (K, 2, 15, 15)
    anchor_refined: np.ndarray,  # (2, 15, 15)
    target: SampleTarget,
    forward_xy: ForwardModelWrapper,
    forward_z: ForwardModelWrapper,
    config: Dict,
) -> List[CandidateResult]:
    """
    步骤 3: 用 XY+Z 前向模型对候选进行三维打分

    返回按 err_xyz 排序的候选结果列表
    """
    w_xy = config["weight_xy"]
    w_z = config["weight_z"]

    # 构建目标
    target_xy = np.stack([target.abs_x_16, target.abs_y_16], axis=0)  # (2, 16, 16)
    target_corot_z = target.corot_z_16  # (16, 16)
    target_abs_z = target.abs_z_16  # (16, 16)

    results: List[CandidateResult] = []

    # 评估所有候选
    for i, mat in enumerate(candidates):
        xy_pred = _maybe_to_2ch_16x16(np.asarray(forward_xy.predict(mat), dtype=np.float32))
        xy_pred = _apply_forward_xy_bc(xy_pred, config)
        z_pred = np.asarray(forward_z.predict(mat), dtype=np.float32)
        if z_pred.ndim == 3:
            z_pred = z_pred[0]

        z_pred_abs = _recompose_abs_z_pred(z_pred, target.rigid_z_16, config)
        err_xy = compute_l2_norm_error(xy_pred, target_xy)
        err_z = compute_l2_norm_error(z_pred, target_corot_z)
        err_xyz = compute_l2_norm_error(
            np.concatenate([xy_pred * w_xy, z_pred_abs[None, ...] * w_z], axis=0),
            np.concatenate([target_xy * w_xy, target_abs_z[None, ...] * w_z], axis=0),
        )
        err_xyz_unscaled = compute_l2_norm_error(
            np.concatenate([xy_pred, z_pred_abs[None, ...]], axis=0),
            np.concatenate([target_xy, target_abs_z[None, ...]], axis=0),
        )

        results.append(CandidateResult(
            material=mat,
            err_xy=err_xy,
            err_z=err_z,
            err_xyz=err_xyz,
            err_xyz_unscaled=err_xyz_unscaled,
            source=f"ensemble_sample_{i}",
        ))

    # 评估 anchor_refined
    xy_pred = _maybe_to_2ch_16x16(np.asarray(forward_xy.predict(anchor_refined), dtype=np.float32))
    xy_pred = _apply_forward_xy_bc(xy_pred, config)
    z_pred = np.asarray(forward_z.predict(anchor_refined), dtype=np.float32)
    if z_pred.ndim == 3:
        z_pred = z_pred[0]

    z_pred_abs = _recompose_abs_z_pred(z_pred, target.rigid_z_16, config)
    err_xy = compute_l2_norm_error(xy_pred, target_xy)
    err_z = compute_l2_norm_error(z_pred, target_corot_z)
    err_xyz = compute_l2_norm_error(
        np.concatenate([xy_pred * w_xy, z_pred_abs[None, ...] * w_z], axis=0),
        np.concatenate([target_xy * w_xy, target_abs_z[None, ...] * w_z], axis=0),
    )
    err_xyz_unscaled = compute_l2_norm_error(
        np.concatenate([xy_pred, z_pred_abs[None, ...]], axis=0),
        np.concatenate([target_xy, target_abs_z[None, ...]], axis=0),
    )

    results.append(CandidateResult(
        material=anchor_refined,
        err_xy=err_xy,
        err_z=err_z,
        err_xyz=err_xyz,
        err_xyz_unscaled=err_xyz_unscaled,
        source="anchor_refined",
    ))

    # 按 err_xyz 排序
    results.sort(key=lambda r: r.err_xyz)

    return results


def refine_topk_with_grad(
    topk_results: List[CandidateResult],
    target: SampleTarget,
    xyz_forward: XYZForwardWrapper,
    forward_xy: ForwardModelWrapper,
    forward_z: ForwardModelWrapper,
    config: Dict,
    tolerance_map: Optional[np.ndarray] = None,  # (2, 15, 15) 不确定性图
    design_packet: Optional[Dict[str, np.ndarray]] = None,  # 给 GA 的候选包
) -> Tuple[np.ndarray, float, Dict]:
    """
    步骤 4: 对 topK 候选进行可选优化（梯度精修/离散局部搜索/二者结合）

    使用 tolerance_map 作为像素级 trust 权重：
    - 高不确定区域：弱约束，允许大幅修改
    - 低不确定区域：强约束，保持原值

    返回最优的材料和误差（best_err 默认对应未加权 err_xyz，便于与历史结果对齐）
    """
    w_xy = config["weight_xy"]
    w_z = config["weight_z"]
    strategy_raw = str(config.get("refine_strategy", "grad")).strip().lower()
    run_ga_pre = False
    run_ga_post = True
    strategy = strategy_raw
    if strategy_raw in {"ga_then_grad+discrete", "ga_then_gd", "ga_then_grad_discrete"}:
        run_ga_pre = True
        run_ga_post = False
        strategy = "grad+discrete"
    select_by = str(config.get("select_best_by", "unscaled")).strip().lower()
    if strategy_raw not in {"none", "grad", "discrete", "grad+discrete", "ga", "ga_then_grad+discrete", "ga_then_gd", "ga_then_grad_discrete"}:
        raise ValueError(
            "refine_strategy must be one of: none/grad/discrete/grad+discrete/ga/ga_then_grad+discrete, "
            f"got {strategy_raw!r}"
        )
    if select_by not in {"unscaled", "scaled"}:
        raise ValueError(f"select_best_by must be one of: unscaled/scaled, got {select_by!r}")

    # 构建加权目标 (3, 16, 16) —— 使用 abs_z 作为优化目标
    target_xyz_scaled = np.concatenate([
        target.abs_x_16[None, ...] * w_xy,
        target.abs_y_16[None, ...] * w_xy,
        target.abs_z_16[None, ...] * w_z,
    ], axis=0).astype(np.float32)

    xyz_forward_obj = XYZAbsZObjectiveWrapper(xyz_forward, target.rigid_z_16)

    def _compute_metrics_for_material(mat: np.ndarray) -> Dict:
        xy_pred = _maybe_to_2ch_16x16(np.asarray(forward_xy.predict(mat), dtype=np.float32))
        xy_pred = _apply_forward_xy_bc(xy_pred, config)
        z_pred_corot = np.asarray(forward_z.predict(mat), dtype=np.float32)
        if z_pred_corot.ndim == 3:
            z_pred_corot = z_pred_corot[0]

        target_xy = np.stack([target.abs_x_16, target.abs_y_16], axis=0)
        err_xy = compute_l2_norm_error(xy_pred, target_xy)
        err_z_corot = compute_l2_norm_error(z_pred_corot, target.corot_z_16)

        z_pred_abs = _recompose_abs_z_pred(z_pred_corot, target.rigid_z_16, config)
        err_z_abs = compute_l2_norm_error(z_pred_abs, target.abs_z_16)

        err_xyz_unscaled = compute_l2_norm_error(
            np.concatenate([xy_pred, z_pred_abs[None, ...]], axis=0),
            np.concatenate([target_xy, target.abs_z_16[None, ...]], axis=0),
        )
        err_xyz_scaled = compute_l2_norm_error(
            np.concatenate([xy_pred * w_xy, z_pred_abs[None, ...] * w_z], axis=0),
            np.concatenate([target_xy * w_xy, target.abs_z_16[None, ...] * w_z], axis=0),
        )

        return {
            "err_xy": float(err_xy),
            "err_z_corot": float(err_z_corot),
            "err_z_abs": float(err_z_abs),
            "err_xyz": float(err_xyz_unscaled),
            "err_xyz_scaled": float(err_xyz_scaled),
            "pred_xy": xy_pred,
            "pred_corot_z": z_pred_corot,
            "pred_abs_z": z_pred_abs,
        }

    def _score_for_selection(metrics: Dict[str, np.ndarray]) -> float:
        return float(metrics["err_xyz"]) if select_by == "unscaled" else float(metrics["err_xyz_scaled"])

    # 如果不做优化，直接返回打分最好的 top-1
    if strategy_raw == "none":
        mat0 = topk_results[0].material
        m0 = _compute_metrics_for_material(mat0)
        m0["strategy"] = strategy_raw
        m0["stage"] = "none"
        return mat0, float(m0["err_xyz"]), m0

    # GA -> local refine（可选）：先用 GA 找一个较好解，再用 G+D 精修
    if run_ga_pre:
        ga_raw = dict(config.get("ga_refine", {}))
        if not bool(ga_raw.get("enabled", False)):
            raise ValueError("refine_strategy=ga_then_grad+discrete requires ga_refine.enabled=True")

        try:
            import inspect

            allowed = set(inspect.signature(GAConfig).parameters.keys())
            filtered = {k: v for k, v in ga_raw.items() if k in allowed}
            ga_cfg = GAConfig(**filtered)
        except Exception:
            ga_cfg = GAConfig()

        ga_cfg.verbose = bool(ga_raw.get("verbose", True))
        ga_seed = int(ga_raw.get("seed", 0))

        # Build a seed packet: prefer external design_packet (full candidate pool), else fallback to topk_results.
        ga_packet = None
        if design_packet is not None and ("candidates" in design_packet):
            anchor0 = np.asarray(design_packet.get("anchor", topk_results[0].material), dtype=np.float32)
            ga_packet = {
                "candidates": np.asarray(design_packet["candidates"], dtype=np.float32),
                "anchor": anchor0,
                "tolerance": np.asarray(design_packet.get("tolerance", np.zeros_like(anchor0)), dtype=np.float32),
            }
        else:
            mats = np.asarray([np.asarray(c.material, dtype=np.float32) for c in topk_results], dtype=np.float32)
            anchor0 = np.asarray(topk_results[0].material, dtype=np.float32)
            ga_packet = {
                "candidates": mats,
                "anchor": anchor0,
                "tolerance": np.zeros_like(anchor0, dtype=np.float32),
            }

        print(
            f"      [GA(pre)] start: pop={ga_cfg.population_size} gens={ga_cfg.n_generations} "
            f"mut={ga_cfg.mutation_rate} seed={ga_seed}"
        )
        ga_opt = GeneticOptimizer(forward_model=xyz_forward_obj, inverse_model=None, config=ga_cfg)
        rng_state = np.random.get_state()
        np.random.seed(ga_seed)
        try:
            ga_res = ga_opt.optimize(target_xyz_scaled, design_packet=ga_packet)
        finally:
            np.random.set_state(rng_state)

        # 记录 GA(pre) 的收敛历史（用于可视化；不影响最终选择）
        if bool(config.get("save_arrays", False)) and hasattr(ga_res, "history") and isinstance(ga_res.history, dict):
            ga_history_run = {}
            for k, v in ga_res.history.items():
                try:
                    ga_history_run[str(k)] = np.asarray(v)
                except Exception:
                    continue

        mat_ga = np.asarray(ga_res.best_material, dtype=np.float32)
        m_ga = _compute_metrics_for_material(mat_ga)
        print(
            f"      [GA(pre)] best_error_scaled={float(ga_res.best_error):.4f} | "
            f"err_xyz_unscaled={m_ga['err_xyz']:.4f} err_xyz_scaled={m_ga['err_xyz_scaled']:.4f}"
        )

        topk_results = [
            CandidateResult(
                material=mat_ga,
                err_xy=float(m_ga["err_xy"]),
                err_z=float(m_ga["err_z_corot"]),
                err_xyz=float(m_ga["err_xyz_scaled"]),
                err_xyz_unscaled=float(m_ga["err_xyz"]),
                source="ga_best",
            )
        ]
        # stash GA(pre) info for later trace
        config = dict(config)
        config["_ga_pre_trace"] = {
            "ga_enabled": True,
            "ga_pre_best_error_scaled": float(ga_res.best_error),
            "ga_pre_generations": int(ga_res.generations),
            "ga_pre_seed": int(ga_seed),
        }

    grad_cfg_kwargs = dict(
        n_steps=config["grad_steps"],
        lr=config["grad_lr"],
        lambda_trust=config["lambda_trust"],
        lambda_tv=config["lambda_tv"],
        temp_start=float(config.get("grad_temp_start", 1.0)),
        temp_end=float(config.get("grad_temp_end", 1.0)),
        lambda_binarize=float(config.get("grad_lambda_binarize", 0.0)),
        verbose=False,
        tolerance_map=tolerance_map,  # 像素级 trust 权重（若不支持会被自动忽略）
    )

    try:
        import inspect

        allowed = set(inspect.signature(GradConfig).parameters.keys())
        filtered = {k: v for k, v in grad_cfg_kwargs.items() if k in allowed}
        grad_cfg = GradConfig(**filtered)
        if ("tolerance_map" in grad_cfg_kwargs) and ("tolerance_map" not in allowed):
            print(
                "      [警告] 当前 optimizer_grad.GradConfig 不支持 tolerance_map，"
                "将禁用不确定性指导（请同步更新 optimizer_grad.py）。"
            )
    except TypeError:
        # 兜底：极老版本 GradConfig 可能无法正确反射 signature
        grad_cfg = GradConfig(
            n_steps=config["grad_steps"],
            lr=config["grad_lr"],
            lambda_trust=config["lambda_trust"],
            lambda_tv=config["lambda_tv"],
            verbose=False,
        )

    # 离散局部搜索配置（可选）
    disc_raw = dict(config.get("discrete_refine", {}))
    disc_enabled = bool(disc_raw.get("enabled", False)) or ("discrete" in strategy)
    disc_cfg = DiscreteRefineConfig(
        enabled=disc_enabled,
        n_steps=int(disc_raw.get("n_steps", 30)),
        candidates_per_step=int(disc_raw.get("candidates_per_step", 24)),
        max_flips_per_candidate=int(disc_raw.get("max_flips_per_candidate", 2)),
        min_gain=float(disc_raw.get("min_gain", 1e-4)),
        seed=int(disc_raw.get("seed", 0)),
    )

    best_mat: Optional[np.ndarray] = None
    best_metrics: Dict = {}
    best_select_score = float("inf")
    best_refine_trace: Dict = {}
    best_grad_history: Optional[Dict[str, np.ndarray]] = None
    best_disc_history: Optional[np.ndarray] = None
    ga_history_run: Optional[Dict[str, np.ndarray]] = None

    for i, cand in enumerate(topk_results):
        print(
            f"      优化起点 {i+1}/{len(topk_results)} ({cand.source}): "
            f"初始 err_xyz_scaled={cand.err_xyz:.4f} | err_xyz_unscaled={cand.err_xyz_unscaled:.4f}"
        )

        collect_history = bool(config.get("save_arrays", False))
        current_mat = cand.material
        current_stage = "init"
        current_obj_err_scaled = float(cand.err_xyz)

        trace: Dict = {
            "start_source": str(cand.source),
            "start_err_xyz_scaled": float(cand.err_xyz),
            "start_err_xyz_unscaled": float(cand.err_xyz_unscaled),
            "strategy": str(strategy_raw),
            "select_best_by": str(select_by),
        }
        if isinstance(config.get("_ga_pre_trace"), dict):
            trace.update(dict(config.get("_ga_pre_trace")))
        grad_history: Optional[Dict[str, np.ndarray]] = None
        disc_history: Optional[np.ndarray] = None

        # 1) 梯度精修（可选）
        if "grad" in strategy:
            if collect_history:
                mat_refined, _, err_scaled, grad_history = refine_with_grad_from_config_detailed(
                    forward_model=xyz_forward_obj,
                    target_disp=target_xyz_scaled,
                    init_material=current_mat,
                    config=grad_cfg,
                )
            else:
                mat_refined, _, err_scaled = refine_with_grad_from_config(
                    forward_model=xyz_forward_obj,
                    target_disp=target_xyz_scaled,
                    init_material=current_mat,
                    config=grad_cfg,
                )
            current_mat = mat_refined
            current_stage = "grad"
            current_obj_err_scaled = float(err_scaled)
            trace["after_grad_objective_err_scaled"] = float(current_obj_err_scaled)

            m_grad = _compute_metrics_for_material(current_mat)
            print(
                f"        [grad] err_xy={m_grad['err_xy']:.4f}, err_z_corot={m_grad['err_z_corot']:.4f}, "
                f"err_z_abs={m_grad['err_z_abs']:.4f}, err_xyz_unscaled={m_grad['err_xyz']:.4f}, "
                f"err_xyz_scaled={m_grad['err_xyz_scaled']:.4f} | objective_err_scaled={current_obj_err_scaled:.4f}"
            )
            trace["after_grad_err_xyz_scaled"] = float(m_grad["err_xyz_scaled"])
            trace["after_grad_err_xyz_unscaled"] = float(m_grad["err_xyz"])

        # 2) 离散局部搜索（可选）
        if disc_cfg.enabled and (strategy != "none"):
            if collect_history:
                mat_disc, disc_err_scaled, disc_history = greedy_discrete_refine(
                    forward_model=xyz_forward_obj,
                    target_disp=target_xyz_scaled,
                    init_material=current_mat,
                    config=disc_cfg,
                    tolerance_map=tolerance_map,
                    return_history=True,
                )
            else:
                mat_disc, disc_err_scaled = greedy_discrete_refine(
                    forward_model=xyz_forward_obj,
                    target_disp=target_xyz_scaled,
                    init_material=current_mat,
                    config=disc_cfg,
                    tolerance_map=tolerance_map,
                )
            current_mat = mat_disc
            current_stage = "grad+discrete" if current_stage == "grad" else "discrete"
            current_obj_err_scaled = float(disc_err_scaled)
            trace["after_discrete_objective_err_scaled"] = float(current_obj_err_scaled)

            m_disc = _compute_metrics_for_material(current_mat)
            print(
                f"        [disc] err_xy={m_disc['err_xy']:.4f}, err_z_corot={m_disc['err_z_corot']:.4f}, "
                f"err_z_abs={m_disc['err_z_abs']:.4f}, err_xyz_unscaled={m_disc['err_xyz']:.4f}, "
                f"err_xyz_scaled={m_disc['err_xyz_scaled']:.4f} | objective_err_scaled={current_obj_err_scaled:.4f}"
            )
            trace["after_discrete_err_xyz_scaled"] = float(m_disc["err_xyz_scaled"])
            trace["after_discrete_err_xyz_unscaled"] = float(m_disc["err_xyz"])

        m_final = _compute_metrics_for_material(current_mat)
        m_final["strategy"] = strategy_raw
        m_final["stage"] = current_stage
        m_final["objective_err_scaled"] = float(current_obj_err_scaled)
        trace["final_stage"] = str(current_stage)
        trace["final_objective_err_scaled"] = float(current_obj_err_scaled)
        trace["final_err_xyz_scaled"] = float(m_final["err_xyz_scaled"])
        trace["final_err_xyz_unscaled"] = float(m_final["err_xyz"])

        cur_score = _score_for_selection(m_final)
        if cur_score < best_select_score:
            best_select_score = cur_score
            best_mat = current_mat
            best_metrics = dict(m_final)
            best_refine_trace = dict(trace)
            best_grad_history = grad_history
            best_disc_history = disc_history

    if best_mat is None:
        raise RuntimeError("No candidate material found (unexpected).")

    # 3) GA 全局优化（可选；通常在 grad/discrete 后再跑一次）
    ga_raw = dict(config.get("ga_refine", {}))
    if run_ga_post and bool(ga_raw.get("enabled", False)):
        try:
            import inspect

            allowed = set(inspect.signature(GAConfig).parameters.keys())
            filtered = {k: v for k, v in ga_raw.items() if k in allowed}
            ga_cfg = GAConfig(**filtered)
        except Exception:
            ga_cfg = GAConfig()

        # 兼容：把 verbose/seed 单独处理
        ga_cfg.verbose = bool(ga_raw.get("verbose", True))
        ga_seed = int(ga_raw.get("seed", 0))

        ga_opt = GeneticOptimizer(forward_model=xyz_forward_obj, inverse_model=None, config=ga_cfg)

        # 用当前 best_mat 作为 trust region 中心（避免 GA “破坏” 已经收敛的结构）
        ga_packet = None
        if design_packet is not None:
            ga_packet = {
                "candidates": np.asarray(design_packet["candidates"], dtype=np.float32),
                "anchor": np.asarray(best_mat, dtype=np.float32),
                "tolerance": np.asarray(design_packet["tolerance"], dtype=np.float32),
            }

        print(
            f"      [GA] start: pop={ga_cfg.population_size} gens={ga_cfg.n_generations} "
            f"mut={ga_cfg.mutation_rate} seed={ga_seed}"
        )
        rng_state = np.random.get_state()
        np.random.seed(ga_seed)
        try:
            ga_res = ga_opt.optimize(target_xyz_scaled, design_packet=ga_packet)
        finally:
            np.random.set_state(rng_state)

        # 记录 GA 的收敛历史（用于可视化；不影响最终选择）
        if bool(config.get("save_arrays", False)) and hasattr(ga_res, "history") and isinstance(ga_res.history, dict):
            ga_history_run = {}
            for k, v in ga_res.history.items():
                try:
                    ga_history_run[str(k)] = np.asarray(v)
                except Exception:
                    continue

        mat_ga = np.asarray(ga_res.best_material, dtype=np.float32)
        m_ga = _compute_metrics_for_material(mat_ga)
        m_ga["strategy"] = strategy_raw
        m_ga["stage"] = f"{best_metrics.get('stage', 'refine')}+ga"
        m_ga["objective_err_scaled"] = float(ga_res.best_error)
        m_ga["ga_refine"] = {
            "enabled": True,
            "best_error_scaled": float(ga_res.best_error),
            "generations": int(ga_res.generations),
            "seed": int(ga_seed),
        }

        print(
            f"      [GA] best_error_scaled={float(ga_res.best_error):.4f} | "
            f"err_xyz_unscaled={m_ga['err_xyz']:.4f} err_xyz_scaled={m_ga['err_xyz_scaled']:.4f}"
        )
        best_refine_trace = dict(best_refine_trace)
        best_refine_trace.update(
            {
                "ga_enabled": True,
                "ga_run_best_error_scaled": float(ga_res.best_error),
                "ga_run_generations": int(ga_res.generations),
                "ga_seed": int(ga_seed),
            }
        )

        ga_score = _score_for_selection(m_ga)
        if ga_score < best_select_score:
            best_select_score = ga_score
            best_mat = mat_ga
            best_metrics = dict(m_ga)

    # best_err 与旧逻辑对齐：返回未加权 err_xyz
    best_metrics["_refine_trace"] = dict(best_refine_trace)
    if best_grad_history is not None:
        best_metrics["_grad_history"] = best_grad_history
    if best_disc_history is not None:
        best_metrics["_disc_history"] = np.asarray(best_disc_history)
    if ga_history_run is not None:
        best_metrics["_ga_history"] = dict(ga_history_run)

    return best_mat, float(best_metrics["err_xyz"]), best_metrics


def _run_one_strategy(
    *,
    name: str,
    start: str,
    use_tolerance_map: bool,
    overrides: Optional[Dict],
    base_cfg: Dict,
    scored_results: List[CandidateResult],
    candidates: np.ndarray,
    anchor_refined: np.ndarray,
    tolerance_map: np.ndarray,
    target: SampleTarget,
    xyz_forward: "XYZForwardWrapper",
    forward_xy: ForwardModelWrapper,
    forward_z: ForwardModelWrapper,
    base_time_sec: float = 0.0,
) -> Dict:
    """Run one ablation strategy and return a flat record dict (for CSV/JSON)."""
    cfg = _merge_cfg(base_cfg, overrides)
    topk = int(cfg.get("topk_candidates", base_cfg.get("topk_candidates", 1)))
    topk = max(1, min(topk, len(scored_results)))

    start_key = str(start).strip().lower()
    if start_key not in {"topk", "top1", "anchor_refined"}:
        raise ValueError(f"strategy.start must be one of: topk/top1/anchor_refined, got {start!r}")

    if start_key == "topk":
        topk_for_refine = scored_results[:topk]
    elif start_key == "top1":
        topk_for_refine = [scored_results[0]]
    else:
        topk_for_refine = [
            CandidateResult(
                material=np.asarray(anchor_refined, dtype=np.float32),
                err_xy=0.0,
                err_z=0.0,
                err_xyz=0.0,
                err_xyz_unscaled=0.0,
                source="anchor_refined_init",
            )
        ]

    tol_used = np.asarray(tolerance_map, dtype=np.float32) if bool(use_tolerance_map) else np.zeros_like(tolerance_map, dtype=np.float32)
    design_packet = {"candidates": candidates, "anchor": anchor_refined, "tolerance": tol_used}

    t0 = time.perf_counter()
    best_mat, best_err, best_metrics = refine_topk_with_grad(
        topk_for_refine,
        target,
        xyz_forward,
        forward_xy,
        forward_z,
        cfg,
        tolerance_map=tol_used,
        design_packet=design_packet,
    )
    dt = time.perf_counter() - t0

    # 材料准确率（有真值时）
    mat_acc: Optional[float] = None
    if target.material_gt is not None:
        mat_acc = float(np.mean(np.asarray(best_mat) == np.asarray(target.material_gt)))

    rec = {
        "sample_index": int(target.index),
        "strategy": str(name),
        "start": str(start_key),
        "use_tolerance_map": bool(use_tolerance_map),
        "refine_strategy": str(cfg.get("refine_strategy", "")),
        "topk_candidates": int(topk),
        "grad_steps": int(cfg.get("grad_steps", 0)),
        "discrete_enabled": bool(dict(cfg.get("discrete_refine", {})).get("enabled", False)),
        "ga_enabled": bool(dict(cfg.get("ga_refine", {})).get("enabled", False)),
        "time_sec": float(max(0.0, float(base_time_sec)) + float(dt)),
        "err_xy": float(best_metrics.get("err_xy", float("nan"))),
        "err_z_corot": float(best_metrics.get("err_z_corot", float("nan"))),
        "err_z_abs": float(best_metrics.get("err_z_abs", float("nan"))),
        "err_xyz_unscaled": float(best_metrics.get("err_xyz", float("nan"))),
        "err_xyz_scaled": float(best_metrics.get("err_xyz_scaled", float("nan"))),
        "objective_err_scaled": float(best_metrics.get("objective_err_scaled", best_metrics.get("err_xyz_scaled", float("nan")))),
        "material_accuracy": float(mat_acc) if mat_acc is not None else None,
        "stage": str(best_metrics.get("stage", "")),
    }

    return rec


def save_sample_visualization(
    out_path: Path,
    target: SampleTarget,
    result: OptimizationResult,
) -> None:
    """保存单个样本的可视化图"""
    has_gt = target.material_gt is not None
    n_rows = 3 if has_gt else 3
    fig, axes = plt.subplots(n_rows, 4, figsize=(16, 12))

    # Row 0: XY 位移（同一分量使用一致色标，便于对比）
    titles_row0 = ["abs_x target", "abs_x pred", "abs_y target", "abs_y pred"]
    data_row0 = [
        target.abs_x_16, result.pred_xy[0],
        target.abs_y_16, result.pred_xy[1],
    ]
    # x 分量色标
    vmax_x = float(max(np.max(np.abs(target.abs_x_16)), np.max(np.abs(result.pred_xy[0]))))
    vmax_y = float(max(np.max(np.abs(target.abs_y_16)), np.max(np.abs(result.pred_xy[1]))))
    vmax_list0 = [vmax_x, vmax_x, vmax_y, vmax_y]
    for j, (title, d, vmax) in enumerate(zip(titles_row0, data_row0, vmax_list0)):
        ax = axes[0, j]
        im = ax.imshow(d, cmap="RdBu_r", vmin=-vmax, vmax=vmax)
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

    # Row 1: Z 位移（同一分量使用一致色标，便于对比）
    titles_row1 = ["corot_z target", "corot_z pred", "abs_z target", "abs_z pred"]
    data_row1 = [
        target.corot_z_16, result.pred_corot_z,
        target.abs_z_16, result.pred_abs_z,
    ]
    vmax_cz = float(max(np.max(np.abs(target.corot_z_16)), np.max(np.abs(result.pred_corot_z))))
    vmax_az = float(max(np.max(np.abs(target.abs_z_16)), np.max(np.abs(result.pred_abs_z))))
    vmax_list1 = [vmax_cz, vmax_cz, vmax_az, vmax_az]
    for j, (title, d, vmax) in enumerate(zip(titles_row1, data_row1, vmax_list1)):
        ax = axes[1, j]
        im = ax.imshow(d, cmap="RdBu_r", vmin=-vmax, vmax=vmax)
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

    # Row 2: 材料
    if has_gt:
        titles_row2 = ["material_gt L0", "material_pred L0", "material_gt L1", "material_pred L1"]
        data_row2 = [
            target.material_gt[0], result.best_material[0],
            target.material_gt[1], result.best_material[1],
        ]
    else:
        titles_row2 = ["anchor L0", "material_pred L0", "anchor L1", "material_pred L1"]
        data_row2 = [
            result.anchor_refined[0], result.best_material[0],
            result.anchor_refined[1], result.best_material[1],
        ]
    for j, (title, d) in enumerate(zip(titles_row2, data_row2)):
        ax = axes[2, j]
        im = ax.imshow(d, cmap="gray", vmin=0, vmax=2 if j >= 2 else 1)
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])

    # 标题
    mat_acc_str = f"{result.material_accuracy:.2%}" if result.material_accuracy is not None else "N/A"
    fig.suptitle(
        f"Sample {result.sample_index} | "
        f"err_xy={result.err_xy:.4f} | err_z_corot={result.err_z_corot:.4f} | "
        f"err_z_abs={result.err_z_abs:.4f} | mat_acc={mat_acc_str}",
        fontsize=12,
    )

    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_error_maps_visualization(
    out_path: Path,
    target: SampleTarget,
    result: OptimizationResult,
    cfg: Dict,
) -> Dict[str, float]:
    """
    保存误差热力图（含相对误差）并返回关键统计量。

    注：相对误差在 gt≈0 区域会不稳定，这里使用 eps 自适应稳定化，并对可视化进行裁剪。
    """
    eps_absz = compute_rel_eps_from_target(target.abs_z_16, cfg)
    rel_clip = float(cfg.get("rel_clip_percent", 500.0))

    absz_err = (result.pred_abs_z - target.abs_z_16).astype(np.float32)
    absz_rel = compute_relative_error_map(result.pred_abs_z, target.abs_z_16, eps=eps_absz)

    corot_err = (result.pred_corot_z - target.corot_z_16).astype(np.float32)
    eps_cz = compute_rel_eps_from_target(target.corot_z_16, cfg)
    corot_rel = compute_relative_error_map(result.pred_corot_z, target.corot_z_16, eps=eps_cz)

    fig, axes = plt.subplots(2, 3, figsize=(14, 8))

    # abs_z
    vmax_e = float(np.max(np.abs(absz_err)))
    im = axes[0, 0].imshow(absz_err, cmap="RdBu_r", vmin=-vmax_e, vmax=vmax_e)
    axes[0, 0].set_title("abs_z error (pred-gt)")
    plt.colorbar(im, ax=axes[0, 0], fraction=0.046, pad=0.02)

    im = axes[0, 1].imshow(np.clip(absz_rel, 0, rel_clip), cmap="magma", vmin=0, vmax=rel_clip)
    axes[0, 1].set_title(f"abs_z rel error (%) (eps={eps_absz:.2e})")
    plt.colorbar(im, ax=axes[0, 1], fraction=0.046, pad=0.02)

    im = axes[0, 2].imshow(target.abs_z_16, cmap="RdBu_r")
    axes[0, 2].set_title("abs_z target")
    plt.colorbar(im, ax=axes[0, 2], fraction=0.046, pad=0.02)

    # corot_z
    vmax_e = float(np.max(np.abs(corot_err)))
    im = axes[1, 0].imshow(corot_err, cmap="RdBu_r", vmin=-vmax_e, vmax=vmax_e)
    axes[1, 0].set_title("corot_z error (pred-gt)")
    plt.colorbar(im, ax=axes[1, 0], fraction=0.046, pad=0.02)

    im = axes[1, 1].imshow(np.clip(corot_rel, 0, rel_clip), cmap="magma", vmin=0, vmax=rel_clip)
    axes[1, 1].set_title(f"corot_z rel error (%) (eps={eps_cz:.2e})")
    plt.colorbar(im, ax=axes[1, 1], fraction=0.046, pad=0.02)

    im = axes[1, 2].imshow(target.corot_z_16, cmap="RdBu_r")
    axes[1, 2].set_title("corot_z target")
    plt.colorbar(im, ax=axes[1, 2], fraction=0.046, pad=0.02)

    for ax in axes.flat:
        ax.set_xticks([])
        ax.set_yticks([])

    fig.suptitle(f"Sample {result.sample_index} - Error Maps")
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    # 返回摘要统计（用于 summary.json）
    abs_rel_valid = absz_rel  # 已稳定化，无需 mask
    cz_rel_valid = corot_rel
    return {
        "abs_z_rel_median_percent": float(np.median(abs_rel_valid)),
        "abs_z_rel_p95_percent": float(np.percentile(abs_rel_valid, 95)),
        "abs_z_rel_max_percent": float(np.max(abs_rel_valid)),
        "corot_z_rel_median_percent": float(np.median(cz_rel_valid)),
        "corot_z_rel_p95_percent": float(np.percentile(cz_rel_valid, 95)),
        "corot_z_rel_max_percent": float(np.max(cz_rel_valid)),
    }


def save_3d_surface_visualization(
    out_path: Path,
    target: SampleTarget,
    result: OptimizationResult,
    cfg: Dict,
) -> None:
    """Save 3D surface visualization in an analyze_reachable_shapes-like style."""
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (matplotlib 3d backend import)

    def _plot_surface_analyze_style(
        ax: Any,
        Xv: np.ndarray,
        Yv: np.ndarray,
        Zv: np.ndarray,
        cmap_obj: Any,
        z_norm: Any,
        view: Tuple[float, float],
        show_axes: bool,
    ) -> None:
        facecolors = cmap_obj(z_norm(Zv))
        ax.plot_surface(
            Xv,
            Yv,
            Zv,
            facecolors=facecolors,
            rstride=1,
            cstride=1,
            linewidth=0.0,
            antialiased=True,
            shade=False,
        )
        ax.view_init(elev=float(view[0]), azim=float(view[1]))

        if show_axes:
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            ax.set_zlabel("z")
        else:
            ax.set_axis_off()
            ax.grid(False)
            try:
                ax.xaxis.pane.fill = False
                ax.yaxis.pane.fill = False
                ax.zaxis.pane.fill = False
            except Exception:
                pass
            try:
                ax.set_facecolor((1.0, 1.0, 1.0, 0.0))
            except Exception:
                pass

    H, W = 16, 16
    size_x, size_y = cfg.get("physical_size_xy", (1.0, 1.0))
    x = np.linspace(0.0, float(size_x), W, dtype=np.float32)
    y = np.linspace(0.0, float(size_y), H, dtype=np.float32)
    X, Y = np.meshgrid(x, y)

    # Target/predicted deformed coordinates.
    Xt = X + target.abs_x_16
    Yt = Y + target.abs_y_16
    Zt = target.abs_z_16

    Xp = X + result.pred_xy[0]
    Yp = Y + result.pred_xy[1]
    Zp = result.pred_abs_z

    # Analyze-style rendering params (all can be overridden by cfg).
    surface_render_mode = str(cfg.get("surface_render_mode", "compare")).strip().lower()
    surface_cmap = str(cfg.get("surface_cmap", "RdBu_r"))
    surface_clip_percentile = float(cfg.get("surface_clip_percentile", 99.5))
    surface_view = tuple(cfg.get("surface_view", (35.0, 45.0)))
    surface_single_figsize = tuple(cfg.get("surface_single_figsize", (4.6, 3.4)))
    surface_compare_figsize = tuple(cfg.get("surface_compare_figsize", (9.2, 3.4)))
    surface_show_axes = bool(cfg.get("surface_show_axes", False))
    surface_show_titles = bool(cfg.get("surface_show_titles", False))
    surface_show_suptitle = bool(cfg.get("surface_show_suptitle", False))
    surface_use_xy_deformation = bool(cfg.get("surface_use_xy_deformation", True))
    surface_transparent = bool(cfg.get("surface_transparent", True))
    surface_add_colorbar = bool(cfg.get("surface_add_colorbar", False))
    surface_dpi = int(cfg.get("surface_dpi", 150))

    if not surface_use_xy_deformation:
        Xt, Yt = X, Y
        Xp, Yp = X, Y

    if surface_render_mode in ("pred_only", "pred", "single", "single_pred"):
        panels = [("Predicted surface (abs)", Xp, Yp, Zp)]
    elif surface_render_mode in ("target_only", "target", "single_target"):
        panels = [("Target surface (abs)", Xt, Yt, Zt)]
    else:
        panels = [
            ("Target surface (abs)", Xt, Yt, Zt),
            ("Predicted surface (abs)", Xp, Yp, Zp),
        ]

    z_abs = np.abs(np.concatenate([np.asarray(p[3]).reshape(-1) for p in panels]))
    z_q = float(np.percentile(z_abs, surface_clip_percentile))
    if (not np.isfinite(z_q)) or (z_q <= 1e-12):
        z_q = float(np.max(z_abs) + 1e-6)
    z_norm = plt.Normalize(vmin=-z_q, vmax=z_q)
    cmap_obj = plt.get_cmap(surface_cmap)

    fig_size = surface_single_figsize if len(panels) == 1 else surface_compare_figsize
    fig = plt.figure(figsize=fig_size)
    if surface_transparent:
        try:
            fig.patch.set_alpha(0.0)
        except Exception:
            pass

    axes = []
    for i, (title, Xv, Yv, Zv) in enumerate(panels, start=1):
        ax = fig.add_subplot(1, len(panels), i, projection="3d")
        _plot_surface_analyze_style(
            ax,
            np.asarray(Xv, dtype=np.float32),
            np.asarray(Yv, dtype=np.float32),
            np.asarray(Zv, dtype=np.float32),
            cmap_obj,
            z_norm,
            surface_view,
            surface_show_axes,
        )
        if surface_show_titles:
            ax.set_title(title)
        axes.append(ax)

    if surface_show_suptitle:
        fig.suptitle(f"Sample {result.sample_index} - 3D Surface")

    if surface_add_colorbar:
        sm = plt.cm.ScalarMappable(norm=z_norm, cmap=cmap_obj)
        sm.set_array([])
        fig.colorbar(sm, ax=axes, fraction=0.035, pad=0.02, label="z")

    if (not surface_show_titles) and (not surface_show_suptitle):
        plt.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0, wspace=0.03)
    else:
        plt.tight_layout()

    fig.savefig(out_path, dpi=surface_dpi, bbox_inches="tight", pad_inches=0.0, transparent=surface_transparent)
    plt.close(fig)


def save_3d_surface_overlay_comparison(
    out_path: Path,
    target: SampleTarget,
    result: OptimizationResult,
    cfg: Dict,
) -> None:
    """
    Save an overlay 3D comparison: target and predicted surfaces on the same axes
    with different line styles, and annotate overall R2.
    """
    from mpl_toolkits.mplot3d import Axes3D  # noqa: F401  (matplotlib 3d backend import)
    from matplotlib.lines import Line2D

    H, W = 16, 16
    size_x, size_y = cfg.get("physical_size_xy", (1.0, 1.0))
    x = np.linspace(0.0, float(size_x), W, dtype=np.float32)
    y = np.linspace(0.0, float(size_y), H, dtype=np.float32)
    X, Y = np.meshgrid(x, y)

    use_xy_deformation = bool(cfg.get("surface_use_xy_deformation", True))

    Xt = X + target.abs_x_16
    Yt = Y + target.abs_y_16
    Zt = target.abs_z_16
    Xp = X + result.pred_xy[0]
    Yp = Y + result.pred_xy[1]
    Zp = result.pred_abs_z
    if not use_xy_deformation:
        Xt, Yt = X, Y
        Xp, Yp = X, Y

    view = tuple(cfg.get("surface_view", (35.0, 45.0)))
    fig_size = tuple(cfg.get("surface_overlay_figsize", (4.8, 3.6)))
    dpi = int(cfg.get("surface_overlay_dpi", 300))
    transparent = bool(cfg.get("surface_overlay_transparent", True))

    c_t = str(cfg.get("surface_overlay_target_color", "#1f77b4"))
    c_p = str(cfg.get("surface_overlay_pred_color", "#d62728"))
    ls_t = str(cfg.get("surface_overlay_target_linestyle", "-"))
    ls_p = str(cfg.get("surface_overlay_pred_linestyle", "--"))
    lw = float(cfg.get("surface_overlay_linewidth", 0.9))
    lock_scale_to_pred = bool(cfg.get("surface_overlay_lock_scale_to_pred", True))

    fig = plt.figure(figsize=fig_size)
    if transparent:
        try:
            fig.patch.set_alpha(0.0)
        except Exception:
            pass
    ax = fig.add_subplot(111, projection="3d")

    # Plot prediction first and optionally freeze axes scale to match surface3d.svg amplitude.
    ax.plot_wireframe(
        np.asarray(Xp, dtype=np.float32),
        np.asarray(Yp, dtype=np.float32),
        np.asarray(Zp, dtype=np.float32),
        rstride=1,
        cstride=1,
        color=c_p,
        linewidth=lw,
        linestyle=ls_p,
        alpha=0.95,
    )
    if lock_scale_to_pred:
        xlim_ref = ax.get_xlim3d()
        ylim_ref = ax.get_ylim3d()
        zlim_ref = ax.get_zlim3d()

    ax.plot_wireframe(
        np.asarray(Xt, dtype=np.float32),
        np.asarray(Yt, dtype=np.float32),
        np.asarray(Zt, dtype=np.float32),
        rstride=1,
        cstride=1,
        color=c_t,
        linewidth=lw,
        linestyle=ls_t,
        alpha=0.95,
    )
    if lock_scale_to_pred:
        ax.set_xlim3d(xlim_ref)
        ax.set_ylim3d(ylim_ref)
        ax.set_zlim3d(zlim_ref)

    ax.view_init(elev=float(view[0]), azim=float(view[1]))
    ax.set_axis_off()
    ax.grid(False)
    try:
        ax.xaxis.pane.fill = False
        ax.yaxis.pane.fill = False
        ax.zaxis.pane.fill = False
        ax.set_facecolor((1.0, 1.0, 1.0, 0.0))
    except Exception:
        pass

    if bool(cfg.get("surface_overlay_show_legend", True)):
        handles = [
            Line2D([0], [0], color=c_t, lw=lw + 0.3, linestyle=ls_t, label="Target"),
            Line2D([0], [0], color=c_p, lw=lw + 0.3, linestyle=ls_p, label="Inverse Pred"),
        ]
        ax.legend(
            handles=handles,
            loc="upper right",
            frameon=True,
            framealpha=0.85,
            fontsize=8,
        )

    if bool(cfg.get("surface_overlay_show_r2", True)):
        xyz_pred = np.concatenate([result.pred_xy, result.pred_abs_z[None, ...]], axis=0)
        xyz_gt = np.concatenate(
            [target.abs_x_16[None, ...], target.abs_y_16[None, ...], target.abs_z_16[None, ...]],
            axis=0,
        )
        r2_xyz = compute_regression_metrics(xyz_pred, xyz_gt)["r2"]
        r2_anchor = tuple(cfg.get("surface_overlay_r2_anchor", (0.02, 0.98)))
        r2_x = float(r2_anchor[0]) if len(r2_anchor) >= 1 else 0.02
        r2_y = float(r2_anchor[1]) if len(r2_anchor) >= 2 else 0.98
        r2_ha = str(cfg.get("surface_overlay_r2_ha", "left"))
        r2_va = str(cfg.get("surface_overlay_r2_va", "top"))
        r2_fontsize = float(cfg.get("surface_overlay_r2_fontsize", 8.2))
        r2_digits = int(cfg.get("surface_overlay_r2_digits", 3))
        r2_box_alpha = float(cfg.get("surface_overlay_r2_box_alpha", 0.82))
        r2_box_pad = float(cfg.get("surface_overlay_r2_box_pad", 0.22))
        r2_digits = max(0, min(6, r2_digits))
        r2_value = f"{r2_xyz:.{r2_digits}f}"
        r2_text = (
            f"R²={r2_value}"
            if bool(cfg.get("surface_overlay_r2_use_unicode", True))
            else f"R$^2$={r2_value}"
        )
        ax.text2D(
            r2_x,
            r2_y,
            r2_text,
            transform=ax.transAxes,
            va=r2_va,
            ha=r2_ha,
            fontsize=r2_fontsize,
            clip_on=False,
            bbox=dict(
                boxstyle=f"round,pad={r2_box_pad}",
                facecolor="white",
                alpha=r2_box_alpha,
                edgecolor="none",
                linewidth=0.0,
            ),
        )

    plt.subplots_adjust(left=0.0, right=1.0, top=1.0, bottom=0.0)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight", pad_inches=0.0, transparent=transparent)
    plt.close(fig)


def save_sample_summary_grid_xyz(
    out_path: Path,
    *,
    target: SampleTarget,
    init_material: np.ndarray,
    opt_material: np.ndarray,
    opt_pred_xy: np.ndarray,
    init_pred_abs_z: np.ndarray,
    opt_pred_abs_z: np.ndarray,
    rel_cfg: Optional[Dict] = None,
    init_metrics: Optional[Dict] = None,
    opt_metrics: Optional[Dict] = None,
) -> None:
    """
    Save a compact 5-column summary figure:
      col1 target, col2 init material, col3 optimized material, col4 prediction, col5 error map.

    Layout: 3 rows for (X,Y,abs_z). Materials use layer0 on row0 and layer1 on row1/2.
    """
    init_material = np.asarray(init_material, dtype=np.float32)
    opt_material = np.asarray(opt_material, dtype=np.float32)
    opt_pred_xy = np.asarray(opt_pred_xy, dtype=np.float32)
    init_pred_abs_z = np.asarray(init_pred_abs_z, dtype=np.float32)
    opt_pred_abs_z = np.asarray(opt_pred_abs_z, dtype=np.float32)

    fig, axes = plt.subplots(3, 5, figsize=(14.0, 7.6), constrained_layout=True)

    def _show_field(ax, data: np.ndarray, *, title: str) -> None:
        vmax = float(np.max(np.abs(data))) if data.size else 1.0
        vmax = max(vmax, 1e-6)
        im = ax.imshow(data, cmap="RdBu_r", vmin=-vmax, vmax=vmax, interpolation="nearest")
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

    def _relative_error_percent(pred: np.ndarray, gt: np.ndarray) -> np.ndarray:
        cfg = rel_cfg or {}
        rel_eps_frac_p95 = float(cfg.get("rel_eps_frac_p95", 0.01))
        rel_eps_min = float(cfg.get("rel_eps_min", 1e-6))
        scale = float(np.percentile(np.abs(gt).reshape(-1), 95.0)) if gt.size else 0.0
        eps = max(rel_eps_min, rel_eps_frac_p95 * scale)
        return (pred - gt) / (np.abs(gt) + eps) * 100.0

    def _show_relerr(ax, rel_percent: np.ndarray, *, title: str) -> None:
        cfg = rel_cfg or {}
        clip = float(cfg.get("rel_clip_percent", 500.0))
        a = np.abs(rel_percent).reshape(-1)
        vmax = float(np.percentile(a, 99.0)) if a.size else 1.0
        vmax = max(1e-3, min(clip, vmax))
        rel_show = np.clip(rel_percent, -vmax, vmax)
        im = ax.imshow(rel_show, cmap="RdBu_r", vmin=-vmax, vmax=vmax, interpolation="nearest")
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])
        plt.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

    def _material_layer_to_mask(mat: np.ndarray, layer_idx: int) -> np.ndarray:
        layer = np.asarray(mat[layer_idx], dtype=np.float32)
        if layer_idx == 1 and float(layer.max()) > 1.1:
            layer = layer / 2.0
        return (layer >= 0.5).astype(np.int32)

    def _show_material(ax, mat: np.ndarray, *, layer_idx: int, title: str, color_hex: str) -> None:
        from matplotlib.colors import ListedColormap

        mask = _material_layer_to_mask(mat, layer_idx)
        cmap = ListedColormap(["#FFFFFF", color_hex])
        ax.imshow(mask, cmap=cmap, vmin=0, vmax=1, interpolation="nearest")
        ax.set_title(title)
        ax.set_xticks([])
        ax.set_yticks([])

    # Row 0: X + layer0
    tx = np.asarray(target.abs_x_16, dtype=np.float32)
    px = np.asarray(opt_pred_xy[0], dtype=np.float32)
    relx = _relative_error_percent(px, tx)
    _show_field(axes[0, 0], tx, title="Target $u_x$")
    _show_material(axes[0, 1], init_material, layer_idx=0, title="Init Mat L0", color_hex="#1F77B4")
    _show_material(axes[0, 2], opt_material, layer_idx=0, title="Opt Mat L0", color_hex="#1F77B4")
    _show_field(axes[0, 3], px, title="Pred $u_x$")
    _show_relerr(axes[0, 4], relx, title="RelErr $u_x$ (%)")

    # Row 1: Y + layer1
    ty = np.asarray(target.abs_y_16, dtype=np.float32)
    py = np.asarray(opt_pred_xy[1], dtype=np.float32)
    rely = _relative_error_percent(py, ty)
    _show_field(axes[1, 0], ty, title="Target $u_y$")
    _show_material(axes[1, 1], init_material, layer_idx=1, title="Init Mat L1", color_hex="#8C1D40")
    _show_material(axes[1, 2], opt_material, layer_idx=1, title="Opt Mat L1", color_hex="#8C1D40")
    _show_field(axes[1, 3], py, title="Pred $u_y$")
    _show_relerr(axes[1, 4], rely, title="RelErr $u_y$ (%)")

    # Row 2: abs_z + layer1 (repeat material for readability)
    tz = np.asarray(target.abs_z_16, dtype=np.float32)
    pz = np.asarray(opt_pred_abs_z, dtype=np.float32)
    relz = _relative_error_percent(pz, tz)
    _show_field(axes[2, 0], tz, title="Target $u_z$ (abs)")
    _show_material(axes[2, 1], init_material, layer_idx=1, title="Init Mat L1", color_hex="#8C1D40")
    _show_material(axes[2, 2], opt_material, layer_idx=1, title="Opt Mat L1", color_hex="#8C1D40")
    _show_field(axes[2, 3], pz, title="Pred $u_z$ (abs)")
    _show_relerr(axes[2, 4], relz, title="RelErr $u_z$ (%)")

    parts = [f"Sample {int(target.index)}"]
    try:
        if isinstance(init_metrics, dict) and "err_xy" in init_metrics:
            parts.append(f"init_err_xy={float(init_metrics['err_xy']):.4f}")
    except Exception:
        pass
    try:
        if isinstance(opt_metrics, dict) and "err_xy" in opt_metrics:
            parts.append(f"opt_err_xy={float(opt_metrics['err_xy']):.4f}")
    except Exception:
        pass
    try:
        if isinstance(init_metrics, dict) and "err_z_abs" in init_metrics:
            parts.append(f"init_err_z_abs={float(init_metrics['err_z_abs']):.4f}")
    except Exception:
        pass
    try:
        if isinstance(opt_metrics, dict) and "err_z_abs" in opt_metrics:
            parts.append(f"opt_err_z_abs={float(opt_metrics['err_z_abs']):.4f}")
    except Exception:
        pass
    fig.suptitle(" | ".join(parts), y=1.01)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def save_tolerance_visualization(
    out_path: Path,
    target: SampleTarget,
    result: OptimizationResult,
) -> None:
    """保存 tolerance_map 和修改区域可视化"""
    has_gt = target.material_gt is not None
    n_cols = 4 if has_gt else 3
    fig, axes = plt.subplots(2, n_cols, figsize=(16, 8))

    # Row 0: Layer 0
    layer = 0
    col = 0
    if has_gt:
        axes[0, col].imshow(target.material_gt[layer], cmap="gray", vmin=0, vmax=1)
        axes[0, col].set_title(f"GT L{layer}")
        col += 1
    axes[0, col].imshow(result.anchor_refined[layer], cmap="gray", vmin=0, vmax=1)
    axes[0, col].set_title(f"Anchor L{layer}")
    col += 1
    axes[0, col].imshow(result.best_material[layer], cmap="gray", vmin=0, vmax=1)
    axes[0, col].set_title(f"Final L{layer}")
    col += 1
    im = axes[0, col].imshow(result.tolerance_map[layer], cmap="hot", vmin=0, vmax=1)
    axes[0, col].set_title(f"Tolerance L{layer}")
    plt.colorbar(im, ax=axes[0, col], fraction=0.046, pad=0.02)

    # Row 1: Layer 1
    layer = 1
    col = 0
    if has_gt:
        axes[1, col].imshow(target.material_gt[layer], cmap="gray", vmin=0, vmax=2)
        axes[1, col].set_title(f"GT L{layer}")
        col += 1
    axes[1, col].imshow(result.anchor_refined[layer], cmap="gray", vmin=0, vmax=2)
    axes[1, col].set_title(f"Anchor L{layer}")
    col += 1
    axes[1, col].imshow(result.best_material[layer], cmap="gray", vmin=0, vmax=2)
    axes[1, col].set_title(f"Final L{layer}")
    col += 1
    im = axes[1, col].imshow(result.tolerance_map[layer], cmap="hot", vmin=0, vmax=1)
    axes[1, col].set_title(f"Tolerance L{layer}")
    plt.colorbar(im, ax=axes[1, col], fraction=0.046, pad=0.02)

    for ax in axes.flat:
        ax.set_xticks([])
        ax.set_yticks([])

    fig.suptitle(f"Sample {result.sample_index} - Tolerance & Material Comparison")
    plt.tight_layout()
    fig.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def _export_summary_csv(out_dir: Path, summary: Dict) -> None:
    """将 summary.json 中关键指标扁平化为 CSV（便于论文绘图/表格）。"""
    per_sample = summary.get("per_sample") or []
    if not isinstance(per_sample, list) or len(per_sample) == 0:
        return

    # aggregate_metrics.csv
    try:
        agg = dict(summary.get("aggregate_metrics") or {})
        if agg:
            agg_cols = list(agg.keys())
            with open(out_dir / "summary_aggregate_metrics.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=agg_cols)
                w.writeheader()
                w.writerow({k: agg.get(k, None) for k in agg_cols})
    except Exception:
        pass

    # global_regression.csv
    try:
        gr = summary.get("global_regression") or {}
        rows = []
        for field in ("xy", "corot_z", "abs_z", "xyz"):
            m = dict(gr.get(field) or {})
            if not m:
                continue
            rows.append({"field": field, **m})
        if rows:
            cols = ["field"] + sorted({k for r in rows for k in r.keys() if k != "field"})
            with open(out_dir / "summary_global_regression.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                for r in rows:
                    w.writerow({k: r.get(k, None) for k in cols})
    except Exception:
        pass

    # per_sample.csv: 只导出最关键的 init/final 误差 + gain
    try:
        rows = []
        for r in per_sample:
            base = dict((r or {}).get("baseline_best") or {})
            final = dict((r or {}).get("final") or {})
            imp = dict((r or {}).get("improvement") or {})
            rows.append(
                {
                    "sample_index": int((r or {}).get("index", -1)),
                    "init_err_xy": base.get("err_xy"),
                    "init_err_z_corot": base.get("err_z_corot"),
                    "init_err_z_abs": base.get("err_z_abs"),
                    "init_err_xyz": base.get("err_xyz"),
                    "init_err_xyz_scaled": base.get("err_xyz_scaled"),
                    "final_err_xy": final.get("err_xy"),
                    "final_err_z_corot": final.get("err_z_corot"),
                    "final_err_z_abs": final.get("err_z_abs"),
                    "final_err_xyz": final.get("err_xyz"),
                    "final_err_xyz_scaled": final.get("err_xyz_scaled"),
                    "material_accuracy": final.get("material_accuracy"),
                    "err_xyz_gain": imp.get("err_xyz_gain"),
                    "err_xy_gain": imp.get("err_xy_gain"),
                    "err_z_corot_gain": imp.get("err_z_corot_gain"),
                    "err_z_abs_gain": imp.get("err_z_abs_gain"),
                }
            )
        cols = [
            "sample_index",
            "init_err_xy",
            "init_err_z_corot",
            "init_err_z_abs",
            "init_err_xyz",
            "init_err_xyz_scaled",
            "final_err_xy",
            "final_err_z_corot",
            "final_err_z_abs",
            "final_err_xyz",
            "final_err_xyz_scaled",
            "material_accuracy",
            "err_xyz_gain",
            "err_xy_gain",
            "err_z_corot_gain",
            "err_z_abs_gain",
        ]
        with open(out_dir / "per_sample_metrics.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, None) for k in cols})
    except Exception:
        pass


def _read_strategy_csv(path: Path) -> List[Dict]:
    with open(path, "r", encoding="utf-8", newline="") as f:
        r = csv.DictReader(f)
        return list(r)


def _to_float(x: object) -> float:
    try:
        if x is None:
            return float("nan")
        s = str(x).strip()
        if s == "" or s.lower() == "nan":
            return float("nan")
        return float(s)
    except Exception:
        return float("nan")


def _to_int(x: object, default: int = 0) -> int:
    try:
        if x is None:
            return default
        s = str(x).strip()
        if s == "":
            return default
        return int(float(s))
    except Exception:
        return default


def _to_bool(x: object) -> bool:
    s = str(x).strip().lower()
    return s in {"1", "true", "yes", "y", "t"}


def _write_csv(path: Path, rows: List[Dict], cols: List[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, None) for k in cols})


def _apply_plot_style(cfg: Dict) -> None:
    style = str(cfg.get("plot_style", "paper")).strip().lower()
    theme = str(cfg.get("plot_theme", "")).strip()

    # theme (best effort)
    if theme:
        try:
            if theme == "seaborn-whitegrid":
                plt.style.use("seaborn-v0_8-whitegrid")
            else:
                plt.style.use(theme)
        except Exception:
            pass

    font_family = cfg.get("plot_font_family", ["DejaVu Sans"])
    if isinstance(font_family, str):
        font_family = [font_family]
    if not isinstance(font_family, list) or len(font_family) == 0:
        font_family = ["DejaVu Sans"]

    if style in {"nc", "nature", "science"}:
        plt.rcParams.update(
            {
                "font.family": "sans-serif",
                "font.sans-serif": font_family,
                "font.size": 8.5,
                "axes.titlesize": 9.5,
                "axes.labelsize": 9.0,
                "xtick.labelsize": 8.0,
                "ytick.labelsize": 8.0,
                "legend.fontsize": 8.0,
                "axes.spines.top": False,
                "axes.spines.right": False,
                "axes.linewidth": 0.8,
                "axes.grid": False,
                "xtick.direction": "out",
                "ytick.direction": "out",
                "xtick.major.size": 3.0,
                "ytick.major.size": 3.0,
                "xtick.major.width": 0.8,
                "ytick.major.width": 0.8,
                "lines.linewidth": 1.2,
                "lines.markersize": 4.0,
                "figure.facecolor": "white",
                "axes.facecolor": "white",
                "savefig.facecolor": "white",
                "savefig.transparent": True,
                "axes.unicode_minus": False,
                "svg.fonttype": "none",  # keep text editable in svg
                "pdf.fonttype": 42,
                "ps.fonttype": 42,
                "mathtext.fontset": "dejavusans",
            }
        )
        return

    if style != "paper":
        return

    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": font_family,
            "font.size": 10,
            "axes.titlesize": 12,
            "axes.labelsize": 11,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.fontsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "--",
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "savefig.transparent": True,
            "axes.unicode_minus": False,
            "svg.fonttype": "none",  # keep text editable in svg
        }
    )


def _pretty_strategy_label(s: str) -> str:
    s0 = str(s).strip()
    mapping = {
        "init_best_top1": "Init(top1)",
        "grad+discrete_topk_no_tol": "G+D (topK)",
        "grad+discrete_topk_no_tv": "G+D (topK, noTV)",
        "grad+discrete+ga_topk_no_tol": "G+D+GA (topK)",
        "primary_grad+discrete": "Primary + refine",
    }
    if s0 in mapping:
        return mapping[s0]
    t = s0.replace("_", " ")
    t = t.replace("grad+discrete+ga", "G+D+GA")
    t = t.replace("grad+discrete", "G+D")
    t = t.replace("grad", "G")
    t = t.replace("topk", "topK")
    return t


def _pretty_pool_label(pool: str) -> str:
    p = str(pool).strip().lower()
    if p == "ensemble":
        return "Diffusion-init"
    if p == "random":
        return "Random-init"
    return p


def _strategy_effects_table(
    rows: List[Dict],
    *,
    pools: List[str],
    strategies: List[str],
    metric_col: str,
) -> List[Dict]:
    out: List[Dict] = []
    for pool in pools:
        for s in strategies:
            vals = [_to_float(r.get(metric_col)) for r in rows if r.get("candidate_pool_mode") == pool and r.get("strategy") == s and (not r.get("has_error"))]
            vals = [v for v in vals if np.isfinite(v)]
            times = [_to_float(r.get("time_sec")) for r in rows if r.get("candidate_pool_mode") == pool and r.get("strategy") == s and (not r.get("has_error"))]
            times = [v for v in times if np.isfinite(v)]
            n_all = sum(1 for r in rows if r.get("candidate_pool_mode") == pool and r.get("strategy") == s)
            n_ok = len(vals)
            row = {
                "candidate_pool_mode": pool,
                "strategy": s,
                "strategy_label": _pretty_strategy_label(s),
                "n_total": int(n_all),
                "n_ok": int(n_ok),
                "success_rate": float(n_ok / max(1, n_all)),
                "err_mean": float(np.mean(vals)) if vals else float("nan"),
                "err_median": float(np.median(vals)) if vals else float("nan"),
                "err_p90": float(np.percentile(vals, 90)) if len(vals) > 0 else float("nan"),
                "time_mean": float(np.mean(times)) if times else float("nan"),
                "time_median": float(np.median(times)) if times else float("nan"),
                "time_p90": float(np.percentile(times, 90)) if len(times) > 0 else float("nan"),
            }
            out.append(row)
    return out


def _apply_run_mode(cfg: Dict) -> Dict:
    """
    Apply high-level run modes so the user can run without manually editing many fields.
    """
    out = dict(cfg)
    mode = str(out.get("run_mode", "ablation_main")).strip().lower()

    # Common defaults for this paper setup
    out.setdefault("topk_candidates", 5)
    out.setdefault("candidate_pool_total_candidates", 50)

    # Keep GA time limit consistent with config (GA-only / +GA variants)
    ga_only_t = float(out.get("ga_only_time_limit_sec", 60.0))
    try:
        for s in (out.get("strategies") or []):
            if not isinstance(s, dict):
                continue
            if str(s.get("name", "")).strip() in {
                "ga_only_top1",
                "ga_then_grad+discrete_top1_no_tol",
                "grad+discrete+ga_topk_no_tol",
                "ga_then_grad+discrete_topk_no_tol",
            }:
                over = s.get("overrides") or {}
                if isinstance(over, dict):
                    ga = over.get("ga_refine") or {}
                    if isinstance(ga, dict):
                        ga["max_time_sec"] = float(ga_only_t)
                        over["ga_refine"] = ga
                        s["overrides"] = over
    except Exception:
        pass

    if mode in {"random_only", "random"}:
        # Only run random candidate pool + optimization (no ablation/compare)
        out["compare_strategies"] = False
        out["compare_candidate_pools"] = False
        out["ablation_plots_enabled"] = False
        out["auto_plot_results"] = False
        out["primary_candidate_pool_mode"] = "random"
        out["candidate_pool_modes"] = ["random"]
        out["candidate_pool_total_candidates"] = int(out.get("candidate_pool_total_candidates", 50))
        # Random baseline should follow the same G+D pipeline; disable GA explicitly.
        out["refine_strategy"] = "grad+discrete"
        out.setdefault("discrete_refine", {})
        if isinstance(out["discrete_refine"], dict):
            out["discrete_refine"]["enabled"] = True
        out.setdefault("ga_refine", {})
        if isinstance(out["ga_refine"], dict):
            out["ga_refine"]["enabled"] = False
        # Auto-suffix output_dir for random-only runs
        try:
            od = Path(str(out.get("output_dir", "")).strip())
            if od.name:
                out["output_dir"] = str(od.with_name(f"{od.name}_random_only"))
        except Exception:
            pass
        # keep refine_strategy / topk_candidates as configured
        return out

    if mode in {"ablation_only_g_d_ga", "ablation_g_d_ga_only"}:
        out["compare_strategies"] = True
        out["compare_candidate_pools"] = True
        out["candidate_pool_modes"] = ["single_model", "random"]
        out["candidate_pool_total_candidates"] = int(out.get("candidate_pool_total_candidates", 50))
        out["topk_candidates"] = 1

        only_methods = list(out.get("ablation_only_g_d_ga_methods", []))
        out["ablation_methods_main"] = only_methods
        if only_methods:
            out["ablation_method_baseline_key"] = str(only_methods[0].get("key", "g_only"))
        out["ablation_methods_supp_ga"] = []
        out["ablation_methods_components"] = []
        out["ablation_plot_kinds"] = ["main_methods", "main_efficiency"]

        out["strategies"] = [
            {
                "name": "grad+discrete_top1_no_tol",
                "start": "top1",
                "use_tolerance_map": False,
                "pools": ["single_model", "random"],
                "overrides": {
                    "refine_strategy": "grad+discrete",
                    "topk_candidates": 1,
                    "ga_refine": {"enabled": False},
                    "discrete_refine": {"enabled": True},
                },
            },
            {
                "name": "grad_top1_no_tol",
                "start": "top1",
                "use_tolerance_map": False,
                "pools": ["single_model"],
                "overrides": {
                    "refine_strategy": "grad",
                    "topk_candidates": 1,
                    "ga_refine": {"enabled": False},
                    "discrete_refine": {"enabled": False},
                },
            },
            {
                "name": "discrete_top1_no_tol",
                "start": "top1",
                "use_tolerance_map": False,
                "pools": ["single_model"],
                "overrides": {
                    "refine_strategy": "discrete",
                    "topk_candidates": 1,
                    "grad_steps": 0,
                    "ga_refine": {"enabled": False},
                    "discrete_refine": {"enabled": True},
                },
            },
            {
                "name": "grad+discrete_topk_no_tol",
                "start": "topk",
                "use_tolerance_map": False,
                "pools": ["single_model"],
                "overrides": {
                    "refine_strategy": "grad+discrete",
                    "topk_candidates": 5,
                    "ga_refine": {"enabled": False},
                    "discrete_refine": {"enabled": True},
                },
            },
            {
                "name": "ga_only_top1",
                "start": "top1",
                "use_tolerance_map": False,
                "pools": ["single_model"],
                "overrides": {
                    "refine_strategy": "ga",
                    "topk_candidates": 1,
                    "grad_steps": 0,
                    "discrete_refine": {"enabled": False},
                    "ga_refine": {"enabled": True},
                },
            },
        ]
        return out

    if mode in {"topk_gd_only", "topk_grad_discrete_only"}:
        out["compare_strategies"] = False
        out["compare_candidate_pools"] = False
        out["ablation_plots_enabled"] = False
        out["auto_plot_results"] = False
        out["primary_candidate_pool_mode"] = "single_model"
        out["refine_strategy"] = "grad+discrete"
        out["topk_candidates"] = int(out.get("topk_candidates", 5))
        out.setdefault("discrete_refine", {})
        if isinstance(out["discrete_refine"], dict):
            out["discrete_refine"]["enabled"] = True
        out.setdefault("ga_refine", {})
        if isinstance(out["ga_refine"], dict):
            out["ga_refine"]["enabled"] = False
        out["candidate_pool_modes"] = ["single_model"]
        out["candidate_pool_total_candidates"] = int(out.get("candidate_pool_total_candidates", 50))
        return out

    # ablation_main: ensure we have the needed pools for method-level plots
    if mode in {"ablation_main", "ablation"}:
        out["compare_strategies"] = True
        out["compare_candidate_pools"] = bool(out.get("compare_candidate_pools", False))
        if bool(out.get("compare_candidate_pools", False)):
            out["candidate_pool_modes"] = ["single_model", "random"]
        out["candidate_pool_total_candidates"] = int(out.get("candidate_pool_total_candidates", 50))
        out["topk_candidates"] = int(out.get("topk_candidates", 5))
        return out

    return out


def _pool_delta_table(effects: List[Dict], *, pools: List[str], baseline_pool: str = "single_model") -> List[Dict]:
    """
    Compute (other_pool - baseline_pool) deltas for error/time, per strategy.
    """
    by = {(str(r.get("candidate_pool_mode")), str(r.get("strategy"))): r for r in effects}
    out: List[Dict] = []
    for pool in pools:
        if pool == baseline_pool:
            continue
        strategies = sorted({k[1] for k in by.keys()})
        for s in strategies:
            a = by.get((baseline_pool, s), {})
            b = by.get((pool, s), {})
            if not a or not b:
                continue
            out.append(
                {
                    "strategy": s,
                    "strategy_label": _pretty_strategy_label(s),
                    "baseline_pool": baseline_pool,
                    "pool": pool,
                    "delta_err_mean": _to_float(b.get("err_mean")) - _to_float(a.get("err_mean")),
                    "delta_time_mean": _to_float(b.get("time_mean")) - _to_float(a.get("time_mean")),
                    "delta_err_median": _to_float(b.get("err_median")) - _to_float(a.get("err_median")),
                    "delta_time_median": _to_float(b.get("time_median")) - _to_float(a.get("time_median")),
                    "err_ratio_mean": (_to_float(b.get("err_mean")) / max(1e-12, _to_float(a.get("err_mean")))),
                    "time_ratio_mean": (_to_float(b.get("time_mean")) / max(1e-12, _to_float(a.get("time_mean")))),
                }
            )
    return out


def _effects_vs_baseline(
    effects: List[Dict],
    *,
    pools: List[str],
    strategies: List[str],
    baseline_strategy: str,
) -> List[Dict]:
    by = {(str(r.get("candidate_pool_mode")), str(r.get("strategy"))): r for r in effects}
    out: List[Dict] = []
    for pool in pools:
        base = by.get((pool, baseline_strategy))
        if not base:
            continue
        b_err = _to_float(base.get("err_mean"))
        b_time = _to_float(base.get("time_mean"))
        for s in strategies:
            r = by.get((pool, s))
            if not r:
                continue
            err = _to_float(r.get("err_mean"))
            t = _to_float(r.get("time_mean"))
            improve = float(b_err - err) if (np.isfinite(b_err) and np.isfinite(err)) else float("nan")
            extra_t = float(t - b_time) if (np.isfinite(b_time) and np.isfinite(t)) else float("nan")
            out.append(
                {
                    "candidate_pool_mode": pool,
                    "baseline_strategy": baseline_strategy,
                    "strategy": s,
                    "strategy_label": _pretty_strategy_label(s),
                    "baseline_err_mean": b_err,
                    "baseline_time_mean": b_time,
                    "err_mean": err,
                    "time_mean": t,
                    "err_improvement_mean": improve,
                    "extra_time_mean": extra_t,
                    "improve_per_extra_sec": (improve / max(1e-12, extra_t)) if (np.isfinite(improve) and np.isfinite(extra_t) and extra_t > 0) else float("nan"),
                }
            )
    return out


def _plot_summary_error_time(
    rows: List[Dict],
    plots_dir: Path,
    *,
    cfg: Dict,
    pools: List[str],
    strategies: List[str],
    metric_col: str,
    metric_label: str,
) -> None:
    ok = [r for r in rows if (not r.get("has_error"))]

    c_ens = _palette(cfg, "ensemble", "#4C78A8")
    c_rnd = _palette(cfg, "random", "#7F7F7F")
    c_line = _palette(cfg, "line", "#A0A0A0")
    time_log = bool(cfg.get("time_log_scale", False))
    show_points = bool(cfg.get("summary_show_points", False))
    pt_alpha = float(cfg.get("plot_point_alpha", 0.25))
    pt_size = float(cfg.get("plot_point_size", 8))
    ci_z = float(cfg.get("summary_ci_z", 1.96))

    fig, axes = plt.subplots(2, 1, figsize=(max(8.6, 1.08 * len(strategies)), 5.3), sharex=True)
    ax_err, ax_time = axes[0], axes[1]

    x = np.arange(len(strategies), dtype=np.float32)
    offsets = {pools[0]: -0.18, pools[1]: +0.18} if len(pools) >= 2 else {pools[0]: 0.0}

    all_err: List[float] = []
    all_time: List[float] = []
    for pool in pools:
        col = c_ens if pool == "ensemble" else (c_rnd if pool == "random" else "#888888")
        off = float(offsets.get(pool, 0.0))

        for si, s in enumerate(strategies):
            vals_e = [_to_float(r.get(metric_col)) for r in ok if r.get("candidate_pool_mode") == pool and r.get("strategy") == s]
            vals_e = [v for v in vals_e if np.isfinite(v)]
            vals_t = [_to_float(r.get("time_sec")) for r in ok if r.get("candidate_pool_mode") == pool and r.get("strategy") == s]
            vals_t = [v for v in vals_t if np.isfinite(v)]
            all_err.extend(vals_e)
            all_time.extend(vals_t)

            if vals_e:
                m = float(np.mean(vals_e))
                se = float(np.std(vals_e) / np.sqrt(max(1, len(vals_e))))
                ax_err.errorbar(
                    x[si] + off,
                    m,
                    yerr=ci_z * se,
                    fmt="o",
                    color=col,
                    ecolor=col,
                    elinewidth=1.0,
                    capsize=2.5,
                    markersize=4.5,
                    zorder=3,
                )
                if show_points and len(vals_e) > 1:
                    rng = np.random.default_rng(0)
                    jitter = rng.uniform(-0.06, 0.06, size=len(vals_e)).astype(np.float32)
                    ax_err.scatter(
                        np.full((len(vals_e),), x[si] + off, dtype=np.float32) + jitter,
                        np.asarray(vals_e, dtype=np.float32),
                        s=pt_size,
                        c=col,
                        alpha=pt_alpha,
                        edgecolors="none",
                        zorder=2,
                    )

            if vals_t:
                m = float(np.mean(vals_t))
                se = float(np.std(vals_t) / np.sqrt(max(1, len(vals_t))))
                ax_time.errorbar(
                    x[si] + off,
                    m,
                    yerr=ci_z * se,
                    fmt="o",
                    color=col,
                    ecolor=col,
                    elinewidth=1.0,
                    capsize=2.5,
                    markersize=4.5,
                    zorder=3,
                )
                if show_points and len(vals_t) > 1:
                    rng = np.random.default_rng(0)
                    jitter = rng.uniform(-0.06, 0.06, size=len(vals_t)).astype(np.float32)
                    ax_time.scatter(
                        np.full((len(vals_t),), x[si] + off, dtype=np.float32) + jitter,
                        np.asarray(vals_t, dtype=np.float32),
                        s=pt_size,
                        c=col,
                        alpha=pt_alpha,
                        edgecolors="none",
                        zorder=2,
                    )

    ax_err.set_ylabel(metric_label)
    ax_time.set_ylabel("time_sec (mean ± 95% CI)")
    if time_log:
        ax_time.set_yscale("log")
    else:
        _set_nice_ylims(ax_time, all_time)
    _set_nice_ylims(ax_err, all_err)

    ax_time.set_xticks(x)
    ax_time.set_xticklabels([_pretty_strategy_label(s) for s in strategies], rotation=18, ha="right")
    ax_err.axhline(float(np.nanmin(all_err)) if all_err else 0.0, color=c_line, lw=0.0)  # keep style consistent

    from matplotlib.patches import Patch

    handles = []
    for pool in pools:
        col = c_ens if pool == "ensemble" else (c_rnd if pool == "random" else "#888888")
        handles.append(Patch(facecolor=col, edgecolor=col, alpha=0.85, label=_pretty_pool_label(pool)))
    ax_err.legend(handles=handles, frameon=False, loc="best")

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"summary_error_time.{ext}", bbox_inches="tight")
    plt.close(fig)


def _plot_efficiency_tradeoff(
    effects: List[Dict],
    plots_dir: Path,
    *,
    cfg: Dict,
    pools: List[str],
    strategies: List[str],
    baseline_strategy: str,
) -> None:
    """
    Scatter: x = mean extra time (vs baseline), y = mean error improvement (baseline_err - err).
    """
    by = {(str(r.get("candidate_pool_mode")), str(r.get("strategy"))): r for r in effects}
    fig, ax = plt.subplots(1, 1, figsize=(6.2, 4.4))
    c_ens = _palette(cfg, "ensemble", "#4C78A8")
    c_rnd = _palette(cfg, "random", "#F58518")
    c_line = _palette(cfg, "line", "#A0A0A0")

    xs: List[float] = []
    ys: List[float] = []
    for pool in pools:
        base = by.get((pool, baseline_strategy))
        if not base:
            continue
        base_err = _to_float(base.get("err_mean"))
        base_time = _to_float(base.get("time_mean"))
        if not (np.isfinite(base_err) and np.isfinite(base_time)):
            continue
        col = c_ens if pool == "ensemble" else (c_rnd if pool == "random" else "#888888")
        for s in strategies:
            if s == baseline_strategy:
                continue
            r = by.get((pool, s))
            if not r:
                continue
            err = _to_float(r.get("err_mean"))
            t = _to_float(r.get("time_mean"))
            if not (np.isfinite(err) and np.isfinite(t)):
                continue
            extra_t = float(t - base_time)
            improve = float(base_err - err)  # positive is better
            xs.append(extra_t)
            ys.append(improve)
            ax.scatter(extra_t, improve, s=55, c=col, alpha=0.95, edgecolors="white", linewidths=0.7, zorder=3)
            ax.text(extra_t, improve, f"  {_pretty_strategy_label(s)}", fontsize=8.0, ha="left", va="center")

    ax.axhline(0.0, color=c_line, lw=0.9, alpha=0.8)
    ax.axvline(0.0, color=c_line, lw=0.9, alpha=0.8)
    ax.set_xlabel("extra time_sec (mean, vs Init(top1))")
    ax.set_ylabel("error improvement (mean, Init - strategy)")
    _set_nice_ylims(ax, ys)
    ax.grid(False)

    from matplotlib.patches import Patch

    handles = []
    for pool in pools:
        col = c_ens if pool == "ensemble" else (c_rnd if pool == "random" else "#888888")
        handles.append(Patch(facecolor=col, edgecolor=col, alpha=0.85, label=_pretty_pool_label(pool)))
    ax.legend(handles=handles, frameon=False, loc="best")

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"efficiency_tradeoff.{ext}", bbox_inches="tight")
    plt.close(fig)


def _normalize_method_specs(specs: object) -> List[Dict]:
    if not isinstance(specs, list):
        return []
    out: List[Dict] = []
    for s in specs:
        if not isinstance(s, dict):
            continue
        key = str(s.get("key", "")).strip()
        label = str(s.get("label", key)).strip() or key
        pool = str(s.get("pool", "")).strip().lower()
        strategy = str(s.get("strategy", "")).strip()
        if key == "" or pool == "" or strategy == "":
            continue
        out.append({"key": key, "label": label, "pool": pool, "strategy": strategy})
    return out


def _collect_method_data(rows: List[Dict], *, methods: List[Dict], metric_col: str) -> List[Dict]:
    """
    Build per-sample rows for each method spec (pool+strategy).
    Deduplicate by (method_key, sample_index) using best metric.
    """
    by: Dict[Tuple[str, int], Dict] = {}
    for m in methods:
        mkey = str(m["key"])
        pool = str(m["pool"])
        strat = str(m["strategy"])
        for r in rows:
            if bool(r.get("has_error")):
                continue
            if str(r.get("candidate_pool_mode", "")).strip().lower() != pool:
                continue
            if str(r.get("strategy", "")).strip() != strat:
                continue
            sid = _to_int(r.get("sample_index"), default=-1)
            err = _to_float(r.get(metric_col))
            t = _to_float(r.get("time_sec"))
            if not (np.isfinite(err) and np.isfinite(t) and sid >= 0):
                continue
            key = (mkey, sid)
            rec = {
                "method_key": mkey,
                "method_label": str(m.get("label", mkey)),
                "candidate_pool_mode": pool,
                "strategy": strat,
                "sample_index": int(sid),
                "err": float(err),
                "time_sec": float(t),
            }
            if key not in by or float(err) < float(by[key]["err"]):
                by[key] = rec
    return list(by.values())


def _summarize_method_data(method_rows: List[Dict]) -> List[Dict]:
    by: Dict[str, List[Dict]] = {}
    for r in method_rows:
        by.setdefault(str(r["method_key"]), []).append(r)

    out: List[Dict] = []
    for k, rows in by.items():
        err = np.asarray([_to_float(x.get("err")) for x in rows], dtype=np.float64)
        err = err[np.isfinite(err)]
        tt = np.asarray([_to_float(x.get("time_sec")) for x in rows], dtype=np.float64)
        tt = tt[np.isfinite(tt)]
        n = int(min(err.size, tt.size))
        if n == 0:
            continue
        out.append(
            {
                "method_key": k,
                "method_label": str(rows[0].get("method_label", k)),
                "candidate_pool_mode": str(rows[0].get("candidate_pool_mode", "")),
                "strategy": str(rows[0].get("strategy", "")),
                "n": int(len(rows)),
                "err_mean": float(np.mean(err)),
                "err_std": float(np.std(err)),
                "err_p50": float(np.percentile(err, 50)),
                "err_p90": float(np.percentile(err, 90)),
                "time_mean": float(np.mean(tt)),
                "time_std": float(np.std(tt)),
                "time_p50": float(np.percentile(tt, 50)),
                "time_p90": float(np.percentile(tt, 90)),
            }
        )
    return out


def _plot_methods_error_time(
    *,
    cfg: Dict,
    plots_dir: Path,
    method_summary: List[Dict],
    metric_label: str,
    out_name: str,
) -> None:
    ci_z = float(cfg.get("summary_ci_z", 1.96))
    show_titles = bool(cfg.get("plot_show_titles", False))
    time_log = bool(cfg.get("time_log_scale", False))

    keys = [r["method_key"] for r in method_summary]
    labels = [r["method_label"] for r in method_summary]
    x = np.arange(len(keys), dtype=np.float32)

    fig, axes = plt.subplots(2, 1, figsize=(max(8.4, 1.10 * len(keys)), 5.2), sharex=True)
    ax_err, ax_time = axes[0], axes[1]

    all_err = []
    all_time = []
    for i, r in enumerate(method_summary):
        pool = str(r.get("candidate_pool_mode", "")).strip().lower()
        col = _palette(cfg, pool, _palette(cfg, "ensemble", "#1F77B4"))
        n = max(1, int(r.get("n", 1)))
        err_mean = float(r["err_mean"])
        err_ci = ci_z * float(r["err_std"]) / np.sqrt(n)
        t_mean = float(r["time_mean"])
        t_ci = ci_z * float(r["time_std"]) / np.sqrt(n)
        all_err.append(err_mean)
        all_time.append(t_mean)

        ax_err.errorbar(
            x[i],
            err_mean,
            yerr=err_ci,
            fmt="o",
            color=col,
            ecolor=col,
            elinewidth=1.0,
            capsize=2.5,
            markersize=4.5,
        )
        ax_time.errorbar(
            x[i],
            t_mean,
            yerr=t_ci,
            fmt="o",
            color=col,
            ecolor=col,
            elinewidth=1.0,
            capsize=2.5,
            markersize=4.5,
        )

    ax_err.set_ylabel(metric_label)
    ax_time.set_ylabel("total time (s)")
    if time_log:
        ax_time.set_yscale("log")
    else:
        _set_nice_ylims(ax_time, all_time)
    _set_nice_ylims(ax_err, all_err)
    ax_time.set_xticks(x)
    ax_time.set_xticklabels(labels, rotation=18, ha="right")
    if show_titles:
        ax_err.set_title("Error (mean ± 95% CI)")
        ax_time.set_title("Total time (mean ± 95% CI)")

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"{out_name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def _plot_methods_efficiency(
    *,
    cfg: Dict,
    plots_dir: Path,
    method_summary: List[Dict],
    baseline_key: str,
    metric_label: str,
    out_name: str,
) -> None:
    by = {str(r["method_key"]): r for r in method_summary}
    base = by.get(str(baseline_key))
    if not base:
        return
    base_err = float(base["err_mean"])
    base_time = float(base["time_mean"])

    fig, ax = plt.subplots(1, 1, figsize=(6.2, 4.3))
    c_line = _palette(cfg, "line", "#A0A0A0")

    xs: List[float] = []
    ys: List[float] = []
    for r in method_summary:
        k = str(r["method_key"])
        if k == str(baseline_key):
            continue
        err = float(r["err_mean"])
        t = float(r["time_mean"])
        if not (np.isfinite(err) and np.isfinite(t)):
            continue
        extra_t = t - base_time
        improve = base_err - err
        pool = str(r.get("candidate_pool_mode", "")).strip().lower()
        col = _palette(cfg, pool, _palette(cfg, "ensemble", "#1F77B4"))
        xs.append(extra_t)
        ys.append(improve)
        ax.scatter(extra_t, improve, s=55, c=col, alpha=0.95, edgecolors="white", linewidths=0.7, zorder=3)
        ax.text(extra_t, improve, f"  {r['method_label']}", fontsize=8.0, ha="left", va="center")

    ax.axhline(0.0, color=c_line, lw=0.9, alpha=0.85)
    ax.axvline(0.0, color=c_line, lw=0.9, alpha=0.85)
    ax.set_xlabel("extra total time (s) vs Inverse(top1)")
    ax.set_ylabel(f"error improvement vs Inverse(top1)  (Δ{metric_label})")
    _set_nice_ylims(ax, ys)
    ax.grid(False)

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"{out_name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def _palette(cfg: Dict, key: str, default: str) -> str:
    pal = cfg.get("plot_palette", {}) if isinstance(cfg.get("plot_palette", {}), dict) else {}
    return str(pal.get(key, default))


def _set_nice_ylims(ax: plt.Axes, ys: List[float]) -> None:
    arr = np.asarray([y for y in ys if np.isfinite(y)], dtype=np.float64)
    if arr.size == 0:
        return
    lo = float(np.percentile(arr, 2))
    hi = float(np.percentile(arr, 98))
    if not np.isfinite(lo) or not np.isfinite(hi):
        return
    if hi <= lo:
        pad = 0.05 * (abs(hi) + 1e-6)
        ax.set_ylim(lo - pad, hi + pad)
        return
    pad = 0.08 * (hi - lo)
    ax.set_ylim(lo - pad, hi + pad)


def _normalize_strategy_rows(rows: List[Dict]) -> List[Dict]:
    out: List[Dict] = []
    for r in rows:
        rr = dict(r)
        rr["sample_index"] = _to_int(rr.get("sample_index"), default=-1)
        rr["candidate_pool_mode"] = str(rr.get("candidate_pool_mode", "")).strip()
        rr["candidate_pool_tag"] = str(rr.get("candidate_pool_tag", "")).strip()
        rr["strategy"] = str(rr.get("strategy", "")).strip()
        rr["ga_enabled"] = _to_bool(rr.get("ga_enabled"))
        rr["discrete_enabled"] = _to_bool(rr.get("discrete_enabled"))
        rr["time_sec"] = _to_float(rr.get("time_sec"))
        rr["material_accuracy"] = _to_float(rr.get("material_accuracy"))
        rr["err_xy"] = _to_float(rr.get("err_xy"))
        rr["err_z_corot"] = _to_float(rr.get("err_z_corot"))
        rr["err_z_abs"] = _to_float(rr.get("err_z_abs"))
        rr["err_xyz_unscaled"] = _to_float(rr.get("err_xyz_unscaled"))
        rr["err_xyz_scaled"] = _to_float(rr.get("err_xyz_scaled"))
        rr["error"] = str(rr.get("error", "") or "").strip()
        rr["has_error"] = bool(rr["error"])
        out.append(rr)
    return out


def _group_mean_std(rows: List[Dict], *, key_cols: List[str], metric_col: str) -> List[Dict]:
    groups: Dict[Tuple, List[float]] = {}
    for r in rows:
        if bool(r.get("has_error")):
            continue
        v = _to_float(r.get(metric_col))
        if not np.isfinite(v):
            continue
        key = tuple(r.get(k, "") for k in key_cols)
        groups.setdefault(key, []).append(float(v))
    out: List[Dict] = []
    for key, vals in groups.items():
        arr = np.asarray(vals, dtype=np.float64)
        row = {k: key[i] for i, k in enumerate(key_cols)}
        row.update(
            {
                "n": int(arr.size),
                "mean": float(np.mean(arr)),
                "std": float(np.std(arr)),
                "p50": float(np.percentile(arr, 50)),
                "min": float(np.min(arr)),
                "max": float(np.max(arr)),
            }
        )
        out.append(row)
    return out


def _compute_ablation_deltas(
    rows: List[Dict],
    *,
    metric_col: str,
    strategies_focus: List[str],
    no_ga_strategy: str,
    ga_strategy: str,
) -> List[Dict]:
    ok = [r for r in rows if (not r.get("has_error")) and np.isfinite(_to_float(r.get(metric_col)))]
    by = {}
    for r in ok:
        key = (int(r["sample_index"]), str(r["candidate_pool_mode"]), str(r["strategy"]))
        by[key] = float(_to_float(r.get(metric_col)))

    out: List[Dict] = []
    for s in strategies_focus:
        sample_ids = sorted(set(k[0] for k in by.keys() if k[2] == s and k[1] in {"ensemble", "random"}))
        for sid in sample_ids:
            e = by.get((sid, "ensemble", s), float("nan"))
            rr = by.get((sid, "random", s), float("nan"))
            if not (np.isfinite(e) and np.isfinite(rr)):
                continue
            out.append(
                {
                    "kind": "random_minus_ensemble",
                    "sample_index": int(sid),
                    "strategy": s,
                    "ensemble": float(e),
                    "random": float(rr),
                    "delta": float(rr - e),
                }
            )

    for pool in ("ensemble", "random"):
        sample_ids = sorted(set(k[0] for k in by.keys() if k[1] == pool and k[2] in {no_ga_strategy, ga_strategy}))
        for sid in sample_ids:
            a = by.get((sid, pool, no_ga_strategy), float("nan"))
            b = by.get((sid, pool, ga_strategy), float("nan"))
            if not (np.isfinite(a) and np.isfinite(b)):
                continue
            out.append(
                {
                    "kind": "ga_minus_noga",
                    "sample_index": int(sid),
                    "candidate_pool_mode": pool,
                    "no_ga": float(a),
                    "with_ga": float(b),
                    "delta": float(b - a),
                }
            )
    return out


def _plot_ablation_pool_compare(
    rows: List[Dict],
    plots_dir: Path,
    *,
    strategies: List[str],
    metric_col: str,
    metric_label: str,
) -> None:
    ok = [r for r in rows if (not r["has_error"]) and np.isfinite(_to_float(r.get(metric_col)))]
    pools = ["ensemble", "random"]
    fig, ax = plt.subplots(1, 1, figsize=(max(8.5, 1.35 * len(strategies)), 5.0))
    x = np.arange(len(strategies), dtype=np.float32)
    width = 0.38
    for pi, pool in enumerate(pools):
        means = []
        for s in strategies:
            vals = [_to_float(r.get(metric_col)) for r in ok if r["candidate_pool_mode"] == pool and r["strategy"] == s]
            vals = [v for v in vals if np.isfinite(v)]
            means.append(float(np.mean(vals)) if vals else float("nan"))
        offset = (-0.5 + pi) * width
        ax.bar(x + offset, means, width=width, label=pool, alpha=0.85)
        for si, s in enumerate(strategies):
            vals = [_to_float(r.get(metric_col)) for r in ok if r["candidate_pool_mode"] == pool and r["strategy"] == s]
            vals = [v for v in vals if np.isfinite(v)]
            if not vals:
                continue
            xs = np.full((len(vals),), x[si] + offset, dtype=np.float32)
            ys = np.asarray(vals, dtype=np.float32)
            ax.scatter(xs, ys, s=20, c="k", alpha=0.65, zorder=5)
    ax.set_xticks(x)
    ax.set_xticklabels(strategies, rotation=18, ha="right")
    ax.set_ylabel(metric_label)
    ax.set_title("Candidate pool ablation (diffusion-init vs random-init)")
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend()
    plt.tight_layout()
    fig.savefig(plots_dir / "pool_compare.svg", bbox_inches="tight")
    plt.close(fig)


def _plot_ablation_ga(
    rows: List[Dict],
    plots_dir: Path,
    *,
    metric_col: str,
    metric_label: str,
    no_ga_strategy: str,
    ga_strategy: str,
) -> None:
    ok = [r for r in rows if (not r["has_error"]) and np.isfinite(_to_float(r.get(metric_col)))]
    pools = ["ensemble", "random"]
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.3), sharey=True)
    for ax, pool in zip(axes, pools):
        a = {r["sample_index"]: _to_float(r.get(metric_col)) for r in ok if r["candidate_pool_mode"] == pool and r["strategy"] == no_ga_strategy}
        b = {r["sample_index"]: _to_float(r.get(metric_col)) for r in ok if r["candidate_pool_mode"] == pool and r["strategy"] == ga_strategy}
        common = sorted(set(a.keys()) & set(b.keys()))
        common = [i for i in common if np.isfinite(a.get(i, float("nan"))) and np.isfinite(b.get(i, float("nan")))]
        if not common:
            ax.set_title(f"{pool} (no data)")
            continue
        xs0 = np.zeros(len(common), dtype=np.float32)
        xs1 = np.ones(len(common), dtype=np.float32)
        y0 = np.asarray([a[i] for i in common], dtype=np.float32)
        y1 = np.asarray([b[i] for i in common], dtype=np.float32)
        for i in range(len(common)):
            ax.plot([xs0[i], xs1[i]], [y0[i], y1[i]], color="0.5", lw=1.0, alpha=0.7)
        ax.scatter(xs0, y0, s=28, label=no_ga_strategy)
        ax.scatter(xs1, y1, s=28, label=ga_strategy)
        ax.set_xticks([0, 1])
        ax.set_xticklabels(["no_GA", "with_GA"])
        ax.set_title(f"GA ablation ({pool})")
        ax.grid(True, axis="y", alpha=0.25)
        delta = (y1 - y0).astype(np.float64)
        ax.text(
            0.02,
            0.98,
            f"mean Δ = {float(np.mean(delta)):+.4f}",
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=10,
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="none"),
        )
    axes[0].set_ylabel(metric_label)
    axes[1].legend(loc="best", fontsize=9)
    plt.tight_layout()
    fig.savefig(plots_dir / "ga_ablation.svg", bbox_inches="tight")
    plt.close(fig)


def _plot_ablation_overview_boxplot(
    rows: List[Dict],
    plots_dir: Path,
    *,
    metric_col: str,
    metric_label: str,
) -> None:
    ok = [r for r in rows if (not r["has_error"]) and np.isfinite(_to_float(r.get(metric_col)))]
    by_key: Dict[str, List[float]] = {}
    for r in ok:
        key = f"{r['candidate_pool_tag']}::{r['strategy']}"
        v = _to_float(r.get(metric_col))
        if np.isfinite(v):
            by_key.setdefault(key, []).append(float(v))
    keys = sorted(by_key.keys())
    if not keys:
        return
    data = [by_key[k] for k in keys]
    fig = plt.figure(figsize=(max(10, 0.45 * len(keys)), 5.2))
    plt.boxplot(data, labels=keys, showfliers=True)
    plt.ylabel(metric_label)
    plt.title("Strategy overview (per-sample)")
    plt.xticks(rotation=20, ha="right")
    plt.grid(True, axis="y", alpha=0.25)
    plt.tight_layout()
    fig.savefig(plots_dir / "strategy_overview_boxplot.svg", bbox_inches="tight")
    plt.close(fig)


def _plot_ablation_pool_compare_v2(
    rows: List[Dict],
    plots_dir: Path,
    *,
    cfg: Dict,
    strategies: List[str],
    metric_col: str,
    metric_label: str,
) -> None:
    ok = [r for r in rows if (not r.get("has_error")) and np.isfinite(_to_float(r.get(metric_col)))]
    pools = ["ensemble", "random"]
    fig, ax = plt.subplots(1, 1, figsize=(max(9.2, 1.22 * len(strategies)), 4.8))

    x = np.arange(len(strategies), dtype=np.float32)
    offsets = {"ensemble": -0.18, "random": +0.18}
    width = 0.30

    c_ens = _palette(cfg, "ensemble", "#4C78A8")
    c_rnd = _palette(cfg, "random", "#F58518")
    c_line = _palette(cfg, "line", "#A0A0A0")
    c_mean = _palette(cfg, "mean", "#222222")
    pt_alpha = float(cfg.get("plot_point_alpha", 0.35))
    pt_size = float(cfg.get("plot_point_size", 10))
    show_fliers = bool(cfg.get("plot_show_fliers", False))

    all_vals: List[float] = []
    rng = np.random.default_rng(0)
    for pool in pools:
        col = c_ens if pool == "ensemble" else c_rnd
        data: List[List[float]] = []
        positions: List[float] = []
        for si, s in enumerate(strategies):
            vals = [_to_float(r.get(metric_col)) for r in ok if r.get("candidate_pool_mode") == pool and r.get("strategy") == s]
            vals = [v for v in vals if np.isfinite(v)]
            data.append(vals)
            positions.append(float(x[si] + offsets[pool]))
            all_vals.extend(vals)

        ax.boxplot(
            [d if len(d) > 0 else [float("nan")] for d in data],
            positions=positions,
            widths=width,
            patch_artist=True,
            showfliers=show_fliers,
            medianprops={"color": c_mean, "linewidth": 1.4},
            whiskerprops={"color": c_line, "linewidth": 1.0},
            capprops={"color": c_line, "linewidth": 1.0},
            boxprops={"facecolor": col, "edgecolor": col, "alpha": 0.20, "linewidth": 1.2},
        )

        for pos, vals in zip(positions, data):
            if not vals:
                continue
            jitter = rng.uniform(-0.06, 0.06, size=len(vals)).astype(np.float32)
            ax.scatter(
                np.full((len(vals),), pos, dtype=np.float32) + jitter,
                np.asarray(vals, dtype=np.float32),
                s=pt_size,
                c=col,
                alpha=pt_alpha,
                edgecolors="none",
                zorder=3,
            )

    ax.set_xticks(x)
    ax.set_xticklabels([_pretty_strategy_label(s) for s in strategies], rotation=18, ha="right")
    ax.set_ylabel(metric_label)
    if bool(cfg.get("plot_show_titles", False)):
        ax.set_title("Diffusion-init vs Random-init (same budget)")
    _set_nice_ylims(ax, all_vals)

    from matplotlib.patches import Patch

    ax.legend(
        handles=[
            Patch(facecolor=c_ens, edgecolor=c_ens, alpha=0.35, label=_pretty_pool_label("ensemble")),
            Patch(facecolor=c_rnd, edgecolor=c_rnd, alpha=0.35, label=_pretty_pool_label("random")),
        ],
        frameon=False,
        loc="best",
    )

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"pool_compare.{ext}", bbox_inches="tight")
    plt.close(fig)


def _plot_ablation_ga_v2(
    rows: List[Dict],
    plots_dir: Path,
    *,
    cfg: Dict,
    metric_col: str,
    metric_label: str,
    no_ga_strategy: str,
    ga_strategy: str,
) -> None:
    ok = [r for r in rows if (not r.get("has_error")) and np.isfinite(_to_float(r.get(metric_col)))]
    pools = ["ensemble", "random"]
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.2), sharey=True)

    c_ens = _palette(cfg, "ensemble", "#4C78A8")
    c_rnd = _palette(cfg, "random", "#F58518")
    c_line = _palette(cfg, "line", "#A0A0A0")

    all_vals: List[float] = []
    for ax, pool in zip(axes, pools):
        a = {r["sample_index"]: _to_float(r.get(metric_col)) for r in ok if r.get("candidate_pool_mode") == pool and r.get("strategy") == no_ga_strategy}
        b = {r["sample_index"]: _to_float(r.get(metric_col)) for r in ok if r.get("candidate_pool_mode") == pool and r.get("strategy") == ga_strategy}
        common = sorted(set(a.keys()) & set(b.keys()))
        common = [i for i in common if np.isfinite(a.get(i, float("nan"))) and np.isfinite(b.get(i, float("nan")))]
        if not common:
            ax.set_title(f"{pool} (no data)")
            continue

        col = c_ens if pool == "ensemble" else c_rnd
        xs0 = np.zeros(len(common), dtype=np.float32)
        xs1 = np.ones(len(common), dtype=np.float32)
        y0 = np.asarray([a[i] for i in common], dtype=np.float32)
        y1 = np.asarray([b[i] for i in common], dtype=np.float32)
        all_vals.extend([float(x) for x in y0] + [float(x) for x in y1])

        for i in range(len(common)):
            ax.plot([xs0[i], xs1[i]], [y0[i], y1[i]], color=c_line, lw=1.0, alpha=0.55, zorder=1)
        ax.scatter(xs0, y0, s=36, c=col, alpha=0.75, edgecolors="white", linewidths=0.6, label="no_GA", zorder=3)
        ax.scatter(xs1, y1, s=36, c=col, alpha=0.95, edgecolors="white", linewidths=0.6, label="with_GA", zorder=4)

        ax.set_xticks([0, 1])
        ax.set_xticklabels(["no_GA", "with_GA"])
        if bool(cfg.get("plot_show_titles", False)):
            ax.set_title(f"GA ablation ({pool})")

        delta = (y1 - y0).astype(np.float64)
        ax.text(
            0.02,
            0.98,
            f"mean Δ = {float(np.mean(delta)):+.4f}",
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=10,
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="none"),
        )

    axes[0].set_ylabel(metric_label)
    axes[1].legend(loc="best", fontsize=9, frameon=False)
    _set_nice_ylims(axes[0], all_vals)
    plt.tight_layout()
    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    fig.savefig(plots_dir / f"ga_ablation.{ext}", bbox_inches="tight")
    plt.close(fig)


def _plot_ablation_overview_boxplot_v2(
    rows: List[Dict],
    plots_dir: Path,
    *,
    cfg: Dict,
    metric_col: str,
    metric_label: str,
) -> None:
    ok = [r for r in rows if (not r.get("has_error")) and np.isfinite(_to_float(r.get(metric_col)))]
    by_key: Dict[str, List[float]] = {}
    for r in ok:
        key = f"{r.get('candidate_pool_mode', '')}::{r.get('strategy', '')}"
        v = _to_float(r.get(metric_col))
        if np.isfinite(v):
            by_key.setdefault(key, []).append(float(v))
    if not by_key:
        return

    keys_sorted = sorted(by_key.keys(), key=lambda k: float(np.mean(np.asarray(by_key[k], dtype=np.float64))))
    max_keys = int(cfg.get("overview_max_keys", 18))
    keys = keys_sorted[: max(1, max_keys)]
    data = [by_key[k] for k in keys]

    c_ens = _palette(cfg, "ensemble", "#4C78A8")
    c_rnd = _palette(cfg, "random", "#F58518")
    c_line = _palette(cfg, "line", "#A0A0A0")
    c_mean = _palette(cfg, "mean", "#222222")
    show_fliers = bool(cfg.get("plot_show_fliers", False))

    fig_h = max(3.2, 0.32 * len(keys) + 1.2)
    fig, ax = plt.subplots(1, 1, figsize=(9.2, fig_h))
    labels = []
    for k in keys:
        try:
            pool, strategy = k.split("::", 1)
        except Exception:
            pool, strategy = "", k
        labels.append(f"{pool.upper()} | {_pretty_strategy_label(strategy)}")

    bp = ax.boxplot(
        data,
        labels=labels,
        vert=False,
        patch_artist=True,
        showfliers=show_fliers,
        medianprops={"color": c_mean, "linewidth": 1.4},
        whiskerprops={"color": c_line, "linewidth": 1.0},
        capprops={"color": c_line, "linewidth": 1.0},
    )
    for patch, k in zip(bp["boxes"], keys):
        col = c_ens if k.startswith("ensemble::") else (c_rnd if k.startswith("random::") else "#888888")
        patch.set_facecolor(col)
        patch.set_edgecolor(col)
        patch.set_alpha(0.18)
        patch.set_linewidth(1.1)

    ax.set_xlabel(metric_label)
    if bool(cfg.get("plot_show_titles", False)):
        ax.set_title(f"Overview (best {len(keys)} by mean)")
    ax.grid(True, axis="x", alpha=0.25)

    ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".") or "svg"
    plt.tight_layout()
    fig.savefig(plots_dir / f"strategy_overview_boxplot.{ext}", bbox_inches="tight")
    plt.close(fig)


def _generate_ablation_plots_and_csv(out_dir: Path, *, compare_csv: Path, cfg: Dict) -> None:
    metric_col = str(cfg.get("ablation_metric_col", "err_xyz_scaled")).strip()
    metric_label = str(cfg.get("ablation_metric_label", "err_xyz_scaled (lower is better)")).strip()
    kinds = cfg.get("ablation_plot_kinds", ["summary_error_time", "efficiency_tradeoff"])
    if not isinstance(kinds, (list, tuple)):
        kinds = ["summary_error_time", "efficiency_tradeoff"]
    kinds_set = {str(k).strip().lower() for k in kinds}

    _apply_plot_style(cfg)
    rows = _normalize_strategy_rows(_read_strategy_csv(compare_csv))

    plots_dir = out_dir / "plots"
    _safe_mkdir(plots_dir)
    data_dir = out_dir / "plot_data"
    _safe_mkdir(data_dir)

    plot_cols = [
        "sample_index",
        "candidate_pool_mode",
        "candidate_pool_tag",
        "strategy",
        "ga_enabled",
        "discrete_enabled",
        "time_sec",
        "err_xy",
        "err_z_corot",
        "err_z_abs",
        "err_xyz_unscaled",
        "err_xyz_scaled",
        "material_accuracy",
        "error",
        "has_error",
    ]
    _write_csv(data_dir / "plot_data.csv", rows, plot_cols)

    # Method-level outputs (for paper writing)
    main_methods = _normalize_method_specs(cfg.get("ablation_methods_main", []))
    supp_ga_methods = _normalize_method_specs(cfg.get("ablation_methods_supp_ga", []))
    component_methods = _normalize_method_specs(cfg.get("ablation_methods_components", []))
    baseline_key = str(cfg.get("ablation_method_baseline_key", "inverse_top1")).strip()

    main_rows = _collect_method_data(rows, methods=main_methods, metric_col=metric_col)
    _write_csv(
        data_dir / "method_data_main.csv",
        sorted(main_rows, key=lambda r: (r["method_key"], int(r["sample_index"]))),
        ["method_key", "method_label", "candidate_pool_mode", "strategy", "sample_index", "err", "time_sec"],
    )
    main_summary = _summarize_method_data(main_rows)
    # keep config order
    order = {m["key"]: i for i, m in enumerate(main_methods)}
    main_summary_sorted = sorted(main_summary, key=lambda r: order.get(r["method_key"], 999))
    _write_csv(
        data_dir / "method_summary_main.csv",
        main_summary_sorted,
        [
            "method_key",
            "method_label",
            "candidate_pool_mode",
            "strategy",
            "n",
            "err_mean",
            "err_std",
            "err_p50",
            "err_p90",
            "time_mean",
            "time_std",
            "time_p50",
            "time_p90",
        ],
    )

    # Pairwise deltas of key interest: (random_topk_refine - single_topk_refine)
    def _get_summary(key: str) -> Optional[Dict]:
        for r in main_summary_sorted:
            if str(r.get("method_key")) == key:
                return r
        return None

    deltas_rows: List[Dict] = []
    ens = _get_summary("single_topk_refine")
    rnd = _get_summary("random_topk_refine")
    if ens and rnd:
        deltas_rows.append(
            {
                "pair": "random_topk_refine_minus_single_topk_refine",
                "delta_err_mean": float(rnd["err_mean"]) - float(ens["err_mean"]),
                "delta_time_mean": float(rnd["time_mean"]) - float(ens["time_mean"]),
                "err_ratio_mean": float(rnd["err_mean"]) / max(1e-12, float(ens["err_mean"])),
                "time_ratio_mean": float(rnd["time_mean"]) / max(1e-12, float(ens["time_mean"])),
            }
        )
    base = _get_summary(baseline_key)
    if base:
        for r in main_summary_sorted:
            if str(r["method_key"]) == baseline_key:
                continue
            deltas_rows.append(
                {
                    "pair": f"{r['method_key']}_minus_{baseline_key}",
                    "delta_err_mean": float(r["err_mean"]) - float(base["err_mean"]),
                    "delta_time_mean": float(r["time_mean"]) - float(base["time_mean"]),
                    "err_ratio_mean": float(r["err_mean"]) / max(1e-12, float(base["err_mean"])),
                    "time_ratio_mean": float(r["time_mean"]) / max(1e-12, float(base["time_mean"])),
                }
            )
    if deltas_rows:
        _write_csv(
            data_dir / "method_deltas_main.csv",
            deltas_rows,
            ["pair", "delta_err_mean", "delta_time_mean", "err_ratio_mean", "time_ratio_mean"],
        )

    # Main plots
    if "main_methods" in kinds_set:
        _plot_methods_error_time(
            cfg=cfg,
            plots_dir=plots_dir,
            method_summary=main_summary_sorted,
            metric_label=metric_label,
            out_name="main_methods_error_time",
        )
    if "main_efficiency" in kinds_set:
        _plot_methods_efficiency(
            cfg=cfg,
            plots_dir=plots_dir,
            method_summary=main_summary_sorted,
            baseline_key=baseline_key,
            metric_label=metric_label,
            out_name="main_methods_efficiency",
        )

    # Supplement: GA-only
    if "supp_ga_only" in kinds_set and len(supp_ga_methods) > 0:
        supp_rows = _collect_method_data(rows, methods=supp_ga_methods, metric_col=metric_col)
        _write_csv(
            data_dir / "method_data_supp_ga.csv",
            sorted(supp_rows, key=lambda r: (r["method_key"], int(r["sample_index"]))),
            ["method_key", "method_label", "candidate_pool_mode", "strategy", "sample_index", "err", "time_sec"],
        )
        supp_summary = _summarize_method_data(supp_rows)
        order2 = {m["key"]: i for i, m in enumerate(supp_ga_methods)}
        supp_summary_sorted = sorted(supp_summary, key=lambda r: order2.get(r["method_key"], 999))
        _write_csv(
            data_dir / "method_summary_supp_ga.csv",
            supp_summary_sorted,
            [
                "method_key",
                "method_label",
                "candidate_pool_mode",
                "strategy",
                "n",
                "err_mean",
                "err_std",
                "err_p50",
                "err_p90",
                "time_mean",
                "time_std",
                "time_p50",
                "time_p90",
            ],
        )
        _plot_methods_error_time(
            cfg=cfg,
            plots_dir=plots_dir,
            method_summary=supp_summary_sorted,
            metric_label=metric_label,
            out_name="supp_ga_only",
        )

    # Extra CSV: components (G-only / D-only), no additional plots by default
    if len(component_methods) > 0:
        comp_rows = _collect_method_data(rows, methods=component_methods, metric_col=metric_col)
        _write_csv(
            data_dir / "method_data_components.csv",
            sorted(comp_rows, key=lambda r: (r["method_key"], int(r["sample_index"]))),
            ["method_key", "method_label", "candidate_pool_mode", "strategy", "sample_index", "err", "time_sec"],
        )
        comp_summary = _summarize_method_data(comp_rows)
        order3 = {m["key"]: i for i, m in enumerate(component_methods)}
        comp_summary_sorted = sorted(comp_summary, key=lambda r: order3.get(r["method_key"], 999))
        _write_csv(
            data_dir / "method_summary_components.csv",
            comp_summary_sorted,
            [
                "method_key",
                "method_label",
                "candidate_pool_mode",
                "strategy",
                "n",
                "err_mean",
                "err_std",
                "err_p50",
                "err_p90",
                "time_mean",
                "time_std",
                "time_p50",
                "time_p90",
            ],
        )

# ============================================================
# 主函数
# ============================================================

def run(config: Optional[Dict] = None) -> Path:
    """运行 XYZ 联合优化 Pipeline"""
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    except Exception:
        pass

    cfg = dict(RUN_XYZ_CONFIG)
    cfg.update(config or {})

    cfg = _apply_run_mode(cfg)

    # 统一绘图风格（影响 visualizations/ 与 plots/）
    _apply_plot_style(cfg)

    # Torch backend 兼容性设置（避免部分环境下 cuDNN engine 选择失败）
    try:
        torch.backends.cudnn.enabled = bool(cfg.get("cudnn_enabled", True))
        torch.backends.cudnn.deterministic = bool(cfg.get("cudnn_deterministic", False))
        torch.backends.cudnn.benchmark = bool(cfg.get("cudnn_benchmark", True))
        if hasattr(torch, "use_deterministic_algorithms"):
            torch.use_deterministic_algorithms(bool(cfg.get("use_deterministic_algorithms", False)))
    except Exception:
        pass

    # 自动生成“全套消融”策略：保证直接运行脚本就能输出完整对比表
    if bool(cfg.get("compare_strategies", False)):
        strategies_cfg = cfg.get("strategies", None)
        if strategies_cfg is None or strategies_cfg == "auto":
            cfg["strategies"] = _build_default_ablation_strategies(cfg)
        elif isinstance(strategies_cfg, list) and len(strategies_cfg) == 0:
            cfg["strategies"] = _build_default_ablation_strategies(cfg)

    print("=" * 70, flush=True)
    print(f"XYZ 联合优化 Pipeline | script={Path(__file__).resolve()}", flush=True)
    print("=" * 70, flush=True)

    # 打印误差度量定义（避免误解 err_xyz 与 err_xy/err_z 的关系）
    metric_defs = get_error_metric_definitions(float(cfg["weight_xy"]), float(cfg["weight_z"]))
    print("\n[metric] 误差定义（关键）")
    print(f"  - base: {metric_defs['base']}")
    print(f"  - err_xy: {metric_defs['err_xy']}")
    print(f"  - err_z: {metric_defs['err_z']}")
    print(f"  - err_xyz_scaled: {metric_defs['err_xyz_scaled']}")
    print(f"  - objective_err_scaled: {metric_defs['objective_err_scaled']}")
    print(f"  - note: {metric_defs['note']}\n")

    # 创建输出目录（若用户配置的盘符/目录不可写，则回退到脚本目录下）
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(cfg["output_dir"]) / ts
    try:
        _safe_mkdir(out_dir)
    except Exception as e:
        fallback_root = Path(__file__).resolve().parent / "_demo_outputs"
        out_dir = fallback_root / ts
        _safe_mkdir(out_dir)
        print(f"[WARN] output_dir 不可用，已回退到: {out_dir} (原因: {e})", flush=True)
    vis_dir = out_dir / "visualizations"
    _safe_mkdir(vis_dir)
    arrays_dir = out_dir / "arrays"
    if cfg.get("save_arrays", False):
        _safe_mkdir(arrays_dir)

    fig_ext = str(cfg.get("figure_format", "svg")).strip().lstrip(".")
    if fig_ext == "":
        fig_ext = "svg"

    # 先写入本次运行的配置与输出目录提示，避免中途异常导致“没有输出”的误解
    try:
        (out_dir / "run_config.json").write_text(
            json.dumps(cfg, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass
    print(f"\n[output] 输出目录: {out_dir}")
    print(
        f"[output] compare_strategies={bool(cfg.get('compare_strategies', False))} | "
        f"save_arrays={bool(cfg.get('save_arrays', False))} | "
        f"save_visualizations={bool(cfg.get('save_visualizations', False))}"
    )

    # 快速自检：路径是否存在（避免“无输出”其实是路径不对）
    try:
        to_check = {
            "dataset_npz_path": cfg.get("dataset_npz_path"),
            "forward_xy_ckpt": cfg.get("forward_xy_ckpt"),
            "forward_xy_config": cfg.get("forward_xy_config"),
            "forward_z_ckpt": cfg.get("forward_z_ckpt"),
            "forward_z_config": cfg.get("forward_z_config"),
            "inverse_ensemble_dir": cfg.get("inverse_ensemble_dir"),
        }
        lines = []
        for k, v in to_check.items():
            if not v:
                lines.append(f"- {k}: <empty>")
                continue
            ok = Path(str(v)).exists()
            lines.append(f"- {k}: {v} | exists={ok}")
        (out_dir / "path_check.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except Exception:
        pass

    # 步骤 1: 加载目标数据
    try:
        targets, indices, data = load_all_targets(cfg)
    except Exception as e:
        err_txt = f"[FATAL] load_all_targets failed: {e}\n\n{traceback.format_exc()}"
        try:
            (out_dir / "error_traceback.txt").write_text(err_txt, encoding="utf-8")
        except Exception:
            pass
        print(err_txt)
        return out_dir

    # 步骤 2: 初始化模型
    print("\n" + "=" * 70)
    print("[2] 初始化模型")
    print("=" * 70)

    print("  加载 XY 前向模型...")
    try:
        forward_xy = ForwardModelWrapper(
            checkpoint_path=cfg["forward_xy_ckpt"],
            config_path=cfg["forward_xy_config"],
        )
    except Exception as e:
        err_txt = f"[FATAL] load forward_xy failed: {e}\n\n{traceback.format_exc()}"
        try:
            (out_dir / "error_traceback.txt").write_text(err_txt, encoding="utf-8")
        except Exception:
            pass
        print(err_txt)
        return out_dir

    print("\n  加载 Z 前向模型...")
    try:
        forward_z = ForwardModelWrapper(
            checkpoint_path=cfg["forward_z_ckpt"],
            config_path=cfg["forward_z_config"],
        )
    except Exception as e:
        err_txt = f"[FATAL] load forward_z failed: {e}\n\n{traceback.format_exc()}"
        try:
            (out_dir / "error_traceback.txt").write_text(err_txt, encoding="utf-8")
        except Exception:
            pass
        print(err_txt)
        return out_dir

    print("\n  加载 Inverse Ensemble...")
    try:
        inverse_ensemble = InverseEnsembleWrapper(
            ensemble_dir=cfg["inverse_ensemble_dir"],
        )
    except Exception as e:
        err_txt = f"[FATAL] load inverse_ensemble failed: {e}\n\n{traceback.format_exc()}"
        try:
            (out_dir / "error_traceback.txt").write_text(err_txt, encoding="utf-8")
        except Exception:
            pass
        print(err_txt)
        return out_dir

    print("\n  构建 XYZ 联合前向模型...")
    xyz_forward = XYZForwardWrapper(
        xy_fw=forward_xy,
        z_fw=forward_z,
        w_xy=cfg["weight_xy"],
        w_z=cfg["weight_z"],
        enforce_xy_bc=bool(cfg.get("forward_xy_enforce_bc", False)),
        xy_bc_type=str(cfg.get("forward_xy_bc_type", "diagonal_2point")),
    )

    # -------------------- 候选池规格（单模型 vs 多模型） --------------------
    num_inverse_models = int(len(inverse_ensemble.models))
    candidate_pool_specs = _build_candidate_pool_specs(cfg, num_models=num_inverse_models)
    primary_pool_mode = _normalize_candidate_pool_mode(cfg.get("primary_candidate_pool_mode", "ensemble"))
    primary_pool_model_id = int(cfg.get("candidate_pool_single_model_id", 0)) if primary_pool_mode == "single_model" else None
    primary_pool_spec = None
    for s in candidate_pool_specs:
        if str(s.get("mode")) != primary_pool_mode:
            continue
        if primary_pool_mode == "single_model":
            if int(s.get("model_id", -999)) != int(primary_pool_model_id or 0):
                continue
        primary_pool_spec = dict(s)
        break
    if primary_pool_spec is None:
        primary_pool_spec = {
            "mode": primary_pool_mode,
            "model_id": primary_pool_model_id,
            "total_candidates": max(1, num_inverse_models) * max(1, int(cfg.get("num_samples_per_model", 1))),
            "num_models": num_inverse_models,
        }

    compare_enabled_global = bool(cfg.get("compare_strategies", False))
    compare_candidate_pools = bool(cfg.get("compare_candidate_pools", False)) and compare_enabled_global and len(candidate_pool_specs) > 1

    # 步骤 3-5: 对每个样本进行处理
    print("\n" + "=" * 70)
    print("[3-5] 处理各样本")
    print("=" * 70)

    results: List[OptimizationResult] = []
    per_sample_records: List[Dict] = []
    strategy_compare_records: List[Dict] = []

    # 为全局指标收集数据（跨样本/跨像素展平）
    all_xy_pred, all_xy_gt = [], []
    all_cz_pred, all_cz_gt = [], []
    all_az_pred, all_az_gt = [], []
    all_xyz_pred, all_xyz_gt = [], []

    # 提前加载所有逆向输入数据（避免循环中重复解析/下采样）
    print("\n  [预处理] 加载逆向输入数据...")
    inverse_disp_keys = cfg.get("inverse_displacement_keys", ["disp_abs_x", "disp_abs_y"])
    print(f"    逆向输入键: {inverse_disp_keys}")
    try:
        inverse_inputs_all, inverse_raw_channels = _build_inverse_input_from_keys(
            data, inverse_disp_keys, indices
        )
        print(f"    逆向输入形状: {inverse_inputs_all.shape}")
    except Exception as e:
        print(f"    [警告] 加载逆向输入失败: {e}，将使用默认 XY 模式")
        inverse_inputs_all = None

    export_indices = _parse_index_selection(cfg.get("export_indices"), name="export_indices")
    export_index_set = set(export_indices) if export_indices is not None else None
    if export_index_set is not None:
        print(f"  [导出筛选] 仅导出 sample_index in {sorted(export_index_set)}")
    vis_saved_count = 0

    for i, target in enumerate(targets):
        print(f"\n{'='*50}")
        print(f"样本 {i+1}/{len(targets)} (index={target.index})")
        print(f"{'='*50}")

        sample_strategy_records_all: List[Dict] = []

        # 步骤 2: 生成候选
        print(f"  [2] 生成逆向候选 (pool={primary_pool_spec['mode']})...")
        inverse_input_sample = inverse_inputs_all[i] if inverse_inputs_all is not None else None
        pool_seed = int(cfg.get("random_seed", 0)) * 1000003 + int(target.index)
        t_base_pool = time.perf_counter()
        candidates, anchor_refined, tolerance_map, candidates_binary, cand_meta = generate_inverse_candidates(
            target,
            inverse_ensemble,
            cfg,
            inverse_input=inverse_input_sample,
            candidate_pool_mode=str(primary_pool_spec.get("mode", "ensemble")),
            candidate_pool_model_id=primary_pool_spec.get("model_id", None),
            candidate_pool_total_candidates=int(primary_pool_spec.get("total_candidates", 1)),
            candidate_pool_seed=pool_seed,
        )
        primary_pool_fields = {
            "candidate_pool_mode": str(primary_pool_spec.get("mode", "ensemble")),
            "candidate_pool_model_id": (
                -1
                if str(primary_pool_spec.get("mode", "ensemble")) == "ensemble"
                else (-2 if str(primary_pool_spec.get("mode", "ensemble")) == "random" else int(primary_pool_spec.get("model_id", 0)))
            ),
            "candidate_pool_total_candidates": int(candidates.shape[0]),
            "candidate_pool_num_models": int(num_inverse_models),
            "candidate_pool_tag": _candidate_pool_tag(
                {
                    "mode": str(primary_pool_spec.get("mode", "ensemble")),
                    "model_id": primary_pool_spec.get("model_id", None),
                    "total_candidates": int(candidates.shape[0]),
                    "num_models": int(num_inverse_models),
                }
            ),
        }

        # 步骤 3: 三维打分
        print("  [3] XYZ 三维打分...")
        scored_results = score_candidates_xyz(
            candidates, anchor_refined, target,
            forward_xy, forward_z, cfg
        )
        base_time_sec = float(time.perf_counter() - t_base_pool)

        topk = cfg["topk_candidates"]
        topk_results = scored_results[:topk]
        print(f"    Top-{topk} 候选:")
        for j, r in enumerate(topk_results):
            print(f"      {j+1}. {r.source}: err_xyz_scaled={r.err_xyz:.4f} | err_xyz_unscaled={r.err_xyz_unscaled:.4f}")

        # 基线：打分后的最优候选（未做梯度优化）
        init_best = scored_results[0]
        init_xy_pred = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(init_best.material)), cfg)
        init_cz_pred = _maybe_to_16x16(forward_z.predict(init_best.material))
        init_az_pred = _recompose_abs_z_pred(init_cz_pred, target.rigid_z_16, cfg)
        w_xy = float(cfg.get("weight_xy", 1.0))
        w_z = float(cfg.get("weight_z", 1.0))
        init_metrics = {
            "source": init_best.source,
            "err_xy": float(compute_l2_norm_error(init_xy_pred, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
            "err_z_corot": float(compute_l2_norm_error(init_cz_pred, target.corot_z_16)),
            "err_z_abs": float(compute_l2_norm_error(init_az_pred, target.abs_z_16)),
            "err_xyz_scaled": float(init_best.err_xyz),
            "err_xyz": float(compute_l2_norm_error(
                np.concatenate([init_xy_pred, init_az_pred[None, ...]], axis=0),
                np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
            )),
            "objective_err_scaled": float(init_best.err_xyz),
        }

        # 额外：评估 uncertainty-guided flip/vote 的增益（anchor_base -> anchor_refined）
        fusion_metrics: Dict[str, Dict] = {}
        try:
            anchor_base = np.asarray(cand_meta.get("anchor_base"), dtype=np.float32)
            base_xy_pred = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(anchor_base)), cfg)
            base_cz_pred = _maybe_to_16x16(forward_z.predict(anchor_base))
            base_az_pred = _recompose_abs_z_pred(base_cz_pred, target.rigid_z_16, cfg)
            base_metrics = {
                "source": "anchor_base",
                "err_xy": float(compute_l2_norm_error(base_xy_pred, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
                "err_z_corot": float(compute_l2_norm_error(base_cz_pred, target.corot_z_16)),
                "err_z_abs": float(compute_l2_norm_error(base_az_pred, target.abs_z_16)),
                "err_xyz": float(compute_l2_norm_error(
                    np.concatenate([base_xy_pred, base_az_pred[None, ...]], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
                )),
                "err_xyz_scaled": float(compute_l2_norm_error(
                    np.concatenate([base_xy_pred * w_xy, base_az_pred[None, ...] * w_z], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy, target.abs_z_16[None, ...] * w_z], axis=0),
                )),
                "objective_err_scaled": float(compute_l2_norm_error(
                    np.concatenate([base_xy_pred * w_xy, base_az_pred[None, ...] * w_z], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy, target.abs_z_16[None, ...] * w_z], axis=0),
                )),
            }

            ref_xy_pred = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(anchor_refined)), cfg)
            ref_cz_pred = _maybe_to_16x16(forward_z.predict(anchor_refined))
            ref_az_pred = _recompose_abs_z_pred(ref_cz_pred, target.rigid_z_16, cfg)
            ref_metrics = {
                "source": "anchor_refined",
                "err_xy": float(compute_l2_norm_error(ref_xy_pred, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
                "err_z_corot": float(compute_l2_norm_error(ref_cz_pred, target.corot_z_16)),
                "err_z_abs": float(compute_l2_norm_error(ref_az_pred, target.abs_z_16)),
                "err_xyz": float(compute_l2_norm_error(
                    np.concatenate([ref_xy_pred, ref_az_pred[None, ...]], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
                )),
                "err_xyz_scaled": float(compute_l2_norm_error(
                    np.concatenate([ref_xy_pred * w_xy, ref_az_pred[None, ...] * w_z], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy, target.abs_z_16[None, ...] * w_z], axis=0),
                )),
                "objective_err_scaled": float(compute_l2_norm_error(
                    np.concatenate([ref_xy_pred * w_xy, ref_az_pred[None, ...] * w_z], axis=0),
                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy, target.abs_z_16[None, ...] * w_z], axis=0),
                )),
            }

            flip_mask = np.asarray(cand_meta.get("flip_mask"), dtype=np.float32)
            fusion_metrics = {
                "anchor_base": base_metrics,
                "anchor_refined": ref_metrics,
                "flip_ratio": float(flip_mask.mean()) if flip_mask.size > 0 else None,
                "high_uncertainty_ratio": float((tolerance_map > 0.5).mean()),
            }
        except Exception as e:
            fusion_metrics = {"error": str(e)}

        # -------------------- 额外输出：策略对比（论文消融） --------------------
        compare_enabled = bool(cfg.get("compare_strategies", False))
        sample_strategy_records: List[Dict] = []
        if compare_enabled:
            # 1) init_best / anchor_base / anchor_refined 作为“无优化/仅融合”的基线
            sample_strategy_records.append(
                {
                    "sample_index": int(target.index),
                    "strategy": "init_best_top1",
                    "start": "top1",
                    "use_tolerance_map": False,
                    "refine_strategy": "none",
                    "topk_candidates": 1,
                    "grad_steps": 0,
                    "discrete_enabled": False,
                    "ga_enabled": False,
                    "time_sec": float(base_time_sec),
                    "err_xy": float(init_metrics.get("err_xy", float("nan"))),
                    "err_z_corot": float(init_metrics.get("err_z_corot", float("nan"))),
                    "err_z_abs": float(init_metrics.get("err_z_abs", float("nan"))),
                    "err_xyz_unscaled": float(init_metrics.get("err_xyz", float("nan"))),
                    "err_xyz_scaled": float(init_metrics.get("err_xyz_scaled", float("nan"))),
                    "objective_err_scaled": float(init_metrics.get("objective_err_scaled", float("nan"))),
                    "material_accuracy": float(np.mean(init_best.material == target.material_gt)) if target.material_gt is not None else None,
                    "stage": "init",
                }
            )
            sample_strategy_records[-1].update(primary_pool_fields)

            if isinstance(fusion_metrics, dict) and ("anchor_base" in fusion_metrics) and ("anchor_refined" in fusion_metrics):
                for k in ("anchor_base", "anchor_refined"):
                    m = fusion_metrics.get(k, {})
                    sample_strategy_records.append(
                        {
                            "sample_index": int(target.index),
                            "strategy": f"fusion_{k}",
                            "start": "anchor_refined" if k == "anchor_refined" else "anchor_refined",
                            "use_tolerance_map": False,
                            "refine_strategy": "none",
                            "topk_candidates": 1,
                            "grad_steps": 0,
                            "discrete_enabled": False,
                            "ga_enabled": False,
                            "time_sec": float(base_time_sec),
                            "err_xy": float(m.get("err_xy", float("nan"))),
                                        "err_z_corot": float(m.get("err_z_corot", float("nan"))),
                                        "err_z_abs": float(m.get("err_z_abs", float("nan"))),
                                        "err_xyz_unscaled": float(m.get("err_xyz", float("nan"))),
                                        "err_xyz_scaled": float(m.get("err_xyz_scaled", float("nan"))),
                                        "objective_err_scaled": float(m.get("objective_err_scaled", float("nan"))),
                                        "material_accuracy": float(np.mean(anchor_refined == target.material_gt)) if (k == "anchor_refined" and target.material_gt is not None) else None,
                                        "stage": "fusion",
                                    }
                    )
                    sample_strategy_records[-1].update(primary_pool_fields)

        # 步骤 4: 可选优化（使用 tolerance_map 作为不确定性指导）
        print(f"  [4] 优化策略: {cfg.get('refine_strategy', 'grad')} (topK={topk})...")
        best_mat, best_err, best_metrics = refine_topk_with_grad(
            topk_results, target, xyz_forward,
            forward_xy, forward_z, cfg,
            tolerance_map=tolerance_map,  # 不确定性指导搜索
            design_packet={"candidates": candidates, "anchor": anchor_refined, "tolerance": tolerance_map},
        )

        # 计算材料准确率（有真值时）
        mat_acc: Optional[float] = None
        if target.material_gt is not None:
            mat_acc = float(np.mean(best_mat == target.material_gt))

        result = OptimizationResult(
            sample_index=target.index,
            best_material=best_mat,
            pred_xy=best_metrics["pred_xy"],
            pred_corot_z=best_metrics["pred_corot_z"],
            pred_abs_z=best_metrics["pred_abs_z"],
            err_xy=best_metrics["err_xy"],
            err_z_corot=best_metrics["err_z_corot"],
            err_z_abs=best_metrics["err_z_abs"],
            err_xyz=best_metrics["err_xyz"],
            err_xyz_scaled=best_metrics.get("err_xyz_scaled", None),
            material_accuracy=mat_acc,
            tolerance_map=tolerance_map,
            anchor_refined=anchor_refined,
        )
        results.append(result)

        if compare_enabled:
            # 将主策略也写入对比表（方便统一比较）
            sample_strategy_records.append(
                {
                    "sample_index": int(target.index),
                    "strategy": f"primary_{_safe_strategy_name(str(cfg.get('refine_strategy', 'grad')))}",
                    "start": "topk",
                    "use_tolerance_map": True,
                    "refine_strategy": str(cfg.get("refine_strategy", "")),
                    "topk_candidates": int(cfg.get("topk_candidates", topk)),
                    "grad_steps": int(cfg.get("grad_steps", 0)),
                    "discrete_enabled": bool(dict(cfg.get("discrete_refine", {})).get("enabled", False)),
                    "ga_enabled": bool(dict(cfg.get("ga_refine", {})).get("enabled", False)),
                    "time_sec": float(base_time_sec)
                    + (
                        float(best_metrics.get("_refine_trace", {}).get("time_sec", 0.0))
                        if isinstance(best_metrics.get("_refine_trace", {}), dict)
                        else 0.0
                    ),
                    "err_xy": float(result.err_xy),
                    "err_z_corot": float(result.err_z_corot),
                    "err_z_abs": float(result.err_z_abs),
                    "err_xyz_unscaled": float(result.err_xyz),
                    "err_xyz_scaled": float(result.err_xyz_scaled) if result.err_xyz_scaled is not None else float("nan"),
                    "objective_err_scaled": float(best_metrics.get("objective_err_scaled", result.err_xyz_scaled if result.err_xyz_scaled is not None else float("nan"))),
                    "material_accuracy": float(mat_acc) if mat_acc is not None else None,
                    "stage": str(best_metrics.get("stage", "")),
                }
            )
            sample_strategy_records[-1].update(primary_pool_fields)

            # 额外策略（梯度/离散/GA/tolerance_map ablation）
            extra_strategies = list(cfg.get("strategies") or [])
            for s in extra_strategies:
                try:
                    pools_allow = s.get("pools", None)
                    if isinstance(pools_allow, (list, tuple)) and len(pools_allow) > 0:
                        if str(primary_pool_spec.get("mode", "")).strip().lower() not in {str(x).strip().lower() for x in pools_allow}:
                            continue
                    s_name = str(s.get("name", "strategy"))
                    s_start = str(s.get("start", "topk"))
                    s_use_tol = bool(s.get("use_tolerance_map", True))
                    s_over = dict(s.get("overrides") or {})
                    rec = _run_one_strategy(
                        name=s_name,
                        start=s_start,
                        use_tolerance_map=s_use_tol,
                        overrides=s_over,
                        base_cfg=cfg,
                        scored_results=scored_results,
                        candidates=candidates,
                        anchor_refined=anchor_refined,
                        tolerance_map=tolerance_map,
                        target=target,
                        xyz_forward=xyz_forward,
                        forward_xy=forward_xy,
                        forward_z=forward_z,
                        base_time_sec=float(base_time_sec),
                    )
                    rec.update(primary_pool_fields)
                    sample_strategy_records.append(rec)
                except Exception as e:
                    rec_err = (
                        {
                            "sample_index": int(target.index),
                            "strategy": str(s.get("name", "strategy")),
                            "error": str(e),
                        }
                    )
                    rec_err.update(primary_pool_fields)
                    sample_strategy_records.append(rec_err)

            sample_strategy_records_all.extend(sample_strategy_records)

            # 额外候选池：单模型 vs 多模型（固定候选总数）
            if compare_candidate_pools:
                for pool_spec in candidate_pool_specs:
                    if str(pool_spec.get("mode")) == str(primary_pool_spec.get("mode")):
                        if str(pool_spec.get("mode")) != "single_model":
                            continue
                        if int(pool_spec.get("model_id", -999)) == int(primary_pool_spec.get("model_id", -998)):
                            continue

                    pool_tag = _candidate_pool_tag(pool_spec)
                    print(f"  [消融] 候选池对比: {pool_tag}", flush=True)
                    try:
                        t_base_pool2 = time.perf_counter()
                        cand2, anchor2, tol2, candbin2, meta2 = generate_inverse_candidates(
                            target,
                            inverse_ensemble,
                            cfg,
                            inverse_input=inverse_input_sample,
                            candidate_pool_mode=str(pool_spec.get("mode", "ensemble")),
                            candidate_pool_model_id=pool_spec.get("model_id", None),
                            candidate_pool_total_candidates=int(pool_spec.get("total_candidates", 1)),
                            candidate_pool_seed=pool_seed + 7,
                        )
                        scored2 = score_candidates_xyz(cand2, anchor2, target, forward_xy, forward_z, cfg)
                        base_time_sec2 = float(time.perf_counter() - t_base_pool2)

                        init2 = scored2[0]
                        init2_xy = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(init2.material)), cfg)
                        init2_cz = _maybe_to_16x16(forward_z.predict(init2.material))
                        init2_az = _recompose_abs_z_pred(init2_cz, target.rigid_z_16, cfg)
                        w_xy2 = float(cfg.get("weight_xy", 1.0))
                        w_z2 = float(cfg.get("weight_z", 1.0))
                        init2_metrics = {
                            "err_xy": float(compute_l2_norm_error(init2_xy, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
                            "err_z_corot": float(compute_l2_norm_error(init2_cz, target.corot_z_16)),
                            "err_z_abs": float(compute_l2_norm_error(init2_az, target.abs_z_16)),
                            "err_xyz_scaled": float(init2.err_xyz),
                            "err_xyz": float(compute_l2_norm_error(
                                np.concatenate([init2_xy, init2_az[None, ...]], axis=0),
                                np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
                            )),
                            "objective_err_scaled": float(init2.err_xyz),
                        }

                        pool_fields2 = {
                            "candidate_pool_mode": str(pool_spec.get("mode", "ensemble")),
                            "candidate_pool_model_id": (
                                -1
                                if str(pool_spec.get("mode", "ensemble")) == "ensemble"
                                else (-2 if str(pool_spec.get("mode", "ensemble")) == "random" else int(pool_spec.get("model_id", 0)))
                            ),
                            "candidate_pool_total_candidates": int(cand2.shape[0]),
                            "candidate_pool_num_models": int(num_inverse_models),
                            "candidate_pool_tag": _candidate_pool_tag(
                                {
                                    "mode": str(pool_spec.get("mode", "ensemble")),
                                    "model_id": pool_spec.get("model_id", None),
                                    "total_candidates": int(cand2.shape[0]),
                                    "num_models": int(num_inverse_models),
                                }
                            ),
                        }

                        pool_records: List[Dict] = []
                        pool_records.append(
                            {
                                "sample_index": int(target.index),
                                "strategy": "init_best_top1",
                                "start": "top1",
                                "use_tolerance_map": False,
                                "refine_strategy": "none",
                                "topk_candidates": 1,
                                "grad_steps": 0,
                                "discrete_enabled": False,
                                "ga_enabled": False,
                                "time_sec": float(base_time_sec2),
                                "err_xy": float(init2_metrics.get("err_xy", float("nan"))),
                                "err_z_corot": float(init2_metrics.get("err_z_corot", float("nan"))),
                                "err_z_abs": float(init2_metrics.get("err_z_abs", float("nan"))),
                                "err_xyz_unscaled": float(init2_metrics.get("err_xyz", float("nan"))),
                                "err_xyz_scaled": float(init2_metrics.get("err_xyz_scaled", float("nan"))),
                                "objective_err_scaled": float(init2_metrics.get("objective_err_scaled", float("nan"))),
                                "material_accuracy": float(np.mean(init2.material == target.material_gt)) if target.material_gt is not None else None,
                                "stage": "init",
                            }
                        )
                        pool_records[-1].update(pool_fields2)

                        try:
                            anchor_base2 = np.asarray(meta2.get("anchor_base"), dtype=np.float32)
                            base2_xy = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(anchor_base2)), cfg)
                            base2_cz = _maybe_to_16x16(forward_z.predict(anchor_base2))
                            base2_az = _recompose_abs_z_pred(base2_cz, target.rigid_z_16, cfg)
                            base2_metrics = {
                                "err_xy": float(compute_l2_norm_error(base2_xy, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
                                "err_z_corot": float(compute_l2_norm_error(base2_cz, target.corot_z_16)),
                                "err_z_abs": float(compute_l2_norm_error(base2_az, target.abs_z_16)),
                                "err_xyz": float(compute_l2_norm_error(
                                    np.concatenate([base2_xy, base2_az[None, ...]], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
                                )),
                                "err_xyz_scaled": float(compute_l2_norm_error(
                                    np.concatenate([base2_xy * w_xy2, base2_az[None, ...] * w_z2], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy2, target.abs_z_16[None, ...] * w_z2], axis=0),
                                )),
                                "objective_err_scaled": float(compute_l2_norm_error(
                                    np.concatenate([base2_xy * w_xy2, base2_az[None, ...] * w_z2], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy2, target.abs_z_16[None, ...] * w_z2], axis=0),
                                )),
                            }
                            ref2_xy = _apply_forward_xy_bc(_maybe_to_2ch_16x16(forward_xy.predict(anchor2)), cfg)
                            ref2_cz = _maybe_to_16x16(forward_z.predict(anchor2))
                            ref2_az = _recompose_abs_z_pred(ref2_cz, target.rigid_z_16, cfg)
                            ref2_metrics = {
                                "err_xy": float(compute_l2_norm_error(ref2_xy, np.stack([target.abs_x_16, target.abs_y_16], axis=0))),
                                "err_z_corot": float(compute_l2_norm_error(ref2_cz, target.corot_z_16)),
                                "err_z_abs": float(compute_l2_norm_error(ref2_az, target.abs_z_16)),
                                "err_xyz": float(compute_l2_norm_error(
                                    np.concatenate([ref2_xy, ref2_az[None, ...]], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0), target.abs_z_16[None, ...]], axis=0),
                                )),
                                "err_xyz_scaled": float(compute_l2_norm_error(
                                    np.concatenate([ref2_xy * w_xy2, ref2_az[None, ...] * w_z2], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy2, target.abs_z_16[None, ...] * w_z2], axis=0),
                                )),
                                "objective_err_scaled": float(compute_l2_norm_error(
                                    np.concatenate([ref2_xy * w_xy2, ref2_az[None, ...] * w_z2], axis=0),
                                    np.concatenate([np.stack([target.abs_x_16, target.abs_y_16], axis=0) * w_xy2, target.abs_z_16[None, ...] * w_z2], axis=0),
                                )),
                            }
                            for k_name, m in [("anchor_base", base2_metrics), ("anchor_refined", ref2_metrics)]:
                                pool_records.append(
                                    {
                                        "sample_index": int(target.index),
                                        "strategy": f"fusion_{k_name}",
                                        "start": "anchor_refined",
                                        "use_tolerance_map": False,
                                        "refine_strategy": "none",
                                        "topk_candidates": 1,
                                        "grad_steps": 0,
                                        "discrete_enabled": False,
                                        "ga_enabled": False,
                                        "time_sec": float(base_time_sec2),
                                        "err_xy": float(m.get("err_xy", float("nan"))),
                                        "err_z_corot": float(m.get("err_z_corot", float("nan"))),
                                        "err_z_abs": float(m.get("err_z_abs", float("nan"))),
                                        "err_xyz_unscaled": float(m.get("err_xyz", float("nan"))),
                                        "err_xyz_scaled": float(m.get("err_xyz_scaled", float("nan"))),
                                        "objective_err_scaled": float(m.get("objective_err_scaled", float("nan"))),
                                        "material_accuracy": float(np.mean(anchor2 == target.material_gt)) if (k_name == "anchor_refined" and target.material_gt is not None) else None,
                                        "stage": "fusion",
                                    }
                                )
                                pool_records[-1].update(pool_fields2)
                        except Exception:
                            pass

                        # primary config (same as main cfg) for this pool
                        primary_name = f"primary_{_safe_strategy_name(str(cfg.get('refine_strategy', 'grad')))}"
                        rec_primary2 = _run_one_strategy(
                            name=primary_name,
                            start="topk",
                            use_tolerance_map=True,
                            overrides=None,
                            base_cfg=cfg,
                            scored_results=scored2,
                            candidates=cand2,
                            anchor_refined=anchor2,
                            tolerance_map=tol2,
                            target=target,
                            xyz_forward=xyz_forward,
                            forward_xy=forward_xy,
                            forward_z=forward_z,
                            base_time_sec=float(base_time_sec2),
                        )
                        rec_primary2.update(pool_fields2)
                        pool_records.append(rec_primary2)

                        for s in extra_strategies:
                            try:
                                pools_allow = s.get("pools", None)
                                if isinstance(pools_allow, (list, tuple)) and len(pools_allow) > 0:
                                    if str(pool_spec.get("mode", "")).strip().lower() not in {str(x).strip().lower() for x in pools_allow}:
                                        continue
                                s_name = str(s.get("name", "strategy"))
                                s_start = str(s.get("start", "topk"))
                                s_use_tol = bool(s.get("use_tolerance_map", True))
                                s_over = dict(s.get("overrides") or {})
                                rec2 = _run_one_strategy(
                                    name=s_name,
                                    start=s_start,
                                    use_tolerance_map=s_use_tol,
                                    overrides=s_over,
                                    base_cfg=cfg,
                                    scored_results=scored2,
                                    candidates=cand2,
                                    anchor_refined=anchor2,
                                    tolerance_map=tol2,
                                    target=target,
                                    xyz_forward=xyz_forward,
                                    forward_xy=forward_xy,
                                    forward_z=forward_z,
                                    base_time_sec=float(base_time_sec2),
                                )
                                rec2.update(pool_fields2)
                                pool_records.append(rec2)
                            except Exception as e:
                                rec_err2 = {"sample_index": int(target.index), "strategy": s_name, "error": str(e)}
                                rec_err2.update(pool_fields2)
                                pool_records.append(rec_err2)

                        sample_strategy_records_all.extend(pool_records)
                        print(f"    [消融] {pool_tag}: top1 err_xyz_scaled={float(init2.err_xyz):.4f}", flush=True)
                    except Exception as e:
                        rec_err_pool = {"sample_index": int(target.index), "strategy": f"candidate_pool::{pool_tag}", "error": str(e)}
                        rec_err_pool.update(
                            {
                                "candidate_pool_mode": str(pool_spec.get("mode", "ensemble")),
                                "candidate_pool_model_id": (
                                    -1
                                    if str(pool_spec.get("mode", "ensemble")) == "ensemble"
                                    else (-2 if str(pool_spec.get("mode", "ensemble")) == "random" else int(pool_spec.get("model_id", 0)))
                                ),
                                "candidate_pool_total_candidates": int(pool_spec.get("total_candidates", 0)),
                                "candidate_pool_num_models": int(num_inverse_models),
                                "candidate_pool_tag": pool_tag,
                            }
                        )
                        sample_strategy_records_all.append(rec_err_pool)

            # 每个样本一个对比文件（便于论文写作/复现）
            (out_dir / f"sample_{target.index:06d}_strategy_compare.json").write_text(
                json.dumps(sample_strategy_records_all, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            strategy_compare_records.extend(sample_strategy_records_all)

        mat_acc_str = f"{mat_acc:.2%}" if mat_acc is not None else "N/A (无真值)"
        print(f"\n  [结果] err_xy={result.err_xy:.4f}, err_z_corot={result.err_z_corot:.4f}, "
              f"err_z_abs={result.err_z_abs:.4f}, mat_acc={mat_acc_str}")

        # 回归指标（更直观，便于写论文）
        target_xy = np.stack([target.abs_x_16, target.abs_y_16], axis=0)
        xy_metrics = compute_regression_metrics(result.pred_xy, target_xy)
        cz_metrics = compute_regression_metrics(result.pred_corot_z, target.corot_z_16)
        az_metrics = compute_regression_metrics(result.pred_abs_z, target.abs_z_16)
        print(
            f"  [回归指标] XY: r2={xy_metrics['r2']:.4f} rmse={xy_metrics['rmse']:.4f} | "
            f"corot_z: r2={cz_metrics['r2']:.4f} rmse={cz_metrics['rmse']:.4f} | "
            f"abs_z: r2={az_metrics['r2']:.4f} rmse={az_metrics['rmse']:.4f}"
        )

        # 收集全局指标
        all_xy_pred.append(result.pred_xy.reshape(-1))
        all_xy_gt.append(target_xy.reshape(-1))
        all_cz_pred.append(result.pred_corot_z.reshape(-1))
        all_cz_gt.append(target.corot_z_16.reshape(-1))
        all_az_pred.append(result.pred_abs_z.reshape(-1))
        all_az_gt.append(target.abs_z_16.reshape(-1))
        all_xyz_pred.append(np.concatenate([result.pred_xy, result.pred_abs_z[None, ...]], axis=0).reshape(-1))
        all_xyz_gt.append(np.concatenate([target_xy, target.abs_z_16[None, ...]], axis=0).reshape(-1))

        # 保存可视化
        export_this = (export_index_set is None) or (int(target.index) in export_index_set)
        max_vis = cfg.get("max_visualizations", None)
        should_save_vis = export_this and cfg.get("save_visualizations", True) and (
            max_vis is None or vis_saved_count < int(max_vis)
        )
        if should_save_vis:
            if bool(cfg.get("save_disp_visualization", True)):
                save_sample_visualization(
                    vis_dir / f"sample_{target.index:06d}_disp.{fig_ext}",
                    target, result
                )
            if bool(cfg.get("save_summary_grid_xyz", False)):
                save_sample_summary_grid_xyz(
                    vis_dir / f"sample_{target.index:06d}_summary_xyz.{fig_ext}",
                    target=target,
                    init_material=init_best.material,
                    opt_material=result.best_material,
                    opt_pred_xy=result.pred_xy,
                    init_pred_abs_z=init_az_pred,
                    opt_pred_abs_z=result.pred_abs_z,
                    rel_cfg=cfg,
                    init_metrics=init_metrics,
                    opt_metrics={
                        "err_xy": float(result.err_xy),
                        "err_z_abs": float(result.err_z_abs),
                        "err_xyz_scaled": float(result.err_xyz_scaled) if result.err_xyz_scaled is not None else float("nan"),
                    },
                )
            if bool(cfg.get("save_tolerance_visualization", True)):
                save_tolerance_visualization(
                    vis_dir / f"sample_{target.index:06d}_tolerance.{fig_ext}",
                    target, result
                )
            if cfg.get("save_error_maps", True):
                err_stats = save_error_maps_visualization(
                    vis_dir / f"sample_{target.index:06d}_errors.{fig_ext}",
                    target, result, cfg
                )
            else:
                err_stats = {}

            if cfg.get("save_3d_surfaces", True):
                save_3d_surface_visualization(
                    vis_dir / f"sample_{target.index:06d}_surface3d.{fig_ext}",
                    target, result, cfg
                )
            if cfg.get("save_surface_overlay_compare", True):
                save_3d_surface_overlay_comparison(
                    vis_dir / f"sample_{target.index:06d}_surface3d_overlay.{fig_ext}",
                    target,
                    result,
                    cfg,
                )
            vis_saved_count += 1
        else:
            err_stats = {}

        # 保存数组
        if cfg.get("save_arrays", False) and export_this:
            np.save(arrays_dir / f"sample_{target.index:06d}_material.npy", best_mat)

            # candidate scores (json) for ensemble/ablation visualizations
            cand_scores: List[Dict] = []
            for r in scored_results:
                if str(r.source).startswith("ensemble_sample_"):
                    try:
                        cid = int(str(r.source).split("_")[-1])
                    except Exception:
                        cid = None
                    if cid is None:
                        continue
                    cand_scores.append(
                        {
                            "candidate_id": int(cid),
                            "model_id": int(cand_meta.get("model_id", np.array([], dtype=np.int32))[cid]) if "model_id" in cand_meta else None,
                            "sample_id": int(cand_meta.get("sample_id", np.array([], dtype=np.int32))[cid]) if "sample_id" in cand_meta else None,
                            "source": str(r.source),
                            "err_xy": float(r.err_xy),
                            "err_z_corot": float(r.err_z),
                            "err_xyz_scaled": float(r.err_xyz),
                            "err_xyz_unscaled": float(r.err_xyz_unscaled),
                        }
                    )
                elif str(r.source) == "anchor_refined":
                    cand_scores.append(
                        {
                            "candidate_id": None,
                            "model_id": None,
                            "sample_id": None,
                            "source": str(r.source),
                            "err_xy": float(r.err_xy),
                            "err_z_corot": float(r.err_z),
                            "err_xyz_scaled": float(r.err_xyz),
                            "err_xyz_unscaled": float(r.err_xyz_unscaled),
                        }
                    )

            (arrays_dir / f"sample_{target.index:06d}_candidates_scores.json").write_text(
                json.dumps(
                    {
                        "index": int(target.index),
                        "K": int(candidates.shape[0]),
                        "num_samples_per_model": int(cfg.get("num_samples_per_model", 1)),
                        "scores": sorted(cand_scores, key=lambda d: (1e9 if d["candidate_id"] is None else d["candidate_id"])),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )

            # refinement trace (json) + histories (npz)
            refine_trace = best_metrics.get("_refine_trace", {})
            (arrays_dir / f"sample_{target.index:06d}_refine_trace.json").write_text(
                json.dumps({"index": int(target.index), "trace": refine_trace}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

            extra_npz: Dict[str, np.ndarray] = {}
            for k, v in cand_meta.items():
                try:
                    extra_npz[f"cand_{k}"] = np.asarray(v)
                except Exception:
                    continue
            extra_npz["candidates"] = np.asarray(candidates, dtype=np.float32)
            extra_npz["candidates_binary"] = np.asarray(candidates_binary, dtype=np.float32)

            grad_hist = best_metrics.get("_grad_history", None)
            if isinstance(grad_hist, dict):
                for k, v in grad_hist.items():
                    try:
                        extra_npz[f"grad_{k}"] = np.asarray(v)
                    except Exception:
                        continue
            disc_hist = best_metrics.get("_disc_history", None)
            if disc_hist is not None:
                extra_npz["disc_best_err"] = np.asarray(disc_hist, dtype=np.float32)
            ga_hist = best_metrics.get("_ga_history", None)
            if isinstance(ga_hist, dict):
                for k, v in ga_hist.items():
                    try:
                        extra_npz[f"ga_{k}"] = np.asarray(v)
                    except Exception:
                        continue

            np.savez_compressed(
                arrays_dir / f"sample_{target.index:06d}_metrics.npz",
                pred_xy=result.pred_xy,
                pred_corot_z=result.pred_corot_z,
                pred_abs_z=result.pred_abs_z,
                tolerance_map=tolerance_map,
                anchor_refined=anchor_refined,
                **extra_npz,
            )

        # 记录每样本详细信息（包含未优化基线，便于论文消融/表格）
        per_sample_records.append({
            "index": result.sample_index,
            "baseline_best": init_metrics,
            "fusion": fusion_metrics,
            "candidate_pool": {
                "K": int(candidates.shape[0]),
                "num_samples_per_model": int(cfg.get("num_samples_per_model", 1)),
            },
            "refine_trace": best_metrics.get("_refine_trace", {}),
            "final": {
                "err_xy": result.err_xy,
                "err_z_corot": result.err_z_corot,
                "err_z_abs": result.err_z_abs,
                "err_xyz": result.err_xyz,
                "err_xyz_scaled": result.err_xyz_scaled,
                "material_accuracy": result.material_accuracy,
                "xy_reg": xy_metrics,
                "corot_z_reg": cz_metrics,
                "abs_z_reg": az_metrics,
                **err_stats,
            },
            "improvement": {
                "err_xyz_gain": float(init_metrics["err_xyz"] - result.err_xyz),
                "err_xy_gain": float(init_metrics["err_xy"] - result.err_xy),
                "err_z_corot_gain": float(init_metrics["err_z_corot"] - result.err_z_corot),
                "err_z_abs_gain": float(init_metrics["err_z_abs"] - result.err_z_abs),
            }
        })

    # 步骤 6: 汇总结果
    print("\n" + "=" * 70)
    print("[6] 汇总结果")
    print("=" * 70)

    err_xy_list = [r.err_xy for r in results]
    err_z_corot_list = [r.err_z_corot for r in results]
    err_z_abs_list = [r.err_z_abs for r in results]
    err_xyz_list = [r.err_xyz for r in results]
    mat_acc_list = [r.material_accuracy for r in results if r.material_accuracy is not None]
    has_material_gt = len(mat_acc_list) > 0

    # 全局回归指标（跨样本展平）
    xy_global = compute_regression_metrics(np.concatenate(all_xy_pred), np.concatenate(all_xy_gt))
    cz_global = compute_regression_metrics(np.concatenate(all_cz_pred), np.concatenate(all_cz_gt))
    az_global = compute_regression_metrics(np.concatenate(all_az_pred), np.concatenate(all_az_gt))
    xyz_global = compute_regression_metrics(np.concatenate(all_xyz_pred), np.concatenate(all_xyz_gt))

    summary = {
        "timestamp": datetime.now().isoformat(),
        "config": {
            "dataset": cfg.get("dataset_npz_path_resolved", cfg["dataset_npz_path"]),
            "dataset_raw": cfg["dataset_npz_path"],
            "n_samples": len(results),
            "primary_candidate_pool_mode": str(cfg.get("primary_candidate_pool_mode", "ensemble")),
            "compare_candidate_pools": bool(cfg.get("compare_candidate_pools", False)),
            "candidate_pool_modes": cfg.get("candidate_pool_modes", []),
            "candidate_pool_total_candidates": cfg.get("candidate_pool_total_candidates", None),
            "topk_candidates": cfg["topk_candidates"],
            "num_samples_per_model": cfg["num_samples_per_model"],
            "refine_strategy": cfg.get("refine_strategy", "grad"),
            "select_best_by": cfg.get("select_best_by", "unscaled"),
            "grad_steps": cfg["grad_steps"],
            "grad_lr": cfg["grad_lr"],
            "lambda_trust": cfg["lambda_trust"],
            "lambda_tv": cfg["lambda_tv"],
            "grad_temp_start": cfg.get("grad_temp_start", 1.0),
            "grad_temp_end": cfg.get("grad_temp_end", 1.0),
            "grad_lambda_binarize": cfg.get("grad_lambda_binarize", 0.0),
            "discrete_refine": cfg.get("discrete_refine", {}),
            "ga_refine": cfg.get("ga_refine", {}),
            "weight_xy": cfg["weight_xy"],
            "weight_z": cfg["weight_z"],
        },
        "metric_definitions": get_error_metric_definitions(float(cfg["weight_xy"]), float(cfg["weight_z"])),
        "aggregate_metrics": {
            "err_xy_mean": float(np.mean(err_xy_list)),
            "err_xy_std": float(np.std(err_xy_list)),
            "err_z_corot_mean": float(np.mean(err_z_corot_list)),
            "err_z_corot_std": float(np.std(err_z_corot_list)),
            "err_z_abs_mean": float(np.mean(err_z_abs_list)),
            "err_z_abs_std": float(np.std(err_z_abs_list)),
            "err_xyz_mean": float(np.mean(err_xyz_list)),
            "err_xyz_std": float(np.std(err_xyz_list)),
            "err_xyz_p50": float(np.percentile(err_xyz_list, 50)),
            "err_xyz_p90": float(np.percentile(err_xyz_list, 90)),
            "err_xyz_p95": float(np.percentile(err_xyz_list, 95)),
            "material_accuracy_mean": float(np.mean(mat_acc_list)) if has_material_gt else None,
            "material_accuracy_std": float(np.std(mat_acc_list)) if has_material_gt else None,
        },
        "global_regression": {
            "xy": xy_global,
            "corot_z": cz_global,
            "abs_z": az_global,
            "xyz": xyz_global,
        },
        "per_sample": per_sample_records,
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    if bool(cfg.get("export_summary_csv", True)):
        _export_summary_csv(out_dir, summary)

    # -------------------- 额外输出：策略对比汇总（论文/消融） --------------------
    if bool(cfg.get("compare_strategies", False)) and len(strategy_compare_records) > 0:
        compare_csv = out_dir / "strategy_comparison.csv"
        cols = [
            "sample_index",
            "candidate_pool_mode",
            "candidate_pool_model_id",
            "candidate_pool_total_candidates",
            "candidate_pool_num_models",
            "candidate_pool_tag",
            "strategy",
            "start",
            "use_tolerance_map",
            "refine_strategy",
            "topk_candidates",
            "grad_steps",
            "discrete_enabled",
            "ga_enabled",
            "time_sec",
            "err_xy",
            "err_z_corot",
            "err_z_abs",
            "err_xyz_unscaled",
            "err_xyz_scaled",
            "objective_err_scaled",
            "material_accuracy",
            "stage",
            "error",
        ]
        with open(compare_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in strategy_compare_records:
                row = {k: r.get(k, None) for k in cols}
                w.writerow(row)

        # per-strategy summary
        by_strategy: Dict[str, List[Dict]] = {}
        for r in strategy_compare_records:
            pool = str(r.get("candidate_pool_tag") or "pool_unknown")
            s = str(r.get("strategy", "unknown"))
            key = f"{pool}::{s}"
            by_strategy.setdefault(key, []).append(r)

        summary_by_strategy: Dict[str, Dict] = {}
        for s, rows in by_strategy.items():
            err_scaled = [float(x.get("err_xyz_scaled")) for x in rows if x.get("err_xyz_scaled") is not None and str(x.get("err_xyz_scaled")).lower() != "nan"]
            err_unscaled = [float(x.get("err_xyz_unscaled")) for x in rows if x.get("err_xyz_unscaled") is not None and str(x.get("err_xyz_unscaled")).lower() != "nan"]
            t_sec = [float(x.get("time_sec")) for x in rows if x.get("time_sec") is not None and str(x.get("time_sec")).lower() != "nan"]
            n_err = sum(1 for x in rows if "error" in x and x.get("error"))
            summary_by_strategy[s] = {
                "n_rows": int(len(rows)),
                "n_error": int(n_err),
                "err_xyz_scaled": _summarize_numeric(err_scaled),
                "err_xyz_unscaled": _summarize_numeric(err_unscaled),
                "time_sec": _summarize_numeric(t_sec),
            }

        compare_summary = out_dir / "strategy_summary.json"
        compare_summary.write_text(
            json.dumps(
                {
                    "timestamp": datetime.now().isoformat(),
                    "compare_strategies": True,
                    "compare_candidate_pools": bool(cfg.get("compare_candidate_pools", False)),
                    "metric": "err_xyz_scaled (lower is better)",
                    "strategies": summary_by_strategy,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        # 生成消融图（plots/ + plot_data/，只依赖 strategy_comparison.csv；不需要额外画图脚本）
        if bool(cfg.get("auto_plot_results", True)) and bool(cfg.get("ablation_plots_enabled", True)):
            try:
                _generate_ablation_plots_and_csv(out_dir, compare_csv=compare_csv, cfg=cfg)
            except Exception as e:
                print(f"[WARN] ablation plots failed: {e}", flush=True)

    print(f"\n  err_xy: {summary['aggregate_metrics']['err_xy_mean']:.4f} ± {summary['aggregate_metrics']['err_xy_std']:.4f}")
    print(f"  err_z_corot: {summary['aggregate_metrics']['err_z_corot_mean']:.4f} ± {summary['aggregate_metrics']['err_z_corot_std']:.4f}")
    print(f"  err_z_abs: {summary['aggregate_metrics']['err_z_abs_mean']:.4f} ± {summary['aggregate_metrics']['err_z_abs_std']:.4f}")
    print(f"  err_xyz: {summary['aggregate_metrics']['err_xyz_mean']:.4f} ± {summary['aggregate_metrics']['err_xyz_std']:.4f}")
    print(f"  err_xyz percentiles: p50={summary['aggregate_metrics']['err_xyz_p50']:.4f} "
          f"p90={summary['aggregate_metrics']['err_xyz_p90']:.4f} "
          f"p95={summary['aggregate_metrics']['err_xyz_p95']:.4f}")
    print(
        "  global r2: "
        f"xy={summary['global_regression']['xy']['r2']:.4f} | "
        f"corot_z={summary['global_regression']['corot_z']['r2']:.4f} | "
        f"abs_z={summary['global_regression']['abs_z']['r2']:.4f} | "
        f"xyz={summary['global_regression']['xyz']['r2']:.4f}"
    )
    if has_material_gt:
        print(f"  material_accuracy: {summary['aggregate_metrics']['material_accuracy_mean']:.2%} ± {summary['aggregate_metrics']['material_accuracy_std']:.2%}")
    else:
        print(f"  material_accuracy: N/A (无真值材料)")

    print(f"\n  输出目录: {out_dir}")
    print("\n" + "=" * 70)
    print("XYZ 联合优化 Pipeline 完成!")
    print("=" * 70)

    return out_dir


if __name__ == "__main__":
    run(RUN_XYZ_CONFIG)
