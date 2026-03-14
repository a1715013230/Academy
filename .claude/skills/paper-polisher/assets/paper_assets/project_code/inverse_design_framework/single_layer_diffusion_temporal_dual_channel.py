#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
单模型多通道时间序列扩散模型
同时预测两层材料分布

关键改变：
- 输入/输出通道数从1改为2（Layer 0 + Layer 1）
- Layer 1编码转换：训练时{0,2}→{0,1}，预测后恢复
- 联合损失函数处理两层目标
"""

import math
from typing import Optional, Tuple

import torch
import torch.nn as nn
import torch.nn.functional as F


class ConvBNAct(nn.Module):
    def __init__(self, in_ch, out_ch, drop=0.0):
        super().__init__()
        g = 32 if out_ch >= 32 else max(1, out_ch // 2)
        self.net = nn.Sequential(
            nn.Conv2d(in_ch, out_ch, 3, padding=1),
            nn.GroupNorm(g, out_ch),
            nn.SiLU(inplace=True),
            nn.Conv2d(out_ch, out_ch, 3, padding=1),
            nn.GroupNorm(g, out_ch),
            nn.SiLU(inplace=True),
            nn.Dropout(drop) if drop > 0 else nn.Identity(),
        )

    def forward(self, x):
        return self.net(x)


class Down(nn.Module):
    def __init__(self, in_ch, out_ch, drop=0.0):
        super().__init__()
        self.block = ConvBNAct(in_ch, out_ch, drop)
        self.pool = nn.Conv2d(out_ch, out_ch, 3, stride=2, padding=1)

    def forward(self, x):
        x = self.block(x)
        skip = x
        x = self.pool(x)
        return x, skip


class Up(nn.Module):
    def __init__(self, in_ch, out_ch, skip_ch, drop=0.0):
        super().__init__()
        self.up = nn.ConvTranspose2d(in_ch, out_ch, 2, stride=2)
        self.block = ConvBNAct(out_ch + skip_ch, out_ch, drop)

    def forward(self, x, skip):
        x = self.up(x)
        if x.shape[-2:] != skip.shape[-2:]:
            H, W = skip.shape[-2:]
            x = F.pad(x, (0, max(0, W - x.shape[-1]), 0, max(0, H - x.shape[-2])))
            x = x[..., :H, :W]
        x = torch.cat([x, skip], dim=1)
        return self.block(x)


class TimeEmbedding(nn.Module):
    def __init__(self, dim: int = 128):
        super().__init__()
        self.dim = dim
        self.lin1 = nn.Linear(dim, dim*4)
        self.act = nn.SiLU()
        self.lin2 = nn.Linear(dim*4, dim)

    def forward(self, t: torch.Tensor) -> torch.Tensor:
        half = self.dim // 2
        freqs = torch.exp(torch.linspace(0, math.log(10000), half, device=t.device))
        args = t.float().unsqueeze(1) * freqs.unsqueeze(0)
        emb = torch.cat([torch.sin(args), torch.cos(args)], dim=1)
        if emb.shape[1] < self.dim:
            emb = F.pad(emb, (0, self.dim - emb.shape[1]))
        return self.lin2(self.act(self.lin1(emb)))


class UNet2DTemporal(nn.Module):
    """支持时间序列条件和多通道输出的UNet"""
    def __init__(self, in_ch: int, out_ch: int = 2, base: int = 64, drop: float = 0.1, t_dim: int = 128):
        super().__init__()
        self.t_proj = nn.Linear(t_dim, base)
        self.in_block = ConvBNAct(in_ch, base, drop)
        self.down1 = Down(base, base*2, drop)
        self.down2 = Down(base*2, base*4, drop)
        self.mid = ConvBNAct(base*4, base*4, drop)
        self.up2 = Up(base*4, base*2, base*4, drop)
        self.up1 = Up(base*2, base, base*2, drop)
        self.out = nn.Conv2d(base, out_ch, 1)

    def forward(self, x, t_emb):
        t = self.t_proj(t_emb).unsqueeze(-1).unsqueeze(-1)
        x = self.in_block(x)
        x = x + t
        x, s1 = self.down1(x)
        x, s2 = self.down2(x)
        x = self.mid(x)
        x = self.up2(x, s2)
        x = self.up1(x, s1)
        return self.out(x)


def cosine_beta_schedule(timesteps: int, s: float = 0.008) -> torch.Tensor:
    steps = timesteps + 1
    x = torch.linspace(0, timesteps, steps, dtype=torch.float64)
    alphas_cumprod = torch.cos(((x / timesteps) + s) / (1 + s) * math.pi * 0.5) ** 2
    alphas_cumprod = alphas_cumprod / alphas_cumprod[0]
    betas = 1 - (alphas_cumprod[1:] / alphas_cumprod[:-1])
    return betas.to(torch.float32).clamp(1e-5, 0.999)


def extract(a: torch.Tensor, t: torch.Tensor, x_shape: torch.Size) -> torch.Tensor:
    out = a.gather(-1, t.long())
    return out.view(-1, 1, 1, 1).expand(x_shape)


class DualChannelConditionalDiffusionTemporal(nn.Module):
    """
    单模型多通道时间序列条件扩散模型

    同时预测两层材料分布：
    - Layer 0: {0, 1}
    - Layer 1: {0, 2}（训练时转换为{0,1}，预测后恢复）
    """

    def __init__(
        self,
        loss_type: str = "bce",
        objective: str = "x0",
        base_channels: int = 64,
        dropout: float = 0.1,
        timesteps: int = 1000,
        threshold: float = 0.5,
        n_frames: int = 5,
        channels_per_frame: int = 4,
        output_channels: int = 2,  # Layer 0 + Layer 1
    ):
        super().__init__()
        assert objective == "x0", "only x0 objective supported in this variant"
        assert loss_type in {"mse", "bce", "ce"}
        assert output_channels == 2, "only 2-channel output supported for dual-channel model"

        self.loss_type = loss_type
        self.objective = objective
        self.timesteps = timesteps
        self.threshold = threshold
        self.n_frames = n_frames
        self.channels_per_frame = channels_per_frame
        self.output_channels = output_channels

        # 条件是时序展平后的形状数据
        self.cond_channels = channels_per_frame * n_frames  # C*T
        # 输入 = 两层材料 + 时序条件
        self.in_channels = output_channels + self.cond_channels

        self.out_channels = output_channels  # 始终是2

        self.unet = UNet2DTemporal(self.in_channels, self.out_channels, base_channels, dropout, 128)

        self.t_embed = TimeEmbedding(128)
        self.register_buffer('k3', torch.ones(1, 1, 3, 3) / 9.0)

        betas = cosine_beta_schedule(timesteps)
        alphas = 1.0 - betas
        alphas_cumprod = torch.cumprod(alphas, dim=0)
        alphas_cumprod_prev = torch.cat([torch.tensor([1.0]), alphas_cumprod[:-1]], dim=0)

        self.register_buffer("betas", betas)
        self.register_buffer("alphas", alphas)
        self.register_buffer("alphas_cumprod", alphas_cumprod)
        self.register_buffer("alphas_cumprod_prev", alphas_cumprod_prev)
        self.register_buffer("sqrt_alphas_cumprod", torch.sqrt(alphas_cumprod))
        self.register_buffer("sqrt_one_minus_alphas_cumprod", torch.sqrt(1.0 - alphas_cumprod))
        self.register_buffer("posterior_variance", betas * (1.0 - alphas_cumprod_prev) / (1.0 - alphas_cumprod))
        self.register_buffer("posterior_log_variance", torch.log(torch.clamp(self.posterior_variance, min=1e-20)))
        self.register_buffer("posterior_mean_coef1", betas * torch.sqrt(alphas_cumprod_prev) / (1.0 - alphas_cumprod))
        self.register_buffer("posterior_mean_coef2", (1.0 - alphas_cumprod_prev) * torch.sqrt(alphas) / (1.0 - alphas_cumprod))

    def flatten_temporal_channels(self, x: torch.Tensor) -> torch.Tensor:
        """将时间维度展平到通道维度: (B, C, T, H, W) -> (B, C*T, H, W)"""
        B, C, T, H, W = x.shape
        return x.permute(0, 1, 3, 4, 2).contiguous().view(B, C*T, H, W)

    def q_sample(self, x0: torch.Tensor, t: torch.Tensor, noise: Optional[torch.Tensor] = None) -> torch.Tensor:
        if noise is None:
            noise = torch.randn_like(x0)
        return extract(self.sqrt_alphas_cumprod, t, x0.shape) * x0 + extract(self.sqrt_one_minus_alphas_cumprod, t, x0.shape) * noise

    def model_logits(self, x: torch.Tensor, t: torch.Tensor, cond: torch.Tensor) -> torch.Tensor:
        """
        模型前向传播

        Args:
            x: (B, 2, H, W) 两层材料
            t: (B,) 扩散时间步
            cond: (B, C*T, H, W) 条件输入
        """
        t_emb = self.t_embed(t)
        if cond.shape[-2:] != x.shape[-2:]:
            cond = F.interpolate(cond, size=x.shape[-2:], mode='bilinear', align_corners=False)
        x_in = torch.cat([x, cond], dim=1)
        return self.unet(x_in, t_emb)

    def logits_to_probs(self, logits: torch.Tensor) -> torch.Tensor:
        if self.loss_type in {"mse", "bce"}:
            return torch.sigmoid(logits)
        return F.softmax(logits, dim=1)

    def compute_loss(self, x0: torch.Tensor, cond: torch.Tensor,
                     w_layer0: float = 1.0,
                     w_layer1: float = 1.0) -> torch.Tensor:
        """
        计算加权联合损失（两层）

        改进：根据诊断结果，Layer 1原始数据类不平衡（74% vs 36%）
        可能导致梯度竞争。使用加权损失来平衡两层的学习。

        Args:
            x0: 两层目标材料 (B, 2, H, W)
                x0[:, 0] = Layer 0 {0, 1}
                x0[:, 1] = Layer 1 {0, 1}（已转换，预测后需恢复为{0,2}）
            cond: 条件输入 (B, C*T, H, W)
            w_layer0: Layer 0 的损失权重（建议值：1.0）
            w_layer1: Layer 1 的损失权重（建议值：0.95，基于原始类不平衡比例）
        """
        b = x0.shape[0]
        device = x0.device
        t = torch.randint(0, self.timesteps, (b,), device=device)
        noise = torch.randn_like(x0)
        x0_prob = x0.float()
        x_t = self.q_sample(x0_prob, t, noise)
        logits = self.model_logits(x_t, t, cond)

        if self.loss_type == "bce":
            # 分别计算两层损失，使用加权平均
            loss_layer0 = F.binary_cross_entropy_with_logits(logits[:, 0:1], x0_prob[:, 0:1])
            loss_layer1 = F.binary_cross_entropy_with_logits(logits[:, 1:2], x0_prob[:, 1:2])

            # 规范化权重
            total_weight = w_layer0 + w_layer1
            w0_norm = w_layer0 / total_weight
            w1_norm = w_layer1 / total_weight

            return w0_norm * loss_layer0 + w1_norm * loss_layer1

        elif self.loss_type == "mse":
            pred = torch.sigmoid(logits)
            return F.mse_loss(pred, x0_prob)

        else:  # ce
            y = (x0_prob > 0.5).long()
            return F.cross_entropy(logits, y)

    @torch.no_grad()
    def p_sample(self, x_t: torch.Tensor, t: torch.Tensor, cond: torch.Tensor, temperature: float = 1.0) -> torch.Tensor:
        logits = self.model_logits(x_t, t, cond)
        x0_prob = self.logits_to_probs(logits).clamp(0.0, 1.0)
        coef1 = extract(self.posterior_mean_coef1, t, x_t.shape)
        coef2 = extract(self.posterior_mean_coef2, t, x_t.shape)
        mean = coef1 * x0_prob + coef2 * x_t
        log_var = extract(self.posterior_log_variance, t, x_t.shape)
        if (t == 0).all():
            return mean
        noise = torch.randn_like(x_t) * temperature
        return mean + torch.exp(0.5 * log_var) * noise

    @torch.no_grad()
    def sample(
        self,
        cond: torch.Tensor,
        num_steps: Optional[int] = None,
        temperature: float = 1.0,
        threshold: float = 0.5,
        device: Optional[torch.device] = None,
    ) -> torch.Tensor:
        """
        采样两层材料分布

        Returns:
            (B, 2, H, W) 两层材料预测
            - [:, 0] = Layer 0 {0, 1}
            - [:, 1] = Layer 1 {0, 1}（需要映射回{0, 2}）
        """
        if device is None:
            device = next(self.parameters()).device
        cond = cond.to(device)
        b = cond.shape[0]
        h, w = cond.shape[-2:] if cond.shape[-2:] != (0, 0) else (16, 16)

        # 初始化两层
        x = torch.randn((b, 2, h, w), device=device)

        if num_steps is None or num_steps <= 0 or num_steps >= self.timesteps:
            steps = list(range(self.timesteps - 1, -1, -1))
        else:
            t_list = torch.linspace(self.timesteps - 1, 0, num_steps, dtype=torch.long, device=device)
            steps = t_list.tolist()

        for step in steps:
            t = torch.full((b,), int(step), device=device, dtype=torch.long)
            x = self.p_sample(x, t, cond, temperature)
            x = x.clamp(0.0, 1.0)

        # 二值化两层
        x = (x >= threshold).float()
        return x  # (B, 2, H, W)


def build_temporal_model(
    loss_type: str = "bce",
    objective: str = "x0",
    base_channels: int = 64,
    dropout: float = 0.1,
    timesteps: int = 1000,
    threshold: float = 0.5,
    n_frames: int = 5,
    channels_per_frame: int = 4,
    output_channels: int = 2,  # 多通道版本必须是2
) -> DualChannelConditionalDiffusionTemporal:
    """
    构建单模型多通道时间序列条件扩散模型

    Args:
        output_channels: 输出通道数（多通道版本必须是2）
    """
    assert output_channels == 2, "Dual-channel model must have output_channels=2"

    return DualChannelConditionalDiffusionTemporal(
        loss_type=loss_type,
        objective=objective,
        base_channels=base_channels,
        dropout=dropout,
        timesteps=timesteps,
        threshold=threshold,
        n_frames=n_frames,
        channels_per_frame=channels_per_frame,
        output_channels=output_channels,
    )
