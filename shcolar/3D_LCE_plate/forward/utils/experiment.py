#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
实验管理工具 - 用于训练监控、日志记录和可重现性管理

包含功能：
- 确定性随机种子设置
- wandb 运行名称生成
- 运行日志记录
- 训练结果汇总
"""

import json
import os
import random
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
import torch


def set_deterministic_seeds(seed=42, deterministic=True):
    """
    设置所有随机种子，确保实验可重现

    参数:
        seed: 随机种子值
        deterministic: 是否启用完全确定性（可能影响性能）
    """
    print(f"🎯 设置确定性随机种子: {seed}")

    # Python内置随机数
    random.seed(seed)
    os.environ['PYTHONHASHSEED'] = str(seed)

    # NumPy随机数
    np.random.seed(seed)

    # PyTorch随机数
    torch.manual_seed(seed)
    torch.cuda.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)

    if deterministic:
        # 完全确定性（可能影响性能）
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        print("  ✅ 启用完全确定性模式")
    else:
        # 仅设置种子，允许优化
        torch.backends.cudnn.deterministic = False
        torch.backends.cudnn.benchmark = True
        print("  ⚡ 种子固定，但允许性能优化")

    print(f"  🔒 所有随机源已固定到种子 {seed}")
    print()


def _json_default(obj):
    """Helper for JSON serialization."""
    if isinstance(obj, datetime):
        return obj.isoformat()
    if isinstance(obj, Path):
        return str(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return str(obj)


def append_run_log(entry: Dict[str, Any], log_path: str) -> None:
    """Append a JSON line to the specified log path (UTF-8)."""
    if not log_path:
        return
    try:
        log_file = Path(log_path)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        with log_file.open('a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=_json_default) + '\n')
    except Exception as err:
        print(f"[WARN] unable to append run log {log_path}: {err}")


def summarize_run_results(trainer, history) -> Dict[str, Any]:
    """Collect best metrics and latest losses for logging."""
    summary = {}
    hist_data = history
    if hist_data is None and trainer is not None:
        hist_data = getattr(trainer, 'history', None)
    if trainer is not None:
        summary.update({
            'best_epoch': getattr(trainer, 'best_epoch', None),
            'best_val_loss': getattr(trainer, 'best_val_loss', None),
            'best_val_r2': getattr(trainer, 'best_val_r2', None),
            'best_val_accuracy': getattr(trainer, 'best_val_accuracy', None),
        })
        opt = getattr(trainer, 'optimizer', None)
        if opt is not None:
            summary['final_learning_rate'] = opt.param_groups[0]['lr']
    if hist_data:
        def _tail(key):
            values = hist_data.get(key)
            return values[-1] if values else None
        summary['history_tail'] = {
            'train_loss': _tail('train_loss'),
            'val_loss': _tail('val_loss'),
            'val_r2': _tail('val_r2'),
            'val_accuracy': _tail('val_accuracy'),
            'learning_rate': _tail('learning_rates'),
        }
        summary['epochs_completed'] = len(hist_data.get('train_loss', []))
    return summary


def generate_wandb_group_name(
    data_paths: list,
    encoding_type: str,
    model_type: str,
    output_mode: str = "abs",
    num_samples: int = None
) -> str:
    """
    生成wandb group名称 (消融实验分组)

    格式: {dataset_abbr}-{encoding_abbr}-{output_type_suffix}-{model_abbr}
    示例: 138k-enc3c-abs_deformed_bc1-dwse

    Args:
        data_paths: 数据文件路径列表
        encoding_type: 编码类型
        model_type: 模型类型
        output_mode: 输出模式 ('abs', 'corot', etc)
        num_samples: 实际样本数

    Returns:
        group名称字符串
    """
    import re

    # 1. 数据集缩写
    if num_samples:
        if num_samples >= 1000:
            dataset_abbr = f"{num_samples//1000}k"
        else:
            dataset_abbr = str(num_samples)
    else:
        # 从文件名估算
        total_samples = 0
        for path in data_paths:
            match = re.search(r'(\d+)k', str(path))
            if match:
                total_samples += int(match.group(1)) * 1000
        if total_samples >= 1000:
            dataset_abbr = f"{total_samples//1000}k"
        else:
            dataset_abbr = "unk"

    # 2. 编码缩写
    encoding_abbr = {
        '2channel': 'enc2c',
        '3channel': 'enc3c',
        '3channel_no_is': 'enc2cs',
        '3channel_overlap': 'enc3co',
        'simple_shift': 'encss',
        'matlab_2channel': 'encm2c'
    }.get(encoding_type, encoding_type)

    # 3. 输出类型后缀 (简化)
    output_suffix = {
        'abs': 'abs_deformed_bc1',  # 绝对位移+变形坐标+BC1变换
        'corot': 'corot_bc1',       # 共旋转位移+BC1变换
        'absolute': 'abs_deformed_bc1',
        'corotational': 'corot_bc1'
    }.get(output_mode, output_mode)

    # 4. 模型缩写
    model_abbr = {
        'resnet': 'rn11',
        'resnet_lite': 'rnlite',
        'resnet40': 'rn40',
        'deepwide': 'dw',
        'deepwide_se': 'dwse',
        'deepwide_se_m': 'dwse_m',
        'deepwide_se_xl': 'dwse_xl',
        'unet_resnet': 'unet',
        'attention_resnet': 'attn'
    }.get(model_type, model_type)

    return f"{dataset_abbr}-{encoding_abbr}-{output_suffix}-{model_abbr}"


def generate_wandb_tags(
    bc_loss_weight: float = 0.0,
    learning_rate: float = 1e-3,
    random_seed: int = 42,
    auto_tags: bool = True
) -> list:
    """
    生成wandb tags (用于消融实验标记)

    Args:
        bc_loss_weight: BC损失权重
        learning_rate: 学习率
        random_seed: 随机种子
        auto_tags: 是否自动生成tags

    Returns:
        tags列表
    """
    if not auto_tags:
        return []

    tags = []

    # 物理损失标记
    if bc_loss_weight == 0.0:
        tags.append("no_phys_loss")
        tags.append("bcw0.00")
    else:
        tags.append("phys_loss")
        tags.append(f"bcw{bc_loss_weight:.2f}")

    # 学习率标记 (非默认值时)
    if learning_rate != 1e-3:
        lr_str = f"{learning_rate:.0e}".replace("-0", "-").replace("e-0", "e-")
        tags.append(f"lr{lr_str}")

    # 种子标记 (非默认值时)
    if random_seed != 42:
        tags.append(f"seed{random_seed}")

    return tags


def generate_wandb_run_name(
    data_paths: list,
    encoding_type: str,
    model_type: str,
    learning_rate: float,
    random_seed: int,
    input_channels: int = None,
    output_channels: int = None,
    output_components: list = None,
    loss_type: str = None,
    num_samples: int = None,
    bc_loss_weight: float = None,
    weight_decay: float = None,
    batch_size: int = None
) -> str:
    """
    生成简洁的wandb run名称

    格式：<数据量>-<输出>-<编码>-<模型>[-非默认配置]-<日期>
    示例：72k-uxy-3c-unet-1129
          36k-uz-3c-unet-1129
          72k-uxy-3c-unet-bc01-1129 (有BC损失时)

    参数:
        data_paths: 数据文件路径列表
        encoding_type: 编码类型 ('2channel', '3channel', '3channel_overlap')
        model_type: 模型类型
        learning_rate: 学习率
        random_seed: 随机种子
        input_channels: 输入通道数
        output_channels: 输出通道数
        output_components: 输出通道语义名称
        loss_type: 损失函数类型
        num_samples: 实际样本数
        bc_loss_weight: 边界条件损失权重
        weight_decay: 权重衰减
        batch_size: 批次大小

    返回:
        格式化的run名称字符串
    """
    import re

    # 1. 数据量缩写
    if num_samples:
        total_samples = num_samples
        if total_samples >= 1000:
            dataset_abbr = f"{total_samples//1000}k"
        else:
            dataset_abbr = f"{total_samples}"
    else:
        total_samples = 0
        if data_paths and any(data_paths):
            for path in data_paths:
                if isinstance(path, str):
                    match = re.search(r'(\d+)k', path)
                    if match:
                        total_samples += int(match.group(1))
        dataset_abbr = f"{total_samples}k" if total_samples > 0 else "unk"

    # 2. 输出通道标签
    if output_components:
        out_label = ''.join([c.replace('u', '') for c in output_components])
        out_label = 'u' + out_label
    elif output_channels:
        if output_channels == 1:
            out_label = 'uz'
        elif output_channels == 2:
            out_label = 'uxy'
        elif output_channels == 3:
            out_label = 'uxyz'
        else:
            out_label = f"o{output_channels}"
    else:
        out_label = "uxy"

    # 3. 编码缩写（极简）
    encoding_map = {
        '2channel': '2c',
        '3channel': '3c',
        '3channel_overlap': '3co',
        'simple_shift': 'ss',
        'matlab_2channel': 'm2c'
    }
    encoding_abbr = encoding_map.get(encoding_type, encoding_type[:3])

    # 4. 模型缩写（极简）
    model_map = {
        'unet16_resse_attn_medium': 'unet',
        'unet16_resse_attn': 'unet',
        'deepwide_se': 'dwse',
        'deepwide_se_m': 'dwse',
        'deepwide_se_xl': 'dwxl',
        'resnet': 'rn',
        'resnet40': 'rn40',
        'resnet50': 'rn50'
    }
    model_abbr = model_map.get(model_type, model_type[:4])

    # 5. 日期（MMDD）
    date_abbr = datetime.now().strftime("%m%d")

    # 6. 可选后缀（只添加非默认值）
    optional_parts = []

    # BC损失（非0时添加）
    if bc_loss_weight is not None and bc_loss_weight > 0:
        optional_parts.append(f"bc{bc_loss_weight:.1f}".replace('.', ''))

    # 非默认种子（42是默认）
    if random_seed != 42:
        optional_parts.append(f"s{random_seed}")

    # 非默认学习率（1e-5是当前默认）
    if learning_rate != 1e-5:
        if learning_rate >= 1e-3:
            optional_parts.append(f"lr{int(learning_rate*1000)}e3")
        elif learning_rate >= 1e-4:
            optional_parts.append(f"lr{int(learning_rate*10000)}e4")
        else:
            optional_parts.append(f"lr{learning_rate:.0e}".replace('-0', ''))

    # 7. 组合最终名称
    # 核心部分: <数据量>-<输出>-<编码>-<模型>
    parts = [dataset_abbr, out_label, encoding_abbr, model_abbr]

    # 添加可选后缀
    parts.extend(optional_parts)

    # 最后加日期
    parts.append(date_abbr)

    run_name = "-".join(parts)
    return run_name
