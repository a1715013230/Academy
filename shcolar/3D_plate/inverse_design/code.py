import torch
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path
import os
import sys
import random
import time
import json
import gc
from datetime import datetime
from deap import base, creator, tools, algorithms
import scipy.io as sio
from contextlib import contextmanager
from typing import Optional, Tuple, Union, Dict, Any

# 配置文件处理
class Config:
    """配置管理类"""
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or self._find_config_file()
        self.config = self._load_config()
    
    def _find_config_file(self) -> str:
        """自动查找配置文件"""
        possible_paths = [
            Path(__file__).parent / 'config.json',
            Path(__file__).parent.parent / 'config.json', 
            Path.cwd() / 'config.json'
        ]
        for path in possible_paths:
            if path.exists():
                return str(path)
        return str(Path(__file__).parent / 'config.json')
    
    def _load_config(self) -> Dict[str, Any]:
        """加载配置文件"""
        default_config = {
            "paths": {
                "root_dir": str(Path(__file__).parent.parent.parent.parent),
                "model_dir": "DeepL/results/models",
                "data_dir": "data/disp&distribution", 
                "results_dir": "DeepL/inverse_design/results"
            },
            "model": {
                "input_channels": 2,
                "default_model_name": "best_model_20250517_001506.pt"
            },
            "optimization": {
                "global_population_size": 50,
                "global_generations": 80,
                "subdomain_population_size": 30,
                "subdomain_generations": 40
            }
        }
        
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r', encoding='utf-8') as f:
                    loaded_config = json.load(f)
                self._merge_config(default_config, loaded_config)
            except Exception as e:
                print(f"警告：加载配置文件失败 {e}，使用默认配置")
        else:
            # 创建默认配置文件
            try:
                os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
                with open(self.config_path, 'w', encoding='utf-8') as f:
                    json.dump(default_config, f, indent=4, ensure_ascii=False)
                print(f"已创建默认配置文件: {self.config_path}")
            except Exception as e:
                print(f"警告：无法创建配置文件 {e}")
                
        return default_config
    
    def _merge_config(self, default: Dict, loaded: Dict):
        """合并配置"""
        for key, value in loaded.items():
            if key in default and isinstance(default[key], dict) and isinstance(value, dict):
                self._merge_config(default[key], value)
            else:
                default[key] = value
    
    def get_path(self, path_key: str) -> Path:
        """获取路径配置"""
        root_dir = Path(self.config['paths']['root_dir'])
        if path_key == 'root_dir':
            return root_dir
        return root_dir / self.config['paths'][path_key]

# 全局配置实例
config = Config()

# 动态添加路径
root_dir = config.get_path('root_dir')
sys.path.append(str(root_dir))
sys.path.append(str(root_dir / 'shcolar/3D_plate/DeepL'))

# 现在直接导入模块
try:
    from models.ResNet import ResNetRN11
    from train.train_mat import PlateDeformationPredictor, data_convertBC1, load_matlab_data
except ImportError as e:
    print(f"模块导入失败: {e}")
    print("请检查路径配置和模块是否存在")
    sys.exit(1)

# 全局路径变量
results_dir = config.get_path('results_dir')
fig_dir = results_dir / 'figures'
model_dir = results_dir / 'models' 
inverse_design_dir = results_dir / 'inverse_designs'

# 创建必要的目录
@contextmanager
def ensure_directories(*dirs):
    """上下文管理器，确保目录存在"""
    try:
        for dir_path in dirs:
            if not dir_path.exists():
                dir_path.mkdir(parents=True, exist_ok=True)
        yield
    except Exception as e:
        print(f"目录创建失败: {e}")
        raise

with ensure_directories(results_dir, fig_dir, model_dir, inverse_design_dir):
    pass

class ShapeProcessor:
    """形状处理器，简化维度转换逻辑"""
    
    @staticmethod
    def normalize_shape_format(shape: np.ndarray, target_format: str = 'HWC') -> np.ndarray:
        """
        统一形状格式转换
        
        Args:
            shape: 输入形状数组
            target_format: 目标格式 ('HWC' 或 'CHW')
            
        Returns:
            转换后的形状数组
        """
        if len(shape.shape) == 2:
            # 单通道，添加通道维度
            return np.expand_dims(shape, axis=-1 if target_format == 'HWC' else 0)
        elif len(shape.shape) == 3:
            if target_format == 'HWC':
                if shape.shape[0] <= 3:  # 可能是CHW格式
                    return np.transpose(shape, (1, 2, 0))
            elif target_format == 'CHW':
                if shape.shape[-1] <= 3:  # 可能是HWC格式
                    return np.transpose(shape, (2, 0, 1))
        elif len(shape.shape) == 4:
            # Batch维度，移除batch
            shape = shape.squeeze(0)
            return ShapeProcessor.normalize_shape_format(shape, target_format)
            
        return shape
    
    @staticmethod
    def process_model_output(output: np.ndarray, target_shape: Tuple[int, ...]) -> np.ndarray:
        """
        处理模型输出，转换为目标形状
        
        Args:
            output: 模型输出
            target_shape: 目标形状 (H, W, C)
            
        Returns:
            处理后的形状数组
        """
        # 移除batch维度
        if len(output.shape) == 4:
            output = output.squeeze(0)
        
        # 转换为HWC格式
        output = ShapeProcessor.normalize_shape_format(output, 'HWC')
        
        # 如果尺寸不匹配，进行插值调整
        if output.shape != target_shape:
            output = ShapeProcessor._resize_with_interpolation(output, target_shape)
            
        return output
    
    @staticmethod
    def _resize_with_interpolation(source: np.ndarray, target_shape: Tuple[int, ...]) -> np.ndarray:
        """使用插值调整尺寸"""
        try:
            from scipy.interpolate import griddata
            
            src_h, src_w = source.shape[:2]
            tgt_h, tgt_w, channels = target_shape
            
            # 创建网格
            src_x = np.linspace(0, 1, src_w)
            src_y = np.linspace(0, 1, src_h)
            tgt_x = np.linspace(0, 1, tgt_w)
            tgt_y = np.linspace(0, 1, tgt_h)
            
            XX, YY = np.meshgrid(tgt_x, tgt_y)
            result = np.zeros(target_shape)
            
            # 对每个通道进行插值
            for c in range(min(channels, source.shape[-1])):
                points = [(src_y[i], src_x[j]) for i in range(src_h) for j in range(src_w)]
                values = [source[i, j, c] for i in range(src_h) for j in range(src_w)]
                
                result[..., c] = griddata(
                    np.array(points), np.array(values), 
                    (YY, XX), method='linear', fill_value=0.0
                )
            
            return result
        except ImportError:
            print("警告: scipy不可用，使用简单缩放")
            return ShapeProcessor._simple_resize(source, target_shape)
    
    @staticmethod
    def _simple_resize(source: np.ndarray, target_shape: Tuple[int, ...]) -> np.ndarray:
        """简单的缩放方法"""
        src_h, src_w = source.shape[:2]
        tgt_h, tgt_w, channels = target_shape
        
        # 使用最近邻插值
        result = np.zeros(target_shape)
        for i in range(tgt_h):
            for j in range(tgt_w):
                src_i = min(int(i * src_h / tgt_h), src_h - 1)
                src_j = min(int(j * src_w / tgt_w), src_w - 1)
                for c in range(min(channels, source.shape[-1])):
                    result[i, j, c] = source[src_i, src_j, c]
        
        return result

class ImprovedInverseDesigner:
    """基于EA算法的声学板材料分布逆向设计器
    
    实现了全局优化和子域优化相结合的策略，适用于复杂形状的逆向设计问题
    """
    def __init__(self, forward_model, device=None, shape_mean=None, shape_std=None):
        """
        初始化逆向设计器
        
        参数:
            forward_model: 训练好的神经网络模型
            device: 计算设备
            shape_mean: 位移场的均值，用于反归一化
            shape_std: 位移场的标准差，用于反归一化
        """
        self.model = forward_model
        self.device = device if device else torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        self.shape_mean = shape_mean
        self.shape_std = shape_std
        
        # 材料分布的统计属性，用于归一化
        self.material_mean = 0.5
        self.material_std = 0.5
        
        # 从配置文件加载参数
        opt_config = config.config['optimization']
        
        # EA全局优化参数
        self.global_population_size = opt_config.get('global_population_size', 50)
        self.global_crossover_prob = opt_config.get('global_crossover_prob', 0.8)
        self.global_mutation_prob = opt_config.get('global_mutation_prob', 0.2)
        self.global_generations = opt_config.get('global_generations', 80)
        self.global_tournament_size = opt_config.get('global_tournament_size', 3)
        self.global_elite_size = opt_config.get('global_elite_size', 2)
        
        # EA子域优化参数
        self.subdomain_population_size = opt_config.get('subdomain_population_size', 30)
        self.crossover_prob = opt_config.get('crossover_prob', 0.8)
        self.mutation_prob = opt_config.get('mutation_prob', 0.3)
        self.subdomain_generations = opt_config.get('subdomain_generations', 40)
        self.subdomain_tournament_size = opt_config.get('subdomain_tournament_size', 3)
        self.subdomain_elite_size = opt_config.get('subdomain_elite_size', 2)
        
        # 子域大小和迭代数
        self.subdomain_size = opt_config.get('subdomain_size', 100)  
        self.subdomain_steps = opt_config.get('subdomain_steps', 3)   
        
        # 保存全局和子域优化历史记录
        self.global_fitness_history = []
        self.subdomain_fitness_history = []
        
        # 初始化EA算法框架
        self._setup_ea()
        
        # 初始化形状处理器
        self.shape_processor = ShapeProcessor()
        
    def _setup_ea(self):
        """设置进化算法框架"""
        # 清除已有的DEAP定义（如果存在）
        if hasattr(creator, 'FitnessMin'):
            del creator.FitnessMin
        if hasattr(creator, 'Individual'):
            del creator.Individual
            
        # 定义适应度函数（最小化误差）
        creator.create("FitnessMin", base.Fitness, weights=(-1.0,))
        creator.create("Individual", list, fitness=creator.FitnessMin)
        
        # 创建工具箱
        self.toolbox = base.Toolbox()
        self.toolbox.register("attr_bool", random.randint, 0, 1)
        
    def _create_toolbox(self, material_shape):
        """创建针对特定材料形状的工具箱"""
        n_height, n_width = material_shape
        individual_size = n_height * n_width
        
        # 初始化个体和种群创建函数
        self.toolbox.register("individual", tools.initRepeat, creator.Individual, 
                            self.toolbox.attr_bool, individual_size)
        self.toolbox.register("population", tools.initRepeat, list, self.toolbox.individual)
        
        # 注册遗传操作
        self.toolbox.register("mate", tools.cxTwoPoint)
        self.toolbox.register("mutate", tools.mutFlipBit, indpb=0.05)
        self.toolbox.register("select", tools.selTournament, tournsize=self.global_tournament_size)
        self.toolbox.register("evaluate", self._evaluate)
        
    def _evaluate(self, individual):
        """评估个体的适应度（与目标形状的误差）"""
        try:
            # 将一维个体转换为二维材料分布
            n_height, n_width = self.material_shape
            material = np.array(individual).reshape(n_height, n_width)
            
            # 添加通道维度并复制到两个通道
            material_with_channel = np.stack([material, material], axis=2)
            
            # 标准化
            material_norm = (material_with_channel - self.material_mean) / self.material_std
            
            # 转换为模型输入格式
            material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0).to(self.device)
            
            # 使用前向模型预测
            with torch.no_grad():
                predicted_shape = self.model(material_tensor).cpu().numpy()
            
            # 使用形状处理器处理输出
            predicted_shape = self.shape_processor.process_model_output(
                predicted_shape, self.target_shape.shape
            )
            
            # 反归一化预测形状
            if self.shape_mean is not None and self.shape_std is not None:
                predicted_shape_denorm = predicted_shape * self.shape_std + self.shape_mean
            else:
                predicted_shape_denorm = predicted_shape
                
            # 计算MSE误差（使用反归一化后的预测形状与目标形状直接比较）
            mse = np.mean((predicted_shape_denorm - self.target_shape) ** 2)
            return (mse,)
            
        except Exception as e:
            print(f"评估过程中发生错误: {e}")
            return (float('inf'),)  # 返回无穷大值作为惩罚
    
    def _find_subdomain(self, material, predicted_shape, n_voxels):
        """找出预测结果与目标之间误差最大的子域"""
        # 计算每个位置的误差
        error_map = np.sum((predicted_shape - self.target_shape) ** 2, axis=-1)
        flat_error = error_map.flatten()
        top_indices = np.argsort(flat_error)[-n_voxels:]
        # 防止越界
        top_indices = np.array(top_indices)
        top_indices = top_indices[top_indices < material.size]
        subdomain_mask = np.zeros_like(material, dtype=bool)
        subdomain_mask.flat[top_indices] = True
        return subdomain_mask
    
    def _optimize_subdomain(self, material, subdomain_indices, initial_values):
        """优化子域中的材料分布"""
        print(f"开始子域优化，子域大小: {len(subdomain_indices)}")
        
        # 创建评估函数来计算子域优化的误差
        def evaluate_subdomain(individual):
            # 创建完整材料分布的副本
            new_material = material.copy()
            
            # 用优化的值替换子域体素
            for i, idx in enumerate(subdomain_indices):
                new_material.flat[idx] = individual[i]
            
            # 添加通道维度并复制到两个通道
            material_with_channel = np.stack([new_material, new_material], axis=2)
            
            # 标准化
            material_norm = (material_with_channel - self.material_mean) / self.material_std
            
            # 转换为模型输入格式
            material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0).to(self.device)
            
            # 使用处理函数获取预测形状
            with gpu_memory_manager():
                predicted_shape = self._process_prediction(material_tensor)
            
            # 反归一化预测形状
            if self.shape_mean is not None and self.shape_std is not None:
                predicted_shape_denorm = predicted_shape * self.shape_std + self.shape_mean
            else:
                predicted_shape_denorm = predicted_shape
                
            # 计算MSE误差（使用反归一化后的值）
            mse = np.mean((predicted_shape_denorm - self.target_shape) ** 2)
            return (mse,)
        
        # 配置子域优化工具箱
        subdomain_toolbox = base.Toolbox()
        
        # 创建初始个体
        def create_subdomain_individual():
            """创建仅包含子域体素的个体"""
            return creator.Individual(initial_values)
        
        subdomain_toolbox.register("individual", create_subdomain_individual)
        subdomain_toolbox.register("population", tools.initRepeat, list, subdomain_toolbox.individual)
        subdomain_toolbox.register("mate", tools.cxTwoPoint)
        subdomain_toolbox.register("mutate", tools.mutGaussian, mu=0, sigma=0.2, indpb=0.2)
        subdomain_toolbox.register("select", tools.selTournament, tournsize=3)
        subdomain_toolbox.register("evaluate", evaluate_subdomain)
        
        # 创建子域种群
        subdomain_pop = subdomain_toolbox.population(n=self.subdomain_population_size)
        
        # 评估初始种群
        subdomain_fitnesses = list(map(subdomain_toolbox.evaluate, subdomain_pop))
        for ind, fit in zip(subdomain_pop, subdomain_fitnesses):
            ind.fitness.values = fit
        
        # 记录最佳解和适应度
        best_ind = tools.selBest(subdomain_pop, 1)[0]
        best_fitness = best_ind.fitness.values[0]
        
        # 子域优化循环
        for gen in range(self.subdomain_generations):
            # 选择下一代个体
            offspring = subdomain_toolbox.select(subdomain_pop, len(subdomain_pop))
            offspring = list(map(subdomain_toolbox.clone, offspring))
                
            # 应用交叉和变异
            for i in range(1, len(offspring), 2):
                if i < len(offspring) - 1:
                    if random.random() < self.crossover_prob:
                        subdomain_toolbox.mate(offspring[i-1], offspring[i])
                    del offspring[i-1].fitness.values
                    del offspring[i].fitness.values
                        
            for i in range(len(offspring)):
                if random.random() < self.mutation_prob:
                    subdomain_toolbox.mutate(offspring[i])
                    del offspring[i].fitness.values
                    
            # 评估新个体
            invalid_ind = [ind for ind in offspring if not ind.fitness.valid]
            fitnesses = list(map(subdomain_toolbox.evaluate, invalid_ind))
            for ind, fit in zip(invalid_ind, fitnesses):
                ind.fitness.values = fit
                
            # 替换种群
            subdomain_pop[:] = offspring
            
            # 更新最佳解
            current_best = tools.selBest(subdomain_pop, 1)[0]
            if current_best.fitness.values[0] < best_fitness:
                best_ind = tools.selBest(subdomain_pop, 1)[0]
                best_fitness = best_ind.fitness.values[0]
                print(f"子域优化 - 代数 {gen}: 新最佳适应度 = {best_fitness:.6f}")
            
            # 每几代打印一次统计信息
            if gen % 5 == 0:
                fits = [ind.fitness.values[0] for ind in subdomain_pop]
                print(f"子域优化 - 代数 {gen}: 最小 = {min(fits):.6f}, 平均 = {sum(fits)/len(fits):.6f}")
        
        # 构造优化后的材料分布
        optimized_material = material.copy()
        for i, idx in enumerate(subdomain_indices):
            optimized_material.flat[idx] = best_ind[i]
        
        return optimized_material, best_fitness
    
@contextmanager
def gpu_memory_manager():
    """
GPU内存管理上下文管理器
    自动清理GPU内存的上下文管理器
    """
    try:
        yield
    finally:
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()

class ResourceManager:
    """资源管理类，处理GPU内存和系统资源"""
    
    @staticmethod
    def cleanup_memory():
        """清理内存"""
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        gc.collect()
    
    @staticmethod
    def get_memory_usage():
        """获取内存使用情况"""
        if torch.cuda.is_available():
            allocated = torch.cuda.memory_allocated() / 1024**3  # GB
            cached = torch.cuda.memory_reserved() / 1024**3  # GB
            return f"GPU内存: 已分配 {allocated:.2f}GB, 已缓存 {cached:.2f}GB"
        return "CPU模式"
    
    @staticmethod
    def monitor_memory(func):
        """内存监控装饰器"""
        def wrapper(*args, **kwargs):
            print(f"执行 {func.__name__} 前: {ResourceManager.get_memory_usage()}")
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                ResourceManager.cleanup_memory()
                print(f"执行 {func.__name__} 后: {ResourceManager.get_memory_usage()}")
        return wrapper
        """处理模型预测结果并转换为正确的形状"""
        with torch.no_grad():
            predicted_shape = self.model(material_tensor).cpu().numpy()
        
        # 确保形状一致 - 处理不同的输出格式
        if len(predicted_shape.shape) == 4:  # [batch, channels, height, width]
            batch, channels, height, width = predicted_shape.shape
            # 转换为[height, width, channels]格式
            predicted_shape = predicted_shape.squeeze(0).transpose(1, 2, 0)
        elif len(predicted_shape.shape) == 3:  # [channels, height, width]
            channels, height, width = predicted_shape.shape
            predicted_shape = predicted_shape.transpose(1, 2, 0)
        elif len(predicted_shape.shape) == 2:  # [batch, flattened]
            # 计算可能的高度和宽度
            total_elements = predicted_shape.shape[1]
            channels = self.target_shape.shape[-1]
            area = total_elements // channels
            height = width = int(np.sqrt(area))
            
            if height * width * channels != total_elements:
                # 如果不是完美平方数，使用目标高度
                height = self.target_shape.shape[0]
                width = total_elements // (height * channels)
                
            predicted_shape = predicted_shape.reshape(height, width, channels)
        
        # 如果维度仍不匹配，则进行插值调整到目标尺寸
        if predicted_shape.shape != self.target_shape.shape:
            from scipy.interpolate import griddata
            
            # 创建原始和目标网格
            src_h, src_w = predicted_shape.shape[:2]
            tgt_h, tgt_w = self.target_shape.shape[:2]
            channels = self.target_shape.shape[-1]
            
            src_x = np.linspace(0, 1, src_w)
            src_y = np.linspace(0, 1, src_h)
            tgt_x = np.linspace(0, 1, tgt_w)
            tgt_y = np.linspace(0, 1, tgt_h)
            
            XX, YY = np.meshgrid(tgt_x, tgt_y)
            
            # 创建调整后的形状数组
            adjusted_shape = np.zeros(self.target_shape.shape)
            
            # 对每个通道进行插值
            for c in range(channels):
                # 创建源点和值
                points = []
                values = []
                for i in range(src_h):
                    for j in range(src_w):
                        points.append([src_y[i], src_x[j]])
                        values.append(predicted_shape[i, j, c])
                
                # 在目标网格上插值
                adjusted_shape[..., c] = griddata(np.array(points), np.array(values), (YY, XX), method='linear')
            
            predicted_shape = adjusted_shape
            
        return predicted_shape

    def _evaluate_material(self, material: np.ndarray) -> Tuple[np.ndarray, float]:
        """评估给定材料分布的预测形状与MSE。"""
        material_with_channel = np.stack([material, material], axis=2)
        material_norm = (material_with_channel - self.material_mean) / self.material_std
        material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0).to(self.device)
        with torch.no_grad():
            predicted_shape = self.model(material_tensor).cpu().numpy()
        predicted_shape = self.shape_processor.process_model_output(
            predicted_shape, self.target_shape.shape
        )
        if self.shape_mean is not None and self.shape_std is not None:
            predicted_shape_denorm = predicted_shape * self.shape_std + self.shape_mean
        else:
            predicted_shape_denorm = predicted_shape
        mse = np.mean((predicted_shape_denorm - self.target_shape) ** 2)
        return predicted_shape_denorm, mse

    def design(self, target_shape, material_shape=(15, 15), normalize=True, init_material: Optional[np.ndarray] = None):
        """
        执行逆向设计过程，寻找能够产生目标变形的最佳材料分布
        
        参数:
            target_shape: 目标形状 [C, H, W] 或 [H, W, C]
            material_shape: 材料分布的形状 (高度, 宽度)
            normalize: 是否对目标形状进行归一化 (已不再使用，保留参数兼容性)
            
        返回:
            最佳材料分布
        """
        start_time = time.time()
        print(f"开始逆向设计 - 目标形状: {target_shape.shape}, 材料形状: {material_shape}")
        
        # 保存材料形状
        self.material_shape = material_shape
        
        # 确保形状正确
        if target_shape.shape[-1] != 2 and target_shape.shape[-1] != 3:
            if target_shape.shape[0] == 2 or target_shape.shape[0] == 3:
                # 转换 [C, H, W] 到 [H, W, C]
                target_shape = np.transpose(target_shape, (1, 2, 0))
        
        # 保存原始目标形状，不再进行归一化
        self.target_shape = target_shape
        
        print(f"目标形状准备完成，开始全局优化...")
        
        # 重新创建工具箱
        self._create_toolbox(material_shape)
        
        # 第一步: 全局优化
        print("步骤1: 全局优化...")
        population = self.toolbox.population(n=self.global_population_size)
        
        # 全局优化
        best_ind = None
        best_fitness = float('inf')
        
        for gen in range(self.global_generations):
            # 评估种群
            fitnesses = list(map(self.toolbox.evaluate, population))
            for ind, fit in zip(population, fitnesses):
                ind.fitness.values = fit
                
            # 记录当前最佳解
            current_best = tools.selBest(population, 1)[0]
            current_best_fitness = current_best.fitness.values[0]
            self.global_fitness_history.append(current_best_fitness)
            
            if current_best_fitness < best_fitness:
                best_fitness = current_best_fitness
                best_ind = creator.Individual(current_best)
                
            # 每10代显示一次当前最佳适应度
            if gen % 10 == 0 or gen == self.global_generations - 1:
                print(f"全局优化 - 代数: {gen+1}/{self.global_generations}, 最佳适应度: {best_fitness:.6f}")
                
            # 选择下一代个体
            offspring = self.toolbox.select(population, len(population) - self.global_elite_size)
            
            # 添加精英个体
            elite = tools.selBest(population, self.global_elite_size)
            offspring = list(map(self.toolbox.clone, offspring))
            offspring.extend(elite)
            
            # 交叉
            for i in range(1, len(offspring) - self.global_elite_size, 2):
                if random.random() < self.global_crossover_prob:
                    offspring[i-1], offspring[i] = self.toolbox.mate(offspring[i-1], offspring[i])
                    del offspring[i-1].fitness.values
                    del offspring[i].fitness.values
                    
            # 变异
            for i in range(len(offspring) - self.global_elite_size):
                if random.random() < self.global_mutation_prob:
                    offspring[i], = self.toolbox.mutate(offspring[i])
                    del offspring[i].fitness.values
                    
            # 重新评估有效性未知的个体
            invalid_ind = [ind for ind in offspring if not ind.fitness.valid]
            fitnesses = map(self.toolbox.evaluate, invalid_ind)
            for ind, fit in zip(invalid_ind, fitnesses):
                ind.fitness.values = fit
                
            # 替换种群
            population[:] = offspring
        
        # 获取全局优化的最佳解
        if best_ind is None:
            best_ind = tools.selBest(population, 1)[0]
            best_fitness = best_ind.fitness.values[0]
            
        global_best_material = np.array(best_ind).reshape(self.material_shape)
        global_best_fitness = best_fitness
        
        print(f"\n全局优化完成 - 最佳适应度: {global_best_fitness:.6f}")
        
        # 使用前向模型预测全局最佳解的形状
        material_with_channel = np.stack([global_best_material, global_best_material], axis=2)
        material_norm = (material_with_channel - self.material_mean) / self.material_std
        material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0).to(self.device)
        
        # 使用处理函数获取预测形状并反归一化
        predicted_shape_norm = self._process_prediction(material_tensor)
        if self.shape_mean is not None and self.shape_std is not None:
            global_predicted_shape = predicted_shape_norm * self.shape_std + self.shape_mean
        else:
            global_predicted_shape = predicted_shape_norm
        
        # 第二步: 子域优化
        best_material = global_best_material
        best_fitness = global_best_fitness
        predicted_shape = global_predicted_shape
        
        print("\n步骤2: 子域优化...")
        
        for step in range(self.subdomain_steps):
            print(f"子域优化阶段 {step+1}/{self.subdomain_steps}:")
            
            # 找出误差最大的子域
            subdomain_mask = self._find_subdomain(best_material, predicted_shape, self.subdomain_size)
            
            # 运行子域优化
            optimized_subdomain_material, subdomain_fitness = self._optimize_subdomain(
                best_material, np.where(subdomain_mask)[0], best_material.flatten())
            
            # 用子域优化结果更新材料分布
            best_material = optimized_subdomain_material
            
            # 最终评估
            material_with_channel = np.stack([best_material, best_material], axis=2)
            material_norm = (material_with_channel - self.material_mean) / self.material_std
            material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0).to(self.device)
            
            # 使用处理函数获取最终预测形状
            final_predicted_shape_norm = self._process_prediction(material_tensor)
            
            # 反标准化为实际位移
            if self.shape_mean is not None and self.shape_std is not None:
                final_predicted_shape = final_predicted_shape_norm * self.shape_std + self.shape_mean
            else:
                final_predicted_shape = final_predicted_shape_norm
            
            # 计算最终误差（使用反归一化后的值）
            final_mse = np.mean((final_predicted_shape - self.target_shape) ** 2)
            print(f"优化完成。最终误差: {final_mse:.6f}")
            
            # 如果子域优化改进了结果，更新最佳解
            if final_mse < best_fitness:
                improvement = (best_fitness - final_mse) / best_fitness * 100
                best_material = optimized_subdomain_material
                best_fitness = final_mse
                predicted_shape = final_predicted_shape
                print(f"子域优化成功 - 新适应度: {final_mse:.6f}，改进: {improvement:.2f}%")
            else:
                print(f"子域优化未能改进结果 - 子域适应度: {subdomain_fitness:.6f}，最佳适应度: {best_fitness:.6f}")
        
        total_time = time.time() - start_time
        print(f"\n逆向设计完成 - 总耗时: {total_time:.2f}秒, 最终适应度: {best_fitness:.6f}")
            
        # 可视化结果
        self._visualize_results(best_material, final_predicted_shape, target_shape)
        
        # 显示优化历史
        self._plot_optimization_history()
        
        return best_material, final_predicted_shape
    
    def _visualize_results(self, material, predicted_shape, target_shape):
        """可视化逆向设计结果"""
        plt.figure(figsize=(15, 12))
        
        # 显示材料分布
        plt.subplot(3, 2, 1)
        plt.imshow(material, cmap='binary')
        plt.colorbar()
        plt.title('Designed Material Distribution')
        
        # 显示目标形状
        plt.subplot(3, 2, 2)
        if target_shape.shape[-1] == 2:
            # 如果是二维位移，显示位移场的幅值
            target_shape_mag = np.sqrt(np.sum(target_shape**2, axis=-1))
            plt.imshow(target_shape_mag)
            plt.colorbar()
            plt.title('Target Deformation Magnitude')
        else:
            # 如果是三维位移，先显示XY平面的位移幅值
            target_shape_mag = np.sqrt(np.sum(target_shape[...,:2]**2, axis=-1))
            plt.imshow(target_shape_mag)
            plt.colorbar()
            plt.title('Target Deformation XY Magnitude')
        
        # 显示预测的XY变形场
        plt.subplot(3, 2, 3)
        if predicted_shape.shape[-1] >= 2:
            pred_shape_mag_xy = np.sqrt(np.sum(predicted_shape[...,:2]**2, axis=-1))
            plt.imshow(pred_shape_mag_xy)
            plt.colorbar()
            plt.title('Predicted Deformation XY Magnitude')
        
        # 显示X方向位移
        plt.subplot(3, 2, 4)
        plt.imshow(predicted_shape[...,0])
        plt.colorbar()
        plt.title('Displacement in X')
        
        # 显示Y方向位移
        plt.subplot(3, 2, 5)
        plt.imshow(predicted_shape[...,1])
        plt.colorbar()
        plt.title('Displacement in Y')
        
        # 如果有Z方向位移，也显示
        if predicted_shape.shape[-1] >= 3:
            plt.subplot(3, 2, 6)
            plt.imshow(predicted_shape[...,2])
            plt.colorbar()
            plt.title('Displacement in Z')
        
        # 保存图像
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = inverse_design_dir / f'inverse_design_result_{timestamp}.png'
        plt.tight_layout()
        plt.savefig(save_path)
        print(f"可视化结果已保存到: {save_path}")
        plt.close()
    
    def _plot_optimization_history(self):
        """绘制优化历史"""
        plt.figure(figsize=(12, 6))
        
        # 绘制全局优化历史
        plt.subplot(1, 2, 1)
        plt.plot(range(1, len(self.global_fitness_history) + 1), self.global_fitness_history)
        plt.xlabel('Generation')
        plt.ylabel('Fitness')
        plt.title('Global Optimization History')
        plt.grid(True)
        
        # 绘制子域优化历史
        if self.subdomain_fitness_history:
            plt.subplot(1, 2, 2)
            for i, history in enumerate(self.subdomain_fitness_history):
                plt.plot(range(1, len(history) + 1), history, label=f'Subdomain {i+1}')
            plt.xlabel('Generation')
            plt.ylabel('Fitness')
            plt.title('Subdomain Optimization History')
            plt.legend()
            plt.grid(True)
        
        # 保存图像
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_path = inverse_design_dir / f'optimization_history_{timestamp}.png'
        plt.tight_layout()
        plt.savefig(save_path)
        print(f"优化历史已保存到: {save_path}")
        plt.close()

def run_inverse_design(target_shape, material_shape=(15, 15), model_path=None):
    """执行逆向设计的主函数"""
    # 设置设备
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f'使用设备: {device}')
    
    # 加载预训练模型
    if model_path is None:
        # 查找最新的模型文件
        model_path = Path("F:/Academy/shcolar/3D_plate/DeepL/results/models")
        model_files = list(model_path.glob("best_model_20250517_001506.pt"))
        if not model_files:
            print("错误: 未找到预训练模型")
            return None
            
        model_path = sorted(model_files, key=os.path.getmtime)[-1]
    
    print(f"加载预训练模型: {model_path}")
    
    # 创建模型并加载权重
    input_channels = 2  # 修改为2，与预训练模型匹配
    output_channels = target_shape.shape[-1] if target_shape.shape[-1] in [2, 3] else target_shape.shape[0]
    
    predictor = PlateDeformationPredictor(
        input_channels=input_channels,
        output_channels=output_channels,
        device=device
    )
    
    checkpoint = predictor.load_model(model_path, load_optimizer=False)
    
    # 获取数据统计信息(如果存在)
    shape_mean = checkpoint.get('shape_mean', None)
    shape_std = checkpoint.get('shape_std', None)
    
    # 打印统计信息，帮助调试
    print(f"形状均值: {shape_mean}")
    print(f"形状标准差: {shape_std}")
    
    # 如果缺少统计信息，设为默认值
    if shape_mean is None:
        shape_mean = 0.0
        print("警告: 使用默认形状均值 0.0")
    if shape_std is None:
        shape_std = 1.0
        print("警告: 使用默认形状标准差 1.0")
    
    # 创建逆向设计器
    designer = ImprovedInverseDesigner(
        forward_model=predictor.model,
        device=device,
        shape_mean=shape_mean,
        shape_std=shape_std
    )
    
    # 执行逆向设计
    result_material, result_predicted = designer.design(target_shape, material_shape)
    
    # 显示设计结果的详细评估
    print("\n设计结果评估:")
    
    # 计算与目标之间的均方误差
    mse = np.mean((result_predicted - target_shape) ** 2)
    print(f"均方误差 (MSE): {mse:.6f}")
    
    # 计算相对误差（只统计目标值较大的点）
    mask = np.abs(target_shape) > 1.0
    rel_error = np.nan  # 先给默认值，防止未赋值报错
    if np.any(mask):
        rel_error = np.mean(np.abs(result_predicted[mask] - target_shape[mask]) / (np.abs(target_shape[mask]) + 1e-8))
        print(f"平均相对误差(过滤小值): {rel_error:.2%}")
    else:
        print("目标值大于1的点太少，无法统计相对误差")
    
    # 计算最大位移方向的误差
    max_dir = np.argmax(np.mean(np.abs(target_shape), axis=(0, 1)))
    dir_names = ['X', 'Y', 'Z']
    max_dir_name = dir_names[max_dir] if max_dir < len(dir_names) else f"方向{max_dir}"
    max_dir_error = np.mean(np.abs(result_predicted[..., max_dir] - target_shape[..., max_dir]))
    print(f"主要位移方向({max_dir_name})的平均误差: {max_dir_error:.6f}")
    
    # 以专门的文件格式保存结果
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    result_path = inverse_design_dir / f'design_result_{timestamp}.npz'
    np.savez(
        result_path,
        material=result_material,
        predicted=result_predicted,
        target=target_shape,
        mse=mse,
        relative_error=rel_error
    )
    print(f"设计结果已保存到: {result_path}")
    
    return result_material, result_predicted

def create_target_shape(shape_type='saddle', size=(15, 15), amplitude=0.01):
    """
    创建目标变形形状用于测试
    
    参数:
        shape_type: 形状类型，可选'saddle'(鞍形),'dome'(穹顶),'twist'(扭转)
        size: 形状尺寸 (height, width)
        amplitude: 变形幅度
    
    返回:
        目标形状数组 [H, W, C]，其中C=2表示X,Y方向位移
    """
    height, width = size
    x = np.linspace(-1, 1, width)
    y = np.linspace(-1, 1, height)
    xx, yy = np.meshgrid(x, y)
    
    target = np.zeros((height, width, 2))
    
    if shape_type == 'saddle':
        # 鞍形变形 - X和Y方向的位移与坐标成正比
        target[:,:,0] = amplitude * xx * yy  # X方向位移
        target[:,:,1] = amplitude * xx * yy  # Y方向位移
    
    elif shape_type == 'dome':
        # 穹顶形变形 - 中心向外辐射的位移
        r = np.sqrt(xx**2 + yy**2)
        theta = np.arctan2(yy, xx)
        displacement = amplitude * (1 - r)
        target[:,:,0] = displacement * np.cos(theta)  # X方向位移
        target[:,:,1] = displacement * np.sin(theta)  # Y方向位移
    
    elif shape_type == 'twist':
        # 扭转变形 - 类似于材料的扭转
        r = np.sqrt(xx**2 + yy**2)
        theta = np.arctan2(yy, xx)
        target[:,:,0] = -amplitude * r * np.sin(theta)  # X方向位移
        target[:,:,1] = amplitude * r * np.cos(theta)  # Y方向位移
    
    else:
        raise ValueError(f"未知的形状类型: {shape_type}")
    
    return target

def create_custom_surface_with_downsampling(
    high_res_grid=(46, 46), 
    low_res_grid=(16, 16),  # 改为16×16
    domain_size_mm=40.0, 
    amplitude=1.0
):
    """
    1. 在高分辨率网格上生成一个位移场，基于函数 z=0.2(u+v)(2-u-v)。
    2. 将位移加到原始坐标上得到变形后的坐标。
    3. 直接采样降采样到低分辨率网格（从第1个点开始，每隔2个点取样）。
    4. 得到变形后的坐标作为最终的目标位移场。
    """
    # 1. 定义高分辨率网格 (46x46 for 40mm)
    high_res_x = np.linspace(0, domain_size_mm, high_res_grid[0])
    high_res_y = np.linspace(0, domain_size_mm, high_res_grid[1])
    xx_high, yy_high = np.meshgrid(high_res_x, high_res_y, indexing='ij')

    # 2. 计算位移场：使用函数 z=0.2(u+v)(2-u-v)
    # 将物理坐标归一化到函数定义域 [0,2]
    u = xx_high * (2.0 / domain_size_mm)  # 映射到 [0,2]
    v = yy_high * (2.0 / domain_size_mm)  # 映射到 [0,2]
    
    # 计算函数值作为位移
    z = 0.2 * (u + v) * (2 - u - v)
    
    # 使用函数值作为位移增量（乘以振幅系数来控制位移大小）
    dx_high = amplitude * z
    dy_high = amplitude * z

    # 3. 计算变形后的坐标（原始坐标 + 位移）
    deformed_x_high = xx_high + dx_high
    deformed_y_high = yy_high + dy_high

    # 4. 直接采样到低分辨率网格
    # 从第1个点开始，每隔2个点取样
    indices = np.arange(0, 46, 3)  # 生成[0,3,6,...,45]的索引
    
    # 使用这些索引进行采样
    xx_low = xx_high[indices][:, indices]
    yy_low = yy_high[indices][:, indices]
    deformed_x_low = deformed_x_high[indices][:, indices]
    deformed_y_low = deformed_y_high[indices][:, indices]

    # 5. 最终的目标位移场就是变形后的坐标
    target_dx = deformed_x_low 
    target_dy = deformed_y_low 
    print(f"target_dx: {target_dx}")
    print(f"target_dy: {target_dy}")
    # 6. 组合成最终的目标形状
    target_shape = np.zeros((low_res_grid[0], low_res_grid[1], 2))
    target_shape[..., 0] = target_dx
    target_shape[..., 1] = target_dy

    return target_shape

def main():
    """主函数 - 演示逆向设计流程"""
    # 设置随机种子
    np.random.seed(42)
    random.seed(42)
    torch.manual_seed(42)
    
    # 选择目标类型
    print("请选择目标类型：")
    print("1. 使用数据集中的样本作为目标")
    print("2. 使用模型生成的目标形状 (如saddle/dome/twist)")
    print("3. 随机生成材料分布并用模型预测变形场作为目标")
    print("4. 自定义生成目标位移场 (高分辨率生成后降采样)")
    print("5. 从测试集加载目标形状")
    choice = input("输入1、2、3、4或5: ").strip()
    
    if choice == '1':
        # 1. 加载训练集数据
        data_path = r"F:\Academy\shcolar\3D_plate\data\disp&distribution\1515_3000_temp100_frame5_float64.mat"
        material_distribution, displacement_field = load_matlab_data(data_path, num_samples=3000, random_sampling=False)
        
        # 2. 选取一个样本（比如第0个）作为逆向目标，只用xy方向
        target_idx = int(input("请输入要选用的数据集样本索引（0~2999）: ").strip() or "0")
        target_shape = displacement_field[target_idx][..., :2]  # shape: [15, 15, 2]
        print("目标形状统计：", "均值", target_shape.mean(), "最大", target_shape.max(), "最小", target_shape.min())
        material_shape = (15, 15)
    elif choice == '2':
        # 选择生成目标的类型
        print("可选形状类型: saddle, dome, twist")
        shape_type = input("请输入形状类型（默认saddle）: ").strip() or 'saddle'
        amplitude = float(input("请输入幅值（默认0.01）: ").strip() or "202")
        material_shape = (15, 15)
        target_shape = create_target_shape(shape_type=shape_type, size=material_shape, amplitude=amplitude)
        print(f"生成的目标形状类型: {shape_type}, 幅值: {amplitude}")
        print("目标形状统计：", "均值", target_shape.mean(), "最大", target_shape.max(), "最小", target_shape.min())
    elif choice == '3':
        # 随机生成材料分布并用模型预测变形场作为目标
        material_shape = (15, 15)
        # 生成二值材料分布
        material = np.random.randint(0, 2, size=material_shape)
        print("已随机生成材料分布。材料统计：均值", material.mean(), "最大", material.max(), "最小", material.min())
        # 构造模型输入
        material_with_channel = np.stack([material, material], axis=2)
        material_mean = 0.5
        material_std = 0.5
        material_norm = (material_with_channel - material_mean) / material_std
        material_tensor = torch.from_numpy(material_norm).float().permute(2, 0, 1).unsqueeze(0)
        # 设备选择
        device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        material_tensor = material_tensor.to(device)
        # 加载模型
        model_path = Path("F:/Academy/shcolar/3D_plate/DeepL/results/models")
        model_files = list(model_path.glob("best_model_20250517_001506.pt"))
        if not model_files:
            print("错误: 未找到预训练模型")
            return
        model_path = sorted(model_files, key=os.path.getmtime)[-1]
        input_channels = 2
        # 先用2通道输出
        output_channels = 2
        predictor = PlateDeformationPredictor(
            input_channels=input_channels,
            output_channels=output_channels,
            device=device
        )
        checkpoint = predictor.load_model(model_path, load_optimizer=False)
        shape_mean = checkpoint.get('shape_mean', 0.0)
        shape_std = checkpoint.get('shape_std', 1.0)
        # 正向预测
        with torch.no_grad():
            predicted_shape = predictor.model(material_tensor).cpu().numpy()
        # 反归一化
        if len(predicted_shape.shape) == 4:
            predicted_shape = predicted_shape.squeeze(0).transpose(1, 2, 0)
        elif len(predicted_shape.shape) == 3:
            predicted_shape = predicted_shape.transpose(1, 2, 0)
        predicted_shape = predicted_shape * shape_std + shape_mean
        target_shape = predicted_shape
        print("用模型正向预测得到目标形状。目标形状统计：", "均值", target_shape.mean(), "最大", target_shape.max(), "最小", target_shape.min())
    elif choice == '4':
        # 使用自定义函数生成目标位移场，并进行降采样
        material_shape = (16, 16)  # 改为16×16
        amplitude = float(input("请输入位移场幅值（默认1.0，控制位移大小）: ").strip() or "1.0")
        target_shape = create_custom_surface_with_downsampling(
            high_res_grid=(46, 46),
            low_res_grid=material_shape,
            domain_size_mm=40.0,
            amplitude=amplitude
        )
        print(f"\n已生成目标位移场 (基于函数z=0.2(u+v)(2-u-v), 40mm正方形, 从46x46降采样到16x16, 幅值={amplitude})。")
        print("目标形状统计：", "均值", target_shape.mean(), "最大", target_shape.max(), "最小", target_shape.min())
        surface_function = (f"z=0.2(u+v)(2-u-v) (amp={amplitude}) on 40mm grid, "
                          f"downsampled from 46x46 to 16x16")
    elif choice == '5':
        # 从测试集加载目标形状
        print("\n从测试集加载目标形状")
        test_data_path = input("请输入测试集路径（直接回车使用默认路径）: ").strip()
        if not test_data_path:
            test_data_path = r"F:\Academy\shcolar\3D_plate\data\disp&distribution\test_data.mat"
        
        # 加载测试集数据
        if not os.path.exists(test_data_path):
            print(f"错误: 找不到测试集文件 {test_data_path}")
            return
        
        print(f"正在加载测试集: {test_data_path}")
        mat_data = sio.loadmat(test_data_path)
        displacement_field = mat_data.get('displacement_field')
        
        if displacement_field is None:
            print("错误: 数据文件中没有'displacement_field'字段")
            return
        
        # 显示数据集信息
        print(f"\n测试集信息:")
        print(f"样本总数: {len(displacement_field)}")
        print(f"每个样本的形状: {displacement_field[0].shape}")
        
        # 让用户选择样本
        while True:
            try:
                idx = int(input(f"\n请输入要选择的样本索引 (0-{len(displacement_field)-1}): "))
                if 0 <= idx < len(displacement_field):
                    break
                print(f"索引必须在0和{len(displacement_field)-1}之间")
            except ValueError:
                print("请输入有效的数字")
        
        # 获取选择的样本，只取XY方向的位移
        target_shape = displacement_field[idx][..., :2]
        material_shape = (15, 15)
        
        # 显示选择的样本信息
        print(f"\n选择的样本 {idx} 统计信息:")
        print(f"X方向位移范围: [{target_shape[...,0].min():.4f}, {target_shape[...,0].max():.4f}]")
        print(f"Y方向位移范围: [{target_shape[...,1].min():.4f}, {target_shape[...,1].max():.4f}]")
        print(f"位移场均值: {target_shape.mean():.4f}")
        print(f"位移场标准差: {target_shape.std():.4f}")
        
        # 创建图形展示目标形状
        plt.figure(figsize=(15, 5))
        
        # 绘制X方向位移场
        plt.subplot(131)
        plt.imshow(target_shape[..., 0], cmap='viridis')
        plt.colorbar()
        plt.title('X方向位移场')
        
        # 绘制Y方向位移场
        plt.subplot(132)
        plt.imshow(target_shape[..., 1], cmap='viridis')
        plt.colorbar()
        plt.title('Y方向位移场')
        
        # 绘制位移场大小
        plt.subplot(133)
        displacement_magnitude = np.sqrt(np.sum(target_shape**2, axis=-1))
        plt.imshow(displacement_magnitude, cmap='viridis')
        plt.colorbar()
        plt.title('位移场大小')
        
        plt.tight_layout()
        plt.show()
    else:
        print("无效输入，退出。")
        return
    
    # 运行逆向设计
    result_material, result_prediction = run_inverse_design(
        target_shape=target_shape,
        material_shape=material_shape
    )
    
    # 如果是自定义函数，输出函数表达式
    if 'surface_function' in locals():
        print(f"本次目标曲面函数表达式: {surface_function}")
    
    print("逆向设计完成!")

if __name__ == "__main__":
    main()
