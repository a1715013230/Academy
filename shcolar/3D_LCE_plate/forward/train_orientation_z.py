#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Forward 训练脚本 - 带取向编码和坐标编码版本

相比原版 train.py 的改进：
1. 材料数据包含取向信息：6通道 [is_LCE, orient_cos, orient_sin, x_norm, y_norm, r_norm]
   - is_LCE: LCE材料标识 (0/1)
   - orient_cos/orient_sin: LCE取向的三角函数编码
   - x_norm/y_norm: 归一化空间坐标 [-1, 1]
   - r_norm: 距中心的归一化径向距离 [0, √2]

2. 数据增强时同步变换取向向量和坐标：
   - flipX: cos分量和x_norm取反
   - flipY: sin分量和y_norm取反
   - swapXY: cos↔sin, x_norm↔y_norm 交换

3. 这样增强后的(材料→位移)对仍满足FEM物理规律，避免标签与输入失配

直接运行：
    python forward/train_with_orientation.py
"""

import sys
from pathlib import Path
from datetime import datetime
import os
import json
import re
import hashlib
import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
import wandb

DEFAULT_RUN_LOG_PATH = './results/run_logs/run_history.jsonl'

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SAMPLE_KEYS_NPZ_KEY = "sample_keys"
SAMPLE_KEYS_ALGO_KEY = "sample_keys_algorithm"
SAMPLE_KEYS_ALGO = "sha256(uint8(materials>0))"

def _json_default(obj):
    """JSON序列化的默认处理器，用于numpy/torch对象"""
    if isinstance(obj, (np.integer, np.floating)):
        return float(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, torch.Tensor):
        return obj.detach().cpu().numpy().tolist()
    if callable(obj):
        return str(obj)
    return str(obj)


def _serialize_disp_stat(val):
    """序列化 disp_mean/disp_std（支持标量或列表）"""
    if isinstance(val, (list, tuple)):
        return [float(x) for x in val]
    elif isinstance(val, np.ndarray):
        return [float(x) for x in val.flat]
    else:
        return float(val)

# 支持作为脚本直接运行
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir.parent))

from forward.config import TrainingConfig
from forward.training import Trainer, ZSobolevLoss
from forward.data import load_matlab_data, load_multiple_matlab_data, load_dual_data_paths, create_data_loaders, create_data_loaders_with_indices
from forward.data.onthefly_augmentation import create_augmented_data_loaders
from forward.utils import (
    set_deterministic_seeds,
    generate_wandb_run_name,
    generate_wandb_group_name,
    generate_wandb_tags,
    append_run_log,
    summarize_run_results
)
from forward.data import (
    encode_materials_2channel,
    encode_materials_3channel,
    encode_materials_3channel_overlap,
    data_flipX_with_orientation,
    data_flipY_with_orientation,
    data_flipZ,
    data_swapXY_with_orientation
)
from forward.data.transforms import data_convertBC1_improved
from forward.data import data_augmentation_with_orientation as data_augmentation


# ============================================================
# 配置区域 - 所有参数在这里改（放在最前面）
# ============================================================

# 📂 路径配置 - 在这里集中指定所有输出路径
PATHS_CONFIG = {
    'output_base_dir': r'E:/results',                    # 所有输出的基础目录
    'checkpoint_base_dir': r'E:/results/checkpoints/test_z_new',    # checkpoint 基础目录（每个 run 会创建子目录）
    'tensorboard_base_dir': r'E:/results/tensorboard',   # TensorBoard 基础目录
    'run_log_path': r'E:/results/run_logs/run_history.jsonl',  # 运行日志 JSONL 路径
    'wandb_dir': r'E:/results/wandb',                    # wandb 本地日志目录
}

# 数据路径和基本配置
DATA_CONFIG = {
    # 单文件模式
    # : 'shcolar/3D_LCE_plate/move2sever/inverse_design/move2sever/data/lce_plate_layered_island_10x30_21x61_9ch_temp50.mat',

    # 多文件模式 - 列表形式（推荐用于大数据）
    'data_paths': [
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk000.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk001.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk002.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk003.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk004.npz",
    ],

    # ⭐ 双列表加载模式 - 需要转置的数据路径（可选）
    # 用于混合不同来源的数据：
    # - data_paths: 新格式数据（不需要转置）
    # - data_paths_transposed: 旧格式数据（需要转置）
    'data_paths_transposed': [
        # r"E:\data\old_format_file.npz",
    ],

    # 如果 data_paths 和 data_paths_transposed 都为空，使用单文件模式
     'data_path': 'shcolar/3D_LCE_plate/move2sever/inverse_design/move2sever/data/lce_plate_layered_island_10x30_21x61_9ch_temp50.mat',
}

# 数据预处理配置
PREPROCESSING_CONFIG = {
    'num_samples': None,  # None = 全部，或指定数字
    'do_data_augment': True,  # 是否进行数据增强
    'target_height': 16,  # 降采样目标高度
    'target_width': 16,   # 降采样目标宽度
    'use_data_convertBC1': False,  # ✅ 禁用data_convertBC1（LCE使用diagonal_2point BC，已固定刚体运动）
    'enable_outlier_filter': True,  # ⭐ 是否启用异常值过滤（3σ准则）
    'outlier_threshold': 3.0,  # 异常值阈值倍数（推荐: 3.0严格, 5.0宽松）

    # ⭐ 位移标准化模式
    'disp_normalization_mode': 'global',  # 'per_channel': 按通道独立标准化 | 'global': 全局统一标准化
                                               # per_channel: disp_mean/std = [mx, my, mz], 每个通道独立N(0,1)
                                               # global: disp_mean/std = scalar, 所有通道共用一个均值/标差
}

# 数据增强策略配置
#
# ⚠️ 重要：数据增强的适用条件和边界条件要求
#
# 取向编码版本的增强逻辑（3通道版本）：
# - 材料现在是3通道：[is_LCE, orient_cos, orient_sin]
# - flipX时：对orient_cos取反，实现物理上的180°翻转
# - flipY时：对orient_sin取反，实现物理上的镜像翻转
# - 这样增强后的样本保持物理一致性
#
# 边界条件要求：
# - L_shaped_3point BC: 不对称，禁用flipx/flipy
# - diagonal_2point BC: 对称，可启用所有增强
#
AUGMENTATION_CONFIG = {
    'flip_x': False,     # 左右翻转（L_shaped_3point BC下禁用）
    'flip_y': False,     # 前后翻转（L_shaped_3point BC下禁用）
    'flip_z': False,     # Z轴翻转（禁用）
    'swap_xy': True,    # 交换XY轴（禁用）
}

# 位移和模型配置
DISPLACEMENT_CONFIG = {
    'displacement_mode': 'auto',  # auto|absolute|corotational|multi_channel

    # ⭐ 位移通道配置（核心配置，决定模型输出通道数）
    # 1 通道：['disp_abs_x']
    # 2 通道：['disp_abs_x', 'disp_abs_y']
    # 3 通道：['disp_abs_x', 'disp_abs_y', 'disp_abs_z']
    'displacement_keys': ['disp_corot_z'],

    # 🧪 多任务XYZ模式下使用的通道配置（默认使用共回转位移）
    # 当 TRAINING_CONFIG['multi_task_xyz'] 为 True 时，会自动切换为该列表
   # 'multi_task_xyz_keys': ['disp_abs_x', 'disp_abs_y', 'disp_abs_z'],

    # ⭐ 输出通道语义名称（与 displacement_keys 一一对应）
    # 如果不指定，会自动从 displacement_keys 推断
    # 'output_components': ['ux', 'uy'],  # 或 ['ux', 'uy', 'uz']

    # output_channels 不写，交给 TrainingConfig.__post_init__ 自动 = len(displacement_keys)

    # 模型类型（model_type）
    # 说明：具体可用字符串与实现以 forward/training/trainer.py 中的模型工厂为准。
    #
    # Z-only 常用可选项：
    # - 'unet16_z_light'：Z-only 轻量级 UNet
    # - 'unet16_z_light_gainbias'：在 unet16_z_light 基础上增加“样本级仿射校准”(z_pred = g*z_raw + b)，用于修正幅值/均值偏差
    #
    # 也可以直接复用通用 16×16 位移模型（输出通道设为 1 即可训练 z）：
    # - 'unet16' / 'unet16_resse' / 'unet16_resse_attn' / 'unet16_resse_attn_medium' / 'unet16_resse_attn_medium_gc'
    # - 'resnet_lite' / 'deepwide_se'（用于基线对比）
    #
    # 消融实验建议（最多 5 个模型；你最终采用 UNet 系列时，建议这样做）：
    # 1) resnet_lite（baseline）
    # 2) deepwide_se（CNN 强基线）
    # 3) unet16（UNet 基线）
    # 4) unet16_z_light（Z-only 轻量 UNet）
    # 5) unet16_z_light_gainbias（最终采用/主力候选：幅值/均值偏差更稳）
    'model_type': 'unet16_z_light',

    # ⭐ 特征配置选项
    'use_coordinate_encoding': False,  # True: 根据编码类型添加坐标 (2channel→5, 3channel→6, simple_shift→4), False: 仅基础编码 (2channel→2, 3channel→3, simple_shift→1)
    'material_encoding_type': '3channel',  # 🎯 '2channel': [has_0deg, has_90deg] 存在性编码 | '3channel': [is_LCE, orient_cos, orient_sin] 方向编码（overlap 默认归一化到 0.707/0.707） | '3channel_amp': 3channel但保留 overlap 幅值（overlap=1/1，推荐用于 z） | '3channel_overlap': [has_0deg, has_90deg, overlap_flag]
                                           # ⭐ NEW: 'simple_shift': [material-1] 论文风格，{0,1,2}→{-1,0,1} 单通道编码 | 'matlab_2channel': [raw_material_0, raw_material_1] MATLAB全局标准化
                                           # 推荐: 3channel（保持方向连续性，与374fdc9一致）| simple_shift（论文对标，最简洁）

    # ⭐ 变形坐标配置（对标MATLAB readFEA_oriBC_frame）
    'use_deformed_coords': False,    # True: 将位移转换为变形后坐标 (初始坐标 + 位移)
    'initial_grid_shape': (61, 61),  # 初始网格形状
    'physical_size': (45.0, 45.0),     # 物理尺寸 (length, width)
    'initial_z_value': 0.5,          # 初始Z坐标值（仅记录用，z 通道不加初始坐标）
}

# 🚀 训练配置 - 加速优化版本
TRAINING_CONFIG = {
    'batch_size': 128,           # 🚀 提升批大小（数据加载优化后可用更大批次）
    'num_epochs': 1000,
    'learning_rate': 1e-3,      # ✅ 提升到1e-3，恢复正常学习能力
    'weight_decay': 1e-2,       # ✅ 降低正则化强度
    'train_ratio': 0.90,
    'val_ratio': 0.10,
    'test_ratio': 0.0,
    'early_stop_patience': 18,   # ✅ 延长耐心值，允许更充分训练
    # 选择“最佳模型/早停/Plateau调度”的监控指标（核心：对齐你最终关心的指标）
    'monitor_metric': 'val_r2',   # 'val_loss' | 'val_r2' | 'val_accuracy'
    'monitor_mode': 'max',        # 'min'（loss）或 'max'（r2/accuracy）

    # 损失函数
    # 'mse'｜'huber'｜'l1'：普通像素损失
    # 'z_sobolev'：原始 z-only Sobolev 损失
    # 'amp_shape_z'：幅值+形状解耦的 Sobolev 损失
    # 'rel_mse_sobolev'：💎 RelMSE + Sobolev（直接优化 R²，推荐 Z-only）
    'loss_type': 'mse',
    'huber_delta': 0.05,    # 仅当 loss_type='huber' 或 smooth L1 时生效

    # ⭐ ZSobolevLoss配置（z-only训练专用）
    # 当 loss_type='z_sobolev' 或 'amp_shape_z' 时启用，对 z 形状应用 Sobolev 约束
    'z_sobolev_value_weight': 1,   # z值损失权重
    'z_sobolev_grad_weight': 20,   # 梯度损失权重（∂z/∂x, ∂z/∂y）
    'z_sobolev_lap_weight': 0,     # 拉普拉斯损失权重（曲率约束，可选）

    # ⭐ AmpShapeZSobolevLoss 配置（loss_type='amp_shape_z' 时生效）
    # L = lambda_amp * L_amp + lambda_shape * L_shape
    'amp_shape_lambda_amp': 1.0,
    'amp_shape_lambda_shape': 1.0,
    # 幅值项使用哪些统计量（更“密集”的统计量能更稳定地推动幅值校准）
    # - maxabs: max(|z|)（梯度稀疏）
    # - mean/std: 对应样本的均值/标准差（梯度密集，推荐用于 gain/bias 校准）
    # - rms: sqrt(mean(z^2))
    'amp_shape_amp_weight_maxabs': 0.2,
    'amp_shape_amp_weight_std': 1.0,
    'amp_shape_amp_weight_mean': 0.2,
    'amp_shape_amp_weight_rms': 0.0,
    # 若为 None，则沿用 z_sobolev_grad_weight
    'amp_shape_grad_weight': 10,

    # 💎 RelMSESobolevLoss配置（Z-only 推荐，直接优化 R²）
    # 当 loss_type='rel_mse_sobolev' 时启用
    # 损失组成：L = rel_mse + lambda_sob * sobolev
    # rel_mse ≈ 1 - R²，训练方向直接是 R² 最大化
    'rel_mse_lambda_sob': 0.05,    # Sobolev 正则权重（明显小于 1，不抢主角）
    'rel_mse_eps': 1e-4,           # 防除零的小常数
    'rel_mse_max_rel': 10.0,       # 防止极端样本梯度爆炸的最大相对误差

    # 🆕 边界条件物理约束损失配置
    'bc_loss_weight': 0,       # 边界条件损失权重 (0.0=禁用, 推荐: 0.1~1.0)
    # BC损失细节：在16×16输出上对角点施加物理约束
    # - 点(0,0): 固定约束 ux=uy=0
    # - 点(15,15): 等位移约束 ux=uy
    # 突破R²=0.967平台的尝试：通过物理约束引导网络学习正确的边界行为

    # 🎯 可重现性配置（确保对比实验公平性）
    'random_seed': 42,          # 🎯 固定随机种子，确保数据切分和权重初始化一致
    'deterministic': True,      # 🎯 启用确定性训练（牺牲少量性能换取完全可重现）

    # 🚀 数据加载优化参数
    'num_workers': 0,           # ⚠️ Windows上设为0避免多进程问题
    'pin_memory': False,         # 加速GPU传输
    'use_cosine_scheduler': False,  # 使用ReduceLROnPlateau（更适合本任务后期“挖潜”）
    'warmup_epochs': 12,          # ❌ 关闭Warmup（设为0）

    # 🧪 多任务开关：同时预测 [ux, uy, uz]
    'multi_task_xyz': False,          # False: 仅预测 z；True: 同时预测 ux, uy, uz
    'multi_task_lambda_xy': 1.0,      # xy 的 MSE 损失权重
    'multi_task_lambda_z': 1.0,       # z 的 Sobolev 损失权重

    # 🧪 验证集划分开关：强制使用前 N 个样本作为验证集（例如前 N 个都是 island）
    # None: 使用默认随机划分；正整数: 前 N 个样本作为 val，其余全部用于 train，不再切 test
    'island_val_size': None,

    # 🔧 Scheduler配置（ReduceLROnPlateau）
    'scheduler_factor': 0.5,    # 学习率衰减因子（每次降到50%）
    'scheduler_patience': 8,   # ✅ 提高patience到15，不要频繁降低学习率

    # ⭐ 梯度裁剪配置
    'grad_clip_norm': 10.0,      # 放宽梯度裁剪阈值（从1.0提升到5.0，观察后最多到10.0）

    # 🧪 gain/bias head（仅当 model_type='unet16_z_light_gainbias' 时有效）
    # head 通常需要更快的学习、更弱的 weight_decay 来对齐“幅值/均值”
    'gainbias_head_lr_mult': 5.0,
    'gainbias_head_weight_decay': 0.0,
    # 传给 UNet16_Z_Light_GainBias
    'gain_clamp': (-1.0, 1.0),
    'bias_scale': 0.5,
    'gain_mlp_hidden': 128,

    # 🧪 Strategy 3：teacher 校准监督（用当前 z_raw 与 gt 计算闭式最优仿射 g*/b* 来监督 head）
    # 目标：让 head 学到“样本相关”的校准能力，逼近 diagnose_z_bottleneck.py 的 R2_scaled_demean 上界
    'gain_calib_weight': 0.05,        # 0 关闭；建议 0.02~0.1
    'gain_calib_start_epoch': 10,     # 先让主干学形状，再开始校准监督
    'gain_calib_eps': 1e-6,
    'gain_calib_gmax': 5.0,           # 限制闭式解斜率范围，避免早期爆炸
    'gain_calib_use_bias': True,      # True: 监督 (g,b)；False: 仅监督 g

    # =========================
    # 评估-only：仿射校准诊断（方案A）
    # =========================
    # 说明：
    # - 只用 train 拟合（不使用 val/test 拟合，避免泄漏），并在 val 上评估校准后的 R2；
    # - 特征仅来自 pred 统计量（mean/std/rms/maxabs），最轻量、最不改数据管线。
    'enable_conditional_affine_eval': True,
    'conditional_affine_use_bias': True,
    'conditional_affine_fit_max_batches': None,   # None 表示用完整 train_loader
    'conditional_affine_ridge_lambda': 1e-3,     # ridge 正则：防止病态
    'conditional_affine_clamp_a_min': 0.0,
    'conditional_affine_clamp_a_max': 10.0,
    'conditional_affine_eps': 1e-6,

    # 📊 wandb 可视化配置
    'use_wandb': True,              # 启用 wandb 日志
    'wandb_project': 'lce-forward-train',  # wandb 项目名
    'run_name': None,               # 运行名称，None 表示自动生成

    # 🆕 实验组织策略 (group + tag)
    'wandb_group_strategy': 'single',  # 'ablation' = 消融实验分组 | 'single' = 单独运行
    'wandb_tags_auto': True,        # 自动生成tags (根据bc_loss_weight等)

    'run_log_path': DEFAULT_RUN_LOG_PATH,

    # 🔄 检查点和恢复训练配置
    # 'resume_from_checkpoint': r"E:\results\checkpoints\1145.-3in-uz-3channel_amp-amp_shape_z-unet16_z_light-1e3-wd10e3-bc0-bs512-s42-1226\best_model.pth",  # checkpoint文件路径，None表示从头开始
    # 'resume_from_checkpoint': 'E:/results/checkpoints/best_model.pth',  # 示例路径
    # 'load_optimizer_state': True,  # ⭐ False=只加载模型权重（推荐，避免旧动量污染），True=完整恢复
    'save_best_only': True,     # 只保存最佳模型
}

# ============================================================


class MultiTaskXYZLoss(nn.Module):
    """
    多任务损失：
    - xy 通道使用 MSE
    - z 通道使用 ZSobolevLoss

    约定：
    outputs/targets 的通道顺序为 [ux, uy, uz]（或 [disp_x, disp_y, disp_z]）
    """

    def __init__(self,
                 value_weight: float = 1.0,
                 grad_weight: float = 0.1,
                 lap_weight: float = 0.0,
                 lambda_xy: float = 1.0,
                 lambda_z: float = 1.0):
        super().__init__()
        self.lambda_xy = float(lambda_xy)
        self.lambda_z = float(lambda_z)
        self.mse_xy = nn.MSELoss()
        # 内部封装一个 ZSobolevLoss，只作用在 z 通道
        self.z_loss = ZSobolevLoss(
            value_weight=value_weight,
            grad_weight=grad_weight,
            lap_weight=lap_weight
        )

    def forward(self, outputs: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """
        Args:
            outputs: [B, 3, H, W]
            targets: [B, 3, H, W]
        """
        if outputs.shape[1] < 3 or targets.shape[1] < 3:
            raise ValueError(
                f"MultiTaskXYZLoss 需要至少 3 个通道 [ux, uy, uz]，"
                f"当前 outputs.shape={outputs.shape}, targets.shape={targets.shape}"
            )

        # xy: MSE
        pred_xy = outputs[:, 0:2, ...]
        true_xy = targets[:, 0:2, ...]
        loss_xy = self.mse_xy(pred_xy, true_xy)

        # z: Sobolev
        pred_z = outputs[:, 2:3, ...]
        true_z = targets[:, 2:3, ...]
        loss_z = self.z_loss(pred_z, true_z)

        return self.lambda_xy * loss_xy + self.lambda_z * loss_z


# ============================================================
class AmpShapeZSobolevLoss(nn.Module):
    """
    幅值 + 形状解耦的 z-loss：
    - 假设 outputs/targets 形状为 [B, 1, H, W]
    - 幅值: A = max |z|
    - 形状: S = z / (A + eps)
    - 总损失: L = λ_amp * L_amp + λ_shape * L_shape
      其中 L_shape 使用 ZSobolevLoss 作用在归一化后的 S 上。
    """

    def __init__(self,
                 value_weight: float = 1.0,
                 grad_weight: float = 0.1,
                 lap_weight: float = 0.0,
                 lambda_amp: float = 1.0,
                 lambda_shape: float = 1.0,
                 amp_weight_maxabs: float = 1.0,
                 amp_weight_std: float = 0.0,
                 amp_weight_mean: float = 0.0,
                 amp_weight_rms: float = 0.0):
        super().__init__()
        self.lambda_amp = float(lambda_amp)
        self.lambda_shape = float(lambda_shape)
        self.amp_weight_maxabs = float(amp_weight_maxabs)
        self.amp_weight_std = float(amp_weight_std)
        self.amp_weight_mean = float(amp_weight_mean)
        self.amp_weight_rms = float(amp_weight_rms)
        self.amp_loss = nn.L1Loss()
        self.shape_loss = ZSobolevLoss(
            value_weight=value_weight,
            grad_weight=grad_weight,
            lap_weight=lap_weight
        )

    def forward(self, outputs: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        # outputs / targets: [B, 1, H, W]
        if outputs.ndim != 4 or targets.ndim != 4:
            raise ValueError(f"AmpShapeZSobolevLoss 期望 4D 张量 [B,1,H,W]，got {outputs.shape}, {targets.shape}")
        if outputs.shape[1] != 1 or targets.shape[1] != 1:
            raise ValueError(
                f"AmpShapeZSobolevLoss 只支持单通道 z，当前 outputs.shape={outputs.shape}, targets.shape={targets.shape}"
            )

        B = outputs.size(0)
        z_pred = outputs.view(B, -1)   # [B, H*W]
        z_true = targets.view(B, -1)   # [B, H*W]

        eps = 1e-6
        # 每个样本的最大绝对值
        A_pred = z_pred.abs().max(dim=1).values  # [B]
        A_true = z_true.abs().max(dim=1).values  # [B]

        # 幅值损失（标量）
        # 说明：max(|z|) 的梯度非常稀疏（只来自极少数像素），在 “需要学幅值校准(gain/bias)” 的场景下不够稳定。
        # 因此支持混入 mean/std/rms 这类“密集统计量”，让幅值校准的梯度更可靠。
        w_maxabs = self.amp_weight_maxabs
        w_std = self.amp_weight_std
        w_mean = self.amp_weight_mean
        w_rms = self.amp_weight_rms
        w_sum = w_maxabs + w_std + w_mean + w_rms
        if w_sum <= 0:
            w_maxabs, w_sum = 1.0, 1.0

        L_amp = 0.0
        if w_maxabs > 0:
            L_amp = L_amp + w_maxabs * self.amp_loss(A_pred, A_true)
        if w_mean > 0:
            mu_pred = z_pred.mean(dim=1)
            mu_true = z_true.mean(dim=1)
            L_amp = L_amp + w_mean * self.amp_loss(mu_pred, mu_true)
        if w_std > 0:
            std_pred = z_pred.std(dim=1, unbiased=False)
            std_true = z_true.std(dim=1, unbiased=False)
            L_amp = L_amp + w_std * self.amp_loss(std_pred, std_true)
        if w_rms > 0:
            rms_pred = torch.sqrt((z_pred * z_pred).mean(dim=1) + eps)
            rms_true = torch.sqrt((z_true * z_true).mean(dim=1) + eps)
            L_amp = L_amp + w_rms * self.amp_loss(rms_pred, rms_true)

        L_amp = L_amp / float(w_sum)

        # 归一化形状：S = z / (A + eps)，再 reshape 回 [B,1,H,W]
        S_pred = (z_pred / (A_pred.unsqueeze(1) + eps)).view_as(outputs)
        S_true = (z_true / (A_true.unsqueeze(1) + eps)).view_as(targets)

        # 形状损失：Sobolev 只作用在归一化后的 S 上
        L_shape = self.shape_loss(S_pred, S_true)

        return self.lambda_amp * L_amp + self.lambda_shape * L_shape


# ============================================================
# RelMSE + Sobolev Loss: 相对 MSE（直接对齐 R²）+ 弱 Sobolev 正则
# ============================================================

class RelMSESobolevLoss(nn.Module):
    """
    RelMSE + Sobolev Loss：直接优化 R² 的 z-only 损失函数

    核心思想：
    - 主损失 L_rel：相对 MSE（按样本归一化），直接对应 1 - R²
    - 辅助损失 L_sob：一阶 Sobolev 正则（空间平滑），防止锯齿/格子噪声

    总损失：L = L_rel + lambda_sob * L_sob

    特点：
    - 训练方向直接就是"平均 R² 最大化"
    - Sobolev 只做物理平滑，不抢主角
    - 简单差分足够用于 16×16 网格

    Args:
        lambda_sob: Sobolev 正则权重（默认 0.05，明显小于 1）
        eps: 防止除零的小常数（默认 1e-4）
        max_rel: 防止极端样本梯度爆炸的最大相对误差（默认 10.0）
    """

    def __init__(self,
                 lambda_sob: float = 0.05,
                 eps: float = 1e-4,
                 max_rel: float = 10.0):
        super().__init__()
        self.lambda_sob = float(lambda_sob)
        self.eps = float(eps)
        self.max_rel = float(max_rel)

    def _relative_mse(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        """
        相对 MSE 损失（按样本归一化）

        返回值约等于 1 - R²，越小越好
        """
        # pred, target: (B, 1, H, W)
        diff = pred - target                                    # (B, 1, H, W)
        mse_per_sample = diff.pow(2).mean(dim=[1, 2, 3])       # (B,)

        # 每个样本 target 的方差（去均值）
        target_mean = target.mean(dim=[1, 2, 3], keepdim=True)  # (B, 1, 1, 1)
        var_per_sample = (target - target_mean).pow(2).mean(dim=[1, 2, 3])  # (B,)

        # 相对 MSE：约等于 1 - R²
        rel = mse_per_sample / (var_per_sample + self.eps)

        # 防止个别极端样本把梯度冲爆
        rel = torch.clamp(rel, 0.0, self.max_rel)

        return rel.mean()

    def _sobolev_grad(self, pred: torch.Tensor, target: torch.Tensor) -> torch.Tensor:
        """
        一阶 Sobolev loss：约束 z 的 x/y 方向梯度

        使用简单一阶差分，对 16×16 网格足够
        """
        # pred, target: (B, 1, H, W)

        # x 方向差分 (沿 H 维度)
        gradx_p = pred[..., 1:, :] - pred[..., :-1, :]  # (B, 1, H-1, W)
        gradx_t = target[..., 1:, :] - target[..., :-1, :]

        # y 方向差分 (沿 W 维度)
        grady_p = pred[..., :, 1:] - pred[..., :, :-1]  # (B, 1, H, W-1)
        grady_t = target[..., :, 1:] - target[..., :, :-1]

        loss_gradx = (gradx_p - gradx_t).pow(2).mean()
        loss_grady = (grady_p - grady_t).pow(2).mean()

        return loss_gradx + loss_grady

    def forward(self, outputs: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """
        Args:
            outputs: 预测 z 位移，shape (B, 1, H, W)
            targets: 目标 z 位移，shape (B, 1, H, W)

        Returns:
            loss: 标量 tensor
        """
        if outputs.ndim != 4 or targets.ndim != 4:
            raise ValueError(f"RelMSESobolevLoss 期望 4D 张量 [B,1,H,W]，got {outputs.shape}, {targets.shape}")

        # 主损失：相对 MSE（直接对齐 R²）
        rel_mse = self._relative_mse(outputs, targets)

        # 辅助损失：一阶 Sobolev 正则（空间平滑）
        sobolev = self._sobolev_grad(outputs, targets)

        return rel_mse + self.lambda_sob * sobolev

    def get_component_losses(self, outputs: torch.Tensor, targets: torch.Tensor) -> dict:
        """
        获取各项损失分量（用于日志记录）

        Returns:
            dict: {'rel_mse': ..., 'sobolev': ..., 'approx_r2': ...}
        """
        with torch.no_grad():
            rel_mse = self._relative_mse(outputs, targets)
            sobolev = self._sobolev_grad(outputs, targets)
            approx_r2 = 1.0 - rel_mse.item()

        return {
            'rel_mse': rel_mse.item(),
            'sobolev': sobolev.item(),
            'approx_r2': approx_r2,
        }


# ============================================================


def _to_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {'1', 'true', 'yes', 'y', 'on'}
    return bool(value)


def _apply_wandb_sweep_overrides() -> dict:
    """
    Apply wandb sweep parameters early so the actual training config matches the
    sweep config shown in the UI.
    """
    if os.environ.get('WANDB_SWEEP_ID') is None:
        return {}
    if not TRAINING_CONFIG.get('use_wandb', True):
        return {}

    if wandb.run is None:
        try:
            wandb.init(
                project=os.environ.get('WANDB_PROJECT', TRAINING_CONFIG.get('wandb_project', 'lce-forward-train')),
                dir=PATHS_CONFIG.get('wandb_dir'),
                settings=wandb.Settings(console='wrap', init_timeout=180)
            )
        except Exception as e:
            print(f"[WARN] wandb init (early sweep) failed: {e}")
            return {}

    try:
        sweep_cfg = dict(wandb.config)
    except Exception:
        sweep_cfg = {}

    if not sweep_cfg:
        return {}

    def _set(cfg: dict, key: str, value, cast=None) -> None:
        if value is None:
            return
        try:
            cfg[key] = cast(value) if cast else value
        except Exception:
            return

    def _set_displacement_keys(value) -> None:
        if value is None:
            return
        if isinstance(value, str):
            keys = [v.strip() for v in value.split(',') if v.strip()]
            if not keys and value.strip():
                keys = [value.strip()]
        elif isinstance(value, (list, tuple)):
            keys = [str(v).strip() for v in value if str(v).strip()]
        else:
            return

        if keys:
            DISPLACEMENT_CONFIG['displacement_keys'] = keys

    _set(DISPLACEMENT_CONFIG, 'model_type', sweep_cfg.get('model_type'), str)
    _set(DISPLACEMENT_CONFIG, 'material_encoding_type', sweep_cfg.get('material_encoding_type'), str)
    _set_displacement_keys(sweep_cfg.get('displacement_keys'))

    _set(TRAINING_CONFIG, 'batch_size', sweep_cfg.get('batch_size'), int)
    _set(TRAINING_CONFIG, 'learning_rate', sweep_cfg.get('learning_rate'), float)
    _set(TRAINING_CONFIG, 'weight_decay', sweep_cfg.get('weight_decay'), float)
    _set(TRAINING_CONFIG, 'bc_loss_weight', sweep_cfg.get('bc_loss_weight'), float)
    _set(TRAINING_CONFIG, 'loss_type', sweep_cfg.get('loss_type'), str)
    _set(TRAINING_CONFIG, 'random_seed', sweep_cfg.get('random_seed'), int)
    _set(TRAINING_CONFIG, 'use_cosine_scheduler', sweep_cfg.get('use_cosine_scheduler'), _to_bool)
    _set(TRAINING_CONFIG, 'warmup_epochs', sweep_cfg.get('warmup_epochs'), int)
    _set(TRAINING_CONFIG, 'scheduler_patience', sweep_cfg.get('scheduler_patience'), int)
    _set(TRAINING_CONFIG, 'early_stop_patience', sweep_cfg.get('early_stop_patience'), int)
    _set(TRAINING_CONFIG, 'wandb_group_strategy', sweep_cfg.get('wandb_group_strategy'), str)
    _set(TRAINING_CONFIG, 'wandb_tags_auto', sweep_cfg.get('wandb_tags_auto'), _to_bool)

    print("[SWEEP] applied overrides:")
    print(f"  model_type = {DISPLACEMENT_CONFIG.get('model_type')}")
    print(f"  displacement_keys = {DISPLACEMENT_CONFIG.get('displacement_keys')}")
    print(f"  material_encoding_type = {DISPLACEMENT_CONFIG.get('material_encoding_type')}")
    print(f"  batch_size = {TRAINING_CONFIG.get('batch_size')}")
    print(f"  learning_rate = {TRAINING_CONFIG.get('learning_rate')}")
    print(f"  weight_decay = {TRAINING_CONFIG.get('weight_decay')}")
    print(f"  loss_type = {TRAINING_CONFIG.get('loss_type')}")
    return sweep_cfg


def _build_displacement_variant_tag(displacement_keys) -> str:
    keys = [str(k).strip().lower() for k in (displacement_keys or []) if str(k).strip()]
    if not keys:
        return "disp"

    mode = "corot" if any("corot" in k for k in keys) else "abs" if any("abs" in k for k in keys) else "disp"
    axes = []
    for axis in ("x", "y", "z"):
        if any(k.endswith(f"_{axis}") for k in keys):
            axes.append(axis)
    axis_tag = "".join(axes) if axes else "u"
    return f"{mode}_{axis_tag}"


def _reserve_unique_run_dir(base_dir: str, desired_run_name: str):
    root = Path(base_dir)
    root.mkdir(parents=True, exist_ok=True)

    candidate_name = desired_run_name
    candidate_dir = root / candidate_name
    if (not candidate_dir.exists()) or (not any(candidate_dir.iterdir())):
        candidate_dir.mkdir(parents=True, exist_ok=True)
        return candidate_name, str(candidate_dir)

    suffix = 2
    while True:
        candidate_name = f"{desired_run_name}-r{suffix:02d}"
        candidate_dir = root / candidate_name
        if not candidate_dir.exists():
            candidate_dir.mkdir(parents=True, exist_ok=True)
            return candidate_name, str(candidate_dir)
        suffix += 1


# ============================================================


def train_forward_with_orientation():
    """执行训练 - 带取向编码版本"""

    training_start = datetime.now()

    print("" + "="*70)
    print("Forward 训练 - 带取向编码和坐标编码版本")
    print("="*70)
    print(f"开始时间: {training_start.strftime('%Y-%m-%d %H:%M:%S')}")

    # ============================================================
    # 🎯 第一步：应用 sweep 超参数（确保本地训练配置与 wandb sweep 一致）
    # ============================================================
    _apply_wandb_sweep_overrides()

    # ============================================================
    # 🎯 第二步：设置确定性种子（确保对比实验公平性）
    # ============================================================
    random_seed = TRAINING_CONFIG.get('random_seed', 42)
    deterministic = TRAINING_CONFIG.get('deterministic', True)

    set_deterministic_seeds(seed=random_seed, deterministic=deterministic)

    # ============================================================
    # ⭐ 第二步：根据多任务开关，切换位移通道配置
    # ============================================================
    multi_task_xyz = TRAINING_CONFIG.get('multi_task_xyz', False)
    if multi_task_xyz:
        print("="*70)
        print("⭐ 多任务 XYZ 模式已启用：同时预测 [ux, uy, uz]")
        print("   - xy 通道使用 MSE")
        print("   - z  通道使用 ZSobolevLoss")
        print("="*70)
        # 如果配置中提供了自定义通道列表，则优先使用
        keys_xyz = DISPLACEMENT_CONFIG.get('multi_task_xyz_keys') or [
            'disp_corot_x', 'disp_corot_y', 'disp_corot_z'
        ]
        DISPLACEMENT_CONFIG['displacement_keys'] = list(keys_xyz)
        # 可选：提供语义名称，便于日志记录
        DISPLACEMENT_CONFIG.setdefault('output_components', ['ux', 'uy', 'uz'])
    else:
        # 确保回到 z-only 配置
        DISPLACEMENT_CONFIG['displacement_keys'] = DISPLACEMENT_CONFIG.get('displacement_keys')
        # 保持与原逻辑兼容，不强制设置 output_components

    # 加载数据 - 支持单文件、多文件和双列表模式
    print("加载数据...")

    # 判断是否使用双列表或多文件模式
    # 评估 abs + convertBC1 是否有正向作用时，一个常见设置是“只训练 disp_abs_z”。
    # 但 data_convertBC1_improved 需要 (abs_x, abs_y, abs_z) 才能完整估计并移除刚体转动。
    # 因此：当启用 use_data_convertBC1 且训练目标为 abs_* 时，强制加载 xyz 三通道用于转换，
    # 转换完成后再裁剪回 DISPLACEMENT_CONFIG['displacement_keys']（仅影响数据预处理，不改训练逻辑）。
    # 对于 abs_z 训练，如果希望 data_convertBC1_improved 对 z 也生效，
    # 需要同时读取原始 abs_x/abs_y/abs_z 来估计刚体旋转并同步旋回 z；
    # 转换完成后再裁剪回 z-only 即可。
    train_displacement_keys = list(DISPLACEMENT_CONFIG.get('displacement_keys') or [])
    load_displacement_keys = train_displacement_keys
    post_convert_keep_indices = None

    is_corotational_for_convert = False
    if train_displacement_keys:
        is_corotational_for_convert = any('corot' in str(key).lower() for key in train_displacement_keys)
    elif DISPLACEMENT_CONFIG.get('displacement_mode') in ['corotational', 'corot']:
        is_corotational_for_convert = True

    if (not is_corotational_for_convert) and bool(PREPROCESSING_CONFIG.get('use_data_convertBC1', False)):
        if len(train_displacement_keys) == 1 and str(train_displacement_keys[0]).lower() == 'disp_abs_z':
            load_displacement_keys = ['disp_abs_x', 'disp_abs_y', 'disp_abs_z']
            post_convert_keep_indices = [2]

    data_paths = DATA_CONFIG.get('data_paths', [])
    data_paths_transposed = DATA_CONFIG.get('data_paths_transposed', [])

    # Plan B: ensure each dataset NPZ carries stable per-sample keys (used later to recover val set by keys).
    if bool(PREPROCESSING_CONFIG.get('ensure_sample_keys_in_npz', True)):
        paths_to_check = []
        if (data_paths and any(data_paths)) or (data_paths_transposed and any(data_paths_transposed)):
            paths_to_check.extend([p for p in (data_paths or []) if p])
            paths_to_check.extend([p for p in (data_paths_transposed or []) if p])
        else:
            paths_to_check.append(DATA_CONFIG.get('data_path'))

        paths_to_check = [p for p in paths_to_check if p]
        if paths_to_check:
            print(f"[INFO] Ensuring per-sample keys in NPZ datasets (key='{SAMPLE_KEYS_NPZ_KEY}')...")
        for pth in paths_to_check:
            try:
                changed = ensure_npz_has_sample_keys(pth)
                if changed:
                    print(f"  wrote {SAMPLE_KEYS_NPZ_KEY} -> {pth}")
            except Exception as e:
                print(f"[WARN] unable to write {SAMPLE_KEYS_NPZ_KEY} for {pth}: {e}")

    if (data_paths and any(data_paths)) or (data_paths_transposed and any(data_paths_transposed)):
        # 双列表模式或多文件模式
        if data_paths_transposed and any(data_paths_transposed):
            print(f"双列表加载模式:")
            print(f"  - 新格式文件（不转置）: {len(data_paths or [])} 个")
            print(f"  - 旧格式文件（需转置）: {len(data_paths_transposed)} 个")
            materials, displacements = load_dual_data_paths(
                data_paths or [],
                data_paths_transposed,
                num_samples=PREPROCESSING_CONFIG['num_samples'],
                displacement_mode=DISPLACEMENT_CONFIG['displacement_mode'],
                displacement_keys=load_displacement_keys
            )
        else:
            # 仅使用普通列表的多文件模式
            print(f"多文件模式: 加载 {len(data_paths)} 个文件")
            materials, displacements = load_multiple_matlab_data(
                data_paths,
                num_samples=PREPROCESSING_CONFIG['num_samples'],
                displacement_mode=DISPLACEMENT_CONFIG['displacement_mode'],
                displacement_keys=load_displacement_keys
            )
    else:
        print(f"单文件模式: 加载 {DATA_CONFIG['data_path']}")
        materials, displacements = load_matlab_data(
            DATA_CONFIG['data_path'],
            num_samples=PREPROCESSING_CONFIG['num_samples'],
            displacement_mode=DISPLACEMENT_CONFIG['displacement_mode'],
            displacement_keys=load_displacement_keys
        )

    if materials is None or displacements is None:
        print("ERROR: 数据加载失败")
        return

    print(f"[OK] 数据加载完成: 材料{materials.shape}, 位移{displacements.shape}")

    # 材料编码统一化 - 把第二层的 2 改成 1
    print("材料编码统一化 (第二层: 2→1)...")
    materials = materials.astype(np.float32)
    materials[..., 1] = np.where(materials[..., 1] > 0, 1, 0).astype(np.float32)
    print(f"[OK] 材料编码统一化完成: 双通道均为{{0,1}}")

    # ⭐ 变形坐标转换（对标MATLAB readFEA_oriBC_frame）
    use_deformed_coords = DISPLACEMENT_CONFIG.get('use_deformed_coords', False)
    if use_deformed_coords:
        # 导入变形坐标工具函数
        from forward.utils.deformation import add_initial_coords, validate_displacement_shape, print_coords_info

        # 检查是否为corotational模式
        if DISPLACEMENT_CONFIG['displacement_keys']:
            is_corotational = any('corot' in key.lower() for key in DISPLACEMENT_CONFIG['displacement_keys'])
        elif DISPLACEMENT_CONFIG['displacement_mode'] in ['corotational', 'corot']:
            is_corotational = True
        else:
            is_corotational = False

        # 只在非corotational模式下启用变形坐标转换
        if not is_corotational:
            print("="*60)
            print("变形坐标转换 (对标 MATLAB readFEA_oriBC_frame)")
            print(f"模式: 初始坐标 + 位移 → 变形后坐标")

            # 验证输入数据格式
            if validate_displacement_shape(displacements):
                # 打印转换前信息
                print_coords_info(displacements, "位移数据")

                # 执行坐标转换
                grid_shape = DISPLACEMENT_CONFIG.get('initial_grid_shape', (61, 61))
                physical_size = DISPLACEMENT_CONFIG.get('physical_size', (1.0, 1.0))
                z_value = DISPLACEMENT_CONFIG.get('initial_z_value', 0.0)

                deformed_coords = add_initial_coords(
                    displacements,
                    grid_shape=grid_shape,
                    physical_size=physical_size,
                    z_value=z_value
                )

                # 打印转换后信息
                print_coords_info(deformed_coords, "变形后坐标")

                # 更新数据
                displacements = deformed_coords
                print(f"[OK] 变形坐标转换完成: {displacements.shape}")
            else:
                print("错误: 位移数据格式验证失败，跳过变形坐标转换")
            print("="*60)
        else:
            print("跳过变形坐标转换: 当前为corotational模式，已去除刚体位移")
    else:
        print("变形坐标转换: 已禁用")

    # 异常值过滤 - 可选的5σ准则（基于每个样本自身的统计）
    if PREPROCESSING_CONFIG.get('enable_outlier_filter', False):
        print("异常值过滤 (改进的5σ准则)...")
        print("  策略: 基于每个样本自身的位移分布检测极端异常")
        original_count = len(materials)

        # 方法1: 基于样本内部的标准差（更合理）
        num_samples = displacements.shape[0]
        C = displacements.shape[-1]

        # 步骤 1: 为每个样本计算“最大位移幅值”
        if C >= 2:
            # 原来的 xy 合位移：sqrt(ux^2 + uy^2)
            sample_max_disps = np.array([
                np.max(np.sqrt(displacements[i, ..., 0]**2 + displacements[i, ..., 1]**2))
                for i in range(num_samples)
            ])
        elif C == 1:
            # z-only 模型：用 |uz| 的最大值
            sample_max_disps = np.array([
                np.max(np.abs(displacements[i, ..., 0]))
                for i in range(num_samples)
            ])
        else:
            raise ValueError(f"Unexpected displacement channels: {C}")


        # 全局统计 - 用于判断极端异常
        global_mean = np.mean(sample_max_disps)
        global_std = np.std(sample_max_disps)

        print(f"  样本最大位移统计: 均值={global_mean:.4f}, 标准差={global_std:.4f}")

        # 可配置的阈值倍数
        threshold_multiplier = PREPROCESSING_CONFIG.get('outlier_threshold', 5.0)
        upper_bound = global_mean + threshold_multiplier * global_std
        lower_bound = max(0, global_mean - threshold_multiplier * global_std)  # 位移不应为负

        print(f"  异常阈值 ({threshold_multiplier}σ): [{lower_bound:.4f}, {upper_bound:.4f}]")

        # 过滤标准：样本最大位移超过阈值
        valid_mask = (sample_max_disps >= lower_bound) & (sample_max_disps <= upper_bound)

        # 额外检查：过滤包含NaN或Inf的样本
        has_nan_inf = np.array([
            np.any(np.isnan(displacements[i])) or np.any(np.isinf(displacements[i]))
            for i in range(displacements.shape[0])
        ])

        valid_mask = valid_mask & ~has_nan_inf

        materials_clean = materials[valid_mask]
        displacements_clean = displacements[valid_mask]

        # 统计结果
        removed_count = original_count - np.sum(valid_mask)
        nan_inf_count = np.sum(has_nan_inf)

        print(f"  检测结果:")
        print(f"    - 原始样本: {original_count}")
        print(f"    - 超出{threshold_multiplier}σ: {removed_count - nan_inf_count}")
        print(f"    - NaN/Inf异常: {nan_inf_count}")
        print(f"    - 总移除: {removed_count} ({removed_count/original_count*100:.1f}%)")
        print(f"    - 保留样本: {np.sum(valid_mask)}")

        # 更新数据
        materials = materials_clean
        displacements = displacements_clean

        if removed_count > 0:
            print(f"  [OK] 异常值过滤完成: 移除 {removed_count} 个异常样本")
        else:
            print(f"  [OK] 数据质量良好: 无需移除样本")

        print()
    else:
        print("跳过异常值过滤 (enable_outlier_filter=False)")

    # Plan B: compute stable per-sample keys from the base 2-channel materials (after filtering),
    # so val split can be recovered later without relying on indices/order.
    base_sample_keys = None
    try:
        base_mats_n2hw = _normalize_materials_to_n2hw(materials)
        base_sample_keys = _compute_sample_keys_from_materials_n2hw(
            base_mats_n2hw,
            progress_prefix="[INFO] computing base_sample_keys:",
        )
        print(f"[INFO] Base sample keys computed: {len(base_sample_keys)}")
    except Exception as e:
        print(f"[WARN] Unable to compute base sample keys: {e}")
        base_sample_keys = None

    # ============================================================
    # ⭐ 关键步骤：材料编码（支持2/3通道选择）
    # ============================================================
    encoding_type = DISPLACEMENT_CONFIG.get('material_encoding_type', '3channel')

    print("="*70)
    print(f"⭐ 材料编码：{encoding_type}模式")
    print("="*70)

    # 选择编码方式并应用
    # 3channel_overlap 统计指标优化
    if encoding_type in ('3channel_overlap', '3channel_overleap'):
        has_0deg = np.sum(materials[..., 0] > 0.5)
        has_90deg = np.sum(materials[..., 1] > 0.5)

    if encoding_type == '2channel':
        materials, encoding_info = encode_materials_2channel(materials)
        print("编码方案：[has_0deg, has_90deg]")
        print("  - has_0deg: 0°LCE是否存在（0/1）")
        print("  - has_90deg: 90°LCE是否存在（0/1）")
        print()
        print("状态映射:")
        for state, desc in encoding_info['states_mapping'].items():
            print(f"  - {state}: {desc}")

    elif encoding_type == 'matlab_2channel':
        # ⭐ MATLAB 风格编码：直接使用原始材料，仅做标准化处理（对齐 MATLAB NormData）
        print("编码方案：[material_0, material_1] (MATLAB 风格）")
        print("  - 说明：保留原始材料值，仅做全局标准化，完全对标MATLAB版本")
        print()

        # 提取前两个通道（MATLAB通常只用两个通道）
        if materials.shape[-1] >= 2:
            materials_2ch = materials[..., :2].astype(np.float32)

            # 全局标准化（对齐MATLAB NormData）
            mu = np.mean(materials_2ch)
            sigma_val = DISPLACEMENT_CONFIG.get('matlab_material_sigma', 0.5)
            materials_2ch = (materials_2ch - mu) / sigma_val

            # 仅保留两通道
            materials = materials_2ch

            # 记录统计信息
            encoding_info = {
                'channels': '2 (MATLAB style)',
                'states_mapping': {'material_0': 'Channel 0', 'material_1': 'Channel 1'},
                'normalization': {'mu': float(mu), 'sigma': float(sigma_val)}
            }

            print(f"  标准化参数: μ={mu:.4f}, σ={sigma_val}")
            print(f"  标准化后范围: [{materials.min():.4f}, {materials.max():.4f}]")
        else:
            raise ValueError(f"'matlab_2channel'需要至少2个通道，当前只有{materials.shape[-1]}个")

    elif encoding_type == 'simple_shift':
        # ⭐ 论文风格编码：材料值直接减1，映射到 [-1,0,1]
        print("编码方案：[material_shifted] (论文风格)")
        print("  - 说明：原始材料值 {0,1,2} → 减1 → {-1,0,1}")
        print("  - 0=passive → -1, 1=0°LCE → 0, 2=90°LCE → 1")
        print()

        # 检查原始材料值的分布
        original_values = np.unique(materials[..., 0])  # 取第一个通道检查
        print(f"  原始材料值: {sorted(original_values)}")

        # 处理不同的输入格式
        if materials.shape[-1] == 1:
            # 单通道材料编码 (如 [0,1,2])
            material_values = materials[..., 0]
        elif materials.shape[-1] == 2:
            # 双通道材料编码 (如 [has_0deg, has_90deg])
            # 重建为单通道: has_0deg=1 → 1, has_90deg=1 → 2, 都为0 → 0
            has_0deg = materials[..., 0] > 0.5
            has_90deg = materials[..., 1] > 0.5
            material_values = np.zeros(materials.shape[:-1], dtype=np.float32)
            material_values[has_0deg] = 1.0  # 0°LCE
            material_values[has_90deg] = 2.0  # 90°LCE
            # 重叠区域处理：保持为2（90°优先）
        elif materials.shape[-1] >= 3:
            # 三通道或更多：需要推断原始材料分布
            if np.all(materials[..., 0] <= 1):
                # is_LCE类型编码：重建原始材料值
                is_LCE = materials[..., 0] > 0.5
                cos_val = materials[..., 1]
                sin_val = materials[..., 2]

                material_values = np.zeros(materials.shape[:-1], dtype=np.float32)
                # cos > sin → 0°LCE(1), sin > cos → 90°LCE(2)
                is_0deg = is_LCE & (cos_val > sin_val)
                is_90deg = is_LCE & (sin_val >= cos_val)
                material_values[is_0deg] = 1.0
                material_values[is_90deg] = 2.0
            else:
                # 假设第一个通道就是原始材料值
                material_values = materials[..., 0]
        else:
            raise ValueError(f"不支持的材料通道数: {materials.shape[-1]}")

        # 执行简单平移：材料值 - 1
        materials_shifted = material_values.astype(np.float32) - 1.0

        # 扩展为单通道格式 [N, H, W, 1]
        materials = materials_shifted[..., np.newaxis]

        # 统计信息
        unique_shifted = np.unique(materials_shifted)
        print(f"  变换后材料值: {sorted(unique_shifted)}")
        print(f"  取值范围: [{materials_shifted.min():.1f}, {materials_shifted.max():.1f}]")

        # 记录编码信息
        encoding_info = {
            'channels': '1 (simple shift)',
            'states_mapping': {
                '-1': 'passive材料',
                '0': '0°LCE材料',
                '1': '90°LCE材料'
            },
            'transformation': 'materials - 1.0'
        }

    elif encoding_type in ('3channel', '3channel_amp', '3channel_overlap', '3channel_overleap'):
        # 支持3通道编码:
        # - 3channel: cos/sin 方向编码（overlap 归一化到单位向量 0.707/0.707）
        # - 3channel_amp: cos/sin 方向编码（overlap 保留叠加幅值：1/1，更适合 z 弯曲任务）
        # - 3channel_overlap: 显式 overlap_flag
        if encoding_type in ('3channel', '3channel_amp'):
            # 兼容旧版本 forward.data.encode_materials_3channel（不支持 normalize_overlap 参数）
            # - 3channel: overlap 默认归一化为 0.707/0.707（旧逻辑）
            # - 3channel_amp: 在 3channel 基础上，将 overlap 区域 cos/sin 强制为 1/1，保留“叠加幅值”
            materials_raw = materials
            materials, encoding_info = encode_materials_3channel(materials_raw)

            if encoding_type == '3channel_amp':
                overlap_mask = (materials_raw[..., 0] > 0) & (materials_raw[..., 1] > 0)
                if np.any(overlap_mask):
                    # materials: [N,H,W,3] -> [is_LCE, cos, sin]
                    materials[..., 1][overlap_mask] = 1.0
                    materials[..., 2][overlap_mask] = 1.0

                # 修正日志信息，明确这是“不归一化 overlap”的变体
                if isinstance(encoding_info, dict):
                    encoding_info['normalize_overlap'] = False
                    if 'states_mapping' in encoding_info and isinstance(encoding_info['states_mapping'], dict):
                        encoding_info['states_mapping']['(1,2)'] = '[1, 1.000, 1.000] - 重叠叠加(不归一化)'
        else:
            materials, encoding_info = encode_materials_3channel_overlap(materials)
        # 根据编码类型显示对应信息
        if encoding_type in ('3channel', '3channel_amp'):
            print("编码方案：[is_LCE, orient_cos, orient_sin]")
            print("  - is_LCE: LCE材料存在标识（0°和90°都是LCE）")
            print("  - orient_cos/sin: 取向方向向量")
        else:  # 3channel_overlap
            print("编码方案：[has_0deg, has_90deg, overlap_flag]")
            print("  - has_0deg: 0°LCE是否存在（0/1）")
            print("  - has_90deg: 90°LCE是否存在（0/1）")
            print("  - overlap_flag: 重叠区域标识（0/1）")
        print()
        print("状态映射:")
        for state, desc in encoding_info['states_mapping'].items():
            print(f"  - {state}: {desc}")
        if encoding_info.get('overlap_regions', 0) > 0:
            overlap_ratio = encoding_info['overlap_regions'] / (materials.shape[0] * materials.shape[1] * materials.shape[2]) * 100
            print(f"⚠️  检测到重叠区域: {encoding_info['overlap_regions']:,} 个体素")
            print(f"    重叠比例: {overlap_ratio:.2f}%")
            if encoding_type in ('3channel', '3channel_amp'):
                overlap_desc = encoding_info.get('states_mapping', {}).get('(1,2)', None)
                if overlap_desc:
                    print(f"    重叠区域编码: {overlap_desc}")
                else:
                    print(f"    重叠区域编码为45°合成: [1, 0.707, 0.707]")
            else:  # 3channel_overlap
                print(f"    重叠区域显式标记: [..., ..., 1]")
    else:
        raise ValueError(f"不支持的编码类型: {encoding_type}，支持: '2channel', 'matlab_2channel', 'simple_shift', '3channel', '3channel_amp', '3channel_overlap'")

    # 统计信息 - 根据编码类型调整统计逻辑
    if encoding_type == '2channel':
        has_0deg = np.sum(materials[..., 0] > 0.5)  # 直接has_0deg
        has_90deg = np.sum(materials[..., 1] > 0.5)  # 直接has_90deg
        has_passive = np.sum((materials[..., 0] == 0) & (materials[..., 1] == 0))
        overlap_count = np.sum((materials[..., 0] > 0) & (materials[..., 1] > 0))
    elif encoding_type == 'matlab_2channel':
        # MATLAB 2通道：统计信息基于原始值（标准化前）
        has_0deg = np.sum(materials[..., 0] > 0)  # 材料0通道
        has_90deg = np.sum(materials[..., 1] > 0)  # 材料1通道
        has_passive = np.sum((materials[..., 0] == 0) & (materials[..., 1] == 0)) if materials.shape[-1] >= 2 else 0
        overlap_count = np.sum((materials[..., 0] > 0) & (materials[..., 1] > 0)) if materials.shape[-1] >= 2 else 0
    elif encoding_type == 'simple_shift':
        # simple_shift编码：基于平移后的值统计
        has_passive = np.sum(materials[..., 0] == -1)  # -1: passive
        has_0deg = np.sum(materials[..., 0] == 0)      # 0: 0°LCE
        has_90deg = np.sum(materials[..., 0] == 1)     # 1: 90°LCE
        overlap_count = 0  # simple_shift不处理重叠
    elif encoding_type in ('3channel_overlap', '3channel_overleap'):
        has_0deg = np.sum(materials[..., 0] > 0.5)  # has_0deg通道
        has_90deg = np.sum(materials[..., 1] > 0.5)  # has_90deg通道
        has_passive = np.sum((materials[..., 0] == 0) & (materials[..., 1] == 0))
        overlap_count = np.sum(materials[..., 2] > 0.5)  # overlap_flag通道
    else:  # 3channel
        has_0deg = np.sum(materials[..., 1] > 0.5)  # cos>0.5
        has_90deg = np.sum(materials[..., 2] > 0.5)  # sin>0.5
        has_passive = np.sum(materials[..., 0] == 0)
        overlap_count = encoding_info.get('overlap_regions', 0)

    print(f"材料统计:")
    print(f"    - 0°LCE区域:   {has_0deg:,} 个体素")
    print(f"    - 90°LCE区域:  {has_90deg:,} 个体素")
    print(f"    - 被动材料:    {has_passive:,} 个体素")
    print(f"    - 重叠区域:    {overlap_count:,} 个体素")

    print(f"[OK] {encoding_type}编码完成: 材料形状 {materials.shape}")
    print(f"     通道说明: {encoding_info['channels']}")

    if encoding_type == '2channel':
        print(f"     取值范围: has_0deg∈[{materials[...,0].min():.1f}, {materials[...,0].max():.1f}], "f"has_90deg∈[{materials[...,1].min():.1f}, {materials[...,1].max():.1f}]")
    elif encoding_type == 'matlab_2channel':
        print(f"     取值范围: material_0∈[{materials[...,0].min():.4f}, {materials[...,0].max():.4f}], "f"material_1∈[{materials[...,1].min():.4f}, {materials[...,1].max():.4f}]")
    elif encoding_type == 'simple_shift':
        print(f"     取值范围: material_shifted∈[{materials[...,0].min():.1f}, {materials[...,0].max():.1f}]")
    else:
        print(f"     取值范围: is_LCE∈[{materials[...,0].min():.1f}, {materials[...,0].max():.1f}], "f"cos∈[{materials[...,1].min():.1f}, {materials[...,1].max():.1f}], "
              f"sin∈[{materials[...,2].min():.1f}, {materials[...,2].max():.1f}]")
    print()

    # ============================================================
    # ⭐ 可选：添加显式坐标编码特征（空间感知）
    # ============================================================
    use_coord_encoding = DISPLACEMENT_CONFIG.get('use_coordinate_encoding', True)

    # matlab_2channel 模式下不添加坐标编码，保持原始 MATLAB 风格
    if encoding_type == 'matlab_2channel':
        use_coord_encoding = False

    if use_coord_encoding:
        print("="*70)
        print("⭐ Phase 1: 添加显式坐标编码特征（空间感知）")
        print("="*70)
        print("目标：让网络直接感知空间位置和边界效应")
        print("编码方案：")
        print("  - x_norm: X方向归一化坐标 [0, 1]（左→右）")
        print("  - y_norm: Y方向归一化坐标 [0, 1]（下→上，左下角为原点）")
        print("  - r_norm: 距左下角的归一化径向距离 [0, √2]")
        print()

        # 获取当前网格尺寸
        N, H, W, _ = materials.shape

        # 以左下角为原点 (0,0)，坐标范围 [0,1]
        x_coords = np.linspace(0.0, 1.0, W)          # 左→右: 0→1
        y_coords = np.linspace(0.0, 1.0, H)[::-1]    # 下→上: 0→1（反转一维，使底部为0）
        X, Y = np.meshgrid(x_coords, y_coords)

        # r 仍按欧氏距离（会在后续映射到 [-1,1]）
        R = np.sqrt(X**2 + Y**2)

        # 扩展到所有样本维度 [N, H, W]
        x_norm = np.tile(X[None, :, :], (N, 1, 1)).astype(np.float32)
        y_norm = np.tile(Y[None, :, :], (N, 1, 1)).astype(np.float32)
        r_norm = np.tile(R[None, :, :], (N, 1, 1)).astype(np.float32)

        # 将坐标特征添加到材料数据中
        # 对于2通道: [N, H, W, 2] + [x_norm, y_norm, r_norm] → [N, H, W, 5]
        # 对于3通道: [N, H, W, 3] + [x_norm, y_norm, r_norm] → [N, H, W, 6]
        materials = np.concatenate([
            materials,  # [N, H, W, 现有通道数]: 现有特征
            np.stack([x_norm, y_norm, r_norm], axis=-1)  # [N, H, W, 3]: 坐标特征
        ], axis=-1).astype(np.float32)

        print(f"[OK] 坐标编码完成: 材料形状 {materials.shape}")
        if encoding_type == '2channel':
            print(f"     完整通道说明: [has_0deg, has_90deg, x_norm, y_norm, r_norm]")
            print(f"     总通道数: {materials.shape[-1]} (2基础 + 3坐标)")
        elif encoding_type == 'simple_shift':
            print(f"     完整通道说明: [material_shifted, x_norm, y_norm, r_norm]")
            print(f"     总通道数: {materials.shape[-1]} (1基础 + 3坐标)")
        elif encoding_type in ('3channel_overlap', '3channel_overleap'):
            print(f"     完整通道说明: [has_0deg, has_90deg, overlap_flag, x_norm, y_norm, r_norm]")
            print(f"     总通道数: {materials.shape[-1]} (3基础 + 3坐标)")
        else:
            print(f"     完整通道说明: [is_LCE, orient_cos, orient_sin, x_norm, y_norm, r_norm]")
            print(f"     总通道数: {materials.shape[-1]} (3基础 + 3坐标)")
        print(f"     坐标范围: x∈[{x_norm.min():.1f}, {x_norm.max():.1f}], y∈[{y_norm.min():.1f}, {y_norm.max():.1f}], r∈[{r_norm.min():.2f}, {r_norm.max():.2f}]")
    else:
        print("="*70)
        print("⭐ 跳过坐标编码（仅使用基础特征）")
        print("="*70)
        if encoding_type == '2channel':
            print(f"当前配置：仅使用2通道基础取向 [has_0deg, has_90deg]")
        elif encoding_type == 'matlab_2channel':
            print(f"当前配置：仅使用MATLAB风格2通道 [material_0, material_1]（完全对标MATLAB版本）")
        elif encoding_type == 'simple_shift':
            print(f"当前配置：仅使用1通道论文风格编码 [material_shifted]（{-1,0,1}取值）")
        else:
            print(f"当前配置：仅使用3通道基础取向 [is_LCE, orient_cos, orient_sin]")
        print(f"材料形状: {materials.shape}")

    # 检测位移类型 - 判断是否为corotational位移
    is_corotational = False
    if DISPLACEMENT_CONFIG['displacement_keys']:
        is_corotational = any('corot' in key.lower() for key in DISPLACEMENT_CONFIG['displacement_keys'])
    elif DISPLACEMENT_CONFIG['displacement_mode'] in ['corotational', 'corot']:
        is_corotational = True

    # 数据增强配置调整
    # ✅ Corotational位移支持swapXY（镜面对称），但不支持flipX/flipY（需要刚体运动校正）
    augment_config_adjusted = AUGMENTATION_CONFIG.copy()

    if is_corotational:
        print("⚠️  检测到 Corotational 位移 - 调整数据增强策略")
        print("   - swapXY: 允许（镜面对称，不涉及刚体运动）")
        print("   - flipX/flipY: 禁用（需要45°旋转校正，依赖刚体运动）")
        print("   - 坐标变换: 禁用（已移除刚体运动）")

        # 保留swapXY，禁用flipX/flipY
        augment_config_adjusted['flip_x'] = False
        augment_config_adjusted['flip_y'] = False
        # augment_config_adjusted['swap_xy'] 保持原值
    else:
        print("✅ 检测到绝对位移 - 启用完整数据增强和坐标变换")

    # 数据增强 - 使用调整后的配置
    if PREPROCESSING_CONFIG['do_data_augment']:
        # 检查是否有任何增强启用
        has_any_augment = any([
            augment_config_adjusted.get('flip_x', False),
            augment_config_adjusted.get('flip_y', False),
            augment_config_adjusted.get('flip_z', False),
            augment_config_adjusted.get('swap_xy', False)
        ])

        # ============================================================
        # 📝 注释：改用 on-the-fly 增强，避免内存爆炸
        # ============================================================
        # if has_any_augment:
        #     print("="*70)
        #     if is_corotational:
        #         print("数据增强 (Corotational位移，仅swapXY)")
        #     else:
        #         print("数据增强 (带取向编码，完整增强)")
        #     print("="*70)
        #     materials, displacements = data_augmentation(
        #         materials.astype(np.float32),
        #         displacements.astype(np.float32),
        #         do_augment=True,
        #         augment_config=augment_config_adjusted
        #     )
        #     print(f"[OK] 增强后数据: 材料{materials.shape}, 位移{displacements.shape}")
        # else:
        #     print("跳过数据增强 (所有增强选项均已禁用)")
        print("跳过离线数据增强 (改用on-the-fly增强避免内存问题)")
        # 保存增强配置供 later 使用
        data_augmentation_config = augment_config_adjusted if has_any_augment else None

        # 如果启用了“前 N 个样本作为验证集”的开关，则强制关闭 on-the-fly 增强，
        # 以便我们在后面使用自定义的 DataLoader 划分逻辑。
        island_val_size = TRAINING_CONFIG.get('island_val_size', None)
        if island_val_size is not None and island_val_size:
            print("=" * 70)
            print("⚠️ 检测到 TRAINING_CONFIG['island_val_size'] 已设置，")
            print("   为了使用“前 N 个样本作为验证集”的固定划分，")
            print("   将强制关闭 on-the-fly 数据增强（data_augmentation_config=None）。")
            print("=" * 70)
            data_augmentation_config = None
    else:
        print("跳过数据增强 (配置已禁用: do_data_augment=False)")
        data_augmentation_config = None

    # ============================================================
    # ⭐ 坐标变换（搬移到降采样前，在原始网格上执行）
    # ============================================================
    # 注：搬移原因：对齐MATLAB流程（data_convertBC1在降采样前执行）
    if displacements.ndim == 4:
        if not is_corotational and PREPROCESSING_CONFIG['use_data_convertBC1']:
            c_disp = int(displacements.shape[3])

            if c_disp >= 2:
                print("=" * 70)
                print("坐标变换 (应用 data_convertBC1_improved - 在原始网格上, 并同步处理z)")
                print("=" * 70)
                outx = displacements[..., 0].astype(np.float32)
                outy = displacements[..., 1].astype(np.float32)
                has_z = c_disp >= 3
                outz = displacements[..., 2].astype(np.float32) if has_z else np.zeros_like(outx, dtype=np.float32)
                extras = displacements[..., 3:].astype(np.float32) if c_disp > 3 else None

                # 对每个样本进行坐标变换
                for i in range(outx.shape[0]):
                    outx_i, outy_i, outz_i = data_convertBC1_improved(
                        outx[i].astype(np.float32),
                        outy[i].astype(np.float32),
                        outz[i].astype(np.float32)
                    )
                    outx[i] = outx_i.astype(np.float32)
                    outy[i] = outy_i.astype(np.float32)
                    if has_z:
                        outz[i] = outz_i.astype(np.float32)

                # 重新组合位移场（保留原有通道数/顺序：xy[z] + extras）
                if has_z:
                    head = np.stack([outx, outy, outz], axis=-1).astype(np.float32)
                else:
                    head = np.stack([outx, outy], axis=-1).astype(np.float32)
                displacements = head if extras is None else np.concatenate([head, extras], axis=-1).astype(np.float32)
                print("[OK] 坐标变换完成 (原始网格)")

            else:
                print("[WARN] 坐标变换跳过: 位移通道数不足 (需要至少xy)")

        elif is_corotational:
            print("跳过坐标变换 (Corotational位移不需要刚体运动移除)")
        else:
            print("跳过坐标变换 (use_data_convertBC1=False)")

    # 如果为了“abs_z 也参与 convertBC1”而额外读取了 xyz，这里裁剪回训练所需通道（例如只保留 z）
    if post_convert_keep_indices is not None and displacements is not None and displacements.ndim == 4:
        try:
            displacements = displacements[..., post_convert_keep_indices].astype(np.float32)
            print("[OK] 坐标变换后裁剪通道完成 (仅保留训练所需通道)")
        except Exception as e:
            print(f"[WARN] 坐标变换后裁剪通道失败: {e}")

    # 特征点提取 - 降采样位移场到 16x16
    print("="*70)
    print("特征点提取 (降采样位移场)")
    print("="*70)
    print(f"降采样前 - shape:{displacements.shape}")

    # 确保位移场是 [N, H, W, C] 格式
    if displacements.ndim == 4:
        num_disp_channels = displacements.shape[3]  # 实际加载的通道数

        # ⭐ 根据 displacement_keys 确定需要保留的通道数
        configured_channels = len(DISPLACEMENT_CONFIG.get('displacement_keys', ['disp_abs_x', 'disp_abs_y']))
        target_channels = min(num_disp_channels, configured_channels)

        print(f"位移通道: 数据={num_disp_channels}, 配置={configured_channels}, 使用={target_channels}")

        if target_channels >= 1:
            # 目标采样网格：16x16
            nx = PREPROCESSING_CONFIG.get('target_height', 16)
            ny = PREPROCESSING_CONFIG.get('target_width', 16)

            # 计算采样步长
            current_h, current_w = displacements.shape[1], displacements.shape[2]
            num_per_voxel_x = int((current_h - 1) / (nx - 1))
            num_per_voxel_y = int((current_w - 1) / (ny - 1))

            print(f"降采样参数 - H:{current_h}→{nx}, W:{current_w}→{ny}, step:{num_per_voxel_x}")

            # ⭐ 动态处理所有配置的通道
            resampled_channels = []
            channel_names = ['x', 'y', 'z'][:target_channels]
            for i in range(target_channels):
                ch_data = displacements[..., i].astype(np.float32)  # [N, H, W]
                ch_resampled = ch_data[:, ::num_per_voxel_x, ::num_per_voxel_y].astype(np.float32)
                resampled_channels.append(ch_resampled)
                print(f"  通道{i} ({channel_names[i]}): {ch_data.shape} → {ch_resampled.shape}")

            # 重新组合位移场 - 保留所有配置的通道
            displacements = np.stack(resampled_channels, axis=-1).astype(np.float32)
            print(f"[OK] 位移场降采样完成: {displacements.shape} ({target_channels}通道)")
        else:
            print(f"⚠ 错误: 位移通道数只有 {num_disp_channels} 个，至少需要 1 个")
            return

        # ============================================================
        # ⭐ 位移场标准化（支持按通道/全局两种模式）
        # ============================================================
        disp_norm_mode = PREPROCESSING_CONFIG.get('disp_normalization_mode', 'per_channel')
        print(f"位移场标准化 (模式: {disp_norm_mode})...")

        if disp_norm_mode == 'per_channel':
            # 按通道独立计算 mean/std
            # disp_mean/disp_std shape: (1, 1, 1, C)，便于广播
            disp_mean = np.mean(displacements, axis=(0, 1, 2), keepdims=True).astype(np.float32)
            disp_std = np.std(displacements, axis=(0, 1, 2), keepdims=True).astype(np.float32)
            # 防止除零
            disp_std = np.where(disp_std < 1e-8, 1.0, disp_std)
            displacements = ((displacements - disp_mean) / disp_std).astype(np.float32)

            print(f"[OK] 位移场标准化完成 (按通道)")
            channel_names = ['ux', 'uy', 'uz'][:displacements.shape[-1]]
            for i, ch_name in enumerate(channel_names):
                print(f"    {ch_name}: 均值={disp_mean[0,0,0,i]:.6f}, 标差={disp_std[0,0,0,i]:.6f}")
        else:
            # 全局统一计算 mean/std（所有通道共用）
            disp_mean_scalar = np.mean(displacements).astype(np.float32)
            disp_std_scalar = np.std(displacements).astype(np.float32)
            if disp_std_scalar < 1e-8:
                disp_std_scalar = 1.0
            displacements = ((displacements - disp_mean_scalar) / disp_std_scalar).astype(np.float32)

            # 保存为标量（后续保存到config时会处理）
            disp_mean = disp_mean_scalar
            disp_std = disp_std_scalar

            print(f"[OK] 位移场标准化完成 (全局)")
            print(f"    全局均值: {disp_mean_scalar:.6f}, 全局标差: {disp_std_scalar:.6f}")
    else:
        print(f"⚠ 错误: 位移场不是 4D (ndim:{displacements.ndim})")
        return

    # 材料数据预处理 - 动态归一化到 [-1, 1]
    print("材料数据预处理 (动态归一化到 [-1, 1])...")
    materials = materials.astype(np.float32)

    num_channels = materials.shape[-1]
    encoding_type = DISPLACEMENT_CONFIG.get('material_encoding_type', '3channel')

    print(f"检测到 {num_channels} 通道，编码类型: {encoding_type}")

    # 根据编码类型进行不同的归一化处理
    if encoding_type == '2channel' and num_channels >= 2:
        # 2通道编码: [has_0deg, has_90deg]，都在 [0,1]，转换到 [-1,1]
        print("  2通道归一化: has_0deg, has_90deg: [0,1] → [-1,1]")
        materials[..., 0] = materials[..., 0] * 2.0 - 1.0  # has_0deg
        materials[..., 1] = materials[..., 1] * 2.0 - 1.0  # has_90deg

        print(f"[OK] 2通道归一化完成:")
        print(f"      has_0deg: [{materials[..., 0].min():.3f}, {materials[..., 0].max():.3f}]")
        print(f"      has_90deg: [{materials[..., 1].min():.3f}, {materials[..., 1].max():.3f}]")

    elif encoding_type in ('3channel', '3channel_amp') and num_channels >= 3:
        # 3通道编码: [is_LCE, orient_cos, orient_sin]
        # 按旧版本逻辑固定到 [-1,1]：
        # - is_LCE: {0,1} → {-1,1}
        # - orient_cos / orient_sin: 裁剪到 [-1,1]（本身应在该范围内）
        print("  3通道归一化: is_LCE 映射到 [-1,1]，cos/sin 裁剪到 [-1,1]")

        # is_LCE: {0,1} → {-1,1}
        materials[..., 0] = materials[..., 0] * 2.0 - 1.0

        # 取向向量：裁剪防止数值噪声
        materials[..., 1] = np.clip(materials[..., 1], -1.0, 1.0)
        materials[..., 2] = np.clip(materials[..., 2], -1.0, 1.0)

        print(f"[OK] 3通道归一化完成:")
        print(f"      is_LCE: [{materials[..., 0].min():.3f}, {materials[..., 0].max():.3f}]")
        print(f"      orient_cos: [{materials[..., 1].min():.3f}, {materials[..., 1].max():.3f}]")
        print(f"      orient_sin: [{materials[..., 2].min():.3f}, {materials[..., 2].max():.3f}]")

    elif encoding_type in ('3channel_overlap', '3channel_overleap') and num_channels >= 3:
        # 3channel_overlap: [has_0deg, has_90deg, overlap_flag]
        # 保持 {0,1}，不映射到 [-1,1]（指示量语义清晰）
        print("  3channel_overlap归一化: 保持 {0,1}（不映射），仅处理坐标通道")

        print(f"[OK] 3channel_overlap归一化完成:")
        print(f"      has_0deg: [{materials[..., 0].min():.3f}, {materials[..., 0].max():.3f}]")
        print(f"      has_90deg: [{materials[..., 1].min():.3f}, {materials[..., 1].max():.3f}]")
        print(f"      overlap_flag: [{materials[..., 2].min():.3f}, {materials[..., 2].max():.3f}]")

    else:
        print(f"⚠️  编码类型 {encoding_type} 与通道数 {num_channels} 不匹配，使用通用归一化")
        # 通用归一化：假设所有通道都在[0,1]，转换到[-1,1]
        for i in range(min(num_channels, 3)):  # 只处理前3个通道
            materials[..., i] = materials[..., i] * 2.0 - 1.0

    # 通道 3+: 坐标特征（5通道或6通道模式）
    if num_channels >= 5:
        # 确定坐标特征的起始位置
        coord_start_idx = 2 if encoding_type == '2channel' else 3

        # x_norm, y_norm: [0,1] → [-1,1] 归一化
        materials[..., coord_start_idx] = materials[..., coord_start_idx] * 2.0 - 1.0      # x_norm
        materials[..., coord_start_idx + 1] = materials[..., coord_start_idx + 1] * 2.0 - 1.0  # y_norm

        # r_norm: [0, √2] → [-1, 1] 归一化
        r_max = np.sqrt(2.0)
        materials[..., coord_start_idx + 2] = (materials[..., coord_start_idx + 2] / r_max) * 2.0 - 1.0

        print(f"    坐标编码:")
        print(f"      x_norm: [{materials[..., coord_start_idx].min():.3f}, {materials[..., coord_start_idx].max():.3f}]")
        print(f"      y_norm: [{materials[..., coord_start_idx + 1].min():.3f}, {materials[..., coord_start_idx + 1].max():.3f}]")
        print(f"      r_norm: [{materials[..., coord_start_idx + 2].min():.3f}, {materials[..., coord_start_idx + 2].max():.3f}]")

        if encoding_type == '2channel':
            print(f"    材料通道数: {num_channels} (5通道: 2基础 + 3坐标)")
        else:
            print(f"    材料通道数: {num_channels} (6通道: 3基础 + 3坐标)")
    else:
        if encoding_type == '2channel':
            print(f"    材料通道数: {num_channels} (2通道: 仅基础取向)")
        else:
            print(f"    材料通道数: {num_channels} (3通道: 仅基础取向)")

    # 创建数据加载器
    print("创建数据加载器...")
    materials_tensor = torch.from_numpy(materials).float()
    displacements_tensor = torch.from_numpy(displacements).float()

    # 转为正确的通道顺序 [N, C, H, W]
    if materials_tensor.ndim == 4 and materials_tensor.shape[3] <= 6:  # 支持2-6通道：2/3基础 + 可选3坐标
        materials_tensor = materials_tensor.permute(0, 3, 1, 2)
    if displacements_tensor.ndim == 4 and displacements_tensor.shape[3] <= 3:
        displacements_tensor = displacements_tensor.permute(0, 3, 1, 2)

    # ============================================================
    # ⭐ 动态创建配置对象（数据加载完成后）
    # ============================================================
    print("创建训练配置...")

    # 从数据中自动检测通道数
    detected_input_channels = materials_tensor.shape[1]
    detected_output_channels = displacements_tensor.shape[1]

    config = TrainingConfig(
        data_path=DATA_CONFIG['data_path'],
        output_dir=PATHS_CONFIG['output_base_dir'],          # ← 从 PATHS_CONFIG 读取
        checkpoint_dir=PATHS_CONFIG['checkpoint_base_dir'],  # ← 从 PATHS_CONFIG 读取（会在后续生成子目录）

        # 自动检测的通道数
        input_channels=detected_input_channels,
        output_channels=detected_output_channels,

        # 从配置字典中读取其他参数
        model_type=DISPLACEMENT_CONFIG.get('model_type', 'resnet'),
        batch_size=TRAINING_CONFIG['batch_size'],
        num_epochs=TRAINING_CONFIG['num_epochs'],
        learning_rate=TRAINING_CONFIG['learning_rate'],
        weight_decay=TRAINING_CONFIG['weight_decay'],
        scheduler_factor=TRAINING_CONFIG.get('scheduler_factor', 0.2),
        scheduler_patience=TRAINING_CONFIG.get('scheduler_patience', 5),
        train_ratio=TRAINING_CONFIG['train_ratio'],
        val_ratio=TRAINING_CONFIG['val_ratio'],
        test_ratio=TRAINING_CONFIG.get('test_ratio', 0.0),
        early_stop_patience=TRAINING_CONFIG.get('early_stop_patience', 15),
        grad_clip_norm=TRAINING_CONFIG.get('grad_clip_norm', 5.0),

        # 位移配置
        displacement_mode=DISPLACEMENT_CONFIG['displacement_mode'],
        displacement_keys=DISPLACEMENT_CONFIG['displacement_keys'],

        # 编码配置（用于wandb日志）
        material_encoding_type=encoding_type,

        # 🎯 可重现性配置
        random_seed=random_seed,
        deterministic=deterministic,

        # 🚀 数据加载和学习率调度配置
        num_workers=TRAINING_CONFIG.get('num_workers', 4),
        pin_memory=TRAINING_CONFIG.get('pin_memory', True),
        use_cosine_scheduler=TRAINING_CONFIG.get('use_cosine_scheduler', True),
        warmup_epochs=TRAINING_CONFIG.get('warmup_epochs', 15),

        # 📊 wandb 可视化配置 ⭐ 添加这个！
        use_wandb=TRAINING_CONFIG.get('use_wandb', True),

        # 📊 TensorBoard 可视化配置
        use_tensorboard=TRAINING_CONFIG.get('use_tensorboard', True),
        tensorboard_dir=PATHS_CONFIG['tensorboard_base_dir'],  # ← 从 PATHS_CONFIG 读取

        # 💾 检查点配置
        save_best_only=TRAINING_CONFIG.get('save_best_only', True),

        verbose=True
    )

    # Inject runtime options not defined in dataclass (loss and denorm stats)
    try:
        config.loss_type = TRAINING_CONFIG.get('loss_type', 'huber')
        config.huber_delta = TRAINING_CONFIG.get('huber_delta', 0.05)

        # 🆕 边界条件损失配置
        config.bc_loss_weight = TRAINING_CONFIG.get('bc_loss_weight', 0.0)

        # 监控指标：用于最佳模型/早停/Plateau 调度
        config.monitor_metric = TRAINING_CONFIG.get('monitor_metric', 'val_loss')
        config.monitor_mode = TRAINING_CONFIG.get('monitor_mode', None)

        # gain/bias head（仅对 unet16_z_light_gainbias 生效）
        config.gainbias_head_lr_mult = TRAINING_CONFIG.get('gainbias_head_lr_mult', 1.0)
        config.gainbias_head_weight_decay = TRAINING_CONFIG.get('gainbias_head_weight_decay', config.weight_decay)
        config.gain_clamp = TRAINING_CONFIG.get('gain_clamp', (-1.0, 1.0))
        config.bias_scale = TRAINING_CONFIG.get('bias_scale', 0.5)
        config.gain_mlp_hidden = TRAINING_CONFIG.get('gain_mlp_hidden', 128)

        # Strategy 3：teacher 校准监督
        config.gain_calib_weight = TRAINING_CONFIG.get('gain_calib_weight', 0.0)
        config.gain_calib_start_epoch = TRAINING_CONFIG.get('gain_calib_start_epoch', 0)
        config.gain_calib_eps = TRAINING_CONFIG.get('gain_calib_eps', 1e-6)
        config.gain_calib_gmax = TRAINING_CONFIG.get('gain_calib_gmax', 5.0)
        config.gain_calib_use_bias = TRAINING_CONFIG.get('gain_calib_use_bias', True)

        # 全局仿射校准评估（仅评估用）：用训练集拟合 a,b，再用该“校准模型”评估验证集
        config.enable_global_affine_eval = TRAINING_CONFIG.get('enable_global_affine_eval', False)
        config.global_affine_use_bias = TRAINING_CONFIG.get('global_affine_use_bias', True)
        config.global_affine_fit_max_batches = TRAINING_CONFIG.get('global_affine_fit_max_batches', 100)
        config.global_affine_clamp_a_min = TRAINING_CONFIG.get('global_affine_clamp_a_min', 0.0)
        config.global_affine_clamp_a_max = TRAINING_CONFIG.get('global_affine_clamp_a_max', 10.0)

        # 样本级仿射校准评估（仅评估用）：用 train 拟合一个小预测器估计每样本 (a,b)，再评估 val
        config.enable_conditional_affine_eval = TRAINING_CONFIG.get('enable_conditional_affine_eval', False)
        config.conditional_affine_use_bias = TRAINING_CONFIG.get('conditional_affine_use_bias', True)
        config.conditional_affine_fit_max_batches = TRAINING_CONFIG.get('conditional_affine_fit_max_batches', 200)
        config.conditional_affine_ridge_lambda = TRAINING_CONFIG.get('conditional_affine_ridge_lambda', 1e-3)
        config.conditional_affine_clamp_a_min = TRAINING_CONFIG.get('conditional_affine_clamp_a_min', 0.0)
        config.conditional_affine_clamp_a_max = TRAINING_CONFIG.get('conditional_affine_clamp_a_max', 10.0)
        config.conditional_affine_eps = TRAINING_CONFIG.get('conditional_affine_eps', 1e-6)

    except Exception:
        pass
    # Save displacement normalization stats for later denormalized metrics/plots
    # 根据标准化模式保存：per_channel 模式保存列表，global 模式保存标量
    disp_norm_mode = PREPROCESSING_CONFIG.get('disp_normalization_mode', 'per_channel')
    try:
        C = int(displacements_tensor.shape[1])  # [N, C, H, W] 格式
        disp_mean_val = locals().get('disp_mean', None)
        disp_std_val = locals().get('disp_std', None)

        if disp_norm_mode == 'per_channel':
            # 按通道模式：保存为长度为 C 的列表
            if disp_mean_val is None:
                disp_mean_val = np.zeros((1, 1, 1, C), dtype=np.float32)
            if disp_std_val is None:
                disp_std_val = np.ones((1, 1, 1, C), dtype=np.float32)

            # 转为列表：[mean_ch0, mean_ch1, ...] 和 [std_ch0, std_ch1, ...]
            config.disp_mean = [float(disp_mean_val.flat[i]) for i in range(C)]
            config.disp_std = [float(disp_std_val.flat[i]) for i in range(C)]
        else:
            # 全局模式：保存为标量
            if disp_mean_val is None:
                disp_mean_val = 0.0
            if disp_std_val is None:
                disp_std_val = 1.0

            config.disp_mean = float(disp_mean_val)
            config.disp_std = float(disp_std_val)

        # 保存标准化模式到config
        config.disp_normalization_mode = disp_norm_mode

    except Exception:
        C = 2  # 默认2通道
        config.disp_mean = [0.0] * C
        config.disp_std = [1.0] * C
        config.disp_normalization_mode = 'per_channel'

    print(f"[OK] 配置创建完成")
    print(f"     输入通道数: {config.input_channels} (自动检测)")
    print(f"     输出通道数: {config.output_channels} (自动检测)")
    print(f"     模型类型: {config.model_type}")

    # 🚀 初始化 wandb
    if TRAINING_CONFIG.get('use_wandb', True):
        # 数据和预处理统计
        data_stats = {
            'num_samples_total': materials.shape[0],
            'num_samples_per_dataset': {
                f'dataset_{i}': Path(p).stem for i, p in enumerate(data_paths) if data_paths
            },
            'material_shape': list(materials.shape),
            'displacement_shape': list(displacements.shape),
            'input_channels': materials.shape[-1],
            'output_channels': displacements.shape[-1],
            'grid_size': f"{materials.shape[1]}x{materials.shape[2]}",

            # 预处理配置
            'do_data_augment': PREPROCESSING_CONFIG['do_data_augment'],
            'augmentation_ops': [k for k, v in AUGMENTATION_CONFIG.items() if v],
            'displacement_mode': DISPLACEMENT_CONFIG['displacement_mode'],
            'downsample_target': f"{PREPROCESSING_CONFIG['target_height']}x{PREPROCESSING_CONFIG['target_width']}",
            'use_data_convertBC1': PREPROCESSING_CONFIG['use_data_convertBC1'],
            'enable_outlier_filter': PREPROCESSING_CONFIG.get('enable_outlier_filter', False),
            'outlier_threshold': PREPROCESSING_CONFIG.get('outlier_threshold', 5.0),

            # 材料分布统计
            'material_encoding_type': encoding_type,
            'material_0deg_ratio': float(np.sum(materials[..., 0] > 0) / materials[..., 0].size),
            'material_90deg_ratio': float(np.sum(materials[..., 1] > 0) / materials[..., 1].size) if materials.shape[-1] > 1 else 0,
            'overlap_count': overlap_count,
            'overlap_ratio': float(overlap_count / (materials.shape[0] * materials.shape[1] * materials.shape[2]) * 100),

            # 位移统计
            'displacement_mean': float(np.mean(displacements)),
            'displacement_std': float(np.std(displacements)),
            'displacement_min': float(np.min(displacements)),
            'displacement_max': float(np.max(displacements)),
        }

        # 合并到wandb配置
        wandb_config = {
            # ===== 模型相关 =====
            'model_type': config.model_type,
            'input_channels': config.input_channels,
            'output_channels': config.output_channels,

            # ===== 材料编码相关 =====
            'material_encoding_type': encoding_type,  # 🔑 推理必需
            'use_coordinate_encoding': DISPLACEMENT_CONFIG.get('use_coordinate_encoding', False),

            # ===== 网格/变形坐标相关（推理必需）=====
            'use_deformed_coords': DISPLACEMENT_CONFIG.get('use_deformed_coords', False),
            'initial_grid_shape': DISPLACEMENT_CONFIG.get('initial_grid_shape', (61, 61)),
            'physical_size': DISPLACEMENT_CONFIG.get('physical_size', (45.0, 45.0)),
            'target_height': PREPROCESSING_CONFIG.get('target_height', 16),
            'target_width': PREPROCESSING_CONFIG.get('target_width', 16),

            # ===== 位移标准化参数（推理必需）=====
            'disp_mean': getattr(config, 'disp_mean', [0.0, 0.0]),
            'disp_std': getattr(config, 'disp_std', [1.0, 1.0]),

            # ===== 训练超参数 =====
            'batch_size': config.batch_size,
            'learning_rate': config.learning_rate,
            'weight_decay': config.weight_decay,
            'loss_type': getattr(config, 'loss_type', 'huber'),
            'huber_delta': float(getattr(config, 'huber_delta', 0.05)),
            'train_ratio': config.train_ratio,
            'val_ratio': config.val_ratio,
            'num_epochs': config.num_epochs,
            'early_stop_patience': config.early_stop_patience,
            'num_samples': PREPROCESSING_CONFIG['num_samples'],
            'displacement_mode': DISPLACEMENT_CONFIG['displacement_mode'],
            'displacement_keys': DISPLACEMENT_CONFIG['displacement_keys'],
            'use_cosine_scheduler': TRAINING_CONFIG.get('use_cosine_scheduler', False),
            'warmup_epochs': TRAINING_CONFIG.get('warmup_epochs', 5),
            'scheduler_factor': TRAINING_CONFIG.get('scheduler_factor', 0.5),
            'scheduler_patience': TRAINING_CONFIG.get('scheduler_patience', 15),

            # 添加数据统计
            **data_stats
        }

        # 🏷️ 生成规范化的 wandb run 名称
        print(f"🔍 调试wandb命名:")
        data_paths_param = DATA_CONFIG.get('data_paths', [])
        print(f"  data_paths数量: {len(data_paths_param)}")
        print(f"  data_paths[0]: {data_paths_param[0] if data_paths_param else 'N/A'}")
        print(f"  encoding_type: {repr(encoding_type)}")
        print(f"  model_type: {repr(config.model_type)}")
        print(f"  learning_rate: {repr(config.learning_rate)}")
        print(f"  random_seed: {repr(config.random_seed)}")

        # ⭐ 计算增强后的有效样本数（用于wandb命名）
        base_num_samples = int(data_stats.get('num_samples_total', materials.shape[0]))
        if data_augmentation_config is not None:
            # 计算增强倍数：每种启用的增强操作会使样本数翻倍
            # swap_xy: ×2
            augment_multiplier = 1
            if data_augmentation_config.get('swap_xy', False):
                augment_multiplier *= 2
            # 注意：flip_x, flip_y 等如果启用也会增加倍数，但当前on-the-fly只支持swap_xy
            effective_num_samples = base_num_samples * augment_multiplier
            print(f"  数据增强倍数: {augment_multiplier}x (原始{base_num_samples} → 有效{effective_num_samples})")
        else:
            effective_num_samples = base_num_samples

        auto_run_name = generate_wandb_run_name(
            data_paths=data_paths_param,
            encoding_type=encoding_type,
            model_type=config.model_type,
            learning_rate=config.learning_rate,
            random_seed=config.random_seed,
            input_channels=config.input_channels,
            output_channels=config.output_channels,                           # ⭐ 新增：输出通道数
            output_components=getattr(config, 'output_components', None),     # ⭐ 新增：输出通道语义名称 ['ux', 'uy'] 或 ['ux', 'uy', 'uz']
            loss_type=getattr(config, 'loss_type', 'mse'),
            num_samples=effective_num_samples,  # ⭐ 使用增强后的有效样本数
            bc_loss_weight=getattr(config, 'bc_loss_weight', None),
            weight_decay=getattr(config, 'weight_decay', None),
            batch_size=getattr(config, 'batch_size', None)
        )

        print(f"  生成的auto_run_name: {repr(auto_run_name)}，类型: {type(auto_run_name)}")

        # 使用自定义名称或自动生成的名称
        config_run_name = TRAINING_CONFIG.get('run_name')
        if config_run_name is None or config_run_name == "":
            final_run_name = auto_run_name  # 使用自动生成的名称
            print(f"  使用自动生成名称: {final_run_name}")
        else:
            final_run_name = config_run_name  # 使用配置中的自定义名称
            print(f"  使用自定义名称: {final_run_name}")

        # 补全会影响目录区分的关键信息，避免 sweep 不同配置写进同一目录。
        exact_model_tag = str(config.model_type)
        displacement_tag = _build_displacement_variant_tag(DISPLACEMENT_CONFIG.get('displacement_keys'))
        missing_tags = []
        if exact_model_tag and exact_model_tag not in final_run_name:
            missing_tags.append(exact_model_tag)
        if displacement_tag and displacement_tag not in final_run_name:
            missing_tags.append(displacement_tag)
        if missing_tags:
            final_run_name = f"{final_run_name}-{'-'.join(missing_tags)}"
            print(f"  补全区分标签后名称: {final_run_name}")

        print(f"  最终wandb名称: {repr(final_run_name)}")

        # 为每次训练创建唯一的 checkpoint 文件夹，避免 sweep/重跑覆盖旧结果。
        base_ckpt_dir = PATHS_CONFIG['checkpoint_base_dir']
        final_run_name, unique_ckpt_dir = _reserve_unique_run_dir(base_ckpt_dir, final_run_name)
        config.checkpoint_dir = unique_ckpt_dir
        print(f"  checkpoint目录: {config.checkpoint_dir}")

        # ============================================================
        # ⭐ 保存 config.json（与 wandb 配置一致，用于推理时加载）
        # ============================================================
        config_json_path = os.path.join(unique_ckpt_dir, 'config.json')
        inference_config = {
            # ===== 模型配置（推理必需）=====
            'model_type': config.model_type,
            'input_channels': config.input_channels,
            'output_channels': config.output_channels,

            # ===== 材料编码配置（推理必需）=====
            'material_encoding_type': encoding_type,
            'use_coordinate_encoding': DISPLACEMENT_CONFIG.get('use_coordinate_encoding', False),

            # ===== 网格/尺寸配置（推理必需）=====
            'target_height': PREPROCESSING_CONFIG.get('target_height', 16),
            'target_width': PREPROCESSING_CONFIG.get('target_width', 16),
            'initial_grid_shape': DISPLACEMENT_CONFIG.get('initial_grid_shape', (61, 61)),
            'physical_size': DISPLACEMENT_CONFIG.get('physical_size', (45.0, 45.0)),

            # ===== 位移标准化参数（推理必需）=====
            'disp_mean': getattr(config, 'disp_mean', [0.0, 0.0]),
            'disp_std': getattr(config, 'disp_std', [1.0, 1.0]),
            'disp_normalization_mode': getattr(config, 'disp_normalization_mode', 'per_channel'),  # 'per_channel' | 'global'

            # ===== 变形坐标配置 =====
            'use_deformed_coords': DISPLACEMENT_CONFIG.get('use_deformed_coords', False),
            'initial_z_value': DISPLACEMENT_CONFIG.get('initial_z_value', 0.5),

            # ===== 训练超参数（记录用）=====
            'batch_size': config.batch_size,
            'learning_rate': config.learning_rate,
            'weight_decay': config.weight_decay,
            'loss_type': getattr(config, 'loss_type', 'mse'),
            'huber_delta': float(getattr(config, 'huber_delta', 0.05)),
            'num_epochs': config.num_epochs,
            'early_stop_patience': config.early_stop_patience,
            'train_ratio': config.train_ratio,
            'val_ratio': config.val_ratio,
            'random_seed': config.random_seed,

            # ===== 位移模式 =====
            'displacement_mode': DISPLACEMENT_CONFIG['displacement_mode'],
            'displacement_keys': DISPLACEMENT_CONFIG['displacement_keys'],

            # ===== 元信息 =====
            'run_name': final_run_name,
            'timestamp': datetime.now().isoformat(),
            'checkpoint_dir': unique_ckpt_dir,
        }

        with open(config_json_path, 'w', encoding='utf-8') as f:
            json.dump(inference_config, f, ensure_ascii=False, indent=2, default=_json_default)

        print(f"📄 推理配置已保存: {config_json_path}")

        # 绑定本次运行的 Markdown 报告路径（放在该目录下，便于关联）
        run_md_path = os.path.join(config.checkpoint_dir, f"{final_run_name}.md")
        config.run_md_path = run_md_path  # 备后续使用

        # 初始写入：标题 + 基本配置（UTF-8）
        try:
            with open(run_md_path, 'w', encoding='utf-8') as f:
                f.write(f"# Forward Train Report - {final_run_name}\n\n")
                f.write(f"- Created: {datetime.now().isoformat()}\n")
                f.write(f"- Checkpoint Dir: {config.checkpoint_dir}\n\n")

                base_config_block = {
                    'run_name': final_run_name,
                    'timestamp': datetime.now().isoformat(),
                    'checkpoint_dir': config.checkpoint_dir,
                    'report_md': run_md_path,

                    # 模型架构
                    'model_type': config.model_type,
                    'input_channels': config.input_channels,
                    'output_channels': config.output_channels,

                    # 数据编码
                    'material_encoding_type': DISPLACEMENT_CONFIG.get('material_encoding_type'),
                    'use_coordinate_encoding': DISPLACEMENT_CONFIG.get('use_coordinate_encoding', True),

                    # 损失函数
                    'loss_type': getattr(config, 'loss_type', 'mse'),
                    'huber_delta': getattr(config, 'huber_delta', None),

                    # 优化器与学习率
                    'batch_size': config.batch_size,
                    'learning_rate': config.learning_rate,
                    'weight_decay': config.weight_decay,
                    'grad_clip_norm': getattr(config, 'grad_clip_norm', None),

                    # 学习率调度
                    'use_cosine_scheduler': getattr(config, 'use_cosine_scheduler', False),
                    'scheduler_factor': getattr(config, 'scheduler_factor', None),
                    'scheduler_patience': getattr(config, 'scheduler_patience', None),
                    'warmup_epochs': getattr(config, 'warmup_epochs', 0),

                    # 训练策略
                    'num_epochs': config.num_epochs,
                    'early_stop_patience': config.early_stop_patience,
                    'train_ratio': config.train_ratio,
                    'val_ratio': config.val_ratio,
                    'test_ratio': getattr(config, 'test_ratio', 0.0),

                    # 随机性与可重现性
                    'random_seed': config.random_seed,
                    'deterministic': getattr(config, 'deterministic', True),

                    # 日志与监控
                    'use_wandb': config.use_wandb,
                    'wandb_project': TRAINING_CONFIG.get('wandb_project', 'lce-forward-train'),
                }
                f.write("## Base Config\n\n```json\n")
                f.write(json.dumps(base_config_block, ensure_ascii=False, indent=2, default=_json_default))
                f.write("\n```\n\n")
        except Exception as e:
            print(f"[WARN] unable to create run markdown: {e}")

        print(f"🏷️  wandb运行名称: {final_run_name}")
        print(f"     命名规则: <数据集>-<编码>-<模型>-<LR>-<种子>-<日期>")
        print()
        print(f"📁 输出路径:")
        print(f"   checkpoint_dir: {config.checkpoint_dir}")
        print(f"   report_md:      {run_md_path}")
        print(f"   tensorboard:    {config.tensorboard_dir}")
        print()

        # 🆕 使用新的group/tag策略
        wandb_group_strategy = TRAINING_CONFIG.get('wandb_group_strategy', 'ablation')
        wandb_tags_auto = TRAINING_CONFIG.get('wandb_tags_auto', True)

        if wandb_group_strategy == 'ablation':
            # 消融实验模式：group表示配置家族，tags表示消融因子
            group_name = generate_wandb_group_name(
                data_paths=data_paths_param,
                encoding_type=encoding_type,
                model_type=config.model_type,
                output_mode=DISPLACEMENT_CONFIG.get('displacement_mode', 'abs'),
                num_samples=effective_num_samples  # ⭐ 使用增强后的有效样本数
            )

            # 生成消融实验tags
            ablation_tags = generate_wandb_tags(
                bc_loss_weight=getattr(config, 'bc_loss_weight', 0.0),
                learning_rate=config.learning_rate,
                random_seed=config.random_seed,
                auto_tags=wandb_tags_auto
            )

            # 保留一些关键的描述性tags
            key_tags = [
                f"ch:{detected_input_channels}",
                f"model:{config.model_type}",
                f"mat:{encoding_type}"
            ]

            final_tags = ablation_tags + key_tags
            final_group = group_name
            run_name_for_display = final_run_name  # 简化的run名称

            print(f"📊 消融实验模式:")
            print(f"   Group: {final_group}")
            print(f"   Tags:  {final_tags}")
            print(f"   Run:   {run_name_for_display}")

        else:
            # 单独运行模式：构建传统的输出类型标签
            output_type_tags = []

            # 位移类型
            if DISPLACEMENT_CONFIG['displacement_keys']:
                if any('corot' in key.lower() for key in DISPLACEMENT_CONFIG['displacement_keys']):
                    output_type_tags.append('corot')
                else:
                    output_type_tags.append('abs')

            # 变形坐标转换
            if DISPLACEMENT_CONFIG.get('use_deformed_coords', False):
                output_type_tags.append('deformed')

            # 坐标系变换
            if PREPROCESSING_CONFIG.get('use_data_convertBC1', False):
                output_type_tags.append('bc1')

            # 其他标签
            output_type_tags.extend([
                f"mat:{encoding_type}",
                f"model:{config.model_type}",
                f"ch:{detected_input_channels}"
            ])

            # 构建增强的运行名称
            output_desc_parts = []
            if 'corot' in output_type_tags:
                output_desc_parts.append('corot')
            elif 'abs' in output_type_tags:
                output_desc_parts.append('abs')

            if 'deformed' in output_type_tags:
                output_desc_parts.append('deformed')

            if 'bc1' in output_type_tags:
                output_desc_parts.append('bc1')

            output_type_suffix = '+'.join(output_desc_parts) if output_desc_parts else 'default'
            enhanced_run_name = f"{final_run_name}-{output_type_suffix}"

            final_group = None
            final_tags = output_type_tags
            run_name_for_display = enhanced_run_name

            print(f"📊 单独运行模式:")
            print(f"   Tags: {final_tags}")
            print(f"   Run:  {run_name_for_display}")

        # 检测是否在 sweep 模式下运行
        is_sweep_run = os.environ.get('WANDB_SWEEP_ID') is not None

        if is_sweep_run:
            # Sweep 模式：优先复用早期 init 的 run，只更新展示名称与标签。
            print(f"🔄 检测到 Sweep 模式，使用自定义运行名称")
            if wandb.run is None:
                wandb.init(
                    name=run_name_for_display,
                    config=wandb_config,
                    dir=PATHS_CONFIG.get('wandb_dir'),
                    settings=wandb.Settings(console='wrap', init_timeout=180)
                )
            else:
                try:
                    wandb.run.name = run_name_for_display
                    if final_group is not None:
                        wandb.run.group = final_group
                    if final_tags is not None:
                        wandb.run.tags = list(final_tags)
                    wandb.run.save()
                except Exception as e:
                    print(f"[WARN] unable to update sweep run metadata: {e}")

            # sweep 模式下只更新非 sweep 控制的参数（避免 WARNING）
            sweep_controlled_keys = {
                'learning_rate', 'weight_decay', 'bc_loss_weight', 'loss_type',
                'huber_delta', 'random_seed', 'batch_size', 'use_cosine_scheduler',
                'warmup_epochs', 'scheduler_patience', 'early_stop_patience',
                'model_type', 'material_encoding_type', 'displacement_keys',
                'wandb_group_strategy', 'wandb_tags_auto'
            }
            non_sweep_config = {k: v for k, v in wandb_config.items() if k not in sweep_controlled_keys}
            wandb.config.update(non_sweep_config, allow_val_change=True)
        else:
            # 单独运行模式：设置可读的 run id
            safe_run_id = re.sub(r'[^0-9A-Za-z_-]+', '_', run_name_for_display)
            # ⚠️ 重要：run_id 在同一 project/entity 下必须唯一，否则会触发 HTTP 409
            # 这里在可读的基础上追加随机后缀，确保多次重复实验不会冲突。
            try:
                unique_suffix = wandb.util.generate_id()
            except Exception:
                unique_suffix = datetime.now().strftime("%m%d%H%M%S")
            base = safe_run_id[:110]  # 预留后缀长度，避免超过 128
            safe_run_id = f"{base}-{unique_suffix}"
            os.environ['WANDB_RUN_ID'] = safe_run_id
            print(f"🆔 wandb 运行 ID（本地目录名）: {safe_run_id}")

            wandb.init(
                project=TRAINING_CONFIG.get('wandb_project', 'lce-forward-train'),
                id=safe_run_id,
                name=run_name_for_display,
                group=final_group,
                tags=final_tags,
                config=wandb_config,
                dir=PATHS_CONFIG.get('wandb_dir'),
                notes=f"LCE板材变形预测 - {config.model_type}模型 - {detected_input_channels}通道输入 - {encoding_type}编码",
                settings=wandb.Settings(console='wrap', init_timeout=180)  # 增加超时到180秒
            )

        print(f"🌟 wandb 已初始化")
        print(f"     项目: {TRAINING_CONFIG.get('wandb_project', 'lce-forward-train')}")
        print(f"     运行名: {wandb.run.name}")
        print(f"     Web界面: {wandb.run.url}")

        # 🔑 打印推理所需的关键配置（格式对应 INFERENCE_CONFIG）
        print()
        print("=" * 70)
        print("🔑 推理配置（直接复制到 INFERENCE_CONFIG）")
        print("=" * 70)
        print(f"    # 模型配置")
        print(f"    'model_type': '{config.model_type}',")
        print(f"    'input_channels': {config.input_channels},")
        print(f"    'output_channels': {config.output_channels},")
        print()
        print(f"    # 预处理配置 - 必须与训练时完全一致！")
        print(f"    'material_encoding_type': '{encoding_type}',")
        print(f"    'use_coordinate_encoding': {DISPLACEMENT_CONFIG.get('use_coordinate_encoding', False)},")
        print(f"    'target_height': {PREPROCESSING_CONFIG.get('target_height', 16)},")
        print(f"    'target_width': {PREPROCESSING_CONFIG.get('target_width', 16)},")
        print()
        print(f"    # 标准化参数 - 从训练日志中复制这些值！(按通道)")
        print(f"    'disp_mean': {config.disp_mean},")
        print(f"    'disp_std': {config.disp_std},")
        print()
        print(f"    # 变形坐标配置")
        print(f"    'use_deformed_coords': {DISPLACEMENT_CONFIG.get('use_deformed_coords', False)},")
        print(f"    'initial_grid_shape': {DISPLACEMENT_CONFIG.get('initial_grid_shape', (61, 61))},")
        print(f"    'physical_size': {DISPLACEMENT_CONFIG.get('physical_size', (45.0, 45.0))},")
        print("=" * 70)
        print()

    print("🎲 创建确定性数据加载器...")
    print(f"  使用固定种子进行数据切分: {config.random_seed}")
    print(f"  确保2通道vs3通道实验使用相同的训练/验证集")

    # 检查是否需要on-the-fly数据增强
    if data_augmentation_config is not None:
        print(f"🔄 使用on-the-fly数据增强: {data_augmentation_config}")

        # 转换为numpy格式用于增强
        materials_np = materials_tensor.permute(0, 2, 3, 1).numpy()  # [N, C, H, W] -> [N, H, W, C]
        displacements_np = displacements_tensor.permute(0, 2, 3, 1).numpy()  # [N, C, H, W] -> [N, H, W, C]

        train_config = {
            'train_test_split': config.train_ratio / (config.train_ratio + config.val_ratio),
            'batch_size': config.batch_size,
            'num_workers': TRAINING_CONFIG.get('num_workers', 4)
        }

        train_loader, val_loader, split_indices = create_augmented_data_loaders(
            materials_np,
            displacements_np,
            train_config,
            data_augmentation_config,
            random_seed=config.random_seed,
            return_split_indices=True
        )

        test_loader = None  # on-the-fly版本暂不支持test_loader
        print(f"[OK] On-the-fly增强DataLoader创建完成")

        # ? 保存验证集索引到 npz 文件（on-the-fly 分支也保存，便于后续评估做哈希一致性验证）
        val_indices_path = os.path.join(config.checkpoint_dir, 'val_indices.npz')

        # Plan B: only save validation sample keys; later evaluation can recover val set by keys.
        if base_sample_keys is None:
            raise RuntimeError("base_sample_keys is None; cannot save val_sample_keys")

        val_indices_arr = np.asarray(split_indices['val_indices'], dtype=np.int64)
        val_sample_keys = np.asarray(base_sample_keys[val_indices_arr], dtype="<U64")

        print("[INFO] Saving val_indices.npz (1/2)...")
        np.savez(
            val_indices_path,
            val_indices=split_indices['val_indices'],
            train_indices=split_indices['train_indices'],
            test_indices=split_indices['test_indices'],
            n_samples=split_indices['n_samples'],
            random_seed=split_indices['random_seed'],
            train_ratio=split_indices['train_ratio'],
            val_ratio=split_indices['val_ratio'],
            test_ratio=split_indices['test_ratio'],
            all_inputs_hash=split_indices.get('all_inputs_hash', ''),
            all_targets_hash=split_indices.get('all_targets_hash', ''),
            val_inputs_hash=split_indices.get('val_inputs_hash', ''),
            val_targets_hash=split_indices.get('val_targets_hash', ''),
            val_sample_keys=val_sample_keys,
            val_sample_hashes=val_sample_keys,  # backward-compatible alias
            sample_keys_algorithm=np.array(SAMPLE_KEYS_ALGO),
        )
        print(f"[OK] Saved val split info: {val_indices_path}")
        print(f"     val_inputs_hash={split_indices.get('val_inputs_hash', 'N/A')[:16]}...")
        print(f"     val_sample_keys={len(val_sample_keys)}")

        # ⭐ 验证哈希值文件是否成功保存
        try:
            print("[INFO] Verifying val_indices.npz (2/2)...")
            _verify = np.load(val_indices_path, allow_pickle=True)
            _has_val = 'val_sample_keys' in _verify.files
            _verify.close()
            if _has_val:
                print(f"     verification passed: file contains val_sample_keys")
            else:
                raise RuntimeError("val_indices.npz save verification failed: missing val_sample_keys")
        except Exception as e:
            print(f"[WARN] 保存 val_indices.npz 失败: {e}")
    else:
        # 使用标准 DataLoader；根据 island_val_size 开关决定是否使用“前 N 个样本作为验证集”
        from forward.data.dataloaders import AcousticDataset
        from torch.utils.data import DataLoader

        island_val_size = TRAINING_CONFIG.get('island_val_size', None)

        if island_val_size is not None and island_val_size:
            # 自定义划分：前 N 个样本作为验证集，其余全部用于训练
            num_samples = materials_tensor.shape[0]
            n_val = int(island_val_size)
            if n_val > num_samples:
                n_val = num_samples

            print("🔄 使用自定义 DataLoader 划分 (前 N 个样本作为验证集)")
            print(f"  总样本数: {num_samples}")
            print(f"  验证集样本数: {n_val}")
            print(f"  训练集样本数: {num_samples - n_val}")
            print("  ✅ 请确保前 N 个样本都是 island，对应 TRAINING_CONFIG['island_val_size']")

            # 划分索引（不再随机打乱，完全由数据顺序决定）
            all_indices = torch.arange(num_samples)
            val_indices = all_indices[:n_val]
            train_indices = all_indices[n_val:]

            train_dataset = AcousticDataset(
                materials_tensor[train_indices],
                displacements_tensor[train_indices],
                transform=None
            )
            val_dataset = AcousticDataset(
                materials_tensor[val_indices],
                displacements_tensor[val_indices],
                transform=None
            )

            train_loader = DataLoader(
                train_dataset,
                batch_size=config.batch_size,
                shuffle=True,
                num_workers=TRAINING_CONFIG.get('num_workers', 4),
                pin_memory=TRAINING_CONFIG.get('pin_memory', True),
                drop_last=False
            )
            val_loader = DataLoader(
                val_dataset,
                batch_size=config.batch_size,
                shuffle=False,
                num_workers=TRAINING_CONFIG.get('num_workers', 4),
                pin_memory=TRAINING_CONFIG.get('pin_memory', True),
                drop_last=False
            )
            test_loader = None

            # ? 保存验证集索引到 npz 文件（自定义 island_val_size 分支也保存，便于后续评估做哈希一致性验证）
            try:
                from forward.data.dataloaders import compute_data_hash

                val_inputs = materials_tensor[val_indices]
                val_targets = displacements_tensor[val_indices]
                val_inputs_hash = compute_data_hash(val_inputs, algorithm='md5')
                val_targets_hash = compute_data_hash(val_targets, algorithm='md5')
                all_inputs_hash = compute_data_hash(materials_tensor, algorithm='md5')
                all_targets_hash = compute_data_hash(displacements_tensor, algorithm='md5')

                split_indices = {
                    'train_indices': train_indices.numpy(),
                    'val_indices': val_indices.numpy(),
                    'test_indices': np.array([], dtype=np.int64),
                    'n_samples': int(num_samples),
                    'random_seed': int(config.random_seed),
                    'train_ratio': float(config.train_ratio),
                    'val_ratio': float(config.val_ratio),
                    'test_ratio': 0.0,
                    'all_inputs_hash': all_inputs_hash,
                    'all_targets_hash': all_targets_hash,
                    'val_inputs_hash': val_inputs_hash,
                    'val_targets_hash': val_targets_hash,
                }

                val_indices_path = os.path.join(config.checkpoint_dir, 'val_indices.npz')

                # ⭐ 计算所有样本和验证集样本的材料哈希值
                materials_np = materials_tensor.numpy()

                # Plan B: only save validation sample keys; later evaluation can recover val set by keys.
                if base_sample_keys is None:
                    raise RuntimeError("base_sample_keys is None; cannot save val_sample_keys")

                val_indices_arr = np.asarray(split_indices['val_indices'], dtype=np.int64)
                val_sample_keys = np.asarray(base_sample_keys[val_indices_arr], dtype="<U64")

                print("[INFO] Saving val_indices.npz (1/2)...")
                np.savez(
                    val_indices_path,
                    val_indices=split_indices['val_indices'],
                    train_indices=split_indices['train_indices'],
                    test_indices=split_indices['test_indices'],
                    n_samples=split_indices['n_samples'],
                    random_seed=split_indices['random_seed'],
                    train_ratio=split_indices['train_ratio'],
                    val_ratio=split_indices['val_ratio'],
                    test_ratio=split_indices['test_ratio'],
                    all_inputs_hash=split_indices.get('all_inputs_hash', ''),
                    all_targets_hash=split_indices.get('all_targets_hash', ''),
                    val_inputs_hash=split_indices.get('val_inputs_hash', ''),
                    val_targets_hash=split_indices.get('val_targets_hash', ''),
                    val_sample_keys=val_sample_keys,
                    val_sample_hashes=val_sample_keys,  # backward-compatible alias
                    sample_keys_algorithm=np.array(SAMPLE_KEYS_ALGO),
                )
                print(f"[OK] 验证集索引已保存: {val_indices_path}")
                print(f"   验证集哈希: inputs={split_indices.get('val_inputs_hash', 'N/A')[:16]}...")
                print(f"     val_sample_keys={len(val_sample_keys)}")

                # ⭐ 验证保存结果
                print("[INFO] Verifying val_indices.npz (2/2)...")
                _verify = np.load(val_indices_path, allow_pickle=True)
                _has_val = 'val_sample_keys' in _verify.files
                _verify.close()
                if _has_val:
                    print(f"     verification passed: file contains val_sample_keys")
                else:
                    raise RuntimeError("val_indices.npz save verification failed: missing val_sample_keys")
            except Exception as e:
                print(f"[WARN] 保存 val_indices.npz 失败: {e}")
        else:
            print(f"🔄 使用标准DataLoader (无数据增强，随机划分 train/val/test)")
            train_loader, val_loader, test_loader, split_indices = create_data_loaders_with_indices(
                materials_tensor,
                displacements_tensor,
                train_ratio=config.train_ratio,
                val_ratio=config.val_ratio,
                test_ratio=config.test_ratio,
                batch_size=config.batch_size,
                num_workers=TRAINING_CONFIG.get('num_workers', 4),
                pin_memory=TRAINING_CONFIG.get('pin_memory', True),
                seed=config.random_seed  # ⭐ 关键：传递固定种子确保数据切分一致
            )

            # ⭐ 保存验证集索引到 npz 文件
            val_indices_path = os.path.join(config.checkpoint_dir, 'val_indices.npz')

            # Plan B: only save validation sample keys; later evaluation can recover val set by keys.
            if base_sample_keys is None:
                raise RuntimeError("base_sample_keys is None; cannot save val_sample_keys")

            val_indices_arr = np.asarray(split_indices['val_indices'], dtype=np.int64)
            val_sample_keys = np.asarray(base_sample_keys[val_indices_arr], dtype="<U64")

            print("[INFO] Saving val_indices.npz (1/2)...")
            np.savez(
                val_indices_path,
                val_indices=split_indices['val_indices'],
                train_indices=split_indices['train_indices'],
                test_indices=split_indices['test_indices'],
                n_samples=split_indices['n_samples'],
                random_seed=split_indices['random_seed'],
                train_ratio=split_indices['train_ratio'],
                val_ratio=split_indices['val_ratio'],
                test_ratio=split_indices['test_ratio'],
                all_inputs_hash=split_indices.get('all_inputs_hash', ''),   # 全量材料数据哈希
                all_targets_hash=split_indices.get('all_targets_hash', ''), # 全量位移数据哈希
                val_inputs_hash=split_indices.get('val_inputs_hash', ''),   # ⭐ 验证集材料数据哈希
                val_targets_hash=split_indices.get('val_targets_hash', ''), # ⭐ 验证集位移数据哈希
                val_sample_keys=val_sample_keys,
                val_sample_hashes=val_sample_keys,  # backward-compatible alias
                sample_keys_algorithm=np.array(SAMPLE_KEYS_ALGO),
            )
            print(f"[OK] 验证集索引已保存: {val_indices_path}")
            print(f"   验证集哈希: inputs={split_indices.get('val_inputs_hash', 'N/A')[:16]}...")
            print(f"     val_sample_keys={len(val_sample_keys)}")

            # ⭐ 验证哈希值文件是否成功保存
            try:
                print("[INFO] Verifying val_indices.npz (2/2)...")
                _verify = np.load(val_indices_path, allow_pickle=True)
                _has_val = 'val_sample_keys' in _verify.files
                _verify.close()
                if _has_val:
                    print(f"     verification passed: file contains val_sample_keys")
                else:
                    raise RuntimeError("val_indices.npz save verification failed: missing val_sample_keys")
            except Exception as e:
                print(f"[WARN] 保存 val_indices.npz 失败: {e}")


    print(f"[OK] 数据加载器创建完成")
    print(f"     训练集: {len(train_loader.dataset)} 样本")
    print(f"     验证集: {len(val_loader.dataset) if val_loader else 0} 样本")
    print(f"     测试集: {len(test_loader.dataset) if test_loader else 0} 样本")
    print(f"     数据切分固定种子: {config.random_seed} (确保可重现性)")

    # 日志路径（从 PATHS_CONFIG 中读取）
    run_log_path = PATHS_CONFIG['run_log_path']

    dataset_sizes = {
        'train': len(train_loader.dataset),
        'val': len(val_loader.dataset) if val_loader else 0,
        'test': len(test_loader.dataset) if test_loader else 0
    }
    run_log_start_time = datetime.now()
    start_log_entry = {
        'event': 'start',
        'timestamp': run_log_start_time.isoformat(),
        'run_name': final_run_name,
        'auto_run_name': auto_run_name,
        'encoding_type': encoding_type,
        'material_shape': [int(x) for x in materials.shape],
        'displacement_shape': [int(x) for x in displacements.shape],
        'dataset_sizes': dataset_sizes,
        'data_paths': {
            'source_files': data_paths_param if isinstance(data_paths_param, list) else [data_paths_param],
            'num_samples_per_file': PREPROCESSING_CONFIG.get('num_samples'),
            'enable_outlier_filter': PREPROCESSING_CONFIG.get('enable_outlier_filter'),
            'outlier_threshold': PREPROCESSING_CONFIG.get('outlier_threshold'),
        },
        'paths': {
            'log_path': str(run_log_path),
            'output_dir': config.output_dir,
            'checkpoint_dir': config.checkpoint_dir,
            'report_md': config.run_md_path,
            'tensorboard_dir': config.tensorboard_dir,
        },
        'configs': {
            'TrainingConfig': config.to_dict(),
            'DATA_CONFIG': DATA_CONFIG,
            'PREPROCESSING_CONFIG': PREPROCESSING_CONFIG,
            'DISPLACEMENT_CONFIG': DISPLACEMENT_CONFIG,
            'TRAINING_CONFIG': TRAINING_CONFIG,
        },
        'notes': {
            'seed': config.random_seed,
            'model_type': config.model_type,
            'loss_type': getattr(config, 'loss_type', 'huber'),
            'huber_delta': float(getattr(config, 'huber_delta', 0.05)),
            'use_wandb': bool(config.use_wandb),
        },
    }
    append_run_log(start_log_entry, run_log_path)

    # 追加起始条目到 Markdown
    try:
        with open(config.run_md_path, 'a', encoding='utf-8') as f:
            f.write("## Start Entry\n\n```json\n")
            f.write(json.dumps(start_log_entry, ensure_ascii=False, indent=2, default=_json_default))
            f.write("\n```\n\n")
    except Exception as e:
        print(f"[WARN] unable to append start entry to markdown: {e}")

    # 训练
    print("开始训练...")
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    # ⭐ 为训练配置损失函数
    loss_type = TRAINING_CONFIG.get('loss_type', 'mse')
    criterion = None  # 默认为None，让Trainer使用内置loss

    # 多任务 XYZ：xy 用 MSE，z 用 ZSobolevLoss
    if TRAINING_CONFIG.get('multi_task_xyz', False):
        print("="*70)
        print("⭐ 多任务 XYZ 损失: xy 使用 MSE，z 使用 ZSobolevLoss")
        print("="*70)
        criterion = MultiTaskXYZLoss(
            value_weight=TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0),
            grad_weight=TRAINING_CONFIG.get('z_sobolev_grad_weight', 0.1),
            lap_weight=TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0),
            lambda_xy=TRAINING_CONFIG.get('multi_task_lambda_xy', 1.0),
            lambda_z=TRAINING_CONFIG.get('multi_task_lambda_z', 1.0),
        ).to(device)
        print(f"✓ MultiTaskXYZLoss 已配置:")
        print(f"  - lambda_xy: {TRAINING_CONFIG.get('multi_task_lambda_xy', 1.0)}")
        print(f"  - lambda_z:  {TRAINING_CONFIG.get('multi_task_lambda_z', 1.0)}")
        print(f"  - value_weight: {TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0)}")
        print(f"  - grad_weight: {TRAINING_CONFIG.get('z_sobolev_grad_weight', 0.1)}")
        print(f"  - lap_weight: {TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0)}")
        print(f"  - device: {device}")
        print("="*70)
        print()
        try:
            # 仅用于日志标记
            config.loss_type = 'multi_xyz_sobolev'
        except Exception:
            pass

    # 幅值 + 形状解耦的 z-loss
    elif loss_type == 'amp_shape_z':
        print("="*70)
        print("⭐ 使用 AmpShapeZSobolevLoss（幅值+形状解耦的 Sobolev z-loss）")
        print("="*70)
        lambda_amp = float(TRAINING_CONFIG.get('amp_shape_lambda_amp', 1.0))
        lambda_shape = float(TRAINING_CONFIG.get('amp_shape_lambda_shape', 1.0))
        amp_w_maxabs = float(TRAINING_CONFIG.get('amp_shape_amp_weight_maxabs', 1.0))
        amp_w_std = float(TRAINING_CONFIG.get('amp_shape_amp_weight_std', 0.0))
        amp_w_mean = float(TRAINING_CONFIG.get('amp_shape_amp_weight_mean', 0.0))
        amp_w_rms = float(TRAINING_CONFIG.get('amp_shape_amp_weight_rms', 0.0))
        grad_weight = TRAINING_CONFIG.get('amp_shape_grad_weight', None)
        if grad_weight is None:
            grad_weight = TRAINING_CONFIG.get('z_sobolev_grad_weight', 10.0)
        criterion = AmpShapeZSobolevLoss(
            value_weight=TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0),
            grad_weight=grad_weight,
            lap_weight=TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0),
            lambda_amp=lambda_amp,
            lambda_shape=lambda_shape,
            amp_weight_maxabs=amp_w_maxabs,
            amp_weight_std=amp_w_std,
            amp_weight_mean=amp_w_mean,
            amp_weight_rms=amp_w_rms,
        ).to(device)
        print(f"✓ AmpShapeZSobolevLoss 已配置:")
        print(f"  - lambda_amp:  {lambda_amp}")
        print(f"  - lambda_shape:{lambda_shape}")
        print(f"  - amp_weights: maxabs={amp_w_maxabs}, std={amp_w_std}, mean={amp_w_mean}, rms={amp_w_rms}")
        print(f"  - value_weight: {TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0)}")
        print(f"  - grad_weight: {grad_weight}")
        print(f"  - lap_weight: {TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0)}")
        print(f"  - device: {device}")
        print("="*70)
        print()
        try:
            config.loss_type = 'amp_shape_z'
        except Exception:
            pass

    # 纯 z-only：使用单通道 ZSobolevLoss（原始版本）
    elif loss_type == 'z_sobolev':
        print("="*70)
        print("⭐ 使用ZSobolevLoss（Sobolev风格损失，针对z通道优化）")
        print("="*70)
        criterion = ZSobolevLoss(
            value_weight=TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0),
            grad_weight=TRAINING_CONFIG.get('z_sobolev_grad_weight', 0.1),
            lap_weight=TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0)
        ).to(device)  # ⭐ 关键：将loss的buffers（kx, ky, lap）搬到同一device
        print(f"✓ ZSobolevLoss已配置:")
        print(f"  - value_weight: {TRAINING_CONFIG.get('z_sobolev_value_weight', 1.0)}")
        print(f"  - grad_weight: {TRAINING_CONFIG.get('z_sobolev_grad_weight', 0.1)}")
        print(f"  - lap_weight: {TRAINING_CONFIG.get('z_sobolev_lap_weight', 0.0)}")
        print(f"  - device: {device}")
        print("="*70)
        print()

    # 💎 RelMSE + Sobolev Loss：直接优化 R²（推荐用于 Z-only）
    elif loss_type == 'rel_mse_sobolev':
        print("="*70)
        print("💎 使用 RelMSESobolevLoss（直接优化 R²，推荐用于 Z-only）")
        print("="*70)
        lambda_sob = TRAINING_CONFIG.get('rel_mse_lambda_sob', 0.05)
        eps = TRAINING_CONFIG.get('rel_mse_eps', 1e-4)
        max_rel = TRAINING_CONFIG.get('rel_mse_max_rel', 10.0)
        criterion = RelMSESobolevLoss(
            lambda_sob=lambda_sob,
            eps=eps,
            max_rel=max_rel
        ).to(device)
        print(f"✓ RelMSESobolevLoss 已配置:")
        print(f"  - lambda_sob: {lambda_sob} (Sobolev 正则权重)")
        print(f"  - eps: {eps} (防除零)")
        print(f"  - max_rel: {max_rel} (防梯度爆炸)")
        print(f"  - device: {device}")
        print(f"  📝 损失组成: L = rel_mse + {lambda_sob} * sobolev")
        print(f"  📝 训练方向: 直接最大化 R² (rel_mse ≈ 1 - R²)")
        print("="*70)
        print()

    trainer = Trainer(config, device=str(device), criterion=criterion)

    # 🔍 诊断：验证wandb配置是否正确传递
    print(f"🔍 Wandb配置诊断:")
    print(f"   config.use_wandb = {config.use_wandb}")
    print(f"   trainer.use_wandb = {trainer.use_wandb}")
    if not trainer.use_wandb:
        print(f"   ⚠️  警告：trainer.use_wandb=False，wandb日志将不会记录训练指标！")

    # 🔄 从 checkpoint 恢复训练（如果指定）
    resume_path = TRAINING_CONFIG.get('resume_from_checkpoint')
    load_optimizer_state = TRAINING_CONFIG.get('load_optimizer_state', False)  # 默认不加载优化器状态

    if resume_path and Path(resume_path).exists():
        print(f"📂 从检查点恢复训练: {resume_path}")
        print(f"   模式: {'完整恢复（模型+优化器+scheduler）' if load_optimizer_state else '仅恢复模型权重'}")

        try:
            checkpoint = torch.load(resume_path, map_location=device)

            # 🔍 诊断：打印checkpoint中的学习率和scheduler状态
            print(f"🔍 Checkpoint诊断:")
            if 'optimizer_state_dict' in checkpoint:
                old_lr = checkpoint['optimizer_state_dict']['param_groups'][0]['lr']
                print(f"      旧优化器学习率: {old_lr:.2e}")
                if old_lr < 1e-4:
                    print(f"      ⚠️  学习率已经很低！这可能是训练卡住的原因")

            if 'scheduler_state_dict' in checkpoint:
                scheduler_state = checkpoint['scheduler_state_dict']
                print(f"      Scheduler状态: {scheduler_state}")
                if 'best' in scheduler_state:
                    print(f"      Scheduler最佳loss记录: {scheduler_state['best']:.6f}")
                if 'num_bad_epochs' in scheduler_state:
                    print(f"      连续无改善epoch数: {scheduler_state['num_bad_epochs']}")

            # 加载模型状态（总是加载）
            trainer.model.load_state_dict(checkpoint['model_state_dict'])
            print(f"✅ 已加载模型权重")

            # 根据配置决定是否加载优化器和scheduler状态
            if load_optimizer_state:
                # 方案2：完整恢复（保留旧优化器状态）
                print(f"   📦 模式：完整恢复")

                # 加载优化器状态
                if 'optimizer_state_dict' in checkpoint and trainer.optimizer is not None:
                    trainer.optimizer.load_state_dict(checkpoint['optimizer_state_dict'])
                    current_lr = trainer.optimizer.param_groups[0]['lr']
                    print(f"   ✅ 已加载优化器状态 (lr={current_lr:.2e})")

                # 加载调度器状态
                if 'scheduler_state_dict' in checkpoint and trainer.scheduler is not None:
                    trainer.scheduler.load_state_dict(checkpoint['scheduler_state_dict'])
                    print(f"   ✅ 已加载调度器状态")

            else:
                # 方案1：只加载模型权重（推荐）
                print(f"   🔄 模式：只恢复模型权重")
                print(f"   ⚠️  跳过优化器/scheduler状态加载")
                print(f"   💡 原因：避免旧数据的动量污染，用全新的优化器状态适应新数据")
                current_lr = trainer.optimizer.param_groups[0]['lr']
                print(f"   ✅ 优化器重新初始化 (lr={current_lr:.2e})")
                print(f"   ✅ Scheduler重新初始化")

            # 加载训练历史信息（用于记录）
            if 'epoch' in checkpoint:
                print(f"📊 Checkpoint来自第 {checkpoint['epoch']} epoch")
            if 'best_val_loss' in checkpoint:
                # 只用于显示，不覆盖trainer的值（让它重新竞争最佳模型）
                print(f"   🏆 Checkpoint最佳验证损失: {checkpoint['best_val_loss']:.6f}")
            if 'best_val_r2' in checkpoint:
                print(f"   🎯 Checkpoint最佳验证R²: {checkpoint['best_val_r2']:.6f}")

            # 记录到wandb
            if TRAINING_CONFIG.get('use_wandb', True):
                wandb.config.update({
                    'resume_from_checkpoint': str(resume_path),
                    'load_optimizer_state': load_optimizer_state,
                    'checkpoint_epoch': checkpoint.get('epoch', -1),
                    'checkpoint_best_val_loss': checkpoint.get('best_val_loss', float('inf')),
                })

            print(f"🚀 检查点加载完成，开始训练")

        except Exception as e:
            print(f"   ❌ 检查点加载失败: {e}")
            print(f"   🔄 将从头开始训练")

    elif resume_path:
        print(f"⚠️  指定的检查点文件不存在: {resume_path}")
        print(f"🔄 将从头开始训练")

    # 启动训练
    history = None
    training_status = 'success'
    training_exception = None
    try:
        history = trainer.train(train_loader, val_loader, test_loader)
    except KeyboardInterrupt as err:
        training_status = 'interrupted'
        training_exception = repr(err)
        raise
    except Exception as err:
        training_status = 'failed'
        training_exception = repr(err)
        raise
    finally:
        end_entry = {
            'event': 'end',
            'timestamp': datetime.now().isoformat(),
            'run_name': final_run_name,
            'status': training_status,
            'duration_seconds': (datetime.now() - run_log_start_time).total_seconds() if run_log_start_time else None,
            'results': summarize_run_results(trainer, history),
            'exception': training_exception,
            'dataset_sizes': dataset_sizes,
        }
        append_run_log(end_entry, run_log_path)

        # 追加结束条目与结果摘要到 Markdown（保证 Ctrl+C 也能写进去）
        try:
            with open(config.run_md_path, 'a', encoding='utf-8') as f:
                f.write("## End Entry\n\n```json\n")
                f.write(json.dumps(end_entry, ensure_ascii=False, indent=2, default=_json_default))
                f.write("\n```\n\n")
        except Exception as e:
            print(f"[WARN] unable to append end entry to markdown: {e}")

    print("="*70)
    print("训练完成!")
    print("="*70)

    # 显示训练总体统计
    training_epochs = len(trainer.history['train_loss'])
    print(f"实际训练轮数: {training_epochs}/{config.num_epochs}")
    print(f"总训练时间: {(datetime.now() - training_start).total_seconds():.2f}秒")
    print(f"平均每轮时间: {(datetime.now() - training_start).total_seconds() / training_epochs:.2f}秒")

    # 显示最佳模型信息
    print(f"🏆 最佳模型信息:")
    print(f"  最佳Epoch: {trainer.best_epoch}")
    print(f"  最佳验证损失: {trainer.best_val_loss:.6f}")
    print(f"  最佳验证R²: {trainer.best_val_r2:.6f}")
    print(f"  最佳验证准确率: {trainer.best_val_accuracy:.6f}")

    # 记录关键信息到 wandb summary（便于推理和对比时快速查看）
    if TRAINING_CONFIG.get('use_wandb', True) and wandb.run is not None:
        wandb.run.summary['best_val_r2'] = float(trainer.best_val_r2)
        wandb.run.summary['best_val_loss'] = float(trainer.best_val_loss)
        wandb.run.summary['best_epoch'] = int(trainer.best_epoch)
        wandb.run.summary['disp_mean'] = getattr(config, 'disp_mean', [0.0, 0.0])
        wandb.run.summary['disp_std'] = getattr(config, 'disp_std', [1.0, 1.0])
        wandb.run.summary['use_deformed_coords'] = DISPLACEMENT_CONFIG.get('use_deformed_coords', False)
        wandb.run.summary['physical_size'] = DISPLACEMENT_CONFIG.get('physical_size', (45.0, 45.0))
        wandb.run.summary['target_grid'] = f"{PREPROCESSING_CONFIG.get('target_height',16)}x{PREPROCESSING_CONFIG.get('target_width',16)}"

    # 显示最新epoch的详细信息
    if training_epochs > 0:
        latest_train_loss = trainer.history['train_loss'][-1]
        latest_val_loss = trainer.history['val_loss'][-1]
        latest_val_r2 = trainer.history['val_r2'][-1]
        latest_val_accuracy = trainer.history['val_accuracy'][-1]
        latest_lr = trainer.history['learning_rates'][-1]

        print(f"📊 最新Epoch ({training_epochs}) 详细信息:")
        print(f"  训练损失: {latest_train_loss:.6f}")
        print(f"  验证损失: {latest_val_loss:.6f}")
        print(f"  验证R²: {latest_val_r2:.6f}")
        print(f"  验证准确率: {latest_val_accuracy:.6f}")
        print(f"  当前学习率: {latest_lr:.2e}")

        # 与最佳模型的比较
        print(f"📈 最新 vs 最佳模型:")
        loss_diff = latest_val_loss - trainer.best_val_loss
        r2_diff = latest_val_r2 - trainer.best_val_r2
        print(f"  验证损失差: {loss_diff:+.6f} ({'改善' if loss_diff < 0 else '退化'})")
        print(f"  验证R²差: {r2_diff:+.6f} ({'改善' if r2_diff > 0 else '退化'})")

    # 显示模型信息
    print(f"🔧 模型配置:")
    print(f"  模型类型: {config.model_type}")
    print(f"  输入通道: {config.input_channels}")

    # 动态显示通道信息
    if config.input_channels == 2:
        print(f"    2通道基础编码:")
        print(f"      - 通道0: has_0deg (0°LCE存在性)")
        print(f"      - 通道1: has_90deg (90°LCE存在性)")
    elif config.input_channels == 3:
        print(f"    3通道基础编码:")
        print(f"      - 通道0: is_LCE (材料标识)")
        print(f"      - 通道1-2: orient_cos, orient_sin (取向向量)")
    elif config.input_channels == 5:
        print(f"    5通道版本 (2基础 + 3坐标):")
        print(f"      - 通道0-1: has_0deg, has_90deg (基础编码)")
        print(f"      - 通道2-4: x_norm, y_norm, r_norm (坐标编码)")
    elif config.input_channels == 6:
        print(f"    6通道版本 (3基础 + 3坐标):")
        print(f"      - 通道0-2: is_LCE, orient_cos, orient_sin (基础编码)")
        print(f"      - 通道3-5: x_norm, y_norm, r_norm (坐标编码)")
    else:
        print(f"    {config.input_channels}通道版本")

    print(f"  输出通道: {config.output_channels}")
    print(f"  批大小: {config.batch_size}")
    print(f"  初始学习率: {config.learning_rate:.2e}")

    # 显示文件路径和使用说明
    print(f"💾 保存路径:")
    print(f"  结果目录: {config.output_dir}")
    if config.checkpoint_dir:
        print(f"  检查点目录: {config.checkpoint_dir}")
    if config.use_tensorboard:
        print(f"  📊 TensorBoard日志: {config.tensorboard_dir}")
        print(f"🔍 TensorBoard 使用说明:")
        print(f"    1. 启动TensorBoard: tensorboard --logdir {config.tensorboard_dir}")
        print(f"    2. 浏览器访问: http://localhost:6006")
        print(f"    3. 查看训练曲线: loss、R²、学习率变化")

    print(f"🔄 继续训练说明:")
    print(f"    要从最佳模型继续训练，请设置:")
    print(f"    'resume_from_checkpoint': '{config.checkpoint_dir}/best_model.pth'")
    print(f"    然后重新运行训练脚本")

    print(f"🕒 训练时间:")
    training_start_time = training_start.strftime('%Y-%m-%d %H:%M:%S')
    training_end_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"  开始时间: {training_start_time}")
    print(f"  结束时间: {training_end_time}")

    print("="*70 + "")

    # ============================================================
    # 样本级仿射校准评估（方案A，eval-only，无数据泄漏）
    # - 只用 train 拟合：用 gt 计算 oracle(a_i,b_i) 作为监督信号；
    # - 特征只来自 pred 统计量（mean/std/rms/maxabs），不改数据管线；
    # - 在 val 上仅做应用与评估：y_corr = a_hat*y_pred + b_hat。
    # ============================================================
    if (val_loader is not None) and bool(getattr(config, 'enable_conditional_affine_eval', False)):
        try:
            if int(getattr(config, 'output_channels', 1)) != 1:
                print("[WARN] conditional affine eval 仅支持 output_channels=1（z-only）；当前跳过")
            else:
                dev = getattr(trainer, 'device', device)
                model = trainer.model
                model.eval()

                # 尽量使用 best checkpoint（避免用 last epoch 权重评估）
                best_path = getattr(trainer, 'best_model_path', None)
                if not best_path and getattr(config, 'checkpoint_dir', None):
                    best_path = os.path.join(config.checkpoint_dir, 'best_model.pth')
                if best_path and os.path.exists(best_path):
                    ckpt = torch.load(best_path, map_location=dev)
                    state = ckpt
                    if isinstance(ckpt, dict):
                        state = ckpt.get('model_state_dict', ckpt.get('state_dict', ckpt))
                    try:
                        model.load_state_dict(state)
                    except Exception:
                        model_obj = model.module if hasattr(model, 'module') else model
                        model_obj.load_state_dict(state)

                use_bias = bool(getattr(config, 'conditional_affine_use_bias', True))
                max_batches = getattr(config, 'conditional_affine_fit_max_batches', 200)
                ridge_lambda = float(getattr(config, 'conditional_affine_ridge_lambda', 1e-3))
                a_min = float(getattr(config, 'conditional_affine_clamp_a_min', 0.0))
                a_max = float(getattr(config, 'conditional_affine_clamp_a_max', 10.0))
                eps = float(getattr(config, 'conditional_affine_eps', 1e-6))

                # 4个统计特征 + 常数项
                feat_dim = 5
                XTX = np.zeros((feat_dim, feat_dim), dtype=np.float32)
                XTY = np.zeros((feat_dim, 2 if use_bias else 1), dtype=np.float32)
                n_fit_samples = 0

                # 1) 用 train 拟合：feat(pred) -> oracle(a,b)
                with torch.no_grad():
                    for bi, (inputs, targets) in enumerate(train_loader):
                        if max_batches is not None and bi >= int(max_batches):
                            break
                        inputs = inputs.to(dev)
                        targets = targets.to(dev)
                        outputs = model(inputs)

                        if not isinstance(outputs, torch.Tensor) or outputs.shape != targets.shape:
                            raise ValueError(f"conditional affine fit expects tensor outputs==targets, got {type(outputs)} {getattr(outputs,'shape',None)} vs {targets.shape}")

                        x = outputs.float().reshape(outputs.shape[0], -1)
                        y = targets.float().reshape(targets.shape[0], -1)

                        x_mean = x.mean(dim=1, keepdim=True)
                        y_mean = y.mean(dim=1, keepdim=True)
                        x_c = x - x_mean
                        y_c = y - y_mean
                        var_x = (x_c * x_c).mean(dim=1, keepdim=True) + eps
                        cov_xy = (x_c * y_c).mean(dim=1, keepdim=True)
                        a_star = torch.clamp(cov_xy / var_x, min=a_min, max=a_max)
                        if use_bias:
                            b_star = y_mean - a_star * x_mean
                        else:
                            b_star = torch.zeros_like(y_mean)

                        # pred统计特征（每样本）
                        std_x = torch.sqrt((x_c * x_c).mean(dim=1, keepdim=True) + eps)
                        rms_x = torch.sqrt((x * x).mean(dim=1, keepdim=True) + eps)
                        maxabs_x = x.abs().amax(dim=1, keepdim=True)
                        feats = torch.cat([x_mean, std_x, rms_x, maxabs_x], dim=1)  # [B,4]
                        ones = torch.ones((feats.shape[0], 1), device=feats.device, dtype=feats.dtype)
                        feats = torch.cat([feats, ones], dim=1)  # [B,5]

                        X = feats.double().cpu().numpy()
                        Y = torch.cat([a_star, b_star], dim=1).double().cpu().numpy() if use_bias else a_star.double().cpu().numpy()

                        XTX += X.T @ X
                        if use_bias:
                            XTY += X.T @ Y
                        else:
                            XTY[:, 0:1] += X.T @ Y
                        n_fit_samples += int(X.shape[0])

                # ridge: (X^T X + λI)^{-1} X^T Y
                XTX_reg = XTX + ridge_lambda * np.eye(feat_dim, dtype=np.float32)
                W = np.linalg.solve(XTX_reg, XTY)  # [5,2] or [5,1]
                W_t = torch.from_numpy(W).to(dev).double()

                # 2) 在 val 上评估：raw vs conditional affine
                r2_sse_raw = 0.0
                r2_sse_corr = 0.0
                r2_sum_y = 0.0
                r2_sum_y2 = 0.0
                r2_n = 0

                with torch.no_grad():
                    for inputs, targets in val_loader:
                        inputs = inputs.to(dev)
                        targets = targets.to(dev)
                        outputs = model(inputs)

                        x = outputs.float().reshape(outputs.shape[0], -1)
                        y = targets.float().reshape(targets.shape[0], -1)

                        x_mean = x.mean(dim=1, keepdim=True)
                        x_c = x - x_mean
                        std_x = torch.sqrt((x_c * x_c).mean(dim=1, keepdim=True) + eps)
                        rms_x = torch.sqrt((x * x).mean(dim=1, keepdim=True) + eps)
                        maxabs_x = x.abs().amax(dim=1, keepdim=True)
                        feats = torch.cat([x_mean, std_x, rms_x, maxabs_x], dim=1).double()  # [B,4]
                        ones = torch.ones((feats.shape[0], 1), device=feats.device, dtype=feats.dtype)
                        feats = torch.cat([feats, ones], dim=1)  # [B,5]

                        ab = feats @ W_t  # [B,2] or [B,1]
                        a_hat = torch.clamp(ab[:, 0:1], min=a_min, max=a_max).float()
                        if use_bias:
                            b_hat = ab[:, 1:2].float()
                        else:
                            b_hat = torch.zeros_like(a_hat)

                        a_broadcast = a_hat.view(-1, 1, 1, 1)
                        b_broadcast = b_hat.view(-1, 1, 1, 1)
                        outputs_corr = outputs * a_broadcast + b_broadcast

                        diff_raw = outputs - targets
                        diff_corr = outputs_corr - targets
                        r2_sse_raw += torch.sum(diff_raw * diff_raw).item()
                        r2_sse_corr += torch.sum(diff_corr * diff_corr).item()
                        r2_sum_y += torch.sum(targets).item()
                        r2_sum_y2 += torch.sum(targets * targets).item()
                        r2_n += int(targets.numel())

                r2_raw = 0.0
                r2_corr = 0.0
                if r2_n > 0:
                    sst = r2_sum_y2 - (r2_sum_y ** 2) / float(r2_n)
                    if sst > 1e-12:
                        r2_raw = float(1.0 - r2_sse_raw / (sst + 1e-12))
                        r2_corr = float(1.0 - r2_sse_corr / (sst + 1e-12))

                print(f"Val R2 (conditional affine): {r2_corr:.6f} | raw(recomputed)={r2_raw:.6f} | fit_samples={n_fit_samples} | ridge={ridge_lambda:g}")

                # 记录到 wandb（若启用）
                if TRAINING_CONFIG.get('use_wandb', True) and wandb.run is not None:
                    step = int(len(trainer.history.get('train_loss', []))) if hasattr(trainer, 'history') else None
                    wandb.log({
                        'val/r2_conditional_affine': float(r2_corr),
                        'val/r2_raw_recomputed': float(r2_raw),
                        'conditional_affine/fit_samples': int(n_fit_samples),
                        'conditional_affine/ridge_lambda': float(ridge_lambda),
                    }, step=step)
        except Exception as e:
            print(f"[WARN] conditional affine eval failed: {e}")

    # 🚀 完成 wandb 记录
    if TRAINING_CONFIG.get('use_wandb', True):
        # ============================================================
        # ⭐ 创建/更新 config.json，写入前向 wrapper 需要的所有信息
        # ============================================================
        try:
            config_json_path = os.path.join(config.checkpoint_dir, 'config.json')

            if os.path.exists(config_json_path):
                with open(config_json_path, 'r', encoding='utf-8') as f:
                    inference_config = json.load(f)
            else:
                # 第一次创建：写入模型/数据/训练超参等基础配置
                inference_config = {
                    # 模型与输入输出
                    "model_type": config.model_type,
                    "input_channels": int(config.input_channels),
                    "output_channels": int(config.output_channels),

                    # 材料编码与特征
                    "material_encoding_type": DISPLACEMENT_CONFIG.get('material_encoding_type', '3channel'),
                    "use_coordinate_encoding": DISPLACEMENT_CONFIG.get('use_coordinate_encoding', False),

                    # 网格与物理参数
                    "target_height": PREPROCESSING_CONFIG.get('target_height', 16),
                    "target_width": PREPROCESSING_CONFIG.get('target_width', 16),
                    "initial_grid_shape": list(DISPLACEMENT_CONFIG.get('initial_grid_shape', (61, 61))),
                    "physical_size": list(DISPLACEMENT_CONFIG.get('physical_size', (45.0, 45.0))),
                    "initial_z_value": float(DISPLACEMENT_CONFIG.get('initial_z_value', 0.5)),
                    "use_deformed_coords": DISPLACEMENT_CONFIG.get('use_deformed_coords', False),

                    # 位移标准化（用于 forward_wrapper 反标准化）
                    "disp_mean": _serialize_disp_stat(getattr(config, 'disp_mean', [0.0, 0.0])),
                    "disp_std": _serialize_disp_stat(getattr(config, 'disp_std', [1.0, 1.0])),
                    "disp_normalization_mode": getattr(config, 'disp_normalization_mode', 'per_channel'),

                    # 训练超参数（方便记录和后续使用）
                    "batch_size": int(config.batch_size),
                    "learning_rate": float(config.learning_rate),
                    "weight_decay": float(config.weight_decay),
                    "loss_type": getattr(config, 'loss_type', 'mse'),
                    "huber_delta": float(getattr(config, 'huber_delta', 0.05)),
                    "num_epochs": int(config.num_epochs),
                    "early_stop_patience": int(TRAINING_CONFIG.get('early_stop_patience', 15)),
                    "train_ratio": float(TRAINING_CONFIG.get('train_ratio', 0.9)),
                    "val_ratio": float(TRAINING_CONFIG.get('val_ratio', 0.1)),
                    "random_seed": int(getattr(config, 'random_seed', 42)),

                    # 位移模式信息（便于推理脚本和 framework 使用）
                    "displacement_mode": DISPLACEMENT_CONFIG.get('displacement_mode', 'auto'),
                    "displacement_keys": list(DISPLACEMENT_CONFIG.get('displacement_keys', ['disp_abs_x', 'disp_abs_y'])),

                    # run 信息
                    "run_name": final_run_name,
                    "timestamp": datetime.now().isoformat(),
                    "checkpoint_dir": config.checkpoint_dir,
                }

            # 不管是新建还是已有，统一追加训练结果
            inference_config['training_results'] = {
                "best_epoch": int(trainer.best_epoch),
                "best_val_loss": float(trainer.best_val_loss),
                "best_val_r2": float(trainer.best_val_r2),
                "best_val_accuracy": float(trainer.best_val_accuracy),
                "total_epochs": training_epochs,
                "training_time_seconds": (datetime.now() - training_start).total_seconds(),
            }

            with open(config_json_path, 'w', encoding='utf-8') as f:
                json.dump(inference_config, f, ensure_ascii=False, indent=2, default=_json_default)

            print(f"📄 config.json 已创建/更新: {config_json_path}")

        except Exception as e:
            print(f"[WARN] 更新 config.json 失败: {e}")

        wandb.finish()
        print(f"📊 wandb 记录已完成")

    return trainer, history


def _normalize_materials_to_n2hw(materials_raw: np.ndarray) -> np.ndarray:
    """Normalize materials array to (N, 2, H, W) for key computation."""
    arr = np.asarray(materials_raw)
    if arr.ndim != 4:
        raise ValueError(f"materials ndim must be 4, got {arr.shape}")

    # Already (N,2,H,W)
    if arr.shape[1] == 2:
        mats = arr
    # Common: (N,H,W,2)
    elif arr.shape[-1] == 2 and arr.shape[0] not in (15, 16, 61):
        mats = np.transpose(arr, (0, 3, 1, 2))
    # Common MATLAB: (H,W,2,N)
    elif arr.shape[2] == 2:
        mats = np.transpose(arr, (3, 2, 0, 1))
    # Sometimes: (2,H,W,N)
    elif arr.shape[0] == 2:
        mats = np.transpose(arr, (3, 0, 1, 2))
    # Sometimes: (H,W,N,2)
    elif arr.shape[-1] == 2 and arr.shape[0] in (15, 16, 61) and arr.shape[1] in (15, 16, 61):
        mats = np.transpose(arr, (2, 3, 0, 1))
    else:
        # Fallback: assume N is the largest axis, channel axis is the remaining axis with size 2.
        shape = list(arr.shape)
        n_axis = int(np.argmax(shape))
        channel_axes = [i for i, s in enumerate(shape) if s == 2 and i != n_axis]
        if not channel_axes:
            raise ValueError(f"cannot infer channel axis (size==2) from shape {arr.shape}")
        c_axis = int(channel_axes[0])
        hw_axes = [i for i in range(4) if i not in (n_axis, c_axis)]
        mats = np.transpose(arr, (n_axis, c_axis, hw_axes[0], hw_axes[1]))

    if mats.shape[1] != 2:
        raise ValueError(f"normalized materials must have 2 channels, got {mats.shape}")
    return np.asarray(mats, dtype=np.float32, order="C")


def _compute_sample_keys_from_materials_n2hw(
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


def ensure_npz_has_sample_keys(npz_path: str) -> bool:
    """Ensure NPZ has SAMPLE_KEYS_NPZ_KEY; if missing, compute and write back."""
    p = Path(npz_path)
    if p.suffix.lower() != ".npz" or (not p.exists()):
        return False

    with np.load(str(p), allow_pickle=True) as npz_data:
        npz_files = set(getattr(npz_data, "files", []))
        if SAMPLE_KEYS_NPZ_KEY in npz_files:
            return False

        if "inBinary" in npz_files:
            materials_raw = npz_data["inBinary"]
        elif "materials" in npz_files:
            materials_raw = npz_data["materials"]
        else:
            raise KeyError(f"NPZ missing materials key (inBinary/materials): {p}")

        mats_n2hw = _normalize_materials_to_n2hw(materials_raw)
        expected_n = int(mats_n2hw.shape[0])
        sample_keys = _compute_sample_keys_from_materials_n2hw(
            mats_n2hw,
            progress_prefix=f"[INFO] computing {SAMPLE_KEYS_NPZ_KEY} for {p.name}:",
        )
        payload = {k: npz_data[k] for k in npz_data.files}

    payload[SAMPLE_KEYS_NPZ_KEY] = sample_keys
    payload[SAMPLE_KEYS_ALGO_KEY] = np.array(SAMPLE_KEYS_ALGO)

    # IMPORTANT: tmp must end with ".npz" (np.savez_compressed auto-appends ".npz" otherwise).
    tmp_path = str(p) + ".__tmp__.npz"
    try:
        print(f"[INFO] writing {SAMPLE_KEYS_NPZ_KEY} into {p} ...")
        np.savez_compressed(tmp_path, **payload)
        os.replace(tmp_path, str(p))
        print(f"[INFO] verifying {SAMPLE_KEYS_NPZ_KEY} in {p} ...")
        with np.load(str(p), allow_pickle=True) as verify_npz:
            if SAMPLE_KEYS_NPZ_KEY not in getattr(verify_npz, "files", []):
                raise RuntimeError(f"missing key after write: {SAMPLE_KEYS_NPZ_KEY}")
            got = verify_npz[SAMPLE_KEYS_NPZ_KEY]
            got_n = int(np.asarray(got).shape[0])
            if got_n != expected_n:
                raise RuntimeError(f"sample_keys length mismatch after write: expected {expected_n}, got {got_n}")
        print(f"[OK] wrote+verified {SAMPLE_KEYS_NPZ_KEY}: {p}")
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    return True


if __name__ == '__main__':
    train_forward_with_orientation()
