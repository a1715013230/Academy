#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
遗传算法优化器 (Genetic Algorithm Optimizer)

功能：
- 基于前向模型的适应度评估
- 遗传操作：选择、交叉、变异
- 支持离散材料分布优化

使用方法：
    from framework import GeneticOptimizer, ForwardModelWrapper, InverseModelWrapper16x16

    # 初始化模型
    fwd = ForwardModelWrapper(forward_ckpt, config)
    inv = InverseModelWrapper16x16(inverse_ckpt)

    # 创建优化器
    optimizer = GeneticOptimizer(
        forward_model=fwd,
        inverse_model=inv,
        population_size=30,
        n_generations=50,
        mutation_rate=0.02,
    )

    # 优化
    best_material, history = optimizer.optimize(target_disp)
"""

import numpy as np
from typing import Dict, Optional, Tuple, List, Callable, Any
from dataclasses import dataclass, field
from copy import deepcopy
import time


@dataclass
class GAConfig:
    """遗传算法配置"""
    population_size: int = 30       # 种群大小
    n_generations: int = 50         # 最大代数
    max_time_sec: float = 0.0       # 最长运行时间（秒）；<=0 表示不限制
    mutation_rate: float = 0.02     # 变异率（每个格子的翻转概率）
    crossover_rate: float = 0.7     # 交叉概率
    elite_ratio: float = 0.1        # 精英保留比例
    tournament_size: int = 3        # 锦标赛选择的参与者数
    target_error: float = 0.05      # 目标误差阈值（提前停止）
    init_noise_ratio: float = 0.1   # 初始化时的噪声比例
    verbose: bool = True            # 是否打印进度

    # Trust Region + TV 正则
    lambda_trust: float = 0.0       # ||x - x_init|| 权重（惩罚偏离inverse初值）
    lambda_tv: float = 0.0          # TV(x) 权重（惩罚高频噪声）

    # 空间权重配置 - "从固定端开始优化"
    use_spatial_weight: bool = False      # 是否启用空间权重
    fixed_corner: str = "bottom_left"     # 固定端位置: "bottom_left", "bottom_right", "top_left", "top_right", "center"
    spatial_weight_decay: float = 1.0     # 衰减系数，越大则权重衰减越快
    spatial_weight_mode: str = "distance" # "distance": 1/(d+1), "gaussian": exp(-d²/σ²), "linear": max(0, 1-d/d_max)


@dataclass
class OptimizationResult:
    """优化结果"""
    best_material: np.ndarray       # 最佳材料分布 (2, 15, 15)
    best_fitness: float             # 最佳适应度
    best_error: float               # 最佳误差
    generations: int                # 实际运行代数
    history: Dict[str, List]        # 历史记录


class GeneticOptimizer:
    """
    遗传算法优化器

    使用遗传算法优化材料分布，使得前向预测的位移与目标位移匹配
    """

    MATERIAL_GRID = (15, 15)
    DISP_GRID = (16, 16)

    def __init__(
        self,
        forward_model: Any,
        inverse_model: Optional[Any] = None,
        config: Optional[GAConfig] = None,
    ):
        """
        初始化遗传算法优化器

        Args:
            forward_model: 前向模型封装 (ForwardModelWrapper)
            inverse_model: 逆向模型封装 (InverseModelWrapper16x16)，用于初始化
            config: GA 配置
        """
        self.forward_model = forward_model
        self.inverse_model = inverse_model
        self.config = config or GAConfig()

        # inverse 初值（用于 trust region 正则）
        self.base_material: Optional[np.ndarray] = None

        # 空间权重图（用于"从固定端开始优化"）
        self.spatial_weight: Optional[np.ndarray] = None
        if self.config.use_spatial_weight:
            self._build_spatial_weight()

        # 记录
        self.history = {
            'best_fitness': [],
            'mean_fitness': [],
            'best_error': [],
            'diversity': [],
        }

    def _build_spatial_weight(self):
        """
        构建空间权重图，固定端附近权重大

        权重图形状: (16, 16) 对应位移网格
        """
        H, W = self.DISP_GRID  # 16, 16
        cfg = self.config

        # 计算固定端坐标
        corner_map = {
            "bottom_left": (0, 0),
            "bottom_right": (0, W - 1),
            "top_left": (H - 1, 0),
            "top_right": (H - 1, W - 1),
            "center": (H // 2, W // 2),
        }
        if cfg.fixed_corner not in corner_map:
            raise ValueError(f"Unknown fixed_corner: {cfg.fixed_corner}. "
                             f"Choose from: {list(corner_map.keys())}")

        cy, cx = corner_map[cfg.fixed_corner]

        # 构建距离图
        yy, xx = np.meshgrid(np.arange(H), np.arange(W), indexing='ij')
        dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)  # [H, W]

        # 归一化距离
        d_max = np.sqrt((H - 1) ** 2 + (W - 1) ** 2)
        dist_norm = dist / d_max  # [0, 1]

        # 根据 mode 计算权重
        decay = cfg.spatial_weight_decay
        if cfg.spatial_weight_mode == "distance":
            # w = 1 / (d + 1)，decay 控制衰减速度
            w = 1.0 / (decay * dist_norm + 1.0)
        elif cfg.spatial_weight_mode == "gaussian":
            # w = exp(-d² / σ²)，decay 作为 σ 的倒数
            sigma = 1.0 / (decay + 1e-6)
            w = np.exp(-(dist_norm ** 2) / (2 * sigma ** 2))
        elif cfg.spatial_weight_mode == "linear":
            # w = max(0, 1 - d * decay)
            w = np.maximum(0, 1.0 - dist_norm * decay)
        else:
            raise ValueError(f"Unknown spatial_weight_mode: {cfg.spatial_weight_mode}")

        # 归一化权重（使均值为1，不改变总误差量级）
        w = w / (w.mean() + 1e-8)

        self.spatial_weight = w.astype(np.float32)

        if cfg.verbose:
            print(f"[GA] 空间权重已构建: fixed_corner={cfg.fixed_corner}, "
                  f"mode={cfg.spatial_weight_mode}, decay={decay}")
            print(f"     权重范围: [{w.min():.3f}, {w.max():.3f}], 均值={w.mean():.3f}")

    def _tv_penalty(self, material: np.ndarray) -> float:
        """
        计算 Total Variation 正则项，惩罚高频噪声

        Args:
            material: (2, 15, 15) 材料分布

        Returns:
            TV 值（越大说明材料越碎）
        """
        # 对两个 layer 一起算 TV
        diff_row = np.abs(material[:, 1:, :] - material[:, :-1, :])
        diff_col = np.abs(material[:, :, 1:] - material[:, :, :-1])
        tv = diff_row.mean() + diff_col.mean()
        return float(tv)

    def fitness(
        self,
        material: np.ndarray,
        target_disp: np.ndarray,
    ) -> Tuple[float, float]:
        """
        计算适应度

        Args:
            material: (2, 15, 15) 材料分布
            target_disp: (C, 16, 16) 目标位移，C 可以是 1（z-only）或 2（xy）

        Returns:
            fitness: 适应度值（越大越好）
            error: 归一化误差（越小越好）
        """
        # 前向预测
        pred_disp = self.forward_model.predict(material)

        # 计算误差
        diff = pred_disp - target_disp  # (C, 16, 16)

        # 是否使用空间权重
        if self.spatial_weight is not None:
            # 加权 MSE：err = sum(w * sum_c diff_c²) / sum(w * sum_c target_c²)
            if diff.ndim != 3:
                raise ValueError(f"期望 diff 为 3D 数组，实际 {diff.ndim}D, shape={diff.shape}")
            err_sq = np.sum(diff ** 2, axis=0)  # (16, 16)
            weighted_err = np.sum(self.spatial_weight * err_sq)
            target_sq = np.sum(target_disp ** 2, axis=0)
            weighted_target = np.sum(self.spatial_weight * target_sq) + 1e-8
            data_error = np.sqrt(weighted_err / weighted_target)
        else:
            # 原始 L2 归一化误差
            data_error = np.linalg.norm(diff) / (np.linalg.norm(target_disp) + 1e-8)

        # 基础 fitness：负的 data_error（越大越好）
        fitness = -data_error

        # Trust Region：惩罚偏离 inverse 初值
        if self.base_material is not None and self.config.lambda_trust > 0.0:
            dist = np.linalg.norm(material - self.base_material) / material.size
            fitness -= self.config.lambda_trust * dist

        # TV 正则：惩罚高频噪声
        if self.config.lambda_tv > 0.0:
            tv = self._tv_penalty(material)
            fitness -= self.config.lambda_tv * tv

        # 返回 data_error 作为 error（方便和之前对比）
        return fitness, data_error

    def initialize_population(
        self,
        target_disp: np.ndarray,
        design_packet: Optional[Dict[str, np.ndarray]] = None,
    ) -> List[np.ndarray]:
        """
        初始化种群

        Args:
            target_disp: (2, 16, 16) 目标位移
            design_packet: 可选的概率设计包，包含:
                - "candidates": (K, 2, 15, 15) 候选解
                - "anchor": (2, 15, 15) 统计中心
                - "tolerance": (2, 15, 15) 不确定性图

        Returns:
            population: 种群列表
        """
        population = []
        n = self.config.population_size

        # 优先使用概率设计包
        if design_packet is not None:
            candidates = design_packet["candidates"]  # (K, 2, 15, 15)
            anchor = design_packet["anchor"]          # (2, 15, 15)
            self.tolerance = design_packet["tolerance"]  # (2, 15, 15)

            # 用 anchor 作为 trust region 的中心
            self.base_material = anchor.copy()

            K = len(candidates)
            if K >= n:
                # 候选数多于种群大小，随机抽样
                idx = np.random.choice(K, n, replace=False)
                population = [candidates[i].copy() for i in idx]
            else:
                # 候选数不足，全用上 + anchor 噪声补充
                population = [candidates[i].copy() for i in range(K)]
                while len(population) < n:
                    mutated = self._add_noise(anchor, self.config.init_noise_ratio)
                    population.append(mutated)

            if self.config.verbose:
                print(f"  从 design_packet 初始化: {K} candidates, 种群大小 {n}")

        # 退回到单模型 inverse
        elif self.inverse_model is not None:
            base_material = self.inverse_model.infer(target_disp)
            population.append(base_material.copy())

            # 保存 inverse 初值，用于 trust region 正则
            self.base_material = base_material.copy()
            self.tolerance = None

            # 生成变异版本
            for _ in range(n - 1):
                mutated = self._add_noise(base_material, self.config.init_noise_ratio)
                population.append(mutated)
        else:
            # 随机初始化
            self.base_material = None
            self.tolerance = None
            for _ in range(n):
                material = self._random_material()
                population.append(material)

        return population

    def _random_material(self) -> np.ndarray:
        """生成随机材料分布"""
        material = np.zeros((2, *self.MATERIAL_GRID), dtype=np.float32)
        material[0] = np.random.randint(0, 2, self.MATERIAL_GRID).astype(np.float32)
        material[1] = np.random.randint(0, 2, self.MATERIAL_GRID).astype(np.float32) * 2
        return material

    def _add_noise(self, material: np.ndarray, noise_ratio: float) -> np.ndarray:
        """在材料分布上添加噪声"""
        noisy = material.copy()
        H, W = self.MATERIAL_GRID

        # Layer 0: {0, 1}
        n_flip = int(H * W * noise_ratio)
        if n_flip > 0:
            indices = np.random.choice(H * W, n_flip, replace=False)
            for idx in indices:
                i, j = idx // W, idx % W
                noisy[0, i, j] = 1.0 - noisy[0, i, j]

        # Layer 1: {0, 2}
        if n_flip > 0:
            indices = np.random.choice(H * W, n_flip, replace=False)
            for idx in indices:
                i, j = idx // W, idx % W
                noisy[1, i, j] = 2.0 - noisy[1, i, j]

        return noisy

    def selection(
        self,
        population: List[np.ndarray],
        fitness_scores: List[float],
    ) -> List[np.ndarray]:
        """
        选择操作（锦标赛选择）

        Args:
            population: 当前种群
            fitness_scores: 适应度分数

        Returns:
            selected: 选中的个体
        """
        selected = []
        n = len(population)
        k = self.config.tournament_size

        for _ in range(n):
            # 随机选择 k 个参与者
            participants = np.random.choice(n, k, replace=False)
            # 选择最优者
            best_idx = max(participants, key=lambda i: fitness_scores[i])
            selected.append(population[best_idx].copy())

        return selected

    def crossover(
        self,
        parent1: np.ndarray,
        parent2: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        交叉操作（块交叉）

        Args:
            parent1, parent2: 父代个体

        Returns:
            child1, child2: 子代个体
        """
        if np.random.random() > self.config.crossover_rate:
            return parent1.copy(), parent2.copy()

        H, W = self.MATERIAL_GRID
        child1, child2 = parent1.copy(), parent2.copy()

        # 随机选择交叉方式
        crossover_type = np.random.choice(['row', 'col', 'block'])

        if crossover_type == 'row':
            # 行交叉
            cut = np.random.randint(1, H)
            child1[:, :cut, :] = parent2[:, :cut, :]
            child2[:, :cut, :] = parent1[:, :cut, :]

        elif crossover_type == 'col':
            # 列交叉
            cut = np.random.randint(1, W)
            child1[:, :, :cut] = parent2[:, :, :cut]
            child2[:, :, :cut] = parent1[:, :, :cut]

        else:
            # 块交叉
            r1, r2 = sorted(np.random.choice(H, 2, replace=False))
            c1, c2 = sorted(np.random.choice(W, 2, replace=False))
            child1[:, r1:r2, c1:c2] = parent2[:, r1:r2, c1:c2]
            child2[:, r1:r2, c1:c2] = parent1[:, r1:r2, c1:c2]

        return child1, child2

    def mutation(self, individual: np.ndarray) -> np.ndarray:
        """
        变异操作

        Args:
            individual: 个体

        Returns:
            mutated: 变异后的个体
        """
        mutated = individual.copy()
        H, W = self.MATERIAL_GRID

        for layer in range(2):
            for i in range(H):
                for j in range(W):
                    if np.random.random() < self.config.mutation_rate:
                        if layer == 0:
                            # Layer 0: 0 <-> 1
                            mutated[0, i, j] = 1.0 - mutated[0, i, j]
                        else:
                            # Layer 1: 0 <-> 2
                            mutated[1, i, j] = 2.0 - mutated[1, i, j]

        return mutated

    def compute_diversity(self, population: List[np.ndarray]) -> float:
        """计算种群多样性"""
        if len(population) <= 1:
            return 0.0

        # 计算两两之间的汉明距离
        distances = []
        for i in range(len(population)):
            for j in range(i + 1, len(population)):
                dist = np.sum(population[i] != population[j])
                distances.append(dist)

        return np.mean(distances) if distances else 0.0

    def optimize(
        self,
        target_disp: np.ndarray,
        design_packet: Optional[Dict[str, np.ndarray]] = None,
        callback: Optional[Callable[[int, np.ndarray, float], None]] = None,
    ) -> OptimizationResult:
        """
        执行遗传算法优化

        Args:
            target_disp: (2, 16, 16) 目标位移场
            design_packet: 可选的概率设计包 (来自 InverseEnsembleWrapper.sample_packet)
            callback: 每代回调函数 (generation, best_material, best_error)

        Returns:
            OptimizationResult: 优化结果
        """
        config = self.config

        # 重置历史
        self.history = {
            'best_fitness': [],
            'mean_fitness': [],
            'best_error': [],
            'diversity': [],
        }

        # 初始化种群
        if config.verbose:
            print(f"\n初始化种群 (n={config.population_size})...")
        population = self.initialize_population(target_disp, design_packet=design_packet)

        # 评估初始种群
        fitness_scores = []
        errors = []
        for ind in population:
            f, e = self.fitness(ind, target_disp)
            fitness_scores.append(f)
            errors.append(e)

        best_idx = np.argmax(fitness_scores)
        best_material = population[best_idx].copy()
        best_fitness = fitness_scores[best_idx]
        best_error = errors[best_idx]

        if config.verbose:
            print(f"初始最佳误差: {best_error:.4f}")

        t0 = time.perf_counter()
        deadline = None
        if config.max_time_sec and config.max_time_sec > 0:
            deadline = t0 + float(config.max_time_sec)

        # 遗传算法主循环
        last_gen = -1
        for gen in range(config.n_generations):
            if deadline is not None and time.perf_counter() >= deadline:
                if config.verbose:
                    elapsed = time.perf_counter() - t0
                    print(f"\n达到时间上限 {config.max_time_sec:.1f}s（已用 {elapsed:.1f}s），提前停止")
                break
            last_gen = gen

            # 精英保留
            n_elite = max(1, int(len(population) * config.elite_ratio))
            elite_indices = np.argsort(fitness_scores)[-n_elite:]
            elites = [population[i].copy() for i in elite_indices]

            # 选择
            selected = self.selection(population, fitness_scores)

            # 交叉和变异
            new_population = list(elites)  # 保留精英

            while len(new_population) < config.population_size:
                # 随机选择两个父代
                idx1, idx2 = np.random.choice(len(selected), 2, replace=False)
                parent1, parent2 = selected[idx1], selected[idx2]

                # 交叉
                child1, child2 = self.crossover(parent1, parent2)

                # 变异
                child1 = self.mutation(child1)
                child2 = self.mutation(child2)

                new_population.append(child1)
                if len(new_population) < config.population_size:
                    new_population.append(child2)

            population = new_population

            # 评估新种群
            fitness_scores = []
            errors = []
            for ind in population:
                f, e = self.fitness(ind, target_disp)
                fitness_scores.append(f)
                errors.append(e)

            # 更新最佳
            gen_best_idx = np.argmax(fitness_scores)
            if fitness_scores[gen_best_idx] > best_fitness:
                best_material = population[gen_best_idx].copy()
                best_fitness = fitness_scores[gen_best_idx]
                best_error = errors[gen_best_idx]

            # 记录历史
            diversity = self.compute_diversity(population)
            self.history['best_fitness'].append(best_fitness)
            self.history['mean_fitness'].append(np.mean(fitness_scores))
            self.history['best_error'].append(best_error)
            self.history['diversity'].append(diversity)

            # 回调
            if callback is not None:
                callback(gen, best_material, best_error)

            # 打印进度
            if config.verbose and (gen + 1) % 10 == 0:
                print(f"Gen {gen+1:3d}/{config.n_generations}: "
                      f"Best Error = {best_error:.4f}, "
                      f"Mean Fitness = {np.mean(fitness_scores):.4f}, "
                      f"Diversity = {diversity:.1f}")

            # 提前停止
            if best_error < config.target_error:
                if config.verbose:
                    print(f"\n达到目标误差 {config.target_error}，提前停止")
                break

        # 返回结果
        return OptimizationResult(
            best_material=best_material,
            best_fitness=best_fitness,
            best_error=best_error,
            generations=last_gen + 1,
            history=self.history,
        )


# ============================================================
# 测试代码
# ============================================================

if __name__ == "__main__":
    print("GeneticOptimizer 测试")
    print("=" * 50)

    # 模拟测试（不需要实际模型）
    class MockForwardModel:
        """模拟前向模型"""
        def predict(self, material):
            # 返回随机位移
            return np.random.randn(2, 16, 16).astype(np.float32) * 0.1

    class MockInverseModel:
        """模拟逆向模型"""
        def infer(self, disp):
            material = np.zeros((2, 15, 15), dtype=np.float32)
            material[0] = np.random.randint(0, 2, (15, 15))
            material[1] = np.random.randint(0, 2, (15, 15)) * 2
            return material

    # 创建优化器
    config = GAConfig(
        population_size=10,
        n_generations=5,
        verbose=True,
    )

    optimizer = GeneticOptimizer(
        forward_model=MockForwardModel(),
        inverse_model=MockInverseModel(),
        config=config,
    )

    # 目标位移
    target_disp = np.random.randn(2, 16, 16).astype(np.float32) * 0.1

    print(f"\n目标位移形状: {target_disp.shape}")

    # 优化
    result = optimizer.optimize(target_disp)

    print(f"\n优化结果:")
    print(f"  最佳材料形状: {result.best_material.shape}")
    print(f"  最佳误差: {result.best_error:.4f}")
    print(f"  运行代数: {result.generations}")
