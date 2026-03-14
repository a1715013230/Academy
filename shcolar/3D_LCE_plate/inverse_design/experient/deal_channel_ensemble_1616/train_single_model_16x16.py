#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
逆向设计单模型训练脚本 (16×16 版本)

训练双通道时间序列条件扩散模型：
- 输入: 16×16 位移场（时序）
- 输出: 15×15×2 材料分布（双层）

特性：
- wandb 集成（可选）
- 可视化采样结果
- 分组配置（DATA / MODEL / TRAINING / WANDB）
- CLI 参数覆盖（便于 sweeps）

使用方法:
    # 基本训练
    python train_single_model_16x16.py --model_id 0 --seed 42

    # 启用 wandb
    python train_single_model_16x16.py --model_id 0 --seed 42 --use_wandb

    # wandb sweep
    wandb sweep wandb_sweep_config_inverse.yaml
    wandb agent <sweep_id>
"""

import os
import sys
import json
import argparse
import random
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, Tuple, List

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, random_split

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

# 添加项目路径
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent.parent
sys.path.insert(0, str(project_root))

# 导入模块
from data_loader_temporal_16x16 import LceDatasetTemporal16x16
from single_layer_diffusion_temporal_dual_channel import build_temporal_model


# ============================================================
# 分组配置
# ============================================================

DATA_CONFIG = {
    'data_path': r"E:\data\inverse_design\lce_plate_15x15_16x16_tempall_abs&corot_chunks\dataset_manifest.json",
    'design_height': 15,
    'design_width': 15,
    'shape_height': 16,
    'shape_width': 16,
    'frame_indices': [0],
    'n_frames': 1,
    # 位移键配置：指定要从 NPZ 中读取的位移字段
    # 例如：['disp_abs_x', 'disp_abs_y'] 或 ['disp_corot_z_16x16']
    # None 表示自动检测
    'displacement_keys': None,
    # channels_per_frame: 自动从 displacement_keys 推断，无需手动设置
    'max_samples': None,
}

MODEL_CONFIG = {
    'base_channels': 64,
    'dropout': 0.1,
    'timesteps': 1000,
    'threshold': 0.5,
    'loss_type': 'bce',
}

TRAINING_CONFIG = {
    'batch_size': 32,
    'learning_rate': 1e-4,
    'weight_decay': 1e-5,
    'num_epochs': 200,
    'val_ratio': 0.1,
    'val_every': 1,
    'sample_steps': 50,
    'enable_augmentation': False,
    'augment_prob': 0.5,
    'save_best': True,
    'save_every': 50,
    'visualize_every': 20,
    'num_visualize': 4,
    # 早停配置
    'early_stopping': True,         # 是否启用早停
    'early_stopping_patience': 2,  # val_loss 多少轮不改善就停止
    'early_stopping_min_delta': 0.0001,  # 最小改善阈值（小于这个值不算改善）
}

WANDB_CONFIG = {
    'use_wandb': True,
    'project': 'lce-inverse-train',
    'entity': None,
    'run_name': None,  # 自动生成
}

PATHS_CONFIG = {
    'output_dir': r"E:\results\inverse_design\16x16",
    'wandb_dir': r"E:\results\inverse_design\wandb",
}


# ============================================================
# 工具函数
# ============================================================

def set_seed(seed: int):
    """设置全局随机种子"""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False


def generate_run_name(config: Dict, model_id: int, seed: int) -> str:
    """生成可读的 run 名称"""
    n_samples = config.get('max_samples', 'all')
    bs = config.get('batch_size', 32)
    lr = config.get('learning_rate', 1e-4)
    base_ch = config.get('base_channels', 64)
    timesteps = config.get('timesteps', 1000)
    loss = config.get('loss_type', 'bce')
    date = datetime.now().strftime('%m%d')

    return f"{n_samples}-inv16-{loss}-c{base_ch}-t{timesteps}-bs{bs}-lr{lr:.0e}-s{seed}-m{model_id}-{date}"


def compute_metrics(pred: torch.Tensor, target: torch.Tensor,
                    threshold: float = 0.5) -> Dict[str, float]:
    """计算评估指标"""
    pred_binary = (pred >= threshold).float()
    target_binary = (target >= threshold).float()

    acc = (pred_binary == target_binary).float().mean().item()
    intersection = (pred_binary * target_binary).sum().item()
    union = ((pred_binary + target_binary) > 0).float().sum().item()
    iou = intersection / (union + 1e-8)

    metrics = {'accuracy': acc, 'iou': iou}

    if pred.shape[1] >= 2:
        for i in range(2):
            pred_i = pred_binary[:, i:i+1]
            target_i = target_binary[:, i:i+1]
            acc_i = (pred_i == target_i).float().mean().item()
            inter_i = (pred_i * target_i).sum().item()
            union_i = ((pred_i + target_i) > 0).float().sum().item()
            iou_i = inter_i / (union_i + 1e-8)
            metrics[f'accuracy_layer{i}'] = acc_i
            metrics[f'iou_layer{i}'] = iou_i

    return metrics


# ============================================================
# 可视化
# ============================================================

def visualize_samples(
    model: nn.Module,
    val_loader: DataLoader,
    device: torch.device,
    output_dir: Path,
    epoch: int,
    config: Dict,
    num_samples: int = 4,
):
    """可视化采样结果"""
    model.eval()

    try:
        batch = next(iter(val_loader))
    except StopIteration:
        return None

    design = batch['design'][:num_samples].to(device)
    shape = batch['shape'][:num_samples].to(device)
    B = min(num_samples, design.shape[0])

    H_d, W_d = config.get('design_height', 15), config.get('design_width', 15)
    threshold = config.get('threshold', 0.5)

    with torch.no_grad():
        cond = model.flatten_temporal_channels(shape)
        pred = model.sample(cond, num_steps=config.get('sample_steps', 50),
                            threshold=threshold, device=device)
        pred_design = F.adaptive_avg_pool2d(pred, (H_d, W_d))
        pred_design = (pred_design >= threshold).float()

    # 处理 Layer1 编码
    target = design.clone()
    target[:, 1:2] = torch.where(target[:, 1:2] == 2.0,
                                  torch.ones_like(target[:, 1:2]), target[:, 1:2])

    # 绘图
    fig, axes = plt.subplots(4, B, figsize=(3*B, 10))
    if B == 1:
        axes = axes.reshape(-1, 1)

    for i in range(B):
        # 条件位移场可视化（兼容 C=1 的 z-only）
        disp = shape[i, :, 0].cpu().numpy()  # (C, H, W)
        if disp.shape[0] >= 2:
            vis_map = np.sqrt(disp[0]**2 + disp[1]**2)
            vis_title = f'Disp Magnitude {i}'
        else:
            vis_map = disp[0]
            vis_title = f'Disp Channel0 {i}'
        im = axes[0, i].imshow(vis_map, cmap='viridis', aspect='equal')
        axes[0, i].set_title(vis_title)
        axes[0, i].axis('off')
        plt.colorbar(im, ax=axes[0, i], fraction=0.046)

        # Target Layer 0
        axes[1, i].imshow(target[i, 0].cpu().numpy(), cmap='Blues', vmin=0, vmax=1)
        axes[1, i].set_title(f'Target L0')
        axes[1, i].axis('off')

        # Pred Layer 0
        acc0 = (pred_design[i, 0].cpu() == target[i, 0].cpu()).float().mean()
        axes[2, i].imshow(pred_design[i, 0].cpu().numpy(), cmap='Blues', vmin=0, vmax=1)
        axes[2, i].set_title(f'Pred L0 (acc={acc0:.2%})')
        axes[2, i].axis('off')

        # Target vs Pred Layer 1 (拼接)
        ax = axes[3, i]
        combined = np.zeros((H_d, W_d*2))
        combined[:, :W_d] = target[i, 1].cpu().numpy()
        combined[:, W_d:] = pred_design[i, 1].cpu().numpy()
        acc1 = (pred_design[i, 1].cpu() == target[i, 1].cpu()).float().mean()
        ax.imshow(combined, cmap='Reds', vmin=0, vmax=1)
        ax.axvline(x=W_d-0.5, color='white', linewidth=1)
        ax.set_title(f'L1: Target|Pred (acc={acc1:.2%})')
        ax.axis('off')

    plt.suptitle(f'Epoch {epoch}', fontsize=14)
    plt.tight_layout()

    # 保存
    samples_dir = output_dir / 'samples'
    samples_dir.mkdir(exist_ok=True)
    save_path = samples_dir / f'epoch_{epoch:04d}.png'
    plt.savefig(save_path, dpi=120, bbox_inches='tight')
    plt.close(fig)

    return save_path


# ============================================================
# 双通道扩散模型包装器
# ============================================================

class DualChannelDiffusionModel(nn.Module):
    """双通道扩散模型：同时预测两层材料分布"""

    def __init__(self, config: Dict):
        super().__init__()
        self.config = config
        self.n_frames = config.get('n_frames', 1)
        self.channels_per_frame = config.get('channels_per_frame', 2)
        self.threshold = config.get('threshold', 0.5)

        self.model = build_temporal_model(
            loss_type=config.get('loss_type', 'bce'),
            base_channels=config.get('base_channels', 64),
            dropout=config.get('dropout', 0.1),
            timesteps=config.get('timesteps', 1000),
            threshold=self.threshold,
            n_frames=self.n_frames,
            channels_per_frame=self.channels_per_frame,
            output_channels=2,
        )

    def flatten_temporal_channels(self, shape: torch.Tensor) -> torch.Tensor:
        return self.model.flatten_temporal_channels(shape)

    def compute_loss(self, target: torch.Tensor, cond_temporal: torch.Tensor,
                     w_layer0: float = 1.0, w_layer1: float = 1.0) -> Tuple[torch.Tensor, Dict[str, float]]:
        total_loss = self.model.compute_loss(target, cond_temporal, w_layer0=w_layer0, w_layer1=w_layer1)
        return total_loss, {'loss': total_loss.item()}

    @torch.no_grad()
    def sample(self, cond_temporal: torch.Tensor, num_steps: int = 50,
               threshold: float = 0.5, device: torch.device = None) -> torch.Tensor:
        if device is None:
            device = next(self.parameters()).device
        return self.model.sample(cond_temporal, num_steps=num_steps, threshold=threshold, device=device)


# ============================================================
# 训练函数
# ============================================================

def train_single_model(config: Dict, model_id: int = 0, seed: int = 42,
                       output_dir: Optional[str] = None):
    """训练单个逆向模型"""
    training_start = datetime.now()
    set_seed(seed)

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"使用设备: {device}")

    # 输出目录
    if output_dir is None:
        output_dir = config.get('output_dir', 'output')
    output_dir = Path(output_dir) / f"model_{model_id}"
    output_dir.mkdir(parents=True, exist_ok=True)

    # wandb 初始化
    # wandb initialization
    use_wandb = config.get('use_wandb', False)
    wandb_run = None

    if use_wandb:
        try:
            import wandb
            run_name = config.get('run_name') or generate_run_name(config, model_id, seed)
            wandb_group = config.get('wandb_group')
            wandb_tags = config.get('wandb_tags')
            wandb_job_type = config.get('wandb_job_type')
            wandb_notes = config.get('wandb_notes')
            wandb_reinit = config.get('wandb_reinit', True)
            wandb_init_timeout = int(config.get('wandb_init_timeout', 180))

            wandb_config = {
                'model_id': model_id,
                'seed': seed,
                **{
                    k: v for k, v in config.items()
                    if k not in [
                        'use_wandb', 'run_name', 'entity', 'project',
                        'wandb_group', 'wandb_tags', 'wandb_job_type',
                        'wandb_notes', 'wandb_reinit', 'wandb_init_timeout'
                    ]
                }
            }

            init_kwargs = {
                'project': config.get('project', 'lce-inverse-train'),
                'entity': config.get('entity'),
                'name': run_name,
                'config': wandb_config,
                'dir': config.get('wandb_dir'),
                'settings': wandb.Settings(console='wrap', init_timeout=wandb_init_timeout),
                'reinit': wandb_reinit,
            }
            if wandb_group:
                init_kwargs['group'] = wandb_group
            if wandb_tags:
                init_kwargs['tags'] = list(wandb_tags)
            if wandb_job_type:
                init_kwargs['job_type'] = wandb_job_type
            if wandb_notes:
                init_kwargs['notes'] = wandb_notes

            wandb_run = wandb.init(**init_kwargs)
            try:
                wandb.define_metric('epoch')
                for metric_name in [
                    'train_loss', 'val_loss', 'val_accuracy', 'val_iou',
                    'learning_rate', 'epoch_time_sec'
                ]:
                    wandb.define_metric(metric_name, step_metric='epoch')
            except Exception as define_err:
                print(f"[WARN] wandb define_metric failed: {define_err}")

            print(f"wandb initialized: {run_name}")
            if wandb_group:
                print(f"  group: {wandb_group}")
        except ImportError:
            print('WARN: wandb import unavailable; skipping logging')
            use_wandb = False
        except Exception as e:
            print(f'[WARN] wandb init failed: {e}')
            use_wandb = False
            wandb_run = None

    with open(output_dir / "config.json", 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    # 打印配置
    print("=" * 70)
    print("逆向设计模型训练 (16×16 版本)")
    print("=" * 70)
    print(f"  模型 ID: {model_id}")
    print(f"  随机种子: {seed}")
    print(f"  输出目录: {output_dir}")
    print(f"  wandb: {'启用' if use_wandb else '禁用'}")

    H_d, W_d = config.get('design_height', 15), config.get('design_width', 15)
    H_s, W_s = config.get('shape_height', 16), config.get('shape_width', 16)
    print(f"\n  网格配置: 材料 {H_d}×{W_d}, 位移 {H_s}×{W_s}")

    # 数据集
    print("\n加载数据集...")
    displacement_keys = config.get('displacement_keys')
    dataset = LceDatasetTemporal16x16(
        config['data_path'],
        frame_indices=config.get('frame_indices', [0]),
        max_samples=config.get('max_samples'),
        enable_augmentation=config.get('enable_augmentation', False),
        augment_prob=config.get('augment_prob', 0.5),
        displacement_keys=displacement_keys,
    )

    # 从 dataset 获取实际的 channels_per_frame（自动推断后）
    channels_per_frame = dataset.channels_per_frame
    config['channels_per_frame'] = channels_per_frame  # 更新 config 供后续使用
    print(f"  位移通道数: {channels_per_frame}")

    # 覆盖写入配置，确保与实际模型结构一致（尤其是 z-only: channels_per_frame=1）
    with open(output_dir / "config.json", 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    val_ratio = config.get('val_ratio', 0.1)
    n_val = int(len(dataset) * val_ratio)
    n_train = len(dataset) - n_val

    train_dataset, val_dataset = random_split(
        dataset, [n_train, n_val],
        generator=torch.Generator().manual_seed(seed)
    )
    print(f"  训练集: {n_train}, 验证集: {n_val}")

    train_loader = DataLoader(train_dataset, batch_size=config.get('batch_size', 32),
                              shuffle=True, num_workers=0, pin_memory=True)
    val_loader = DataLoader(val_dataset, batch_size=config.get('batch_size', 32),
                            shuffle=False, num_workers=0, pin_memory=True)

    # 模型
    print("\n创建模型...")
    model = DualChannelDiffusionModel(config)
    model = model.to(device)
    n_params = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"  参数量: {n_params / 1e6:.2f}M")

    # 优化器
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config.get('learning_rate', 1e-4),
        weight_decay=config.get('weight_decay', 1e-5),
    )
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
        optimizer, T_max=config.get('num_epochs', 200), eta_min=1e-6
    )

    # 训练循环
    print("\n开始训练...")
    best_val_loss = float('inf')
    best_val_acc = 0.0
    best_epoch = 0
    history = {'train_loss': [], 'val_loss': [], 'val_accuracy': [], 'val_iou': [], 'lr': []}

    num_epochs = config.get('num_epochs', 200)
    val_every = config.get('val_every', 5)
    visualize_every = config.get('visualize_every', 20)
    threshold = config.get('threshold', 0.5)

    # 早停配置
    early_stopping = config.get('early_stopping', True)
    patience = config.get('early_stopping_patience', 15)
    min_delta = config.get('early_stopping_min_delta', 0.0001)  # 最小改善阈值
    no_improve_count = 0  # 连续未改善的验证轮数
    stopped_early = False
    last_val_loss = None
    last_val_accuracy = None
    last_val_iou = None

    for epoch in range(1, num_epochs + 1):
        t_epoch0 = time.perf_counter()
        # 训练
        model.train()
        if hasattr(dataset, 'train'):
            dataset.train()
        train_losses = []

        for batch in train_loader:
            design = batch['design'].to(device)
            shape = batch['shape'].to(device)
            B, C, T, H_shape, W_shape = shape.shape

            cond_temporal = model.flatten_temporal_channels(shape)
            design_upsampled = F.interpolate(design, size=(H_shape, W_shape), mode='nearest')

            target_layer0 = design_upsampled[:, 0:1]
            target_layer1 = design_upsampled[:, 1:2]
            target_layer1 = torch.where(target_layer1 == 2.0, torch.ones_like(target_layer1), target_layer1)
            target = torch.cat([target_layer0, target_layer1], dim=1)

            loss, loss_dict = model.compute_loss(target, cond_temporal)

            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_losses.append(loss_dict['loss'])

        scheduler.step()
        current_lr = optimizer.param_groups[0]['lr']
        avg_train_loss = np.mean(train_losses)
        history['train_loss'].append(avg_train_loss)
        history['lr'].append(current_lr)

        # 验证
        if epoch % val_every == 0 or epoch == num_epochs:
            model.eval()
            if hasattr(dataset, 'eval'):
                dataset.eval()
            val_losses, all_metrics = [], []

            with torch.no_grad():
                for batch in val_loader:
                    design = batch['design'].to(device)
                    shape = batch['shape'].to(device)
                    B, C, T, H_shape, W_shape = shape.shape

                    cond_temporal = model.flatten_temporal_channels(shape)
                    design_upsampled = F.interpolate(design, size=(H_shape, W_shape), mode='nearest')

                    target_layer0 = design_upsampled[:, 0:1]
                    target_layer1 = design_upsampled[:, 1:2]
                    target_layer1 = torch.where(target_layer1 == 2.0, torch.ones_like(target_layer1), target_layer1)
                    target = torch.cat([target_layer0, target_layer1], dim=1)

                    loss, loss_dict = model.compute_loss(target, cond_temporal)
                    val_losses.append(loss_dict['loss'])

                    pred = model.sample(cond_temporal, num_steps=config.get('sample_steps', 50),
                                         threshold=threshold, device=device)
                    pred_design = F.adaptive_avg_pool2d(pred, (H_d, W_d))
                    pred_design = (pred_design >= threshold).float()

                    target_design = design.clone()
                    target_design[:, 1:2] = torch.where(target_design[:, 1:2] == 2.0,
                                                        torch.ones_like(target_design[:, 1:2]), target_design[:, 1:2])
                    metrics = compute_metrics(pred_design, target_design, threshold)
                    all_metrics.append(metrics)

            avg_val_loss = np.mean(val_losses)
            avg_accuracy = np.mean([m['accuracy'] for m in all_metrics])
            avg_iou = np.mean([m['iou'] for m in all_metrics])

            history['val_loss'].append(avg_val_loss)
            history['val_accuracy'].append(avg_accuracy)
            history['val_iou'].append(avg_iou)

            last_val_loss = float(avg_val_loss)
            last_val_accuracy = float(avg_accuracy)
            last_val_iou = float(avg_iou)

            epoch_time_sec = time.perf_counter() - t_epoch0
            print(f"Epoch [{epoch:3d}/{num_epochs}] "
                  f"time: {epoch_time_sec:7.2f}s | "
                  f"Train: {avg_train_loss:.4f} | Val: {avg_val_loss:.4f} | "
                  f"Acc: {avg_accuracy:.4f} | IoU: {avg_iou:.4f}")

            # wandb log
            if use_wandb and wandb_run:
                import wandb
                wandb.log({
                    'train_loss': avg_train_loss,
                    'val_loss': avg_val_loss,
                    'val_accuracy': avg_accuracy,
                    'val_iou': avg_iou,
                    'learning_rate': current_lr,
                    'epoch_time_sec': float(epoch_time_sec),
                    'epoch': epoch,
                })

            # 保存最佳模型（有阈值控制）
            improvement = best_val_loss - avg_val_loss
            if improvement > min_delta:
                # 真正的改善（超过阈值）
                best_val_loss = avg_val_loss
                best_val_acc = avg_accuracy
                best_epoch = epoch
                no_improve_count = 0  # 重置计数器
                torch.save({
                    'epoch': epoch,
                    'model_state_dict': model.state_dict(),
                    'optimizer_state_dict': optimizer.state_dict(),
                    'val_loss': avg_val_loss,
                    'val_accuracy': avg_accuracy,
                    'config': config,
                }, output_dir / "best_model.pth")
                print(f"  *** 保存最佳模型 (Val Loss: {avg_val_loss:.4f}, 改善: {improvement:.6f}) ***")
            else:
                # 改善不足或者变差
                no_improve_count += 1
                if early_stopping and no_improve_count >= patience:
                    print(f"\n早停触发: Val Loss 连续 {patience} 轮改善不足 (阈值: {min_delta})")
                    stopped_early = True
                    break  # 跳出训练循环

        else:
            epoch_time_sec = time.perf_counter() - t_epoch0
            if last_val_loss is not None:
                print(
                    f"Epoch [{epoch:3d}/{num_epochs}] "
                    f"time: {epoch_time_sec:7.2f}s | "
                    f"Train: {avg_train_loss:.4f} | "
                    f"Val(last): {last_val_loss:.4f} | "
                    f"Acc(last): {last_val_accuracy:.4f} | "
                    f"IoU(last): {last_val_iou:.4f}"
                )
            else:
                print(f"Epoch [{epoch:3d}/{num_epochs}] time: {epoch_time_sec:7.2f}s | Train: {avg_train_loss:.4f}")

        # 可视化
        if epoch % visualize_every == 0:
            viz_path = visualize_samples(model, val_loader, device, output_dir, epoch, config)
            if viz_path and use_wandb and wandb_run:
                import wandb
                wandb.log({'samples': wandb.Image(str(viz_path))}, step=epoch)

        # 定期保存
        if epoch % config.get('save_every', 50) == 0:
            torch.save({
                'epoch': epoch,
                'model_state_dict': model.state_dict(),
                'optimizer_state_dict': optimizer.state_dict(),
                'history': history,
                'config': config,
            }, output_dir / f"checkpoint_epoch_{epoch}.pth")

    # 保存最终模型和历史
    torch.save({
        'epoch': num_epochs,
        'model_state_dict': model.state_dict(),
        'optimizer_state_dict': optimizer.state_dict(),
        'history': history,
        'config': config,
    }, output_dir / "final_model.pth")

    with open(output_dir / "history.json", 'w', encoding='utf-8') as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

    # 训练报告
    training_time = (datetime.now() - training_start).total_seconds()
    actual_epochs = epoch  # 实际训练的轮数
    early_stop_info = f"是 (Epoch {actual_epochs})" if stopped_early else "否"
    report = f"""
{'='*70}
逆向设计模型训练报告
{'='*70}

配置信息:
  模型 ID: {model_id}
  随机种子: {seed}
  材料网格: {H_d}×{W_d}
  位移网格: {H_s}×{W_s}

训练数据:
  数据集: {len(dataset)} 样本
  训练集: {n_train} 样本
  验证集: {n_val} 样本

模型:
  参数量: {n_params/1e6:.2f}M
  Base Channels: {config.get('base_channels', 64)}
  Timesteps: {config.get('timesteps', 1000)}

训练结果:
  最佳验证损失: {best_val_loss:.4f} (Epoch {best_epoch})
  最佳验证准确率: {best_val_acc:.4f}
  实际训练轮数: {actual_epochs}/{num_epochs}
  早停触发: {early_stop_info}
  早停配置: patience={patience}, min_delta={min_delta}
  总训练时间: {training_time/60:.1f} 分钟

输出目录: {output_dir}
{'='*70}
"""
    print(report)
    with open(output_dir / "report.txt", 'w', encoding='utf-8') as f:
        f.write(report)

    # wandb summary
    if use_wandb and wandb_run:
        import wandb
        wandb.summary['best_val_loss'] = best_val_loss
        wandb.summary['best_val_accuracy'] = best_val_acc
        wandb.summary['best_epoch'] = best_epoch
        wandb.summary['total_training_time_min'] = training_time / 60
        wandb.finish()

    return model, history


# ============================================================
# 主函数
# ============================================================

def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description="逆向设计单模型训练 (16×16)")

    # 基本参数
    parser.add_argument('--model_id', type=int, default=0, help='模型 ID')
    parser.add_argument('--seed', type=int, default=42, help='随机种子')
    parser.add_argument('--config', type=str, default=None, help='配置文件路径 (JSON)')

    # 数据参数
    parser.add_argument('--data_path', type=str, help='数据文件路径')
    parser.add_argument('--max_samples', type=int, help='最大样本数')

    # 模型参数
    parser.add_argument('--base_channels', type=int, help='UNet 基础通道数')
    parser.add_argument('--timesteps', type=int, help='扩散步数')
    parser.add_argument('--dropout', type=float, help='Dropout 概率')
    parser.add_argument('--loss_type', type=str, choices=['bce', 'mse', 'ce'], help='损失类型')

    # 训练参数
    parser.add_argument('--batch_size', type=int, help='批次大小')
    parser.add_argument('--learning_rate', type=float, help='学习率')
    parser.add_argument('--weight_decay', type=float, help='权重衰减')
    parser.add_argument('--num_epochs', type=int, help='训练轮数')
    parser.add_argument('--val_ratio', type=float, help='验证集比例')
    parser.add_argument('--sample_steps', type=int, help='采样步数')

    # wandb 参数
    parser.add_argument('--use_wandb', action='store_true', default=None, help='启用 wandb')
    parser.add_argument('--wandb_project', type=str, help='wandb 项目名')
    parser.add_argument('--wandb_entity', type=str, help='wandb 实体')

    # 输出参数
    parser.add_argument('--output_dir', type=str, help='输出目录')

    return parser.parse_args()


def main():
    args = parse_args()

    # 合并配置
    config = {}
    config.update(DATA_CONFIG)
    config.update(MODEL_CONFIG)
    config.update(TRAINING_CONFIG)
    config.update(WANDB_CONFIG)
    config.update(PATHS_CONFIG)

    # 从文件加载
    if args.config:
        with open(args.config, 'r') as f:
            file_config = json.load(f)
        config.update(file_config)

    # 命令行覆盖
    cli_overrides = {k: v for k, v in vars(args).items()
                     if v is not None and k not in ['model_id', 'seed', 'config']}

    # 特殊处理 wandb 参数
    if 'wandb_project' in cli_overrides:
        cli_overrides['project'] = cli_overrides.pop('wandb_project')
    if 'wandb_entity' in cli_overrides:
        cli_overrides['entity'] = cli_overrides.pop('wandb_entity')

    config.update(cli_overrides)

    # 训练
    train_single_model(config, model_id=args.model_id, seed=args.seed)


if __name__ == '__main__':
    main()
