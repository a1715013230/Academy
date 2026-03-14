#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
梯度优化器 - 连续放宽 + 梯度下降优化材料分布

功能：
- 将离散材料 {0,1}/{0,2} 放宽为连续概率 [0,1]
- 使用梯度下降优化数据误差 + Trust正则 + TV正则
- 最终阈值化回到离散材料

使用方法：
    from optimizer_grad import refine_with_grad
    mat_final, disp_final, final_err = refine_with_grad(
        forward_model, target_disp, init_material,
        n_steps=300, lr=0.1,
    )
"""

from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
from typing import Dict, Tuple, Optional
from dataclasses import dataclass


@dataclass
class GradConfig:
    """梯度优化配置"""
    n_steps: int = 300          # 优化步数
    lr: float = 0.1             # 学习率
    lambda_trust: float = 0.1   # Trust 正则系数（惩罚偏离初值）
    lambda_tv: float = 0.05     # TV 正则系数（惩罚高频噪声）
    # 退火与离散化（可选增强）
    temp_start: float = 1.0     # sigmoid 温度起点（越小越接近硬阈值）
    temp_end: float = 1.0       # sigmoid 温度终点（<1 会更“二值化”）
    lambda_binarize: float = 0.0  # 二值化惩罚系数（最小化 p*(1-p)，推动 p->0/1）
    verbose: bool = False       # 是否打印中间结果
    tolerance_map: Optional[np.ndarray] = None  # (2, 15, 15) 像素级不确定性权重 [0,1]


def tv_loss(m: torch.Tensor) -> torch.Tensor:
    """
    Total Variation 正则化 - 惩罚材料分布的高频变化

    Args:
        m: (2, 15, 15) 连续材料概率

    Returns:
        TV loss 标量
    """
    diff_row = (m[:, 1:, :] - m[:, :-1, :]).abs()
    diff_col = (m[:, :, 1:] - m[:, :, :-1]).abs()
    return diff_row.mean() + diff_col.mean()


def encode_material_torch(
    m: torch.Tensor,
    target_size: Tuple[int, int] = (16, 16),
) -> torch.Tensor:
    """
    把 (2, 15, 15) 连续材料映射到前向模型输入 (1, 3, H, W)

    编码方式与 3channel 一致：[is_LCE, orient_cos, orient_sin]
    - is_LCE: layer0 + layer1 (是否为LCE材料)
    - orient_cos: layer0 (0° LCE概率)
    - orient_sin: layer1 (90° LCE概率)

    Args:
        m: (2, 15, 15) 连续材料，layer0 ∈ [0,1]，layer1 ∈ [0,1]
        target_size: 目标尺寸 (H, W)

    Returns:
        (1, 3, H, W) 编码后的材料张量
    """
    layer0 = m[0].clamp(0.0, 1.0)  # 0° LCE 概率
    layer1 = m[1].clamp(0.0, 1.0)  # 90° LCE 概率

    is_LCE = (layer0 + layer1).clamp(0.0, 1.0)
    orient_cos = layer0
    orient_sin = layer1

    encoded = torch.stack([is_LCE, orient_cos, orient_sin], dim=0).unsqueeze(0)  # (1, 3, 15, 15)

    # Resize 到目标尺寸
    if encoded.shape[-2:] != target_size:
        encoded = F.interpolate(encoded, size=target_size, mode="nearest")

    return encoded  # (1, 3, H, W)


def refine_with_grad(
    forward_model,  # ForwardModelWrapper
    target_disp: np.ndarray,        # (C, 16, 16)
    init_material: np.ndarray,      # (2, 15, 15), layer0∈{0,1}, layer1∈{0,2}
    n_steps: int = 300,
    lr: float = 0.1,
    lambda_trust: float = 0.1,
    lambda_tv: float = 0.05,
    temp_start: float = 1.0,
    temp_end: float = 1.0,
    lambda_binarize: float = 0.0,
    verbose: bool = False,
    tolerance_map: Optional[np.ndarray] = None,  # (2, 15, 15) 像素级不确定性 [0,1]
    return_history: bool = False,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    使用梯度下降优化材料分布

    将离散材料放宽为连续概率，用梯度下降优化以下目标：
        L = L_data + λ_trust * L_trust + λ_tv * L_tv + λ_bin * L_bin

    其中：
    - L_data: 预测位移与目标位移的 L2 归一化误差
    - L_trust: 当前材料与初始材料的 MSE (防止偏离太远)
      - 如果提供 tolerance_map：高不确定区域弱约束，低不确定区域强约束
      - trust_weight = (1 - tolerance_map)，即 tolerance 越高越允许修改
    - L_tv: Total Variation (防止高频噪声)
    - L_bin: 二值化惩罚，L_bin = mean(p*(1-p))，推动 p -> {0,1}，降低最终阈值化导致的性能回退（可选）

    退火（可选）：
    - 使用 m_prob = sigmoid(logits / temp)，并让 temp 从 temp_start 退火到 temp_end。
      temp 越小越接近“硬阈值”，更利于收敛到可二值化的材料分布。

    Args:
        forward_model: ForwardModelWrapper 实例
        target_disp: (C, 16, 16) 目标位移（纯位移；如果前向模型使用变形坐标，
                     则应为已减去初始坐标后的位移）
        init_material: (2, 15, 15) 初始材料，layer0∈{0,1}, layer1∈{0,2}
        n_steps: 优化步数
        lr: 学习率
        lambda_trust: Trust 正则系数
        lambda_tv: TV 正则系数
        temp_start/temp_end: sigmoid 温度退火（不启用时可保持 1.0）
        lambda_binarize: 二值化惩罚系数（不启用时设为 0.0）
        verbose: 是否打印中间结果
        tolerance_map: (2, 15, 15) 像素级不确定性 [0,1]
                       - 1.0 表示高不确定（允许大幅修改）
                       - 0.0 表示低不确定（强约束保持原值）
                       - None 时使用均匀权重（等价于原逻辑）

    Returns:
        mat_final: (2, 15, 15) 优化后的离散材料
        disp_final: (C, 16, 16) 优化后材料对应的预测位移
        final_err: 最终的 L2 归一化误差
        若 return_history=True：额外返回 history（每一步的 loss/data_err/trust/tv 等曲线，便于可视化）
    """
    device = forward_model.device

    # 把初始材料转成 [0,1] 概率形式
    m0 = torch.from_numpy(init_material.astype(np.float32)).to(device)
    m0_prob = m0.clone()
    m0_prob[1] = m0_prob[1] / 2.0  # {0,2} -> {0,1}

    # 用 logits 做参数，便于约束到 [0,1]
    eps = 1e-3
    p0 = m0_prob.clamp(eps, 1 - eps)
    logits = torch.log(p0 / (1 - p0))
    logits = torch.nn.Parameter(logits)

    optimizer = torch.optim.Adam([logits], lr=lr)

    # 准备目标位移
    target_np = target_disp.astype(np.float32)
    if target_np.ndim == 2:
        # (H, W) -> (1, H, W)
        target_np = target_np[None, ...]
    if target_np.ndim != 3:
        raise ValueError(f"target_disp 期望为 2D 或 3D 数组，实际 {target_np.ndim}D, shape={target_np.shape}")

    target = torch.from_numpy(target_np).to(device).unsqueeze(0)  # (1, C, H, W)
    out_channels = target.shape[1]

    # 检查与前向模型输出通道一致
    if hasattr(forward_model, "disp_mean"):
        model_out_channels = int(forward_model.disp_mean.shape[1])
        if model_out_channels != out_channels:
            raise ValueError(
                f"target_disp 通道数 {out_channels} 与前向模型输出通道数 {model_out_channels} 不一致"
            )

    # 初始材料概率（用于 trust 正则）
    init_prob = m0_prob.clone()

    # 像素级 trust 权重：tolerance 越高，允许修改越多（权重越低）
    trust_weight: Optional[torch.Tensor] = None
    if tolerance_map is not None:
        tol_np = np.asarray(tolerance_map, dtype=np.float32)
        if tol_np.ndim == 2:
            tol_np = np.stack([tol_np, tol_np], axis=0)
        elif tol_np.ndim == 3 and tol_np.shape[0] == 1:
            tol_np = np.repeat(tol_np, repeats=2, axis=0)
        if tol_np.shape != (2, 15, 15):
            raise ValueError(f"tolerance_map 期望为 (2,15,15) 或 (15,15)，实际 {tol_np.shape}")
        tol = torch.from_numpy(tol_np).to(device)
        # trust_weight = 1 - tolerance: 高不确定区域权重低（弱约束），低不确定区域权重高（强约束）
        trust_weight = (1.0 - tol).clamp(0.0, 1.0)
        if verbose:
            print(
                f"  [GradOpt] 使用像素级 trust 权重: "
                f"min={trust_weight.min().item():.3f}, max={trust_weight.max().item():.3f}, mean={trust_weight.mean().item():.3f}"
            )

    # 初始坐标（仅在 use_deformed_coords=True 时使用）
    use_deformed_coords = getattr(forward_model, "use_deformed_coords", False)
    init_coords = None
    if use_deformed_coords and hasattr(forward_model, "initial_coords"):
        init_coords = torch.from_numpy(
            forward_model.initial_coords.astype(np.float32)
        ).to(device).unsqueeze(0)  # (1, 2, H, W)

    # 获取标准化参数
    disp_mean = forward_model.disp_mean  # (1, C, 1, 1)
    disp_std = forward_model.disp_std    # (1, C, 1, 1)

    target_size = forward_model.DISP_GRID  # (16, 16)

    best_data_err = float("inf")
    best_loss = float("inf")
    best_logits_data = logits.data.clone()
    best_logits_loss = logits.data.clone()

    history: Optional[Dict[str, list]] = None
    if return_history:
        history = {
            "step": [],
            "temp": [],
            "loss": [],
            "data_err": [],
            "trust": [],
            "tv": [],
            "binarize": [],
        }

    def _temp_at(step: int) -> float:
        t0 = float(max(1e-4, temp_start))
        t1 = float(max(1e-4, temp_end))
        if n_steps <= 1:
            return t1
        # 几何退火：温度按比例衰减，数值更稳定
        r = float(step) / float(n_steps - 1)
        return float(t0 * ((t1 / t0) ** r))

    def _binarize_from_logits(logits_tensor: torch.Tensor, temp: float) -> np.ndarray:
        p = torch.sigmoid(logits_tensor / float(max(1e-4, temp))).detach().cpu().numpy()  # (2,15,15)
        mat = np.zeros_like(init_material, dtype=np.float32)
        mat[0] = (p[0] > 0.5).astype(np.float32)
        mat[1] = (p[1] > 0.5).astype(np.float32) * 2.0
        return mat

    for step in range(n_steps):
        optimizer.zero_grad()

        temp = _temp_at(step)
        m_prob = torch.sigmoid(logits / temp)  # (2, 15, 15), [0,1]
        x = encode_material_torch(m_prob, target_size)  # (1, 3, 16, 16)

        # 前向推理（直接调用底层模型，输出仍为归一化坐标/位移）
        y = forward_model.model(x)  # (1, C, H, W) 归一化输出

        # 反归一化
        y = y * disp_std + disp_mean

        # 如果使用变形坐标，需要减去初始坐标得到纯位移
        if use_deformed_coords and init_coords is not None:
            coords = init_coords
            if coords.shape[-2:] != y.shape[-2:]:
                coords = F.interpolate(coords, size=y.shape[-2:], mode="bilinear", align_corners=False)
            # 只对 XY 两个通道做修正
            if coords.shape[1] == 2 and y.shape[1] >= 2:
                y[:, :2, :, :] = y[:, :2, :, :] - coords
            else:
                y = y - coords  # 兜底（理论上不会走到这里）

        # 数据误差（L2 归一化）
        diff = y - target
        data_error = torch.linalg.norm(diff) / (torch.linalg.norm(target) + 1e-8)

        # Trust 正则（惩罚偏离初值）
        # 如果有 tolerance_map，使用像素级权重：高不确定区域弱约束
        diff2 = (m_prob - init_prob).pow(2)
        if trust_weight is not None:
            denom = trust_weight.sum().clamp_min(1e-8)
            trust = (diff2 * trust_weight).sum() / denom
        else:
            trust = diff2.mean()

        # TV 正则（惩罚高频噪声）
        tv = tv_loss(m_prob)

        # 二值化惩罚：最小化 p*(1-p)，推动 p -> {0,1}，减小最后阈值化的性能损失
        if lambda_binarize > 0:
            binarize = (m_prob * (1.0 - m_prob)).mean()
        else:
            binarize = torch.zeros((), device=device)

        # 总损失
        loss = data_error + lambda_trust * trust + lambda_tv * tv + lambda_binarize * binarize
        loss.backward()
        optimizer.step()

        # 记录最佳
        with torch.no_grad():
            current_data_err = float(data_error.item())
            current_loss = float(loss.item())
            if current_data_err < best_data_err:
                best_data_err = current_data_err
                best_logits_data = logits.data.clone()
            if current_loss < best_loss:
                best_loss = current_loss
                best_logits_loss = logits.data.clone()

            if history is not None:
                history["step"].append(int(step))
                history["temp"].append(float(temp))
                history["loss"].append(float(current_loss))
                history["data_err"].append(float(current_data_err))
                history["trust"].append(float(trust.item()))
                history["tv"].append(float(tv.item()))
                history["binarize"].append(float(binarize.item()))

        if verbose and (step % 50 == 0 or step == n_steps - 1):
            print(
                f"  Step {step:4d}: loss={loss.item():.4f}, data_err={data_error.item():.4f}, "
                f"trust={trust.item():.4f}, tv={tv.item():.4f}, bin={binarize.item():.4f}, temp={temp:.3f}"
            )

    # 结束后在“离散空间”比较：best_data vs best_loss（阈值化后哪个更好）
    mat_a = _binarize_from_logits(best_logits_data, temp=float(temp_end))
    mat_b = _binarize_from_logits(best_logits_loss, temp=float(temp_end))

    disp_a = forward_model.predict(mat_a)  # (C,16,16)
    err_a = float(np.linalg.norm(disp_a - target_disp) / (np.linalg.norm(target_disp) + 1e-8))
    disp_b = forward_model.predict(mat_b)  # (C,16,16)
    err_b = float(np.linalg.norm(disp_b - target_disp) / (np.linalg.norm(target_disp) + 1e-8))

    if err_b < err_a:
        mat_final, disp_final, final_err = mat_b, disp_b, err_b
    else:
        mat_final, disp_final, final_err = mat_a, disp_a, err_a

    if verbose:
        print(f"  Final binary error: {final_err:.4f} ({final_err:.2%})")

    if history is not None:
        hist_np: Dict[str, np.ndarray] = {k: np.asarray(v) for k, v in history.items()}
        hist_np["best_data_err"] = np.asarray([best_data_err], dtype=np.float32)
        hist_np["best_loss"] = np.asarray([best_loss], dtype=np.float32)
        hist_np["final_err"] = np.asarray([final_err], dtype=np.float32)
        hist_np["final_err_a"] = np.asarray([err_a], dtype=np.float32)
        hist_np["final_err_b"] = np.asarray([err_b], dtype=np.float32)
        return mat_final, disp_final, final_err, hist_np

    return mat_final, disp_final, final_err


def refine_with_grad_from_config(
    forward_model,
    target_disp: np.ndarray,
    init_material: np.ndarray,
    config: GradConfig,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    使用 GradConfig 配置的梯度优化

    Args:
        forward_model: ForwardModelWrapper 实例
        target_disp: (C, 16, 16) 目标位移
        init_material: (2, 15, 15) 初始材料
        config: GradConfig 配置（支持 tolerance_map 像素级权重）

    Returns:
        mat_final, disp_final, final_err
    """
    return refine_with_grad(
        forward_model=forward_model,
        target_disp=target_disp,
        init_material=init_material,
        n_steps=config.n_steps,
        lr=config.lr,
        lambda_trust=config.lambda_trust,
        lambda_tv=config.lambda_tv,
        temp_start=config.temp_start,
        temp_end=config.temp_end,
        lambda_binarize=config.lambda_binarize,
        verbose=config.verbose,
        tolerance_map=config.tolerance_map,
    )


def refine_with_grad_from_config_detailed(
    forward_model,
    target_disp: np.ndarray,
    init_material: np.ndarray,
    config: GradConfig,
) -> Tuple[np.ndarray, np.ndarray, float, Dict[str, np.ndarray]]:
    """与 refine_with_grad_from_config 相同，但额外返回每一步的历史曲线（用于论文可视化）。"""
    mat, disp, err, hist = refine_with_grad(
        forward_model=forward_model,
        target_disp=target_disp,
        init_material=init_material,
        n_steps=config.n_steps,
        lr=config.lr,
        lambda_trust=config.lambda_trust,
        lambda_tv=config.lambda_tv,
        temp_start=config.temp_start,
        temp_end=config.temp_end,
        lambda_binarize=config.lambda_binarize,
        verbose=config.verbose,
        tolerance_map=config.tolerance_map,
        return_history=True,
    )
    return mat, disp, float(err), hist


if __name__ == "__main__":
    # 简单测试
    print("GradientOptimizer 测试")
    print("-" * 50)

    # 创建随机测试数据
    dummy_material = np.random.randint(0, 2, (2, 15, 15)).astype(np.float32)
    dummy_material[1] *= 2  # layer1 ∈ {0, 2}

    print(f"dummy material shape: {dummy_material.shape}")
    print(f"Layer0 unique: {np.unique(dummy_material[0])}")
    print(f"Layer1 unique: {np.unique(dummy_material[1])}")

    # 测试 TV loss
    m_test = torch.randn(2, 15, 15)
    tv = tv_loss(m_test)
    print(f"TV loss test: {tv.item():.4f}")

    # 测试编码
    m_prob = torch.rand(2, 15, 15)
    encoded = encode_material_torch(m_prob, (16, 16))
    print(f"Encoded shape: {encoded.shape}")

    print("\n要运行完整测试，请提供 ForwardModelWrapper 实例。")
