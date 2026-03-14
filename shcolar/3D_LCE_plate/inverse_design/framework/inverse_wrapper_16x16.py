#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
16×16 逆向模型封装 (Inverse Model Wrapper)

功能：
- 从 checkpoint 加载 16×16 逆向扩散模型
- 提供统一的 infer 接口：disp (2,16,16) -> material (2,15,15)
- 支持单模型和 Ensemble 推理

使用方法：
    from framework import InverseModelWrapper16x16

    # 单模型
    inv = InverseModelWrapper16x16(
        checkpoint_path="E:/results/inverse_design/16x16/model_0/best_model.pth",
    )
    material = inv.infer(disp_target)  # (2, 16, 16) -> (2, 15, 15)

    # Ensemble (多模型投票)
    inv_ensemble = InverseModelWrapper16x16.from_ensemble(
        ensemble_dir="E:/results/inverse_design/ensemble_16x16",
    )
    material, uncertainty = inv_ensemble.infer_with_uncertainty(disp_target)

    # 概率设计包 (用于不确定性感知的GA优化)
    packet = inv_ensemble.sample_packet(disp_target, num_samples_per_model=3)
    # packet["candidates"]: (K, 2, 15, 15) - K个候选解
    # packet["anchor"]: (2, 15, 15) - 统计中心，用于trust region
    # packet["tolerance"]: (2, 15, 15) - 不确定性图，高值区域允许更大搜索
"""

import json
import numpy as np
import torch
import torch.nn.functional as F
from pathlib import Path
from typing import Dict, Optional, Union, Tuple, List


def _infer_checkpoint_unet_in_channels(state_dict: Dict) -> Optional[int]:
    """
    从 checkpoint 的 state_dict 中推断 UNet 输入通道数。

    该模型的第一层通常为: unet.in_block.net.0.weight, shape=(out_ch, in_ch, 3, 3)
    """
    preferred_keys = [
        "unet.in_block.net.0.weight",
    ]
    for key in preferred_keys:
        weight = state_dict.get(key)
        if isinstance(weight, torch.Tensor) and weight.ndim == 4:
            return int(weight.shape[1])

    for key, weight in state_dict.items():
        if not (key.endswith("in_block.net.0.weight") or key.endswith(".in_block.net.0.weight")):
            continue
        if isinstance(weight, torch.Tensor) and weight.ndim == 4:
            return int(weight.shape[1])

    return None


class InverseModelWrapper16x16:
    """
    16×16 逆向模型封装类

    统一接口：
    - 输入: disp (2, 16, 16) 位移场 (disp_x, disp_y)
    - 输出: material (2, 15, 15) 两层材料
    """

    # 标准网格尺寸
    MATERIAL_GRID = (15, 15)
    DISP_GRID = (16, 16)

    def __init__(
        self,
        checkpoint_path: str,
        config_path: Optional[str] = None,
        config_dict: Optional[Dict] = None,
        device: Optional[str] = None,
    ):
        """
        初始化逆向模型封装器

        Args:
            checkpoint_path: 模型 checkpoint 路径
            config_path: 配置 JSON 文件路径
            config_dict: 配置字典
            device: 设备 ('cuda' / 'cpu')
        """
        self.checkpoint_path = Path(checkpoint_path)
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu'))

        # 加载配置
        if config_dict is not None:
            self.config = config_dict
        elif config_path is not None:
            with open(config_path, 'r') as f:
                self.config = json.load(f)
        else:
            # 尝试从 checkpoint 目录加载
            config_file = self.checkpoint_path.parent / "config.json"
            if config_file.exists():
                with open(config_file, 'r') as f:
                    self.config = json.load(f)
            else:
                # 使用默认配置
                self.config = self._default_config()

        # 加载模型
        self._load_model()

        print(f"逆向模型已加载: {self.checkpoint_path}")
        print(f"  设备: {self.device}")
        print(f"  采样步数: {self.config.get('sample_steps', 50)}")

    def _default_config(self) -> Dict:
        """默认配置"""
        return {
            'design_height': 15,
            'design_width': 15,
            'shape_height': 16,
            'shape_width': 16,
            'n_frames': 1,
            'channels_per_frame': 2,
            'base_channels': 64,
            'dropout': 0.1,
            'timesteps': 1000,
            'threshold': 0.5,
            'loss_type': 'bce',
            'sample_steps': 50,
        }

    def _load_model(self):
        """加载模型"""
        import sys
        # 添加代码目录，避免按 checkpoint 路径推导导致 import 失败
        framework_dir = Path(__file__).resolve().parent
        inverse_design_root = framework_dir.parent
        project_root = inverse_design_root.parent
        for p in (str(project_root), str(inverse_design_root), str(framework_dir)):
            if p not in sys.path:
                sys.path.insert(0, p)

        # 导入模型构建函数
        try:
            from inverse_design.experient.deal_channel_ensemble_1616.single_layer_diffusion_temporal_dual_channel import (
                build_temporal_model
            )
        except ImportError:
            try:
                from experient.deal_channel_ensemble_1616.single_layer_diffusion_temporal_dual_channel import (
                    build_temporal_model
                )
            except ImportError:
                from single_layer_diffusion_temporal_dual_channel import build_temporal_model

        # 加载权重
        checkpoint = torch.load(self.checkpoint_path, map_location=self.device, weights_only=False)
        if 'model_state_dict' in checkpoint:
            state_dict = checkpoint['model_state_dict']
        else:
            state_dict = checkpoint

        # 处理可能的 'model.' 前缀
        new_state_dict = {}
        for k, v in state_dict.items():
            if k.startswith('model.'):
                new_state_dict[k[6:]] = v  # 去掉 'model.' 前缀
            else:
                new_state_dict[k] = v

        # 尝试从 checkpoint 推断真实的输入通道数，避免 config.json 被覆盖后造成加载失败
        ckpt_unet_in_channels = _infer_checkpoint_unet_in_channels(new_state_dict)
        cfg_n_frames = int(self.config.get("n_frames", 1))
        cfg_channels_per_frame = int(self.config.get("channels_per_frame", 2))
        cfg_unet_in_channels = 2 + cfg_channels_per_frame * cfg_n_frames

        if ckpt_unet_in_channels is not None and ckpt_unet_in_channels != cfg_unet_in_channels:
            ckpt_cond_channels = ckpt_unet_in_channels - 2
            if ckpt_cond_channels <= 0:
                raise RuntimeError(
                    f"checkpoint 的 UNet 输入通道数异常: in_ch={ckpt_unet_in_channels}"
                )

            # 优先保持 n_frames 不变（若可整除），否则退回 n_frames=1
            if cfg_n_frames > 0 and (ckpt_cond_channels % cfg_n_frames == 0):
                inferred_channels_per_frame = ckpt_cond_channels // cfg_n_frames
                inferred_n_frames = cfg_n_frames
            else:
                inferred_channels_per_frame = ckpt_cond_channels
                inferred_n_frames = 1

            print(
                "[警告] 检测到 config.json 与 checkpoint 的输入通道不一致，"
                f"将按 checkpoint 自动修正: "
                f"(n_frames, channels_per_frame)=({cfg_n_frames},{cfg_channels_per_frame}) -> "
                f"({inferred_n_frames},{inferred_channels_per_frame})"
            )
            self.config["n_frames"] = int(inferred_n_frames)
            self.config["channels_per_frame"] = int(inferred_channels_per_frame)

        # 构建模型（使用修正后的 config）
        self.model = build_temporal_model(
            loss_type=self.config.get('loss_type', 'bce'),
            base_channels=self.config.get('base_channels', 64),
            dropout=self.config.get('dropout', 0.1),
            timesteps=self.config.get('timesteps', 1000),
            threshold=self.config.get('threshold', 0.5),
            n_frames=self.config.get('n_frames', 1),
            channels_per_frame=self.config.get('channels_per_frame', 2),
            output_channels=2,
        )

        self.model.load_state_dict(new_state_dict)
        self.model = self.model.to(self.device)
        self.model.eval()

    def _prepare_input(self, disp: np.ndarray) -> torch.Tensor:
        """
        准备模型输入

        Args:
            disp: (2, 16, 16) 位移场

        Returns:
            shape: (1, 2, 1, 16, 16) 时序格式输入
        """
        # 转为 tensor: (2, 16, 16) -> (1, 2, 1, 16, 16)
        shape = torch.from_numpy(disp.astype(np.float32))
        shape = shape.unsqueeze(0).unsqueeze(2)  # (1, 2, 1, 16, 16)
        shape = shape.to(self.device)
        return shape

    @torch.no_grad()
    def _sample_pred_prob_tensor(
        self,
        disp: np.ndarray,
        num_steps: Optional[int] = None,
    ) -> torch.Tensor:
        """
        采样得到 (1,2,16,16) 的软概率张量（不二值化）。
        """
        expected_c = int(self.config.get("channels_per_frame", 2))
        if disp.shape != (expected_c, *self.DISP_GRID):
            raise ValueError(
                f"位移形状错误: 期望 ({expected_c}, 16, 16)，实际 {disp.shape}。"
                f"提示: 请检查逆向模型训练的 displacement_keys / channels_per_frame 与当前输入是否一致。"
            )

        num_steps = num_steps or self.config.get("sample_steps", 50)

        shape = self._prepare_input(disp)
        cond = self.model.flatten_temporal_channels(shape)  # (1, C, 16, 16)

        self.model.eval()
        pred = self.model.sample(
            cond,
            num_steps=num_steps,
            threshold=float(self.config.get("threshold", 0.5)),
            device=self.device,
            binarize=False,
        )
        return pred

    def _decode_output(self, pred: torch.Tensor) -> np.ndarray:
        """
        解码模型输出

        Args:
            pred: (1, 2, H, W) 模型预测

        Returns:
            material: (2, 15, 15) 材料分布
        """
        # 下采样到 15×15
        pred_design = F.adaptive_avg_pool2d(pred, self.MATERIAL_GRID)
        pred_design = (pred_design >= self.config.get('threshold', 0.5)).float()

        # 转为 numpy
        material = pred_design.squeeze(0).cpu().numpy()  # (2, 15, 15)

        # Layer 1: {0, 1} -> {0, 2}
        material[1] = material[1] * 2.0

        return material.astype(np.float32)

    def _decode_output_prob(self, pred: torch.Tensor) -> np.ndarray:
        """
        解码模型输出为软概率图（不二值化，不做 Layer1 映射）

        Args:
            pred: (1, 2, H, W) 模型预测，期望范围 [0,1]

        Returns:
            prob: (2, 15, 15) 概率图，layer 编码为 {0,1} 的连续值
        """
        pred_prob = F.adaptive_avg_pool2d(pred, self.MATERIAL_GRID)
        pred_prob = pred_prob.clamp(0.0, 1.0)
        prob = pred_prob.squeeze(0).detach().cpu().numpy()  # (2, 15, 15)
        return prob.astype(np.float32)

    @torch.no_grad()
    def infer(
        self,
        disp: np.ndarray,
        num_steps: Optional[int] = None,
        threshold: Optional[float] = None,
    ) -> np.ndarray:
        """
        逆向推理：从位移场预测材料分布

        Args:
            disp: (C, 16, 16) 目标位移场
                - C 由训练时的 displacement_keys / channels_per_frame 决定
            num_steps: 采样步数（默认使用配置值）
            threshold: 二值化阈值（默认使用配置值）

        Returns:
            material: (2, 15, 15) 预测材料分布
                - material[0]: Layer 0 {0, 1}
                - material[1]: Layer 1 {0, 2}
        """
        # 验证输入（支持可变通道数）
        expected_c = int(self.config.get("channels_per_frame", 2))
        if disp.shape != (expected_c, *self.DISP_GRID):
            raise ValueError(
                f"位移形状错误: 期望 ({expected_c}, 16, 16)，实际 {disp.shape}。"
                f"提示: 请检查逆向模型训练的 displacement_keys / channels_per_frame 与当前输入是否一致。"
            )

        # 参数
        num_steps = num_steps or self.config.get('sample_steps', 50)
        threshold = threshold or self.config.get('threshold', 0.5)

        # 准备输入
        shape = self._prepare_input(disp)

        # 展平时间维度
        cond = self.model.flatten_temporal_channels(shape)  # (1, 2, 16, 16)

        # 采样
        self.model.eval()
        pred = self.model.sample(
            cond,
            num_steps=num_steps,
            threshold=threshold,
            device=self.device,
        )  # (1, 2, 16, 16)

        # 解码
        material = self._decode_output(pred)

        return material

    @torch.no_grad()
    def infer_prob(
        self,
        disp: np.ndarray,
        num_steps: Optional[int] = None,
    ) -> np.ndarray:
        """
        逆向推理（概率版）：从位移场预测材料概率图

        用于 ensemble 的保守融合 / 不确定性估计。不会在此处二值化，也不会把 Layer1 映射到 {0,2}。

        Args:
            disp: (C, 16, 16) 目标位移场
            num_steps: 采样步数（默认使用配置值）

        Returns:
            prob: (2, 15, 15) 概率图，layer 编码为 {0,1} 的连续值
        """
        pred = self._sample_pred_prob_tensor(disp, num_steps=num_steps)  # (1,2,16,16)
        return self._decode_output_prob(pred)

    def infer_batch(
        self,
        disps: np.ndarray,
        num_steps: Optional[int] = None,
    ) -> np.ndarray:
        """
        批量逆向推理

        Args:
            disps: (N, C, 16, 16) 批量位移场

        Returns:
            materials: (N, 2, 15, 15) 批量材料分布
        """
        expected_c = int(self.config.get("channels_per_frame", 2))
        if disps.ndim != 4 or disps.shape[1:] != (expected_c, *self.DISP_GRID):
            raise ValueError(
                f"disps 形状错误: 期望 (N, {expected_c}, 16, 16)，实际 {disps.shape}"
            )
        N = disps.shape[0]
        materials = np.zeros((N, 2, *self.MATERIAL_GRID), dtype=np.float32)

        for i in range(N):
            materials[i] = self.infer(disps[i], num_steps=num_steps)

        return materials

    @classmethod
    def from_ensemble(
        cls,
        ensemble_dir: str,
        device: Optional[str] = None,
    ) -> 'InverseEnsembleWrapper':
        """
        从 ensemble 目录加载多模型

        Args:
            ensemble_dir: ensemble 训练输出目录
            device: 设备

        Returns:
            InverseEnsembleWrapper 实例
        """
        return InverseEnsembleWrapper(ensemble_dir, device=device)

    def __repr__(self) -> str:
        return (
            f"InverseModelWrapper16x16(\n"
            f"  checkpoint='{self.checkpoint_path}',\n"
            f"  device={self.device},\n"
            f"  sample_steps={self.config.get('sample_steps', 50)},\n"
            f"  input: (2, 16, 16) -> output: (2, 15, 15)\n"
            f")"
        )


class InverseEnsembleWrapper:
    """
    Ensemble 逆向模型封装

    使用多个模型进行推理，并提供不确定性估计
    """

    def __init__(
        self,
        ensemble_dir: str,
        device: Optional[str] = None,
    ):
        """
        初始化 Ensemble 封装器

        Args:
            ensemble_dir: ensemble 训练输出目录
            device: 设备
        """
        self.ensemble_dir = Path(ensemble_dir)
        self.device = torch.device(device or ('cuda' if torch.cuda.is_available() else 'cpu'))

        # 加载 ensemble 配置
        config_file = self.ensemble_dir / "ensemble_config.json"
        if config_file.exists():
            with open(config_file, 'r') as f:
                self.ensemble_config = json.load(f)
        else:
            raise FileNotFoundError(f"找不到 ensemble 配置: {config_file}")

        # 加载所有模型
        self.models: List[InverseModelWrapper16x16] = []
        self._load_models()

        print(f"Ensemble 已加载: {len(self.models)} 个模型")

    def _load_models(self):
        """加载所有子模型"""
        num_models = self.ensemble_config.get('num_models', 5)

        for i in range(num_models):
            model_dir = self.ensemble_dir / f"model_{i}"
            checkpoint = model_dir / "best_model.pth"

            if checkpoint.exists():
                wrapper = InverseModelWrapper16x16(
                    checkpoint_path=str(checkpoint),
                    device=str(self.device),
                )
                self.models.append(wrapper)
            else:
                print(f"警告: 模型 {i} 不存在，跳过")

    @torch.no_grad()
    def infer(
        self,
        disp: np.ndarray,
        num_steps: Optional[int] = None,
    ) -> np.ndarray:
        """
        Ensemble 推理（投票）

        Args:
            disp: (2, 16, 16) 目标位移场

        Returns:
            material: (2, 15, 15) 投票后的材料分布
        """
        if len(self.models) == 0:
            raise RuntimeError("没有可用的模型")

        # 收集所有模型的预测
        predictions = []
        for model in self.models:
            pred = model.infer(disp, num_steps=num_steps)
            predictions.append(pred)

        # 投票（多数表决）
        predictions = np.stack(predictions, axis=0)  # (M, 2, 15, 15)
        # 对于二值材料，使用 > 0.5 * M 的投票
        material = (predictions.mean(axis=0) >= 0.5).astype(np.float32)
        material[1] = material[1] * 2.0  # Layer 1: {0, 1} -> {0, 2}

        return material

    @torch.no_grad()
    def infer_with_uncertainty(
        self,
        disp: np.ndarray,
        num_steps: Optional[int] = None,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        带不确定性估计的 Ensemble 推理

        Args:
            disp: (2, 16, 16) 目标位移场

        Returns:
            material: (2, 15, 15) 投票后的材料分布
            uncertainty: (2, 15, 15) 不确定性（预测方差）
        """
        if len(self.models) == 0:
            raise RuntimeError("没有可用的模型")

        # 收集所有模型的预测（未做 Layer 1 映射的原始值）
        predictions = []
        for model in self.models:
            pred = model.infer(disp, num_steps=num_steps)
            # 暂时不映射 Layer 1
            pred[1] = pred[1] / 2.0  # {0, 2} -> {0, 1}
            predictions.append(pred)

        predictions = np.stack(predictions, axis=0)  # (M, 2, 15, 15)

        # 投票结果
        material = (predictions.mean(axis=0) >= 0.5).astype(np.float32)
        material[1] = material[1] * 2.0  # Layer 1: {0, 1} -> {0, 2}

        # 不确定性（方差）
        uncertainty = predictions.var(axis=0)  # (2, 15, 15)

        return material, uncertainty

    @torch.no_grad()
    def sample_packet(
        self,
        disp: np.ndarray,
        num_samples_per_model: int = 1,
        num_steps: Optional[int] = None,
    ) -> Dict[str, np.ndarray]:
        """
        生成概率设计包 (Probabilistic Design Packet)

        用于不确定性感知的 GA 优化：
        - candidates: 多个候选解，用于初始化 GA 种群
        - anchor: 统计稳定的中心点，用于 trust region 正则
        - tolerance: 不确定性图，高不确定性区域允许更大的搜索范围

        Args:
            disp: (2, 16, 16) 目标位移场
            num_samples_per_model: 每个模型采样次数（扩散模型本身有随机性）
            num_steps: 采样步数

        Returns:
            dict with keys:
                - "candidates": (K, 2, 15, 15) K个候选材料分布
                - "anchor": (2, 15, 15) 统计稳定的中心点
                - "tolerance": (2, 15, 15) 归一化不确定性图 (0~1)
        """
        if len(self.models) == 0:
            raise RuntimeError("没有可用的模型")

        # 收集所有候选（概率与二值）
        candidates_prob = []
        candidates_output = []
        for model in self.models:
            for _ in range(num_samples_per_model):
                pred_prob_16 = model._sample_pred_prob_tensor(disp, num_steps=num_steps)  # (1,2,16,16) in [0,1]
                prob_15 = model._decode_output_prob(pred_prob_16)  # (2,15,15) in [0,1]

                thr = float(model.config.get("threshold", 0.5))
                pred_bin_16 = (pred_prob_16 >= thr).float()
                mat_15 = model._decode_output(pred_bin_16)  # (2,15,15), layer1 为 {0,2}

                candidates_prob.append(prob_15)
                candidates_output.append(mat_15)

        candidates_prob = np.stack(candidates_prob, axis=0).astype(np.float32)  # (K, 2, 15, 15)
        candidates_output = np.stack(candidates_output, axis=0).astype(np.float32)  # (K, 2, 15, 15) layer1 {0,2}

        # 计算 anchor: 统计平均 -> 阈值化
        mean_material = candidates_prob.mean(axis=0)  # (2, 15, 15)
        anchor = (mean_material >= 0.5).astype(np.float32)  # 阈值化
        anchor[1] = anchor[1] * 2.0  # Layer 1: {0, 1} -> {0, 2}

        # 计算 tolerance: 方差归一化到 0~1
        # 二值变量的最大方差是 0.25 (当 p=0.5 时)
        variance = candidates_prob.var(axis=0)  # (2, 15, 15)
        tolerance = np.clip(variance / 0.25, 0.0, 1.0)  # 归一化

        return {
            "candidates": candidates_output.astype(np.float32),
            "candidates_prob": candidates_prob.astype(np.float32),
            "anchor": anchor.astype(np.float32),
            "tolerance": tolerance.astype(np.float32),
        }

    def __repr__(self) -> str:
        return (
            f"InverseEnsembleWrapper(\n"
            f"  ensemble_dir='{self.ensemble_dir}',\n"
            f"  num_models={len(self.models)},\n"
            f"  device={self.device},\n"
            f")"
        )


# ============================================================
# 测试代码
# ============================================================

if __name__ == "__main__":
    print("InverseModelWrapper16x16 测试")
    print("=" * 50)

    # 测试输入
    disp = np.random.randn(2, 16, 16).astype(np.float32) * 0.1

    print(f"测试位移形状: {disp.shape}")
    print(f"位移范围: [{disp.min():.3f}, {disp.max():.3f}]")

    # 如果有实际 checkpoint，可以取消注释以下代码进行测试
    # inv = InverseModelWrapper16x16(
    #     checkpoint_path="E:/results/inverse_design/16x16/model_0/best_model.pth",
    # )
    # material = inv.infer(disp)
    # print(f"预测材料形状: {material.shape}")
    # print(f"Layer 0 唯一值: {np.unique(material[0])}")
    # print(f"Layer 1 唯一值: {np.unique(material[1])}")
