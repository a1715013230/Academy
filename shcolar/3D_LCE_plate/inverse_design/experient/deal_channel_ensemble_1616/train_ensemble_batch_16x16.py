#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
逆向设计 Deep Ensemble 批量训练脚本 (16×16 版本)

功能：
- 批量训练多个逆向模型（不同随机种子）
- 支持断点续训
- 生成 ensemble 报告

使用方法:
    python train_ensemble_batch_16x16.py --num_models 5 --start_seed 42
"""

import os
import sys
import json
import argparse
import subprocess
import re
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

import numpy as np
import wandb


# ============================================================
# 配置区域
# ============================================================

# 路径配置
PATHS_CONFIG = {
    'output_base_dir': r"E:/results/inverse_design",           # 所有输出的基础目录
    'checkpoint_base_dir': r"E:/results/inverse_design/ensemble_checkpoints",  # ensemble模型基础目录
    'wandb_dir': r"E:/results/inverse_design/wandb",           # wandb本地日志目录
}

ENSEMBLE_CONFIG = {
    # Ensemble 配置
    'num_models': 5,          # 集成模型数量
    'start_seed': 42,         # 起始随机种子

    # 数据配置
    'data_path':r"E:\data\inverse_design\lce_plate_15x15_16x16_tempall_abs&corot_chunks\dataset_manifest.json",

    # 网格配置
    'design_height': 15,
    'design_width': 15,
    'shape_height': 16,
    'shape_width': 16,

    # 时间序列配置
    'frame_indices': [0],
    'n_frames': 1,
    # 位移键配置：指定要从 NPZ 中读取的位移字段
    # 例如：['disp_abs_x', 'disp_abs_y'] 或 ['disp_corot_z']
    # 或 3 通道模式：['disp_abs_z', 'disp_corot_x', 'disp_corot_y']
    # None 表示自动检测
    'displacement_keys': ['disp_abs_z', 'disp_corot_x', 'disp_corot_y'],
    # channels_per_frame: 自动从 displacement_keys 推断，无需手动设置

    # 模型配置
    'base_channels': 128,
    'dropout': 0.1,
    'timesteps': 1000,
    'threshold': 0.5,
    'temporal_mode': 'attn',
    'loss_type': 'bce',

    # 训练配置
    'batch_size': 32,
    'learning_rate': 1e-4,
    'weight_decay': 1e-5,
    'num_epochs': 200,
    'val_ratio': 0.1,
    'val_every': 1,
    'sample_steps': 50,

    # 早停配置
    'early_stopping': True,           # 是否启用早停
    'early_stopping_patience': 5,    # val_loss 多少轮不改善就停止
    'early_stopping_min_delta': 0.001,  # 最小改善阈值（小于这个值不算改善）

    # 数据增强
    'enable_augmentation': False,
    'augment_prob': 0.5,

    # 输出配置
    'output_dir': r"E:\results\inverse_design\ensemble_16x16",
    'save_best': True,
    'save_every': 50,
}

# Wandb 配置
WANDB_CONFIG = {
    'use_wandb': True,
    'project': 'lce-inverse-design-ensemble',
    'entity': None,
    'run_name': None,
    'group_strategy': 'single',
    'tags_auto': True,
}


# ============================================================
# 辅助函数
# ============================================================

def _json_default(obj):
    """JSON序列化处理"""
    if isinstance(obj, (np.integer, np.floating)):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


def generate_ensemble_run_name(displacement_keys, model_count, num_epochs):
    """生成ensemble run名称"""
    if displacement_keys:
        # 识别不同的训练模式
        if len(displacement_keys) == 3 and any('abs_z' in key.lower() for key in displacement_keys):
            # 3通道模式：Z + corot_x + corot_y
            mode = 'z+corotxy(3ch)'
        elif any('corot_z' in key.lower() for key in displacement_keys):
            # 单通道 Z 模式
            mode = 'z'
        else:
            # 默认为 XY 模式
            mode = 'xy'
    else:
        mode = 'auto'
    timestamp = datetime.now().strftime("%m%d_%H%M")
    return f"ensemble-{mode}-{model_count}x{num_epochs}ep-{timestamp}"


def prepare_wandb_ensemble_context(config: Dict, num_models: int, run_name: str = None):
    """Prepare wandb metadata for the ensemble without starting a run yet."""
    if not WANDB_CONFIG['use_wandb']:
        return None

    if run_name is None:
        run_name = generate_ensemble_run_name(
            displacement_keys=config.get('displacement_keys'),
            model_count=num_models,
            num_epochs=config.get('num_epochs', 200)
        )

    ensemble_ckpt_dir = os.path.join(
        PATHS_CONFIG['checkpoint_base_dir'],
        run_name
    )
    Path(ensemble_ckpt_dir).mkdir(parents=True, exist_ok=True)

    wandb_config = {
        'base_channels': config.get('base_channels'),
        'dropout': config.get('dropout'),
        'temporal_mode': config.get('temporal_mode'),
        'loss_type': config.get('loss_type'),
        'design_height': config.get('design_height'),
        'design_width': config.get('design_width'),
        'shape_height': config.get('shape_height'),
        'shape_width': config.get('shape_width'),
        'displacement_keys': config.get('displacement_keys'),
        'num_models': num_models,
        'batch_size': config.get('batch_size'),
        'learning_rate': config.get('learning_rate'),
        'weight_decay': config.get('weight_decay'),
        'num_epochs': config.get('num_epochs'),
        'early_stopping_patience': config.get('early_stopping_patience'),
    }

    tags = []
    if config.get('displacement_keys'):
        displacement_keys = config.get('displacement_keys', [])
        if len(displacement_keys) == 3 and any('abs_z' in key.lower() for key in displacement_keys):
            tags.append('3ch-z+corotxy')
        elif any('corot_z' in key.lower() for key in displacement_keys):
            tags.append('corot-z')
        else:
            tags.append('abs-xy')
    tags.extend([
        f"models:{num_models}",
        f"temporal:{config.get('temporal_mode')}",
        f"loss:{config.get('loss_type')}",
    ])

    safe_run_id = re.sub(r'[^0-9A-Za-z_-]+', '_', run_name)
    try:
        unique_suffix = wandb.util.generate_id()
    except Exception:
        unique_suffix = datetime.now().strftime('%m%d%H%M%S')
    base = safe_run_id[:110]
    safe_run_id = f"{base}-{unique_suffix}"

    print('wandb ensemble metadata prepared')
    print(f"   project: {WANDB_CONFIG['project']}")
    print(f"   group: {run_name}")
    print(f"   summary_run_id: {safe_run_id}")
    print(f"   checkpoint_dir: {ensemble_ckpt_dir}")

    return {
        'project': WANDB_CONFIG['project'],
        'entity': WANDB_CONFIG['entity'],
        'group_name': run_name,
        'summary_run_name': run_name,
        'summary_run_id': safe_run_id,
        'checkpoint_dir': ensemble_ckpt_dir,
        'tags': tags,
        'config': wandb_config,
    }


def init_wandb_ensemble_summary_run(wandb_ctx: Optional[Dict]):
    """Start a dedicated summary run after all child model runs finish."""
    if not wandb_ctx or not WANDB_CONFIG['use_wandb']:
        return None

    os.environ['WANDB_RUN_ID'] = wandb_ctx['summary_run_id']
    summary_tags = list(wandb_ctx.get('tags', [])) + ['summary']

    run = wandb.init(
        project=wandb_ctx['project'],
        entity=wandb_ctx.get('entity'),
        id=wandb_ctx['summary_run_id'],
        name=wandb_ctx['summary_run_name'],
        group=wandb_ctx['group_name'],
        tags=summary_tags,
        job_type='ensemble-summary',
        config=wandb_ctx['config'],
        dir=PATHS_CONFIG.get('wandb_dir'),
        settings=wandb.Settings(console='wrap', init_timeout=180)
    )
    print('wandb ensemble summary run initialized')
    print(f'   run_name: {run.name}')
    return run


def log_ensemble_summary_to_wandb(results: List[Dict], report_path: Path):
    """将ensemble总结信息记录到wandb"""
    successful = [r for r in results if r['status'] == 'success']

    if not successful:
        return

    summary_metrics = {
        'ensemble/total_models': len(results),
        'ensemble/successful_models': len(successful),
        'ensemble/failed_models': len(results) - len(successful),
        'ensemble/mean_val_loss': np.mean([r['best_val_loss'] for r in successful]),
        'ensemble/std_val_loss': np.std([r['best_val_loss'] for r in successful]),
        'ensemble/mean_val_accuracy': np.mean([r['final_val_accuracy'] for r in successful]),
        'ensemble/std_val_accuracy': np.std([r['final_val_accuracy'] for r in successful]),
        'ensemble/mean_val_iou': np.mean([r['final_val_iou'] for r in successful]),
        'ensemble/std_val_iou': np.std([r['final_val_iou'] for r in successful]),
    }

    wandb.log(summary_metrics)

    if report_path and report_path.exists():
        wandb.save(str(report_path))


# ============================================================
# 批量训练函数
# ============================================================

def train_ensemble(config: Dict, num_models: int, start_seed: int,
                   resume: bool = False, start_model_id: int = 0):
    """
    批量训练 ensemble 模型

    Args:
        config: 训练配置
        num_models: 模型数量
        start_seed: 起始种子
        resume: 是否续训
        start_model_id: 从第几个模型开始训练 (0-based)
    """
    print("=" * 70)
    print("Deep Ensemble 批量训练 (16×16 版本)")
    print("=" * 70)
    print(f"  模型数量: {num_models}")
    print(f"  起始模型ID: {start_model_id}")
    print(f"  起始种子: {start_seed}")
    print(f"  输出目录: {config['output_dir']}")
    print()

    output_dir = Path(config['output_dir'])
    output_dir.mkdir(parents=True, exist_ok=True)

    # Prepare wandb context without opening a run yet.
    wandb_ctx = None
    ensemble_ckpt_dir = None
    if WANDB_CONFIG['use_wandb']:
        wandb_ctx = prepare_wandb_ensemble_context(config, num_models)
        ensemble_ckpt_dir = wandb_ctx['checkpoint_dir']

    ensemble_config = {
        'num_models': num_models,
        'start_seed': start_seed,
        'start_model_id': start_model_id,
        'seeds': [start_seed + i * 100 for i in range(num_models)],
        'base_config': config,
        'creation_time': datetime.now().isoformat(),
        'ensemble_ckpt_dir': ensemble_ckpt_dir,
        'wandb_group_name': wandb_ctx['group_name'] if wandb_ctx else None,
        'wandb_enabled': WANDB_CONFIG['use_wandb'],
    }

    with open(output_dir / "ensemble_config.json", 'w', encoding='utf-8') as f:
        json.dump(ensemble_config, f, indent=2, ensure_ascii=False, default=_json_default)

    # 导入训练函数
    from train_single_model_16x16 import train_single_model, generate_run_name

    results = []

    for i in range(start_model_id, num_models):
        model_id = i
        seed = start_seed + i * 100

        model_dir = output_dir / f"model_{model_id}"

        # 检查是否已完成
        if resume and (model_dir / "final_model.pth").exists():
            print(f"\n模型 {model_id} 已存在，跳过...")
            continue

        print("\n" + "=" * 70)
        print(f"训练模型 {model_id + 1}/{num_models} (seed={seed})")
        print("=" * 70)

        try:
            model_config = dict(config)
            if WANDB_CONFIG['use_wandb']:
                child_run_name = generate_run_name(model_config, model_id, seed)
                child_tags = list(wandb_ctx.get('tags', [])) if wandb_ctx else []
                child_tags.extend([
                    f"model:{model_id}",
                    f"seed:{seed}",
                    'member',
                ])
                model_config.update({
                    'use_wandb': True,
                    'project': WANDB_CONFIG['project'],
                    'entity': WANDB_CONFIG['entity'],
                    'wandb_dir': PATHS_CONFIG.get('wandb_dir'),
                    'run_name': child_run_name,
                    'wandb_group': wandb_ctx['group_name'] if wandb_ctx else None,
                    'wandb_tags': child_tags,
                    'wandb_job_type': 'ensemble-member',
                    'wandb_notes': (
                        f"ensemble_group={wandb_ctx['group_name']} | model_id={model_id} | seed={seed}"
                        if wandb_ctx else f"model_id={model_id} | seed={seed}"
                    ),
                    'wandb_reinit': True,
                    'wandb_init_timeout': 180,
                })
            else:
                model_config['use_wandb'] = False

            t0 = time.perf_counter()
            model, history = train_single_model(
                model_config,
                model_id=model_id,
                seed=seed,
                output_dir=str(output_dir),
            )
            t1 = time.perf_counter()

            result = {
                'model_id': model_id,
                'seed': seed,
                'status': 'success',
                'best_val_loss': min(history.get('val_loss', [float('inf')])),
                'final_val_accuracy': history.get('val_accuracy', [0])[-1] if history.get('val_accuracy') else 0,
                'final_val_iou': history.get('val_iou', [0])[-1] if history.get('val_iou') else 0,
            }

            print(
                f"模型 {model_id} 完成 | "
                f"best_val_loss={result['best_val_loss']:.6f} | "
                f"final_val_acc={result['final_val_accuracy']:.4f} | "
                f"final_val_iou={result['final_val_iou']:.4f} | "
                f"time={t1 - t0:.1f}s"
            )

        except Exception as e:
            print(f"模型 {model_id} 训练失败: {e}")
            if WANDB_CONFIG['use_wandb']:
                try:
                    wandb.finish()
                except Exception:
                    pass
            result = {
                'model_id': model_id,
                'seed': seed,
                'status': 'failed',
                'error': str(e),
            }

        results.append(result)

        # 保存中间结果
        with open(output_dir / "training_results.json", 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, ensure_ascii=False, default=_json_default)

    # 生成 ensemble 报告
    report_path = generate_ensemble_report(output_dir, results)

    # 记录最终结果到wandb
    # Log aggregate metrics after all child runs finish.
    if WANDB_CONFIG['use_wandb'] and wandb_ctx:
        init_wandb_ensemble_summary_run(wandb_ctx)
        log_ensemble_summary_to_wandb(results, report_path)
        wandb.finish()

    print("\n" + "=" * 70)
    print("Ensemble 训练完成!")
    print("=" * 70)
    print(f"  成功: {sum(1 for r in results if r['status'] == 'success')}/{num_models}")
    print(f"  输出目录: {output_dir}")


def generate_ensemble_report(output_dir: Path, results: List[Dict]):
    """生成 ensemble 报告"""
    successful = [r for r in results if r['status'] == 'success']

    if not successful:
        print("没有成功的模型，跳过报告生成")
        return None

    report = {
        'summary': {
            'total_models': len(results),
            'successful_models': len(successful),
            'failed_models': len(results) - len(successful),
        },
        'metrics': {
            'mean_val_loss': float(np.mean([r['best_val_loss'] for r in successful])),
            'std_val_loss': float(np.std([r['best_val_loss'] for r in successful])),
            'mean_val_accuracy': float(np.mean([r['final_val_accuracy'] for r in successful])),
            'std_val_accuracy': float(np.std([r['final_val_accuracy'] for r in successful])),
            'mean_val_iou': float(np.mean([r['final_val_iou'] for r in successful])),
            'std_val_iou': float(np.std([r['final_val_iou'] for r in successful])),
        },
        'individual_results': results,
        'generation_time': datetime.now().isoformat(),
    }

    report_path = output_dir / "ensemble_report.json"
    with open(report_path, 'w', encoding='utf-8') as f:
        json.dump(report, f, indent=2, ensure_ascii=False, default=_json_default)

    # 打印报告摘要
    print("\nEnsemble 报告摘要:")
    print(f"  平均验证损失: {report['metrics']['mean_val_loss']:.4f} ± {report['metrics']['std_val_loss']:.4f}")
    print(f"  平均准确率: {report['metrics']['mean_val_accuracy']:.4f} ± {report['metrics']['std_val_accuracy']:.4f}")
    print(f"  平均 IoU: {report['metrics']['mean_val_iou']:.4f} ± {report['metrics']['std_val_iou']:.4f}")

    return report_path


# ============================================================
# 主函数
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="逆向设计 Ensemble 批量训练 (16×16)")
    parser.add_argument('--num_models', type=int, default=5, help='Ensemble 模型数量')
    parser.add_argument('--start_seed', type=int, default=42, help='起始随机种子')
    parser.add_argument('--start_model_id', type=int, default=0, help='从第几个模型开始训练 (0-based)')
    parser.add_argument('--config', type=str, default=None, help='配置文件路径')
    parser.add_argument('--output_dir', type=str, default=None, help='输出目录')
    parser.add_argument('--resume', action='store_true', help='续训（跳过已完成的模型）')
    args = parser.parse_args()

    # 加载配置
    if args.config:
        with open(args.config, 'r') as f:
            config = json.load(f)
    else:
        config = ENSEMBLE_CONFIG.copy()

    # 覆盖参数
    if args.output_dir:
        config['output_dir'] = args.output_dir
    if args.num_models:
        config['num_models'] = args.num_models

    # 训练
    train_ensemble(
        config,
        num_models=args.num_models,
        start_seed=args.start_seed,
        resume=args.resume,
        start_model_id=args.start_model_id,
    )


if __name__ == '__main__':
    main()
