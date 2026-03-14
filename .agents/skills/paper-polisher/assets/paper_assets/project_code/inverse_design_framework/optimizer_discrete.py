#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
离散局部搜索优化（可选增强）

用途
----
在梯度精修（连续放宽）之后，做一个轻量的离散局部搜索，
用于缓解“最后一次阈值化”导致的性能回退，并更直接地在离散材料空间改进目标误差。

设计原则
--------
- 只依赖 forward_model.predict(material) 的黑箱评估（无需梯度）
- 优先在 tolerance_map 高（不确定性高）的像素尝试翻转（更符合 coarse-to-fine 逻辑）
- 默认是确定性（给定 seed 可复现）
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class DiscreteRefineConfig:
    enabled: bool = False
    n_steps: int = 30
    candidates_per_step: int = 24
    max_flips_per_candidate: int = 2
    min_gain: float = 1e-4
    seed: int = 0


def _flip_in_place(mat: np.ndarray, layer: int, iy: int, ix: int) -> None:
    if layer == 0:
        mat[0, iy, ix] = 1.0 - mat[0, iy, ix]
        return
    if layer == 1:
        # layer1 is {0,2}
        mat[1, iy, ix] = 2.0 - mat[1, iy, ix]
        return
    raise ValueError(f"layer must be 0 or 1, got {layer}")


def _sample_sites(
    rng: np.random.Generator,
    tolerance_map: Optional[np.ndarray],
    k: int,
) -> np.ndarray:
    """
    返回 shape=(k,3) 的 (layer, iy, ix) 索引。
    若提供 tolerance_map（2,15,15），按其归一化概率采样；否则均匀采样。
    """
    if k <= 0:
        return np.zeros((0, 3), dtype=np.int64)

    if tolerance_map is None:
        layer = rng.integers(0, 2, size=k, dtype=np.int64)
        iy = rng.integers(0, 15, size=k, dtype=np.int64)
        ix = rng.integers(0, 15, size=k, dtype=np.int64)
        return np.stack([layer, iy, ix], axis=1)

    tol = np.asarray(tolerance_map, dtype=np.float64)
    if tol.shape == (15, 15):
        tol = np.stack([tol, tol], axis=0)
    if tol.shape != (2, 15, 15):
        raise ValueError(f"tolerance_map expects (2,15,15) or (15,15), got {tol.shape}")

    p = tol.reshape(-1)
    p = np.clip(p, 0.0, None)
    if float(np.sum(p)) <= 1e-12:
        p = np.ones_like(p, dtype=np.float64)
    p = p / float(np.sum(p))

    # 允许重复采样（更简单、更快）
    flat = rng.choice(p.size, size=k, replace=True, p=p).astype(np.int64)
    layer = flat // (15 * 15)
    rem = flat % (15 * 15)
    iy = rem // 15
    ix = rem % 15
    return np.stack([layer, iy, ix], axis=1)


def greedy_discrete_refine(
    forward_model,
    target_disp: np.ndarray,
    init_material: np.ndarray,
    config: DiscreteRefineConfig,
    tolerance_map: Optional[np.ndarray] = None,
    return_history: bool = False,
) -> Tuple[np.ndarray, float]:
    """
    贪心离散翻转搜索（multi-try per step）。

    Args:
        forward_model: 需要提供 predict(material)->(C,16,16) 的对象（例如 XYZForwardWrapper）
        target_disp: (C,16,16) 目标（应与 forward_model 输出空间一致；若 forward_model 为加权版本，这里也应加权）
        init_material: (2,15,15) 离散材料（layer0∈{0,1}, layer1∈{0,2}）
        config: DiscreteRefineConfig
        tolerance_map: (2,15,15) 或 (15,15)，高处更优先尝试翻转

    Returns:
        best_material, best_err  （err = ||pred-target|| / ||target||）
        若 return_history=True：额外返回 history（每一步的 best_err 曲线）
    """
    mat = np.asarray(init_material, dtype=np.float32).copy()
    tgt = np.asarray(target_disp, dtype=np.float32)
    rng = np.random.default_rng(int(config.seed))

    pred0 = np.asarray(forward_model.predict(mat), dtype=np.float32)
    denom = float(np.linalg.norm(tgt) + 1e-8)
    best_err = float(np.linalg.norm(pred0 - tgt) / denom)
    best_mat = mat.copy()
    hist = [best_err]

    for _step in range(int(config.n_steps)):
        improved = False
        step_best_err = best_err
        step_best_mat = best_mat

        for _c in range(int(config.candidates_per_step)):
            k = int(rng.integers(1, int(config.max_flips_per_candidate) + 1))
            sites = _sample_sites(rng, tolerance_map=tolerance_map, k=k)
            cand = best_mat.copy()
            for layer, iy, ix in sites:
                _flip_in_place(cand, int(layer), int(iy), int(ix))

            pred = np.asarray(forward_model.predict(cand), dtype=np.float32)
            err = float(np.linalg.norm(pred - tgt) / denom)
            if err < step_best_err - float(config.min_gain):
                step_best_err = err
                step_best_mat = cand
                improved = True

        best_err = step_best_err
        best_mat = step_best_mat
        hist.append(best_err)
        if not improved:
            break

    if return_history:
        return best_mat.astype(np.float32), float(best_err), np.asarray(hist, dtype=np.float32)

    return best_mat.astype(np.float32), float(best_err)
