#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
16×16 逆向设计数据加载器

适配前向模型的 15×15 材料 / 16×16 位移场格式

数据格式：
- 材料分布 (design): (N, 2, 15, 15) - 两层材料
- 位移场 (shape): (N, C, T, 16, 16) - 多通道时序位移

支持的输入格式：
1. 构建后的 16×16 逆向数据集（推荐）
   - 来自 build_inverse_dataset_16x16_from_forward.py
   - 格式：MAT 或 NPZ

2. 原始前向 61×61 数据集（自动下采样）
   - 自动检测并下采样到 16×16
   - 与 build 脚本使用相同的下采样规则
"""

import json
import numpy as np
import torch
from torch.utils.data import Dataset, DataLoader
from scipy.io import loadmat
from typing import Dict, Tuple, Optional, List, Union
from pathlib import Path


# ============================================================
# 工具函数
# ============================================================

def downsample_field_61_to_16(field: np.ndarray) -> np.ndarray:
    """
    将 61×61 位移场下采样到 16×16

    下采样规则：step = (61-1)/(16-1) = 4
    采样点：[0, 4, 8, 12, ..., 60]

    Args:
        field: (61, 61, N) 或 (61, 61) 格式的场数据

    Returns:
        (16, 16, N) 或 (16, 16) 下采样后的场数据
    """
    step = 4  # (61-1) / (16-1) = 4

    if field.ndim == 2:
        return field[::step, ::step]
    elif field.ndim == 3:
        return field[::step, ::step, :]
    else:
        raise ValueError(f"不支持的场维度: {field.ndim}")


# ============================================================
# 数据增强
# ============================================================

class DataAugmentationTemporal16x16:
    """
    16×16 版本的时间序列数据增强类

    支持的增强操作：
    - flip_x: 水平翻转
    - flip_y: 垂直翻转
    - swap_xy: 交换 XY 轴（同时交换 disp_x 和 disp_y 通道）
    """

    def __init__(self,
                 flip_prob: float = 0.5,
                 swap_xy_prob: float = 0.3):
        """
        初始化数据增强参数

        Args:
            flip_prob: X、Y 方向翻转概率
            swap_xy_prob: XY 轴交换概率
        """
        self.flip_prob = flip_prob
        self.swap_xy_prob = swap_xy_prob

    def __call__(self, design_data: torch.Tensor,
                 shape_data: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        执行数据增强

        Args:
            design_data: 材料分布 (2, H_d, W_d)
            shape_data: 形状数据 (C, T, H_s, W_s)

        Returns:
            增强后的 (design_data, shape_data)
        """
        # 1. 随机水平翻转 (flip_x)
        if torch.rand(1).item() < self.flip_prob:
            design_data = torch.flip(design_data, dims=[-1])
            shape_data = torch.flip(shape_data, dims=[-1])
            # X 方向翻转后，disp_x 需要取反
            # 注：z-only (C=1) 时不应取反，这里仅在至少有 XY 两通道时处理 disp_x
            if shape_data.shape[0] >= 2:
                shape_data[0] = -shape_data[0]

        # 2. 随机垂直翻转 (flip_y)
        if torch.rand(1).item() < self.flip_prob:
            design_data = torch.flip(design_data, dims=[-2])
            shape_data = torch.flip(shape_data, dims=[-2])
            # Y 方向翻转后，disp_y 需要取反
            if shape_data.shape[0] >= 2:
                shape_data[1] = -shape_data[1]

        # 3. 随机 XY 交换 (swap_xy)
        if torch.rand(1).item() < self.swap_xy_prob:
            # 转置空间维度
            design_data = torch.transpose(design_data, -2, -1)
            shape_data = torch.transpose(shape_data, -2, -1)

            # 交换 disp_x 和 disp_y 通道
            if shape_data.shape[0] >= 2:
                temp = shape_data[0].clone()
                shape_data[0] = shape_data[1]
                shape_data[1] = temp

        return design_data, shape_data


# ============================================================
# 数据集类
# ============================================================

class LceDatasetTemporal16x16(Dataset):
    """
    16×16 版本的时间序列数据集

    网格配置：
    - 材料网格: 15×15
    - 位移网格: 16×16

    输出格式：
    - design: (2, 15, 15) 两层材料分布
    - shape: (C, T, 16, 16) 时序位移场，C=2 (disp_x, disp_y)，T=帧数
    """

    # 期望的网格尺寸
    MATERIAL_GRID = (15, 15)
    SHAPE_GRID_16 = (16, 16)
    SHAPE_GRID_61 = (61, 61)

    def __init__(self,
                 data_path: Union[str, List[str]],
                 frame_indices: List[int] = [0],
                 channels_per_frame: int = None,  # None 表示自动从 displacement_keys 推断
                 displacement_keys: Optional[List[str]] = None,  # 新增：指定要用的位移键
                 max_samples: Optional[int] = None,
                 enable_augmentation: bool = False,
                 augment_prob: float = 0.5):
        """
        初始化数据集

        Args:
            data_path: MAT 或 NPZ 文件路径
            frame_indices: 要加载的帧索引（默认只用最终帧 [0]）
            channels_per_frame: 每帧的通道数（默认从 displacement_keys 自动推断）
            displacement_keys: 指定要用的位移键列表，例如 ['disp_abs_x', 'disp_abs_y'] 或 ['disp_corot_z_16x16']
            max_samples: 最大样本数限制
            enable_augmentation: 是否启用数据增强
            augment_prob: 增强概率
        """
        self.data_path = data_path
        self.data_sources = self._resolve_data_sources(data_path)
        self.frame_indices = frame_indices
        self.n_frames = len(frame_indices)
        self.max_samples = max_samples

        # 位移键配置
        self.displacement_keys = displacement_keys  # 用户指定的键，None 表示自动检测

        # 通道数：如果指定了 displacement_keys，从中推断；否则用 channels_per_frame 或默认 2
        if displacement_keys is not None:
            self.channels_per_frame = len(displacement_keys)
        elif channels_per_frame is not None:
            self.channels_per_frame = channels_per_frame
        else:
            self.channels_per_frame = 2  # 默认 XY 两通道

        # 数据增强
        if enable_augmentation:
            self.augmentor = DataAugmentationTemporal16x16(
                flip_prob=augment_prob,
                swap_xy_prob=augment_prob * 0.5
            )
        else:
            self.augmentor = None

        self.training = False
        self._auto_downsampled = False  # 标记是否进行了自动下采样

        # 加载数据
        self._load_data()

    def _resolve_data_sources(self, data_path: Union[str, List[str]]) -> List[Path]:
        """Support a single npz/mat, a path list, or a chunk-manifest json."""
        if isinstance(data_path, (list, tuple)):
            return [Path(p) for p in data_path]

        path = Path(data_path)
        if path.suffix.lower() != '.json':
            return [path]

        with open(path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)

        chunk_files = manifest.get('chunk_files') or manifest.get('files') or manifest.get('data_paths')
        if not chunk_files:
            raise ValueError(f'Manifest missing chunk_files/files/data_paths: {path}')

        resolved = []
        for item in chunk_files:
            item_path = Path(item)
            if not item_path.is_absolute():
                item_path = path.parent / item_path
            resolved.append(item_path)
        return resolved

    def _load_data(self):
        """Load one or more inverse-data sources and concatenate them."""
        print(f"\nLoading inverse data sources: {len(self.data_sources)}")
        print(f"  frame_indices: {self.frame_indices} (n_frames={self.n_frames})")

        materials_list = []
        shapes_list = []
        total_loaded = 0

        for idx, source_path in enumerate(self.data_sources, start=1):
            print(f"\n[source {idx}/{len(self.data_sources)}] {source_path}")
            if not source_path.exists():
                raise FileNotFoundError(f'Data file not found: {source_path}')

            source_materials, source_shapes = self._load_source_file(source_path)

            if self.max_samples is not None:
                remaining = self.max_samples - total_loaded
                if remaining <= 0:
                    break
                if len(source_materials) > remaining:
                    source_materials = source_materials[:remaining]
                    source_shapes = source_shapes[:remaining]

            materials_list.append(source_materials)
            shapes_list.append(source_shapes)
            total_loaded += len(source_materials)
            print(f"  loaded samples: {len(source_materials)} | running total: {total_loaded}")

            if self.max_samples is not None and total_loaded >= self.max_samples:
                break

        if not materials_list:
            raise ValueError('No inverse data source was loaded successfully')

        if len(materials_list) == 1:
            self.materials = materials_list[0]
            self.shapes = shapes_list[0]
        else:
            self.materials = np.concatenate(materials_list, axis=0)
            self.shapes = np.concatenate(shapes_list, axis=0)

        self._validate_shapes()

        print("\nFinal dataset layout:")
        print(f"  design: {self.materials.shape} -> (N, 2, {self.MATERIAL_GRID[0]}, {self.MATERIAL_GRID[1]})")
        print(f"  shape:  {self.shapes.shape} -> (N, {self.channels_per_frame}, {self.n_frames}, {self.SHAPE_GRID_16[0]}, {self.SHAPE_GRID_16[1]})")
        print(f"  total samples: {len(self.materials)}")

        if self._auto_downsampled:
            print('  [note] displacement fields were auto-downsampled from 61x61 to 16x16')

    def _validate_shapes(self):
        """Validate loaded material and displacement shapes."""
        expected_mat_shape = (None, 2, self.MATERIAL_GRID[0], self.MATERIAL_GRID[1])
        actual_mat_shape = self.materials.shape
        if actual_mat_shape[1:] != expected_mat_shape[1:]:
            raise ValueError(
                f"Material shape mismatch. Expected (N, 2, {self.MATERIAL_GRID[0]}, {self.MATERIAL_GRID[1]}), got {actual_mat_shape}"
            )

        expected_shape_shape = (None, self.channels_per_frame, self.n_frames,
                                self.SHAPE_GRID_16[0], self.SHAPE_GRID_16[1])
        actual_shape_shape = self.shapes.shape
        if actual_shape_shape[1:] != expected_shape_shape[1:]:
            raise ValueError(
                'Displacement shape mismatch. '
                f'Expected (N, {self.channels_per_frame}, {self.n_frames}, {self.SHAPE_GRID_16[0]}, {self.SHAPE_GRID_16[1]}), '
                f'got {actual_shape_shape}. '
                'Build the inverse dataset with build_inverse_dataset_16x16_from_forward.py first.'
            )

        if len(self.materials) != len(self.shapes):
            raise ValueError(
                f"Sample count mismatch between materials and shapes: {len(self.materials)} vs {len(self.shapes)}"
            )

    def _load_source_file(self, source_path: Path) -> Tuple[np.ndarray, np.ndarray]:
        suffix = source_path.suffix.lower()
        if suffix == '.mat':
            return self._load_from_mat(source_path)
        if suffix == '.npz':
            return self._load_from_npz(source_path)
        raise ValueError(f'Unsupported file suffix: {suffix}. Expected .mat or .npz')

    def _load_from_mat(self, source_path: Path) -> Tuple[np.ndarray, np.ndarray]:
        """Load a single MAT source."""
        mat_data = loadmat(str(source_path))
        available_keys = [k for k in mat_data.keys() if not k.startswith('__')]
        print(f"  MAT keys: {available_keys}")

        if 'inBinary' not in mat_data:
            raise ValueError(f"'inBinary' not found in MAT file. Available keys: {available_keys}")

        inBinary = mat_data['inBinary']
        print(f"  inBinary raw shape: {inBinary.shape}")
        if inBinary.ndim == 4 and inBinary.shape[2] == 2:
            materials = np.transpose(inBinary, (3, 2, 0, 1))
        else:
            raise ValueError(f"Unsupported inBinary shape in MAT source: {inBinary.shape}")

        n_samples = materials.shape[0]
        disp_list = self._load_displacement_from_dict(mat_data, available_keys)
        disp_list = self._handle_displacement_shape(disp_list, n_samples)
        shapes = self._build_temporal_shapes(disp_list, n_samples)
        return materials.astype(np.float32), shapes.astype(np.float32)

    def _load_from_npz(self, source_path: Path) -> Tuple[np.ndarray, np.ndarray]:
        """Load a single NPZ source."""
        data = np.load(str(source_path), allow_pickle=True)
        available_keys = list(data.keys())
        print(f"  NPZ keys: {available_keys}")

        if 'inBinary' in data:
            inBinary = data['inBinary']
        elif 'materials' in data:
            inBinary = data['materials']
        else:
            raise ValueError(f"Material array not found in NPZ source. Available keys: {available_keys}")

        print(f"  inBinary raw shape: {inBinary.shape}")
        if inBinary.ndim == 4:
            if inBinary.shape[2] == 2:
                materials = np.transpose(inBinary, (3, 2, 0, 1))
            elif inBinary.shape[1] == 2:
                materials = inBinary
            else:
                raise ValueError(f"Unsupported inBinary shape in NPZ source: {inBinary.shape}")
        else:
            raise ValueError(f"inBinary is expected to be 4D, got {inBinary.ndim}D")

        n_samples = materials.shape[0]
        disp_list = self._load_displacement_from_dict(data, available_keys)
        disp_list = self._handle_displacement_shape(disp_list, n_samples)
        shapes = self._build_temporal_shapes(disp_list, n_samples)
        return materials.astype(np.float32), shapes.astype(np.float32)

    def _load_displacement_from_dict(self, data: dict, available_keys: list) -> List[np.ndarray]:
        """Load displacement arrays from the source dict."""
        if self.displacement_keys is not None:
            disp_list = []
            for key in self.displacement_keys:
                if key not in data:
                    raise ValueError(
                        f"Displacement key not found: {key}\n"
                        f"  available keys: {available_keys}\n"
                        "  Check displacement_keys in the training/evaluation config."
                    )
                disp = np.array(data[key])
                disp_list.append(disp)
                print(f"  load displacement key '{key}': {disp.shape}")
            return disp_list

        if 'disp_abs_x' in data and 'disp_abs_y' in data:
            disp_x = np.array(data['disp_abs_x'])
            disp_y = np.array(data['disp_abs_y'])
            print('  [auto] use disp_abs_x / disp_abs_y')
            print(f'  disp_x raw shape: {disp_x.shape}')
            print(f'  disp_y raw shape: {disp_y.shape}')
            return [disp_x, disp_y]

        if 'deformed_x' in data and 'deformed_y' in data:
            disp_x = np.array(data['deformed_x'])
            disp_y = np.array(data['deformed_y'])
            print('  [auto] use deformed_x / deformed_y')
            print(f'  disp_x raw shape: {disp_x.shape}')
            print(f'  disp_y raw shape: {disp_y.shape}')
            return [disp_x, disp_y]

        if 'disp_corot_z_16x16' in data:
            disp_z = np.array(data['disp_corot_z_16x16'])
            print('  [auto] use disp_corot_z_16x16')
            print(f'  disp_z raw shape: {disp_z.shape}')
            self.channels_per_frame = 1
            return [disp_z]

        if 'disp_corot_z' in data:
            disp_z = np.array(data['disp_corot_z'])
            print('  [auto] use disp_corot_z')
            print(f'  disp_z raw shape: {disp_z.shape}')
            self.channels_per_frame = 1
            return [disp_z]

        if 'disp_abs_z' in data:
            disp_z = np.array(data['disp_abs_z'])
            print('  [auto] use disp_abs_z')
            print(f'  disp_z raw shape: {disp_z.shape}')
            self.channels_per_frame = 1
            return [disp_z]

        raise ValueError(
            "No supported displacement field was found.\n"
            "  expected keys: disp_abs_x/y, deformed_x/y, disp_corot_z_16x16, disp_corot_z, or disp_abs_z\n"
            f"  available keys: {available_keys}\n"
            '  You can also pass displacement_keys explicitly.'
        )

    def _handle_displacement_shape(self, disp_list: List[np.ndarray],
                                    n_samples: int) -> List[np.ndarray]:
        """Normalize displacement shape and auto-downsample 61x61 to 16x16 when needed."""
        processed_list = []

        for i, disp in enumerate(disp_list):
            if disp.ndim == 4:
                disp = np.squeeze(disp, axis=2)

            if disp.ndim == 3 and disp.shape[0] == n_samples:
                disp = np.transpose(disp, (1, 2, 0))

            h, w = disp.shape[:2]
            if (h, w) == self.SHAPE_GRID_61:
                if i == 0:
                    print('  [auto-downsample] detected 61x61 displacement, convert to 16x16')
                disp = downsample_field_61_to_16(disp)
                self._auto_downsampled = True
            elif (h, w) == self.SHAPE_GRID_16:
                pass
            else:
                raise ValueError(
                    f"Unsupported displacement grid: {(h, w)}\n"
                    f"  expected: {self.SHAPE_GRID_16} or {self.SHAPE_GRID_61}\n"
                    "  Build the inverse dataset with build_inverse_dataset_16x16_from_forward.py first."
                )

            if disp.shape[-1] != n_samples:
                raise ValueError(
                    "Material/displacement sample count mismatch.\n"
                    f"  materials: {n_samples}\n"
                    f"  displacement channel {i}: {disp.shape[-1]}"
                )

            processed_list.append(disp)

        if self._auto_downsampled:
            print(f'  downsampled displacement shape: {processed_list[0].shape}')

        return processed_list

    def _build_temporal_shapes(self, disp_list: List[np.ndarray],
                               n_samples: int) -> np.ndarray:
        """
        构建时序形状数据 (N, C, T, H, W)

        Args:
            disp_list: 位移场列表，每个元素形状为 (H, W, N)
            n_samples: 样本数

        Returns:
            形状数据 (N, C, T, H, W)
        """
        shapes = []
        for i in range(n_samples):
            frames_list = []
            for _ in self.frame_indices:
                # 当前只有最终帧数据，重复使用
                # 将所有通道堆叠
                channel_data = [disp[:, :, i] for disp in disp_list]
                frame_data = np.stack(channel_data, axis=0)  # (C, H, W)
                frames_list.append(frame_data)

            shape_temporal = np.stack(frames_list, axis=1)  # (C, T, H, W)
            shapes.append(shape_temporal)

        return np.array(shapes, dtype=np.float32)  # (N, C, T, H, W)

    def __len__(self) -> int:
        return len(self.materials)

    def __getitem__(self, idx: int) -> Dict[str, torch.Tensor]:
        """
        获取一个样本

        Returns:
            字典包含:
            - 'design': (2, 15, 15) 材料分布
            - 'shape': (C, T, 16, 16) 位移场
        """
        design = torch.from_numpy(self.materials[idx].astype(np.float32))
        shape = torch.from_numpy(self.shapes[idx])

        # 在线数据增强
        if self.augmentor is not None and self.training:
            design, shape = self.augmentor(design, shape)

        return {
            'design': design,
            'shape': shape,
        }

    def train(self):
        """设置为训练模式（启用数据增强）"""
        self.training = True

    def eval(self):
        """设置为评估模式（禁用数据增强）"""
        self.training = False

    def __repr__(self) -> str:
        """返回数据集描述"""
        aug_status = "enabled" if self.augmentor else "disabled"
        return (
            f"LceDatasetTemporal16x16(\n"
            f"  samples={len(self)},\n"
            f"  material_grid={self.MATERIAL_GRID},\n"
            f"  shape_grid={self.SHAPE_GRID_16},\n"
            f"  n_frames={self.n_frames},\n"
            f"  channels_per_frame={self.channels_per_frame},\n"
            f"  augmentation={aug_status},\n"
            f"  path='{self.data_path}'\n"
            f")"
        )


# ============================================================
# 工厂函数
# ============================================================

def create_data_loader_16x16(
    data_path: Union[str, List[str]],
    frame_indices: List[int] = [0],
    batch_size: int = 32,
    shuffle: bool = True,
    num_workers: int = 0,
    max_samples: Optional[int] = None,
    enable_augmentation: bool = False,
    augment_prob: float = 0.5,
    displacement_keys: Optional[List[str]] = None,
) -> DataLoader:
    """
    创建 16×16 数据加载器

    Args:
        data_path: 数据文件路径（MAT 或 NPZ）
        frame_indices: 帧索引列表
        batch_size: 批次大小
        shuffle: 是否打乱数据
        num_workers: DataLoader 工作进程数
        max_samples: 最大样本数限制
        enable_augmentation: 是否启用数据增强
        augment_prob: 增强概率
        displacement_keys: 指定要用的位移键列表

    Returns:
        DataLoader 实例
    """
    dataset = LceDatasetTemporal16x16(
        data_path,
        frame_indices=frame_indices,
        max_samples=max_samples,
        enable_augmentation=enable_augmentation,
        augment_prob=augment_prob,
        displacement_keys=displacement_keys,
    )

    dataloader = DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=num_workers,
        pin_memory=torch.cuda.is_available(),
    )

    return dataloader


# ============================================================
# 测试代码
# ============================================================

if __name__ == "__main__":
    print("=" * 70)
    print("测试 16×16 逆向数据加载器")
    print("=" * 70)

    # 测试路径
    test_paths = [
        r"E:\data\inverse_design\lce_plate_15x15_16x16_temp2.npz",
        r"E:\data\inverse_design\lce_plate_15x15_16x16_temp2.mat",
        r"E:\data\deduplicate\deduped_temp2_materials.npz",  # 原始 61×61
    ]

    for test_path in test_paths:
        print(f"\n{'='*70}")
        print(f"测试文件: {test_path}")
        print('='*70)

        try:
            # 创建数据集
            dataset = LceDatasetTemporal16x16(
                test_path,
                frame_indices=[0],
                max_samples=10,
                enable_augmentation=True,
            )

            print(f"\n数据集描述:")
            print(dataset)

            # 获取一个样本
            sample = dataset[0]
            print(f"\n样本形状:")
            print(f"  Design: {sample['design'].shape}")  # 期望 (2, 15, 15)
            print(f"  Shape:  {sample['shape'].shape}")   # 期望 (2, 1, 16, 16)

            # 验证数值范围
            print(f"\n数值范围:")
            print(f"  Design: [{sample['design'].min():.3f}, {sample['design'].max():.3f}]")
            print(f"  Shape:  [{sample['shape'].min():.3f}, {sample['shape'].max():.3f}]")

            # 测试 DataLoader
            dataloader = create_data_loader_16x16(
                test_path,
                batch_size=4,
                max_samples=10,
            )

            batch = next(iter(dataloader))
            print(f"\n批次形状:")
            print(f"  Design: {batch['design'].shape}")  # 期望 (B, 2, 15, 15)
            print(f"  Shape:  {batch['shape'].shape}")   # 期望 (B, 2, 1, 16, 16)

            print("\n✓ 测试通过!")

        except FileNotFoundError:
            print(f"  文件不存在，跳过")
        except Exception as e:
            print(f"  测试失败: {e}")
            import traceback
            traceback.print_exc()

    print("\n" + "=" * 70)
    print("测试完成")
    print("=" * 70)
