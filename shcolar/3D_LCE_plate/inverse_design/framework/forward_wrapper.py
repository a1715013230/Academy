#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Forward model wrapper.

Loads a trained forward model (ResNet/UNet) from checkpoint + config.json
and provides a simple API:

    material (2, 15, 15)  ->  disp (2, 16, 16)

Material encoding is kept consistent with the forward training pipeline:
we reuse `forward.data.encode_materials_*` functions.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


class ForwardModelWrapper:
    """Wrapper around the trained forward model."""

    MATERIAL_GRID = (15, 15)
    DISP_GRID = (16, 16)

    def __init__(
        self,
        checkpoint_path: str,
        config_path: Optional[str] = None,
        config_dict: Optional[Dict] = None,
        device: Optional[str] = None,
        denormalize_output: bool = True,
    ) -> None:
        self.checkpoint_path = Path(checkpoint_path)
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.denormalize_output = denormalize_output  # 是否对输出进行反归一化

        # Load config
        if config_dict is not None:
            self.config = config_dict
        elif config_path is not None:
            self.config = json.loads(Path(config_path).read_text(encoding="utf-8"))
        else:
            cfg_file = self.checkpoint_path.parent / "config.json"
            if not cfg_file.exists():
                raise ValueError(
                    "config.json not found next to checkpoint; "
                    "please provide config_path or config_dict explicitly."
                )
            self.config = json.loads(cfg_file.read_text(encoding="utf-8"))

        # Make sure we can import `forward` package
        self._setup_import_path()

        # Build model and load weights + normalization
        self._load_model()
        self._load_normalization_params()

        # 变形坐标配置（从 config 读取，兼容旧配置）
        # 对应 forward 训练脚本中的 DISPLACEMENT_CONFIG['use_deformed_coords']
        self.use_deformed_coords = bool(self.config.get("use_deformed_coords", True))
        # 物理尺寸用于构建初始坐标（仅在 use_deformed_coords=True 时使用）
        self.physical_size = tuple(self.config.get("physical_size", (45.0, 45.0)))

        # 构建初始网格坐标（用于从变形坐标转回纯位移）
        if self.use_deformed_coords:
            self._build_initial_coords()

        print(f"[ForwardWrapper] Loaded checkpoint: {self.checkpoint_path}")
        print(f"[ForwardWrapper] Device: {self.device}")
        print(f"[ForwardWrapper] Denormalize output: {self.denormalize_output}")
        print(f"[ForwardWrapper] Use deformed coords: {self.use_deformed_coords}")
        if self.use_deformed_coords:
            print(f"[ForwardWrapper] Physical size: {self.physical_size}")
        enc_type = self.config.get(
            "material_encoding_type",
            self.config.get("material_encoding", "3channel"),
        )
        print(f"[ForwardWrapper] Material encoding type: {enc_type}")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _infer_first_conv_in_channels(self) -> Optional[int]:
        for module in self.model.modules():
            if isinstance(module, nn.Conv2d):
                return int(module.in_channels)
        return None

    def _build_initial_coords(self) -> None:
        """构建16x16网格的初始坐标（用于从变形坐标转回纯位移）"""
        h, w = self.DISP_GRID  # 16, 16
        length, width = self.physical_size  # (45.0, 45.0)

        # 构造初始网格坐标（均匀分布）
        xs = np.linspace(0.0, length, w)
        ys = np.linspace(0.0, width, h)
        grid_x, grid_y = np.meshgrid(xs, ys, indexing='xy')

        # 存储为 (2, H, W) 格式
        self.initial_coords = np.stack([grid_x, grid_y], axis=0).astype(np.float32)
        print(f"[ForwardWrapper] Built initial coords: shape={self.initial_coords.shape}, "
              f"x=[{grid_x.min():.1f}, {grid_x.max():.1f}], y=[{grid_y.min():.1f}, {grid_y.max():.1f}]")

    def _setup_import_path(self) -> None:
        """Add project root to sys.path so that `forward` can be imported."""
        here = Path(__file__).resolve()
        candidates = [
            here.parents[1],  # .../inverse_design
            here.parents[2],  # .../3D_LCE_plate
        ]

        project_root: Optional[Path] = None
        for cand in candidates:
            if (cand / "forward").exists():
                project_root = cand
                break

        if project_root is None:
            # Fallback: go two levels up
            project_root = here.parents[2]

        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))

    def _load_model(self) -> None:
        """Create forward model and load checkpoint weights."""
        try:
            from forward.models.ResNet import create_resnet_model
        except ImportError:
            # In case current working dir is already the project root
            from models.ResNet import create_resnet_model

        model_type = self.config.get("model_type", "unet16_resse_attn_medium")
        input_channels = self.config.get("input_channels", self.config.get("in_channels", 3))
        output_channels = self.config.get("output_channels", 2)

        print(
            f"[ForwardWrapper] Building model: type={model_type}, "
            f"in_channels={input_channels}, out_channels={output_channels}"
        )

        self.model = create_resnet_model(
            input_channels=input_channels,
            output_channels=output_channels,
            model_type=model_type,
        )

        ckpt = torch.load(self.checkpoint_path, map_location=self.device)
        state_dict = ckpt.get("model_state_dict", ckpt)
        self.model.load_state_dict(state_dict)
        self.model.to(self.device)
        self.model.eval()

    def _load_normalization_params(self) -> None:
        """Load displacement normalization params (mean/std) from config."""
        out_channels = int(self.config.get("output_channels", 2))

        disp_mean_cfg = self.config.get("disp_mean", 0.0)
        disp_std_cfg = self.config.get("disp_std", 1.0)

        def _to_list(val):
            """Helper: convert scalar / array-like to 1D Python list of float."""
            if isinstance(val, (list, tuple, np.ndarray)):
                arr = np.asarray(val, dtype=float).ravel().tolist()
            else:
                arr = [float(val)]
            return arr

        disp_mean_list = _to_list(disp_mean_cfg)
        disp_std_list = _to_list(disp_std_cfg)

        # Broadcast / trim to match out_channels
        if len(disp_mean_list) == 1:
            disp_mean_list = disp_mean_list * out_channels
        elif len(disp_mean_list) > out_channels:
            # 如果 config 中有多个值但模型只输出少数通道，只取前 out_channels 个
            disp_mean_list = disp_mean_list[:out_channels]
        elif len(disp_mean_list) != out_channels:
            disp_mean_list = (disp_mean_list * (out_channels // len(disp_mean_list) + 1))[:out_channels]

        if len(disp_std_list) == 1:
            disp_std_list = disp_std_list * out_channels
        elif len(disp_std_list) > out_channels:
            # 如果 config 中有多个值但模型只输出少数通道，只取前 out_channels 个
            disp_std_list = disp_std_list[:out_channels]
        elif len(disp_std_list) != out_channels:
            disp_std_list = (disp_std_list * (out_channels // len(disp_std_list) + 1))[:out_channels]

        self.disp_mean = torch.tensor(disp_mean_list, device=self.device, dtype=torch.float32).view(
            1, out_channels, 1, 1
        )
        self.disp_std = torch.tensor(disp_std_list, device=self.device, dtype=torch.float32).view(
            1, out_channels, 1, 1
        )

        print(f"[ForwardWrapper] Normalization params: out_channels={out_channels}, "
              f"disp_mean={disp_mean_list}, disp_std={disp_std_list}")

    # ------------------------------------------------------------------
    # Encoding / decoding
    # ------------------------------------------------------------------
    def _encode_material(self, material: np.ndarray) -> torch.Tensor:
        """
        Encode (2, 15, 15) material mask into model input tensor (1, C, H, W).

        The encoding matches the forward training pipeline:
        - material_encoding_type == '3channel': use encode_materials_3channel
        - '2channel' / '3channel_overlap': use corresponding encoders.
        """
        if material.shape == (2, *self.MATERIAL_GRID):
            material_chw = material
        elif material.shape == (*self.MATERIAL_GRID, 2):
            material_chw = material.astype(np.float32).transpose(2, 0, 1)
        else:
            raise ValueError(f"Expected material shape (2,15,15) or (15,15,2), got {material.shape}")

        try:
            from forward.data import (
                encode_materials_2channel,
                encode_materials_3channel,
                encode_materials_3channel_overlap,
            )
        except ImportError:
            from data import (
                encode_materials_2channel,
                encode_materials_3channel,
                encode_materials_3channel_overlap,
            )

        # Build raw material array [N, H, W, 2] compatible with forward encoders
        layer0 = material_chw[0].astype(np.float64)  # {0,1}
        layer1 = material_chw[1].astype(np.float64)  # {0,2} or {0,1}
        materials_raw = np.stack([layer0, layer1], axis=-1)      # (H, W, 2)
        materials_raw = materials_raw[None, ...]                 # (1, H, W, 2)

        encoding_type_raw = self.config.get(
            "material_encoding_type",
            self.config.get("material_encoding", "3channel"),
        )
        encoding_type = str(encoding_type_raw).strip().lower()
        if encoding_type == "3channel_overleap":
            encoding_type = "3channel_overlap"

        # matlab_2channel follows legacy behavior: no coordinate channels.
        use_coords = self.config.get(
            "use_coordinate_encoding",
            self.config.get("use_coords", False),
        )
        if encoding_type == "matlab_2channel":
            use_coords = False

        if encoding_type == "2channel":
            encoded, _ = encode_materials_2channel(materials_raw)
        elif encoding_type in ("3channel", "3channel_amp"):
            normalize_overlap = (encoding_type == "3channel")
            try:
                encoded, _ = encode_materials_3channel(materials_raw, normalize_overlap=normalize_overlap)
            except TypeError:
                encoded, _ = encode_materials_3channel(materials_raw)
                if not normalize_overlap:
                    overlap = (materials_raw[..., 0] > 0) & (materials_raw[..., 1] > 0)  # (1,H,W)
                    if np.any(overlap):
                        encoded[..., 1][overlap] = 1.0
                        encoded[..., 2][overlap] = 1.0
        elif encoding_type == "3channel_overlap":
            encoded, _ = encode_materials_3channel_overlap(materials_raw)
        elif encoding_type == "3channel_no_is":
            mats3, _ = encode_materials_3channel(materials_raw)
            encoded = np.asarray(mats3[..., 1:3], dtype=np.float64)
        elif encoding_type == "simple_shift":
            has_0deg = (materials_raw[..., 0] > 0).astype(np.float32)
            has_90deg = (materials_raw[..., 1] > 0).astype(np.float32)
            material_values = np.zeros_like(has_0deg, dtype=np.float32)
            material_values[has_0deg > 0] = 1.0
            # overlap keeps 90deg priority, consistent with training code
            material_values[has_90deg > 0] = 2.0
            encoded = (material_values - 1.0)[..., None].astype(np.float64)
        elif encoding_type == "matlab_2channel":
            encoded = np.asarray(materials_raw[..., :2], dtype=np.float64)
            sigma = self.config.get("matlab_material_sigma", None)
            mu = self.config.get("matlab_material_mu", None)
            if sigma is not None:
                sigma_v = float(sigma)
                if abs(sigma_v) < 1e-8:
                    sigma_v = 1.0
                if mu is None:
                    mu_v = float(np.mean(encoded))
                else:
                    mu_v = float(mu)
                encoded = (encoded - mu_v) / sigma_v
        else:
            encoded, _ = encode_materials_2channel(materials_raw)

        # encoded: (1, H, W, C) -> (C, H, W)
        encoded = encoded[0].astype(np.float32).transpose(2, 0, 1)

        # Optional coordinate channels
        if use_coords:
            # NOTE: 必须与 forward/train_orientation_z.py 中的坐标编码逻辑一致：
            # - x_norm, y_norm 初始在 [0,1]（原点在左下角）
            # - r_norm = sqrt(x^2 + y^2)，范围 [0, sqrt(2)]
            # 后续会统一映射到 [-1,1]（见下方 normalize）
            H, W = encoded.shape[1], encoded.shape[2]
            x_coords = np.linspace(0.0, 1.0, W, dtype=np.float32)           # 左→右
            y_coords = np.linspace(0.0, 1.0, H, dtype=np.float32)[::-1]     # 下→上（反转，使底部为0）
            X, Y = np.meshgrid(x_coords, y_coords)  # [H, W]
            R = np.sqrt(X ** 2 + Y ** 2).astype(np.float32)
            coords = np.stack([X, Y, R], axis=0).astype(np.float32)
            encoded = np.concatenate([encoded, coords], axis=0)

        # ------------------------------------------------------------------
        # 关键：输入归一化必须与训练脚本一致（否则推理会严重偏移）
        # ------------------------------------------------------------------
        # forward/train_orientation_z.py 中的材料归一化规则（节选）：
        # - 2channel: has_0deg/has_90deg: [0,1] -> [-1,1]
        # - 3channel: is_LCE: {0,1} -> {-1,1}；cos/sin 裁剪到 [-1,1]
        # - 3channel_overlap: 前3通道保持 {0,1}
        # - 坐标: x/y: [0,1] -> [-1,1]；r: [0,sqrt(2)] -> [-1,1]
        C = int(encoded.shape[0])
        if encoding_type == "2channel":
            if C >= 2:
                encoded[0:2] = encoded[0:2] * 2.0 - 1.0
            coord_start = 2
        elif encoding_type in ("3channel", "3channel_amp"):
            if C >= 1:
                encoded[0] = encoded[0] * 2.0 - 1.0
            if C >= 3:
                encoded[1] = np.clip(encoded[1], -1.0, 1.0)
                encoded[2] = np.clip(encoded[2], -1.0, 1.0)
            coord_start = 3
        elif encoding_type == "3channel_no_is":
            if C >= 2:
                encoded[0] = np.clip(encoded[0], -1.0, 1.0)
                encoded[1] = np.clip(encoded[1], -1.0, 1.0)
            coord_start = 2
        elif encoding_type == "simple_shift":
            if C >= 1:
                encoded[0] = encoded[0] * 2.0 - 1.0
            coord_start = 1
        elif encoding_type == "3channel_overlap":
            coord_start = 3
        elif encoding_type == "matlab_2channel":
            coord_start = 2
        else:
            # 兼容旧/未知配置：按 2channel 处理
            if C >= 2:
                encoded[0:2] = encoded[0:2] * 2.0 - 1.0
            coord_start = 2

        if use_coords and C >= coord_start + 3:
            encoded[coord_start] = encoded[coord_start] * 2.0 - 1.0
            encoded[coord_start + 1] = encoded[coord_start + 1] * 2.0 - 1.0
            r_max = float(np.sqrt(2.0))
            encoded[coord_start + 2] = (encoded[coord_start + 2] / r_max) * 2.0 - 1.0

        x = torch.from_numpy(encoded).unsqueeze(0).to(self.device)  # (1, C, H, W)

        # ------------------------------------------------------------------
        # Important: input grid size depends on model family.
        # - UNet16 family expects / enforces 16x16 internally, so we upsample inputs to target_h/target_w (usually 16).
        # - RN/ResNet family (e.g. rn11) is designed for 15x15 material encoding and uses a transpose-conv to reach 16x16.
        #   If we incorrectly upsample input to 16x16 here, rn11 will output 17x17 (off-by-one), breaking eval and coords subtraction.
        # ------------------------------------------------------------------
        model_type = str(self.config.get("model_type", "")).strip().lower()
        is_unet_family = ("unet" in model_type)
        if is_unet_family:
            target_h = int(self.config.get("target_height", 16))
            target_w = int(self.config.get("target_width", 16))
            if x.shape[-2:] != (target_h, target_w):
                # 与训练时 UNet 内部插值一致：bilinear
                x = F.interpolate(x, size=(target_h, target_w), mode="bilinear", align_corners=False)

        expected_in = self._infer_first_conv_in_channels()
        if expected_in is not None and int(x.shape[1]) != int(expected_in):
            raise ValueError(
                "ForwardModelWrapper channel mismatch: "
                f"encoded_channels={int(x.shape[1])}, expected_in_channels={int(expected_in)}. "
                f"material_encoding_type='{encoding_type_raw}', use_coordinate_encoding={bool(use_coords)}. "
                "Fix by ensuring inference uses the same encoding as training "
                "(e.g. 3channel/3channel_amp/2channel/simple_shift) "
                "and the same coordinate-encoding switch."
            )

        return x

    def _decode_output(self, output: torch.Tensor, denormalize: bool = True) -> np.ndarray:
        """Decode model output tensor into displacement array (2, 16, 16).

        Args:
            output: 模型输出 (1, C, H, W)
            denormalize: 是否进行反归一化（默认True，但如果目标位移也是归一化的则应设为False）

        注意：如果模型训练时使用了变形坐标 (use_deformed_coords=True)，
        输出会自动减去初始坐标，转换为纯位移。
        """
        if denormalize:
            # Denormalize: 将归一化的输出转回原始尺度
            output = output * self.disp_std + self.disp_mean  # (1, C, H, W)
        disp = output.squeeze(0).detach().cpu().numpy()   # (C, H, W)

        # Ensure 16x16 grid
        if disp.shape[1:] != self.DISP_GRID:
            disp_tensor = torch.from_numpy(disp).unsqueeze(0)
            disp_tensor = F.interpolate(
                disp_tensor, size=self.DISP_GRID, mode="bilinear", align_corners=False
            )
            disp = disp_tensor.squeeze(0).numpy()

        # 如果模型输出的是变形坐标，需要减去初始坐标得到纯位移
        if self.use_deformed_coords and hasattr(self, "initial_coords"):
            # initial_coords 只包含 XY 两个通道，只对前两个通道做修正
            if disp.shape[0] >= 2:
                coords = self.initial_coords
                if coords.shape[1:] != disp.shape[1:]:
                    coords_t = torch.from_numpy(coords).unsqueeze(0)
                    coords_t = F.interpolate(
                        coords_t, size=disp.shape[1:], mode="bilinear", align_corners=False
                    )
                    coords = coords_t.squeeze(0).numpy()
                disp[:2] = disp[:2] - coords

        return disp.astype(np.float32)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    @torch.no_grad()
    def predict(self, material: np.ndarray, denormalize: bool = None) -> np.ndarray:
        """Predict displacement for a single material (2, 15, 15).

        Args:
            material: 材料分布 (2, 15, 15)
            denormalize: 是否反归一化输出。None时使用实例默认设置。

        Returns:
            位移场 (2, 16, 16) 或 (1, 16, 16)
        """
        x = self._encode_material(material)
        self.model.eval()
        output = self.model(x)
        do_denorm = self.denormalize_output if denormalize is None else denormalize
        result = self._decode_output(output, denormalize=do_denorm)

        # 调试打印：检查输出范围（只打印前 3 次）
        if not hasattr(self, '_predict_count'):
            self._predict_count = 0
        self._predict_count += 1

        if self._predict_count <= 3:
            print(f"[ForwardWrapper.predict #{self._predict_count}] Output shape: {result.shape}, "
                  f"range: [{result.min():.6f}, {result.max():.6f}], "
                  f"mean: {result.mean():.6f}, std: {result.std():.6f}")

        return result

    @torch.no_grad()
    def predict_batch(self, materials: np.ndarray, denormalize: bool = None) -> np.ndarray:
        """Predict displacement for a batch of materials (N, 2, 15, 15).

        Args:
            materials: 材料分布批次 (N, 2, 15, 15)
            denormalize: 是否反归一化输出。None时使用实例默认设置。

        Returns:
            位移场批次 (N, 2, 16, 16)
        """
        assert materials.ndim == 4 and materials.shape[1:] == (2, *self.MATERIAL_GRID), \
            f"Expected (N, 2, 15, 15), got {materials.shape}"

        do_denorm = self.denormalize_output if denormalize is None else denormalize
        results = [self.predict(materials[i], denormalize=do_denorm) for i in range(materials.shape[0])]
        return np.stack(results, axis=0)

    def __repr__(self) -> str:
        encoding = self.config.get(
            "material_encoding_type",
            self.config.get("material_encoding", "3channel"),
        )
        return (
            "ForwardModelWrapper(\n"
            f"  checkpoint='{self.checkpoint_path}',\n"
            f"  device={self.device},\n"
            f"  encoding='{encoding}',\n"
            "  input: (2, 15, 15) -> output: (2, 16, 16)\n"
            ")"
        )


if __name__ == "__main__":
    # Simple sanity check (no real inference without a checkpoint)
    print("ForwardModelWrapper quick check")
    dummy = np.random.randint(0, 2, (2, 15, 15)).astype(np.float32)
    dummy[1] *= 2
    print("dummy material shape:", dummy.shape)
    print("Layer0 unique:", np.unique(dummy[0]))
    print("Layer1 unique:", np.unique(dummy[1]))
    print("Instantiate this class with a real checkpoint_path to run predictions.")
