#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
逆向设计闭环 Demo (Pipeline Demo)

功能：
- 完整演示：目标位移 → 逆向材料 → 前向预测位移 → 误差统计
- 可选 GA 优化
- 结果可视化和保存

使用方法：
    python pipeline_demo.py \
        --target_disp_path E:/data/target_disp.npy \
        --forward_ckpt E:/results/forward/best_model.pth \
        --inverse_ckpt E:/results/inverse_design/16x16/model_0/best_model.pth \
        --use_ga \
        --output_dir E:/results/pipeline_demo

    # 或使用 Python API
    from framework.pipeline_demo import run_inverse_demo
    result = run_inverse_demo(target_disp, forward_ckpt, inverse_ckpt, ga_config)
"""

import os
import sys
import json
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Tuple, Any
from dataclasses import dataclass, asdict

# 添加项目路径
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

from forward_wrapper import ForwardModelWrapper
from inverse_wrapper_16x16 import InverseModelWrapper16x16, InverseEnsembleWrapper
from optimizer_ga import GeneticOptimizer, GAConfig, OptimizationResult
from optimizer_grad import refine_with_grad


@dataclass
class PipelineConfig:
    """Pipeline 配置"""
    # 模型路径
    forward_ckpt: str = ""
    forward_config: Optional[str] = None
    inverse_ckpt: str = ""
    inverse_config: Optional[str] = None

    # 梯度优化（在inverse之后、GA之前）
    use_grad_refine: bool = False
    grad_steps: int = 300
    grad_lr: float = 0.1
    grad_lambda_trust: float = 0.1
    grad_lambda_tv: float = 0.05

    # GA 优化
    use_ga: bool = False
    ga_population_size: int = 30
    ga_n_generations: int = 50
    ga_mutation_rate: float = 0.02
    ga_target_error: float = 0.05

    # GA Trust Region + TV 正则
    ga_lambda_trust: float = 0.0    # 惩罚偏离inverse初值
    ga_lambda_tv: float = 0.0       # 惩罚高频噪声

    # GA 空间权重 - "从固定端开始优化"
    ga_use_spatial_weight: bool = False
    ga_fixed_corner: str = "bottom_left"
    ga_spatial_weight_decay: float = 1.0
    ga_spatial_weight_mode: str = "distance"

    # 输出
    output_dir: str = "output/pipeline_demo"
    save_results: bool = True
    visualize: bool = True


@dataclass
class PipelineResult:
    """Pipeline 结果"""
    # 输入
    target_disp: np.ndarray            # (2, 16, 16)

    # 逆向输出
    inverse_material: np.ndarray       # (2, 15, 15)
    inverse_pred_disp: np.ndarray      # (2, 16, 16)
    inverse_error: float               # 逆向+前向 误差

    # 梯度优化输出（可选）
    grad_material: Optional[np.ndarray] = None    # (2, 15, 15)
    grad_pred_disp: Optional[np.ndarray] = None   # (2, 16, 16)
    grad_error: Optional[float] = None

    # GA 优化输出（可选）
    ga_material: Optional[np.ndarray] = None      # (2, 15, 15)
    ga_pred_disp: Optional[np.ndarray] = None     # (2, 16, 16)
    ga_error: Optional[float] = None
    ga_generations: Optional[int] = None
    ga_history: Optional[Dict] = None

    # 最终结果
    final_material: np.ndarray = None  # (2, 15, 15)
    final_pred_disp: np.ndarray = None # (2, 16, 16)
    final_error: float = None

    # 真实材料（用于对比可视化）
    ground_truth_material: Optional[np.ndarray] = None  # (2, 15, 15)

    # Z-only 模式辅助信息（可选）
    z_rigid: Optional[np.ndarray] = None        # (16, 16) 刚体部分（abs - corot）
    z_abs_target: Optional[np.ndarray] = None   # (16, 16) 目标绝对 z 位移


def compute_error(pred: np.ndarray, target: np.ndarray) -> Dict[str, float]:
    """
    计算多种误差指标

    Args:
        pred: (C, 16, 16) 预测位移
        target: (C, 16, 16) 目标位移

    Returns:
        误差字典
    """
    if pred.shape != target.shape:
        raise ValueError(f"pred/target 形状不一致: {pred.shape} vs {target.shape}")

    # 确保数据类型正确
    pred = np.asarray(pred, dtype=np.float32)
    target = np.asarray(target, dtype=np.float32)

    diff = pred - target

    # 全通道 L2 归一化误差
    target_norm = np.linalg.norm(target)
    pred_norm = np.linalg.norm(pred)
    diff_norm = np.linalg.norm(diff)

    if target_norm < 1e-10:
        # 如果目标接近 0，返回预测的范数作为误差
        l2_norm_error = diff_norm
        print(f"[compute_error] WARNING: target_norm={target_norm:.2e} (接近0), "
              f"使用 diff_norm={diff_norm:.6f} 作为误差")
    else:
        l2_norm_error = diff_norm / target_norm

    # 调试打印（只打印前 3 次）
    if not hasattr(compute_error, '_call_count'):
        compute_error._call_count = 0
    compute_error._call_count += 1

    if compute_error._call_count <= 3:
        print(f"[compute_error #{compute_error._call_count}] "
              f"pred: shape={pred.shape}, range=[{pred.min():.6f}, {pred.max():.6f}], norm={pred_norm:.6f} | "
              f"target: shape={target.shape}, range=[{target.min():.6f}, {target.max():.6f}], norm={target_norm:.6f} | "
              f"error={l2_norm_error:.6f}")

    # MAE / RMSE
    mae = np.mean(np.abs(diff))
    rmse = np.sqrt(np.mean(diff ** 2))

    metrics: Dict[str, float] = {
        "l2_norm_error": float(l2_norm_error),
        "mae": float(mae),
        "rmse": float(rmse),
    }

    # 分通道误差与相关系数（最多记录 x, y, z 三个通道）
    C = pred.shape[0]
    channel_names = ["x", "y", "z"]
    for c in range(min(C, len(channel_names))):
        name = channel_names[c]
        pred_c = pred[c].reshape(-1)
        tgt_c = target[c].reshape(-1)

        l2_c = np.linalg.norm(pred_c - tgt_c) / (np.linalg.norm(tgt_c) + 1e-8)
        # 当方差过小时相关系数可能为 NaN，此时置为 0
        if np.std(pred_c) < 1e-8 or np.std(tgt_c) < 1e-8:
            corr_c = 0.0
        else:
            corr_c = float(np.corrcoef(pred_c, tgt_c)[0, 1])

        metrics[f"l2_error_{name}"] = float(l2_c)
        metrics[f"corr_{name}"] = corr_c

    return metrics


def visualize_result(
    result: PipelineResult,
    output_dir: Path,
    show_ga: bool = True,
):
    """
    可视化 Pipeline 结果

    Args:
        result: Pipeline 结果
        output_dir: 输出目录
        show_ga: 是否显示 GA 结果
    """
    # 根据通道数区分 XY 模式与 Z-only 模式
    C = int(result.target_disp.shape[0])

    # ---------------- Z-only 模式 (例如共回转 z 位移) ----------------
    if C == 1:
        has_gt = result.ground_truth_material is not None
        has_ga = show_ga and result.ga_material is not None

        z_target = result.target_disp[0]
        z_final = result.final_pred_disp[0]

        # 绝对位移表面：z_abs = z_rigid + z_corot
        z_rigid = getattr(result, "z_rigid", None)
        z_abs_target = getattr(result, "z_abs_target", None)
        if z_abs_target is None:
            if z_rigid is not None:
                z_abs_target = z_rigid + z_target
            else:
                z_abs_target = z_target
        if z_rigid is not None:
            z_abs_final = z_rigid + z_final
        else:
            z_abs_final = z_final

        # 计算 corot 和 abs 误差（使用与 compute_error 一致的方式）
        corot_error = result.final_error
        abs_error = None
        rigid_benefit = None
        if z_rigid is not None and z_abs_target is not None:
            # 使用 L2 范数比（与 compute_error 一致）
            abs_diff_norm = np.linalg.norm((z_abs_final - z_abs_target).flatten())
            abs_target_norm = np.linalg.norm(z_abs_target.flatten())
            if abs_target_norm > 1e-8:
                abs_error = abs_diff_norm / abs_target_norm
            # 刚体位移带来的提升：corot_error vs abs_error
            if abs_error is not None and corot_error > 1e-8:
                rigid_benefit = (corot_error - abs_error) / corot_error * 100  # 百分比

        output_dir.mkdir(parents=True, exist_ok=True)
        from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
        H, W = z_target.shape
        X, Y = np.meshgrid(np.arange(W), np.arange(H))
        abs_err_str = f"{abs_error:.2%}" if abs_error is not None else "N/A"

        # ========== 图1: Corot Z 对比 ==========
        fig1, axes1 = plt.subplots(1, 3, figsize=(15, 4))

        im = axes1[0].imshow(z_target, cmap="RdBu_r", aspect="equal")
        axes1[0].set_title("Target z_corot")
        plt.colorbar(im, ax=axes1[0], fraction=0.046)

        im = axes1[1].imshow(z_final, cmap="RdBu_r", aspect="equal")
        axes1[1].set_title(f"Final Pred z_corot (err={corot_error:.2%})")
        plt.colorbar(im, ax=axes1[1], fraction=0.046)

        im = axes1[2].imshow(z_final - z_target, cmap="RdBu_r", aspect="equal")
        axes1[2].set_title("Corot Error (final - target)")
        plt.colorbar(im, ax=axes1[2], fraction=0.046)

        fig1.suptitle(f"Corot Z Comparison | Error: {corot_error:.2%}", fontsize=14)
        fig1.tight_layout()
        fig1.savefig(output_dir / "1_corot_z.png", dpi=150, bbox_inches="tight")
        plt.close(fig1)

        # ========== 图2: Abs Z 对比 ==========
        fig2, axes2 = plt.subplots(1, 3, figsize=(15, 4))

        im = axes2[0].imshow(z_abs_target, cmap="viridis", aspect="equal")
        axes2[0].set_title("Target z_abs")
        plt.colorbar(im, ax=axes2[0], fraction=0.046)

        im = axes2[1].imshow(z_abs_final, cmap="viridis", aspect="equal")
        axes2[1].set_title(f"Final Pred z_abs (err={abs_err_str})")
        plt.colorbar(im, ax=axes2[1], fraction=0.046)

        im = axes2[2].imshow(z_abs_final - z_abs_target, cmap="RdBu_r", aspect="equal")
        axes2[2].set_title("Abs Error (final - target)")
        plt.colorbar(im, ax=axes2[2], fraction=0.046)

        abs_title = f"Abs Z Comparison | Error: {abs_err_str}"
        fig2.suptitle(abs_title, fontsize=14)
        fig2.tight_layout()
        fig2.savefig(output_dir / "2_abs_z.png", dpi=150, bbox_inches="tight")
        plt.close(fig2)

        # ========== 图3: 3D 表面对比 ==========
        fig3 = plt.figure(figsize=(12, 5))

        ax3d1 = fig3.add_subplot(1, 2, 1, projection="3d")
        surf1 = ax3d1.plot_surface(X, Y, z_abs_target, cmap="viridis", alpha=0.9)
        ax3d1.set_title("Target z_abs (3D)")
        ax3d1.set_xlabel("X")
        ax3d1.set_ylabel("Y")
        ax3d1.set_zlabel("Z")
        fig3.colorbar(surf1, ax=ax3d1, shrink=0.5, aspect=10)

        ax3d2 = fig3.add_subplot(1, 2, 2, projection="3d")
        surf2 = ax3d2.plot_surface(X, Y, z_abs_final, cmap="Reds", alpha=0.9)
        ax3d2.set_title(f"Final Pred z_abs (3D) | err={abs_err_str}")
        ax3d2.set_xlabel("X")
        ax3d2.set_ylabel("Y")
        ax3d2.set_zlabel("Z")
        fig3.colorbar(surf2, ax=ax3d2, shrink=0.5, aspect=10)

        fig3.suptitle("3D Surface Comparison", fontsize=14)
        fig3.tight_layout()
        fig3.savefig(output_dir / "3_surface_3d.png", dpi=150, bbox_inches="tight")
        plt.close(fig3)

        # ========== 图4: 刚体位移场（如果有）==========
        if z_rigid is not None:
            fig4, axes4 = plt.subplots(1, 3, figsize=(15, 4))

            im = axes4[0].imshow(z_rigid, cmap="coolwarm", aspect="equal")
            axes4[0].set_title("Rigid Z (z_abs - z_corot)")
            plt.colorbar(im, ax=axes4[0], fraction=0.046)

            im = axes4[1].imshow(z_target, cmap="RdBu_r", aspect="equal")
            axes4[1].set_title("Corot Z (deformation only)")
            plt.colorbar(im, ax=axes4[1], fraction=0.046)

            im = axes4[2].imshow(z_abs_target, cmap="viridis", aspect="equal")
            axes4[2].set_title("Abs Z = Rigid + Corot")
            plt.colorbar(im, ax=axes4[2], fraction=0.046)

            benefit_str = f"+{rigid_benefit:.1f}%" if rigid_benefit and rigid_benefit > 0 else f"{rigid_benefit:.1f}%" if rigid_benefit else "N/A"
            fig4.suptitle(f"Rigid Body Decomposition | Rigid Benefit: {benefit_str}", fontsize=14)
            fig4.tight_layout()
            fig4.savefig(output_dir / "4_rigid_decomposition.png", dpi=150, bbox_inches="tight")
            plt.close(fig4)

        # ========== 图5: 材料对比（如果有 GT）==========
        if has_gt:
            fig5, axes5 = plt.subplots(1, 4, figsize=(16, 4))

            axes5[0].imshow(result.ground_truth_material[0], cmap="Blues", vmin=0, vmax=1)
            axes5[0].set_title("GT Layer 0")

            axes5[1].imshow(result.ground_truth_material[1] / 2, cmap="Reds", vmin=0, vmax=1)
            axes5[1].set_title("GT Layer 1")

            axes5[2].imshow(result.final_material[0], cmap="Blues", vmin=0, vmax=1)
            axes5[2].set_title("Pred Layer 0")

            mat_diff = (result.final_material != result.ground_truth_material).any(axis=0).astype(float)
            final_acc = np.mean(result.final_material == result.ground_truth_material)
            im = axes5[3].imshow(mat_diff, cmap="Reds", vmin=0, vmax=1)
            axes5[3].set_title(f"Material Diff (acc={final_acc:.1%})")
            plt.colorbar(im, ax=axes5[3], fraction=0.046)

            fig5.suptitle(f"Material Comparison | Accuracy: {final_acc:.1%}", fontsize=14)
            fig5.tight_layout()
            fig5.savefig(output_dir / "5_material.png", dpi=150, bbox_inches="tight")
            plt.close(fig5)

        # ========== 图6: GA 结果（如果有）==========
        if has_ga and result.ga_pred_disp is not None:
            fig6, axes6 = plt.subplots(1, 3, figsize=(15, 4))

            im = axes6[0].imshow(z_target, cmap="RdBu_r", aspect="equal")
            axes6[0].set_title("Target z_corot")
            plt.colorbar(im, ax=axes6[0], fraction=0.046)

            im = axes6[1].imshow(result.ga_pred_disp[0], cmap="RdBu_r", aspect="equal")
            axes6[1].set_title(f"GA Pred z_corot (err={result.ga_error:.2%})")
            plt.colorbar(im, ax=axes6[1], fraction=0.046)

            im = axes6[2].imshow(result.ga_pred_disp[0] - z_target, cmap="RdBu_r", aspect="equal")
            axes6[2].set_title("GA Error (pred - target)")
            plt.colorbar(im, ax=axes6[2], fraction=0.046)

            fig6.suptitle(f"GA Optimization Result | Error: {result.ga_error:.2%}", fontsize=14)
            fig6.tight_layout()
            fig6.savefig(output_dir / "6_ga_result.png", dpi=150, bbox_inches="tight")
            plt.close(fig6)

        # 打印误差分析
        print(f"可视化已保存到: {output_dir}")
        print(f"  1_corot_z.png - Corot Z 对比")
        print(f"  2_abs_z.png - Abs Z 对比")
        print(f"  3_surface_3d.png - 3D 表面对比")
        if z_rigid is not None:
            print(f"  4_rigid_decomposition.png - 刚体位移分解")
        if has_gt:
            print(f"  5_material.png - 材料对比")
        if has_ga and result.ga_pred_disp is not None:
            print(f"  6_ga_result.png - GA 优化结果")
        print()
        print(f"误差分析:")
        print(f"  Corot Error: {corot_error:.4f} ({corot_error:.2%})")
        if abs_error is not None:
            print(f"  Abs Error:   {abs_error:.4f} ({abs_error:.2%})")
        if rigid_benefit is not None:
            if rigid_benefit > 0:
                print(f"  Rigid Benefit: +{rigid_benefit:.1f}% (刚体位移使 abs 误差更低)")
            else:
                print(f"  Rigid Benefit: {rigid_benefit:.1f}% (刚体位移使 abs 误差更高)")
        return

    # ---------------- 以下为原 XY 模式可视化 ----------------

    has_gt = result.ground_truth_material is not None
    has_ga = show_ga and result.ga_material is not None

    # 动态计算布局
    # Row 1: 目标位移 + 真实材料（如果有）
    # Row 2: 逆向材料 + 前向预测
    # Row 3 (可选): GA 材料 + GA预测
    # Row N: 误差图 + 收敛曲线
    n_rows = 3
    if has_ga:
        n_rows += 1
    n_cols = 4

    fig = plt.figure(figsize=(16, 4 * n_rows))

    # ========== Row 1: 目标位移 + 真实材料 ==========
    ax = fig.add_subplot(n_rows, n_cols, 1)
    im = ax.imshow(result.target_disp[0], cmap='RdBu_r', aspect='equal')
    ax.set_title('Target Disp X')
    plt.colorbar(im, ax=ax, fraction=0.046)

    ax = fig.add_subplot(n_rows, n_cols, 2)
    im = ax.imshow(result.target_disp[1], cmap='RdBu_r', aspect='equal')
    ax.set_title('Target Disp Y')
    plt.colorbar(im, ax=ax, fraction=0.046)

    # 真实材料（如果有）
    if has_gt:
        ax = fig.add_subplot(n_rows, n_cols, 3)
        ax.imshow(result.ground_truth_material[0], cmap='Blues', vmin=0, vmax=1)
        ax.set_title('Ground Truth L0', fontweight='bold', color='green')

        ax = fig.add_subplot(n_rows, n_cols, 4)
        ax.imshow(result.ground_truth_material[1] / 2, cmap='Reds', vmin=0, vmax=1)
        ax.set_title('Ground Truth L1', fontweight='bold', color='green')
    else:
        # 显示位移幅值
        ax = fig.add_subplot(n_rows, n_cols, 3)
        magnitude = np.sqrt(result.target_disp[0]**2 + result.target_disp[1]**2)
        im = ax.imshow(magnitude, cmap='viridis', aspect='equal')
        ax.set_title('Target |Disp|')
        plt.colorbar(im, ax=ax, fraction=0.046)

    # ========== Row 2: 逆向材料 + 前向预测 ==========
    # 计算材料准确率（如果有真实材料）
    inv_acc_str = ""
    if has_gt:
        inv_acc = np.mean(result.inverse_material == result.ground_truth_material)
        inv_acc_str = f" (acc={inv_acc:.1%})"

    ax = fig.add_subplot(n_rows, n_cols, 5)
    ax.imshow(result.inverse_material[0], cmap='Blues', vmin=0, vmax=1)
    ax.set_title(f'Inverse Mat L0{inv_acc_str}')

    ax = fig.add_subplot(n_rows, n_cols, 6)
    ax.imshow(result.inverse_material[1] / 2, cmap='Reds', vmin=0, vmax=1)
    ax.set_title('Inverse Mat L1')

    ax = fig.add_subplot(n_rows, n_cols, 7)
    im = ax.imshow(result.inverse_pred_disp[0], cmap='RdBu_r', aspect='equal')
    ax.set_title(f'Inverse Pred X (err={result.inverse_error:.2%})')
    plt.colorbar(im, ax=ax, fraction=0.046)

    ax = fig.add_subplot(n_rows, n_cols, 8)
    im = ax.imshow(result.inverse_pred_disp[1], cmap='RdBu_r', aspect='equal')
    ax.set_title('Inverse Pred Y')
    plt.colorbar(im, ax=ax, fraction=0.046)

    # ========== Row 3 (可选): GA 优化结果 ==========
    if has_ga:
        ga_acc_str = ""
        if has_gt:
            ga_acc = np.mean(result.ga_material == result.ground_truth_material)
            ga_acc_str = f" (acc={ga_acc:.1%})"

        ax = fig.add_subplot(n_rows, n_cols, 9)
        ax.imshow(result.ga_material[0], cmap='Blues', vmin=0, vmax=1)
        ax.set_title(f'GA Mat L0{ga_acc_str}')

        ax = fig.add_subplot(n_rows, n_cols, 10)
        ax.imshow(result.ga_material[1] / 2, cmap='Reds', vmin=0, vmax=1)
        ax.set_title('GA Mat L1')

        ax = fig.add_subplot(n_rows, n_cols, 11)
        im = ax.imshow(result.ga_pred_disp[0], cmap='RdBu_r', aspect='equal')
        ax.set_title(f'GA Pred X (err={result.ga_error:.2%})')
        plt.colorbar(im, ax=ax, fraction=0.046)

        ax = fig.add_subplot(n_rows, n_cols, 12)
        im = ax.imshow(result.ga_pred_disp[1], cmap='RdBu_r', aspect='equal')
        ax.set_title('GA Pred Y')
        plt.colorbar(im, ax=ax, fraction=0.046)

    # ========== 最后一行: 误差图 + 收敛曲线 ==========
    row_idx = n_rows
    ax = fig.add_subplot(n_rows, n_cols, (row_idx-1)*n_cols + 1)
    diff = result.final_pred_disp - result.target_disp
    im = ax.imshow(diff[0], cmap='RdBu_r', aspect='equal')
    ax.set_title('Error X')
    plt.colorbar(im, ax=ax, fraction=0.046)

    ax = fig.add_subplot(n_rows, n_cols, (row_idx-1)*n_cols + 2)
    im = ax.imshow(diff[1], cmap='RdBu_r', aspect='equal')
    ax.set_title('Error Y')
    plt.colorbar(im, ax=ax, fraction=0.046)

    # GA 收敛曲线（如果有）
    if result.ga_history is not None:
        ax = fig.add_subplot(n_rows, n_cols, (row_idx-1)*n_cols + 3)
        ax.plot(result.ga_history['best_error'], 'b-', label='Best Error')
        ax.set_xlabel('Generation')
        ax.set_ylabel('Error')
        ax.set_title('GA Convergence')
        ax.legend()
        ax.grid(True, alpha=0.3)

    # 材料差异图（如果有真实材料）
    if has_gt:
        ax = fig.add_subplot(n_rows, n_cols, (row_idx-1)*n_cols + 4)
        mat_diff = (result.final_material != result.ground_truth_material).any(axis=0).astype(float)
        final_acc = np.mean(result.final_material == result.ground_truth_material)
        ax.imshow(mat_diff, cmap='Reds', vmin=0, vmax=1)
        ax.set_title(f'Material Diff (acc={final_acc:.1%})')

    plt.suptitle(f'Pipeline Result (Final Error: {result.final_error:.2%})', fontsize=14)
    plt.tight_layout()

    # 保存
    output_dir.mkdir(parents=True, exist_ok=True)
    save_path = output_dir / 'pipeline_result.png'
    plt.savefig(save_path, dpi=150, bbox_inches='tight')
    plt.close(fig)

    print(f"可视化已保存: {save_path}")


def run_inverse_demo(
    target_disp: np.ndarray,
    forward_model: ForwardModelWrapper,
    inverse_model,  # InverseModelWrapper16x16 或 InverseEnsembleWrapper
    config: PipelineConfig,
    ground_truth: Optional[np.ndarray] = None,
    design_packet: Optional[Dict[str, np.ndarray]] = None,
    z_rigid: Optional[np.ndarray] = None,
    target_abs_disp: Optional[np.ndarray] = None,
) -> PipelineResult:
    """
    运行逆向设计闭环 Demo

    Args:
        target_disp: (C, 16, 16) 目标位移
        forward_model: 前向模型封装
        inverse_model: 逆向模型封装 (单模型或 Ensemble)
        config: Pipeline 配置
        ground_truth: (2, 15, 15) 真实材料分布（可选，用于对比可视化）
        design_packet: 概率设计包（可选，来自 Ensemble.sample_packet）

    Returns:
        PipelineResult: Pipeline 结果
    """
    print("=" * 70)
    print("逆向设计闭环 Demo")
    print("=" * 70)

    # 1. 逆向推理
    print("\n[1/3] 逆向推理...")
    if design_packet is not None:
        # Ensemble 模式：直接用 anchor 作为逆向材料（更稳定，与 GA trust center 一致）
        inverse_material = design_packet["anchor"].astype(np.float32)
        print("  使用 design_packet anchor 作为逆向材料")
    else:
        # 单模型 / 旧路径
        inverse_material = inverse_model.infer(target_disp)

    inverse_pred_disp = forward_model.predict(inverse_material)

    # 一律在 corot_z 空间计算误差
    inverse_errors = compute_error(inverse_pred_disp, target_disp)
    inverse_error = inverse_errors['l2_norm_error']

    print(f"  逆向材料形状: {inverse_material.shape}")
    print(f"  逆向+前向 误差: {inverse_error:.4f} ({inverse_error:.2%})")

    # 初始化结果
    result = PipelineResult(
        target_disp=target_disp,
        inverse_material=inverse_material,
        inverse_pred_disp=inverse_pred_disp,
        inverse_error=inverse_error,
        final_material=inverse_material,
        final_pred_disp=inverse_pred_disp,
        final_error=inverse_error,
        ground_truth_material=ground_truth,
        z_rigid=z_rigid,
        z_abs_target=target_abs_disp,
    )

    # 当前最佳材料（用于后续步骤）
    current_material = inverse_material
    current_pred_disp = inverse_pred_disp
    current_error = inverse_error

    # 1.5. 梯度细化（可选，在inverse之后、GA之前）
    if config.use_grad_refine:
        print("\n[1.5/3] 梯度细化...")

        grad_mat, grad_disp, grad_err = refine_with_grad(
            forward_model=forward_model,
            target_disp=target_disp,
            init_material=inverse_material,
            n_steps=config.grad_steps,
            lr=config.grad_lr,
            lambda_trust=config.grad_lambda_trust,
            lambda_tv=config.grad_lambda_tv,
            verbose=True,
        )

        # grad_err 已经是 corot_z 空间的误差
        print(f"  梯度优化误差: {grad_err:.4f} ({grad_err:.2%})")
        print(f"  改进: {inverse_error:.4f} -> {grad_err:.4f} ({(1-grad_err/inverse_error)*100:.1f}%)")

        result.grad_material = grad_mat
        result.grad_pred_disp = grad_disp
        result.grad_error = grad_err

        # 更新当前最佳（用于后续GA）
        if grad_err < current_error:
            current_material = grad_mat
            current_pred_disp = grad_disp
            current_error = grad_err
            result.final_material = grad_mat
            result.final_pred_disp = grad_disp
            result.final_error = grad_err

    # 2. GA 优化（可选）
    if config.use_ga:
        print("\n[2/3] GA 优化...")

        ga_config = GAConfig(
            population_size=config.ga_population_size,
            n_generations=config.ga_n_generations,
            mutation_rate=config.ga_mutation_rate,
            target_error=config.ga_target_error,
            lambda_trust=config.ga_lambda_trust,
            lambda_tv=config.ga_lambda_tv,
            # 空间权重
            use_spatial_weight=config.ga_use_spatial_weight,
            fixed_corner=config.ga_fixed_corner,
            spatial_weight_decay=config.ga_spatial_weight_decay,
            spatial_weight_mode=config.ga_spatial_weight_mode,
            verbose=True,
        )

        optimizer = GeneticOptimizer(
            forward_model=forward_model,
            inverse_model=inverse_model,
            config=ga_config,
        )

        # 使用 design_packet 初始化（如果提供）
        ga_result = optimizer.optimize(target_disp, design_packet=design_packet)

        # 前向验证
        ga_pred_disp = forward_model.predict(ga_result.best_material)

        # 一律在 corot_z 空间计算误差
        ga_errors = compute_error(ga_pred_disp, target_disp)
        ga_error = ga_errors['l2_norm_error']

        print(f"  GA 最佳材料: {ga_result.best_material.shape}")
        print(f"  GA+前向 误差: {ga_error:.4f} ({ga_error:.2%})")
        print(f"  改进: {current_error:.4f} -> {ga_error:.4f} ({(1-ga_error/current_error)*100:.1f}%)")

        result.ga_material = ga_result.best_material
        result.ga_pred_disp = ga_pred_disp
        result.ga_error = ga_error
        result.ga_generations = ga_result.generations
        result.ga_history = ga_result.history

        # 更新最终结果
        if ga_error < current_error:
            result.final_material = ga_result.best_material
            result.final_pred_disp = ga_pred_disp
            result.final_error = ga_error
    else:
        print("\n[2/3] 跳过 GA 优化")

    # 3. 结果汇总
    print("\n[3/3] 结果汇总")
    print(f"  最终误差 (corot_z): {result.final_error:.4f} ({result.final_error:.2%})")

    # Z-only 模式：在 abs_z 上验证，只有改进时才保留梯度/GA 结果
    if result.z_rigid is not None and result.z_abs_target is not None and result.final_pred_disp.shape[0] == 1:
        # 计算逆向的 abs_z 误差（基准）
        inverse_abs_pred = result.inverse_pred_disp[0] + result.z_rigid
        inverse_abs_errors = compute_error(inverse_abs_pred[None, ...], result.z_abs_target[None, ...])
        inverse_abs_error = inverse_abs_errors['l2_norm_error']

        # 计算最终的 abs_z 误差
        final_abs_pred = result.final_pred_disp[0] + result.z_rigid
        final_abs_errors = compute_error(final_abs_pred[None, ...], result.z_abs_target[None, ...])
        final_abs_error = final_abs_errors['l2_norm_error']

        print(f"  最终误差 (abs_z):   {final_abs_error:.4f} ({final_abs_error:.2%})")
        print(f"  逆向误差 (abs_z):   {inverse_abs_error:.4f} ({inverse_abs_error:.2%})")

        # Z-only 保护：如果最终误差比逆向更差，回退到逆向结果
        if final_abs_error > inverse_abs_error:
            print(f"  [Z-only 保护] abs_z 误差恶化，回退到逆向结果")
            result.final_material = result.inverse_material
            result.final_pred_disp = result.inverse_pred_disp
            result.final_error = result.inverse_error
            print(f"  最终误差 (corot_z): {result.final_error:.4f} ({result.final_error:.2%}) [已回退]")
        else:
            print(f"  [Z-only 验证] abs_z 误差改进 ✓")

    # 可视化
    if config.visualize:
        output_dir = Path(config.output_dir)
        visualize_result(result, output_dir, show_ga=config.use_ga)

    # 保存结果
    if config.save_results:
        output_dir = Path(config.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        # 保存数值结果
        np.savez(
            output_dir / 'pipeline_result.npz',
            target_disp=result.target_disp,
            inverse_material=result.inverse_material,
            inverse_pred_disp=result.inverse_pred_disp,
            final_material=result.final_material,
            final_pred_disp=result.final_pred_disp,
            ga_material=result.ga_material if result.ga_material is not None else np.array([]),
            ga_pred_disp=result.ga_pred_disp if result.ga_pred_disp is not None else np.array([]),
        )

        # 保存指标
        metrics = {
            'inverse_error': result.inverse_error,
            'ga_error': result.ga_error,
            'final_error': result.final_error,
            'ga_generations': result.ga_generations,
            'timestamp': datetime.now().isoformat(),
        }
        with open(output_dir / 'metrics.json', 'w') as f:
            json.dump(metrics, f, indent=2)

        print(f"  结果已保存: {output_dir}")

    return result


# ============================================================
# 主函数
# ============================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="逆向设计闭环 Demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # 输入
    parser.add_argument('--target_disp_path', type=str, required=True,
                        help='目标位移文件路径 (.npy 或 .npz)')

    # 模型
    parser.add_argument('--forward_ckpt', type=str, required=True,
                        help='前向模型 checkpoint 路径')
    parser.add_argument('--forward_config', type=str, default=None,
                        help='前向模型配置文件')
    parser.add_argument('--inverse_ckpt', type=str, required=True,
                        help='逆向模型 checkpoint 路径')
    parser.add_argument('--inverse_config', type=str, default=None,
                        help='逆向模型配置文件')

    # GA 优化
    parser.add_argument('--use_ga', action='store_true',
                        help='启用 GA 优化')
    parser.add_argument('--ga_population', type=int, default=30,
                        help='GA 种群大小')
    parser.add_argument('--ga_generations', type=int, default=50,
                        help='GA 最大代数')
    parser.add_argument('--ga_mutation', type=float, default=0.02,
                        help='GA 变异率')
    parser.add_argument('--ga_target_error', type=float, default=0.05,
                        help='GA 目标误差')

    # 输出
    parser.add_argument('--output_dir', type=str, default='output/pipeline_demo',
                        help='输出目录')
    parser.add_argument('--no_visualize', action='store_true',
                        help='禁用可视化')

    return parser.parse_args()


def main():
    args = parse_args()

    # 加载目标位移
    target_path = Path(args.target_disp_path)
    if target_path.suffix == '.npy':
        target_disp = np.load(target_path)
    elif target_path.suffix == '.npz':
        data = np.load(target_path)
        # 尝试不同的键名
        if 'disp' in data:
            target_disp = data['disp']
        elif 'target_disp' in data:
            target_disp = data['target_disp']
        else:
            # 使用第一个数组
            target_disp = data[list(data.keys())[0]]
    else:
        raise ValueError(f"不支持的文件格式: {target_path.suffix}")

    # 确保形状正确
    if target_disp.shape != (2, 16, 16):
        raise ValueError(f"目标位移形状错误: {target_disp.shape}，期望 (2, 16, 16)")

    print(f"目标位移已加载: {target_path}")
    print(f"  形状: {target_disp.shape}")
    print(f"  范围: [{target_disp.min():.4f}, {target_disp.max():.4f}]")

    # 初始化模型
    forward_model = ForwardModelWrapper(
        checkpoint_path=args.forward_ckpt,
        config_path=args.forward_config,
    )

    inverse_model = InverseModelWrapper16x16(
        checkpoint_path=args.inverse_ckpt,
        config_path=args.inverse_config,
    )

    # 配置
    config = PipelineConfig(
        forward_ckpt=args.forward_ckpt,
        inverse_ckpt=args.inverse_ckpt,
        use_ga=args.use_ga,
        ga_population_size=args.ga_population,
        ga_n_generations=args.ga_generations,
        ga_mutation_rate=args.ga_mutation,
        ga_target_error=args.ga_target_error,
        output_dir=args.output_dir,
        visualize=not args.no_visualize,
    )

    # 运行
    result = run_inverse_demo(target_disp, forward_model, inverse_model, config)

    print("\n" + "=" * 70)
    print("Demo 完成!")
    print("=" * 70)


if __name__ == '__main__':
    main()
