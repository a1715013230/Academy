#!/usr/bin/env python

# 16×16 LCE 板逆向设计框架说明（framework 版）

> 这一套代码不是“猜原始材料”，而是**在给定目标位移场的前提下，生成一批物理上合理的材料设计，并用前向代理 + GA 做闭环优化**。  
> 评价的核心指标是**位移误差（响应空间）**，而不是材料像素的 accuracy。

---

## 1. 整体目标与算法思路

场景：二维 16×16 网格上的 LCE 板（15×15 材料元胞），给定目标平面位移场

- 目标位移：`u_target ∈ R^{2×16×16}`（`ux, uy`）
- 设计变量：`m ∈ {0,1,2}^{2×15×15}`（两层 0/90° LCE 与基体）

目标：找到一个或一组材料分布 `m`，使得在前向模型 / FEM 下产生的位移 `u(m)` 尽量接近 `u_target`，同时材料分布应：

- 块状、连通，便于制造；
- 不产生明显的椒盐噪声；
- 不跑到前向模型从未见过的 OOD 区域。

框架分三层：

1. **ForwardModelWrapper（前向代理）**  
   学习 `m → u` 的映射，作为 FEM 的快速近似解。

2. **InverseModelWrapper / InverseEnsembleWrapper（逆向提议器）**  
   从 `u_target` 出发生成**一批候选设计**，并给出这些设计的“共识”和“像素级不确定性”：
   - 候选集合：`candidates` —— 多模型、多采样的材料分布；
   - 锚点设计：`anchor` —— 候选的像素平均 / 众数得到的“共识图”；
   - 容差图：`tolerance` —— 候选间的方差，表示“这个像素可以自由调整的程度”。

   这一层的价值是：**提供合理的初始设计和先验结构**，不是 1:1 复原 FEM 里真实的材料。

3. **GeneticOptimizer（GA + Trust Region + TV）**  
   以 `anchor` / `candidates` 为起点，在前向代理的指导下做闭环优化：

   - 适应度主要基于位移误差：  
     `data_loss = ||F(m) - u_target||`
   - 再加上两类正则：
     - **Trust Region**：惩罚设计偏离 `anchor` 太远  
       `λ_trust · ||m - anchor||`
     - **TV 正则**：惩罚材料图中高频噪声  
       `λ_tv · TV(m)`

   这样 GA 不会一味“攻击”前向代理，而是被约束在 inverse 给出的合理设计空间内细调。

最终输出：

- `inverse_material`：逆向模型给出的锚点设计；
- `inverse_disp_pred`：前向代理对 `inverse_material` 的位移预测；
- `ga_best_material`：GA 优化后的材料；
- `ga_best_disp_pred`：对应的前向预测位移；
- 多种误差指标（R² / MAE 等），用于评估闭环质量。

---

## 2. 目录结构与角色分工

```text
inverse_design/framework/
├── __init__.py                     # 导出主要类
├── forward_wrapper.py              # 前向模型封装 (ForwardModelWrapper)
├── inverse_wrapper_16x16.py        # 逆向模型封装：单模型 + Ensemble + sample_packet
├── optimizer_ga.py                 # 遗传算法优化器 (GeneticOptimizer, GAConfig)
├── data_utils.py                   # 测试数据加载 / 保存 / 可视化辅助
├── pipeline_demo.py                # 把 Forward/Inverse/GA 串起来的通用流程
├── run_demo.py                     # 配置驱动的一键 Demo 脚本
└── README.md                       # 本文档
```

**强烈建议先通读本 README，再看各文件中的注释。**

---

## 3. 数据格式与网格约定

### 3.1 材料与位移张量形状

| 名称            | 形状           | 说明                                                  |
|-----------------|----------------|-------------------------------------------------------|
| `material`      | `(2, 15, 15)`  | 逆向 / GA 内部使用的材料编码（2 层）                  |
| `disp`          | `(2, 16, 16)`  | `(ux, uy)`，前向代理和逆向模型的位移表示             |
| `target_disp`   | `(2, 16, 16)`  | demo / pipeline 的目标位移场                         |
| `candidates`    | `(K, 2, 15,15)`| InverseEnsembleWrapper 采样得到的候选材料集合        |
| `anchor`        | `(2, 15,15)`   | 候选材料的“共识图”（Trust Region 中心）               |
| `tolerance`     | `(2, 15,15)`   | 像素方差归一化到 [0,1]，高值=不确定性大=允许更大变异 |

### 3.2 材料编码规则

内部统一约定：

- **Layer 0**：`{0,1}`，表示「无 LCE / 一种 LCE（例如 0°）」  
- **Layer 1**：外部数据使用 `{0,2}`，训练 / 推理内部会映射到 `{0,1}`，最后还原时再乘 2。

> 这一点在 `inverse_wrapper_16x16.py` 和前处理脚本中已经统一处理，使用本框架时只需要遵守 `(2,15,15)` 的形状约束即可。

### 3.3 网格关系

- 原始 FEM 位移：`61×61` 节点；
- 框架使用的代理网格：`16×16`；
- 下采样规则与 forward 训练脚本一致：

```text
step = (61 - 1) / (16 - 1) = 4
采样索引: 0, 4, 8, ..., 60
```

材料网格 `15×15` 则对应单元中心，和 16×16 节点错一格，这在训练数据构造阶段已经处理好。

---

## 4. 核心组件说明

### 4.1 ForwardModelWrapper（`forward_wrapper.py`）

封装训练好的前向 UNet 代理模型，统一提供：

```python
from inverse_design.framework import ForwardModelWrapper

fwd = ForwardModelWrapper(
    checkpoint_path=r"...\forward\best_model.pth",
    config_path=r"...\forward\config.json",  # 训练脚本写出的 config.json
    device="cuda",                           # 可选，默认自动
)

disp_pred = fwd.predict(material)           # material: (2,15,15) -> (2,16,16)
```

主要职责：

1. 读取 `config.json` 中的网络结构、材料编码方式、标准化参数（`disp_mean/std`）；
2. 将 `material` 编码成训练时的输入通道格式（例如 `[is_LCE, orient_cos, orient_sin, x_norm, y_norm, r_norm]`）；
3. 调用 PyTorch 模型做前向推理，并做反标准化得到物理量级的位移。

ForwardWrapper 是 GA 适应度计算的唯一入口。

---

### 4.2 逆向封装：InverseModelWrapper16x16 & InverseEnsembleWrapper

文件：`inverse_wrapper_16x16.py`

#### 4.2.1 单模型逆向：InverseModelWrapper16x16

```python
from inverse_design.framework import InverseModelWrapper16x16

inv = InverseModelWrapper16x16(
    checkpoint_path=r"...\inverse\16x16\model_0\best_model.pth",
    config_path=r"...\inverse\16x16\model_0\config.json",
    device="cuda",
)

material = inv.infer(target_disp)      # (2,16,16) -> (2,15,15)
```

特点：

- 直接加载 `deal_channel_ensemble_1616` 训练得到的单个扩散模型；
- 内部会：
  - 将 `(2,16,16)` 的目标位移编码成模型需要的条件输入；
  - 调用扩散采样得到 `(2,15,15)` 的材料分布；
  - 做 `{0,1}` ↔ `{0,2}` 的映射。

> 单模型模式下，逆向结果是一幅确定图像，更适合做 baseline 与简单 demo。

#### 4.2.2 Ensemble 逆向：InverseEnsembleWrapper + sample_packet

```python
from inverse_design.framework import InverseEnsembleWrapper

inv_ens = InverseEnsembleWrapper(
    ensemble_dir=r"...\inverse\ensemble_16x16",  # 内含 model_0, model_1, ... 子目录
    device="cuda",
)

packet = inv_ens.sample_packet(
    target_disp,              # (2,16,16)
    num_samples_per_model=3,  # 每个子模型采样次数
)
```

`sample_packet` 返回一个“概率设计包 (Probabilistic Design Packet)`：

```python
{
    "candidates": (K, 2, 15, 15),  # 多模型 × 多采样的候选材料
    "anchor":     (2, 15, 15),     # 每个像素的平均/众数 → 共识材料
    "tolerance":  (2, 15, 15),     # 归一化方差 [0,1] → 不确定性 / 容差
}
```

解释：

- `candidates`：GA 初始种群的来源。把这批设计视为 inverse 提供的“起点云团”。
- `anchor`：Trust Region 的中心。GA 的解不应该离它太远。
- `tolerance`：表示“该像素在不同候选中变化有多大”。未来可以用来做：
  - 不同区域不同的变异概率；
  - 在不确定性高的区域更积极地探索，在不确定性低的区域保持结构。

> 重要观念：Ensemble 逆向输出的不是“真材料”，而是一组**合理的设计建议 + 不确定性**，用于引导后续优化，而不是替代 FEM Ground Truth。

---

### 4.3 GA 优化：optimizer_ga.py

核心类：`GAConfig`, `GeneticOptimizer`

#### 4.3.1 配置结构

```python
from inverse_design.framework import GAConfig

ga_cfg = GAConfig(
    population_size=30,
    n_generations=200,
    mutation_rate=0.02,
    crossover_rate=0.7,
    lambda_trust=0.1,  # 惩罚偏离 anchor
    lambda_tv=0.01,    # 惩罚椒盐噪声
)
```

#### 4.3.2 Fitness 设计（响应优先）

在本框架中，GA 的适应度基于**位移误差 + 正则项**：

```text
data_error = ||F(m) - u_target||_2

trust_penalty = λ_trust · ||m - base_material||_2
tv_penalty    = λ_tv    · TV(m)

fitness = - (data_error + trust_penalty + tv_penalty)
```

其中：

- `base_material` 默认取自 `design_packet["anchor"]`（Ensemble 模式），或单模型的逆向结果；
- `TV(m)` 是在 2 层上的总变分和，抑制材料图中的“椒盐噪声”和不规则碎块。

> 整个 GA 完全不再依赖“材料 accuracy”，只关心**响应空间的误差**以及“不要离 anchor 太远、不要太乱”这类物理/制造正则。

#### 4.3.3 与 design_packet 的耦合

`GeneticOptimizer.optimize` 支持一个可选参数 `design_packet`：

```python
result = optimizer.optimize(
    target_disp,              # (2,16,16)
    design_packet=packet,     # None 或 sample_packet 的结果
)
```

在内部：

- 若提供了 `design_packet`：
  - 初始种群从 `packet["candidates"]` 中随机抽样；
  - `base_material` 设为 `packet["anchor"]`；
  - `tolerance` 保存下来以备未来做自适应变异（目前仅存储）。
- 否则：
  - 初始种群会围绕单模型 inverse 的结果随机扰动。

`optimize` 返回一个结果对象（或字典），包含：

- `best_material`：GA 找到的最佳材料；
- `best_pred_disp`：对应前向预测位移；
- `best_error`：位移误差；
- 以及整个进化过程的日志（可选）。

---

### 4.4 pipeline_demo.py & run_demo.py

这两个文件把 Forward / Inverse / GA 串起来，并提供：

- CLI / 配置式运行 demo；
- 对一批目标位移样本进行 pipeline 测试；
- 保存可视化结果和 JSON/CSV 指标。

#### 4.4.1 典型配置（摘自 `run_demo.py`）

```python
SAMPLE_CONFIG = {
    "mode": "from_forward_dataset",  # or "from_custom_demo"
    "dataset_path": r"...\some_forward_dataset.npz",
    "num_samples": 20,
}

FORWARD_CONFIG = {
    "checkpoint": r"...\forward\best_model.pth",
    "config":     r"...\forward\config.json",
}

INVERSE_CONFIG = {
    "use_ensemble": True,
    "ensemble_dir": r"...\inverse\ensemble_16x16",
    "num_samples_per_model": 3,
    # 若 use_ensemble=False，则使用单模型 checkpoint/config
}

GA_CONFIG = {
    "use_ga": True,
    "population_size": 30,
    "n_generations": 200,
    "mutation_rate": 0.02,
    "lambda_trust": 0.1,
    "lambda_tv": 0.01,
}

OUTPUT_CONFIG = {
    "output_dir": r"...\inverse_design\results\pipeline_demo_test",
    "visualize": True,
    "save_results": True,
}
```

运行：

```bash
python run_demo.py
```

输出结构类似：

```text
results/pipeline_demo_test/
├── sample_0000/
│   ├── pipeline_result.png     # 材料/位移对比可视化
│   ├── metrics.json            # 本样本的详细指标
│   └── materials_and_disp.npz  # 中间结果
├── sample_0001/
│   └── ...
└── summary.json                # 所有样本的统计与排序
```

在 `summary.json` 中，更推荐关注：

- `r2_all / r2_x / r2_y`；
- `mae / rmse`；
- GA 后 vs inverse 初值 的位移误差差异。

材料 accuracy（若有）只用于分析 inverse 的“结构偏好”，**不再作为主评价指标**。

---

## 5. 指标与推荐使用方式

### 5.1 主指标：响应空间（位移）

对于任何一个逆向 / 优化结果，最重要的是：

- `R²(u_pred, u_target)`；
- `MAE(u_pred, u_target)` / `RMSE`；
- 可以在关键区域（如固定角附近）加上权重，计算局部 R²。

这些指标可以：

- 由前向代理直接给出（快速评估大量样本）；
- 对少数关键 demo 再用 FEM 验证一遍，作为金标准。

### 5.2 辅助指标：设计空间（材料）

包括：

- `material_accuracy` / IoU（若有真材料可以对比）；
- TV / 连通性 / 复杂度指标；
- 与 inverse anchor 的偏移量。

它们的意义是：

- 描述当前设计是不是“像人画的”、“可制造的”；
- 分析 inverse 学到了怎样的设计先验；
- 在论文里用于定性/定量展示，不作为主优化目标。

> 重要：本框架已经刻意避免用材料 accuracy 驱动 GA 或整体 pipeline 的决策，只在分析阶段参考。

---

## 6. 与训练脚本的对应关系

| 框架模块                        | 对应训练脚本                                                                     |
|---------------------------------|----------------------------------------------------------------------------------|
| `ForwardModelWrapper`          | `forward/train_with_orientation_xy.py` / `forward/train_orientation_z.py` 等    |
| `InverseModelWrapper16x16`     | `inverse_design/experient/deal_channel_ensemble_1616/train_single_model_16x16.py` |
| `InverseEnsembleWrapper`       | `inverse_design/experient/deal_channel_ensemble_1616/train_ensemble_batch_16x16.py` |
| `sample_packet` 概率设计包     | 上述 ensemble 训练 + `inverse_wrapper_16x16.InverseEnsembleWrapper.sample_packet` |

训练脚本会在模型目录写出：

- `best_model.pth`：权重；
- `config.json`：网络结构、编码方式、标准化参数。

框架通过这两个文件自动重建模型，不需要在这里重复指定细节。

---

## 7. FAQ（常见问题）

**Q1：为什么材料准确率已经 90%+，位移误差还是很大？**  

答：因为位移是全局耦合的非线性响应，哪怕只错了关键区域（例如固定角附近的一条刚度通路），全场位移模态也可能完全不同。  
本框架有意不再用材料 accuracy 评价逆向质量，而是看闭环的位移 R² / MAE。

---

**Q2：GA 优化出的材料为什么变成“噪声图”？**

- 若 `lambda_trust` 太小，GA 会大胆偏离 inverse 提供的 anchor，钻 forward 模型的“漏洞”；
- 若 `lambda_tv` 太小，GA 不会受到复杂度惩罚，容易产生高频椒盐噪声；
- 建议：
  - 起步用 `lambda_trust ≈ 0.1~0.3`, `lambda_tv ≈ 0.01~0.05`；
  - 确认 GA 的初始种群来自 `sample_packet["candidates"]` 而不是完全随机。

---

**Q3：Ensemble 不确定性（tolerance）现在用在什么地方？**

目前 `tolerance` 已经在 GA 中保存，可以用于后续扩展：

- 在不确定性高的像素区域提高变异概率；
- 在不确定性低的区域锁定结构；
- 和 forward 侧的 aleatoric / epistemic 不确定性结合，构建真正的 risk-aware 设计框架。

当前版本主要用于分析与可视化，核心闭环已经可以正常运行。

---

**Q4：如何构建一个有“故事”的 demo 目标？**

推荐两条路径：

1. 使用 `function/build_demo_target_disp_16x16.py` 构造解析形状（扭转、径向扩展等），形成一个理想化目标位移；  
2. 使用 `function/select_demo_target_from_fem.py`，在 FEM 数据集中自动搜索与某个模板最相似、复杂度合理的样本，作为真实场景 demo。

然后将 `target_disp` 交给本 framework 的 `run_demo.py`，展示：

> 目标位移 → 逆向候选 → GA 精修 → 前向 / FEM 验证

这条闭环就是论文和答辩中最有“故事感”的部分。

---

## 8. 更新记录（简要）

- **2024‑11‑26**：初始版本  
  - 前向/逆向封装、GA 优化器、数据工具、闭环 Demo。

- **2025‑xx‑xx**：重构 README 与逆向定位  
  - 明确“响应空间优先”的评价哲学，弱化材料 accuracy 的角色；  
  - 引入概率设计包概念（`candidates / anchor / tolerance`），强调 inverse 是设计先验提议器；  
  - GA 统一采用位移误差 + Trust Region + TV 的 fitness 设计。

---

## 9. 研究定位与后续扩展方向（与相关工作的关系）

这一小节不是代码说明，而是帮助梳理本框架在论文/答辩中的**方法论位置**，以及与类似工作（如 Sun et al., Nat. Commun. 2024）的差异点。后续实现时，可将其中“计划中”项逐步落地。

### 9.1 概率设计先验：从单一解到设计分布

- 多数已有工作（包括基于 ML 的 GD/EA）给定目标位移后，只输出一个“最优设计”，没有显式建模多解性与不确定性。  
- 本框架通过扩散逆向 + Ensemble：
  - 输出一组离散候选 `candidates`，覆盖多个可行拓扑；  
  - 通过 `anchor` 提供一个统计意义上的“共识设计”；  
  - 通过 `tolerance` 提供像素级的不确定性估计。  
- 这一结构可以被视为条件分布 `p(m | u_target)` 的一个近似采样 + 统计摘要，是**多解设计问题**中的一个重要创新点。

当前实现：`sample_packet()` 已完整实现上述三者，并在 GA 初始种群与 Trust Region 中使用 `candidates` 和 `anchor`；`tolerance` 已读入 GA，但尚未参与变异/权重调节。

### 9.2 不确定性感知的 GA：抑制“代理模型攻击”

在仅依赖前向代理的情形下，朴素 GA 很容易生成：

- 在前向模型上误差很小、  
- 但在真实 FEM 上表现很差、  
- 且材料分布高度碎片化的“攻击型设计”（对代理模型的 adversarial attack）。

为避免这一现象，本框架已经引入：

- **Trust Region**：强迫 GA 解不远离 inverse 给出的 `anchor`；  
- **TV 正则**：惩罚材料图的高频变化，使设计更连通、可制造。

进一步计划中（尚未实现）：

- **tolerance‑guided mutation（自适应变异）**  
  - 在 GA 的变异算子中，用 `tolerance` 控制像素级变异率：  
    - 高 `tolerance`（模型意见分歧大） → 变异率高，鼓励探索；  
    - 低 `tolerance`（模型高度一致） → 变异率低甚至 0，锁定关键结构。  
  - 这相当于一个“不确定性感知的软子域优化”。

- **tolerance‑weighted trust（加权信任域）**  
  - 将 Trust 项改为：  
    \[
    L_\text{trust} = \lambda_\text{trust} \sum_{i,j} \frac{1}{\text{tolerance}_{ij} + \epsilon} (m_{ij} - anchor_{ij})^2
    \]
  - 低不确定性区域的偏离将受到极大惩罚，高不确定性区域则松绑。

这些扩展将进一步提升 GA 对“代理攻击”的鲁棒性，并充分利用 inverse ensemble 输出的 `tolerance` 信息。

### 9.3 物理特化的位移损失：距离加权与软子域

在一端固定、一端自由的板结构中，靠近固定端的区域对整体变形模式影响更大。  
为更符合这一物理特性，未来可在 GA 的 `data_error` 中加入空间权重：

- 示例：以固定角 (0,0) 为参考，定义拓扑距离 `d_ij`，权重  
  \[
  w_{ij} \propto \frac{1}{d_{ij} + 1}
  \]
- 或利用目标位移的能量分布：  
  \[
  E_{ij} = ux_{ij}^2 + uy_{ij}^2, \quad
  w_{ij} = 1 + \gamma \left(\frac{E_{ij}}{\overline{E}} - 1\right)
  \]
- 位移误差则写为：  
  \[
  L_\text{disp} = \sum_{i,j} w_{ij} \,\|u_{ij}(m) - u_{ij}^\text{target}\|^2
  \]

这样 GA 会自动更关心“力学上关键”的区域（如固定端附近或高变形区），与现有的 Trust/TV 正则互补。

对应于文献中的 Global–Subdomain 思想，本框架也可以进一步：

- 在 GA 后期锁定绝大部分像素，仅允许在高误差 / 高 `tolerance` 的子域中继续变异（软子域优化）；  
- 在实现上只需在 mutation mask 中使用误差 map 与 `tolerance` 的组合。

### 9.4 高阶选项：Forward‑guided Inverse 训练与 ML‑GD 精修

这部分目前尚未在代码中实现，属于更长期的研究方向：

1. **Forward‑guided Inverse 训练（Physics‑guided inverse）**  
   - 冻结训练好的 forward 模型 `F`；  
   - 在逆向训练中，同时优化材料 loss 和位移 loss，例如：  
     \[
     L = L_\text{mat}(m_\text{pred}, m_\text{true}) + \alpha \,\| F(m_\text{pred}) - u_\text{true}\|^2
     \]
   - 需配合 soft material 表达（如概率图 + soft embedding），避免离散化阻断梯度。  
   - 目标是在训练阶段就增强 inverse 对“响应空间”的感知。

2. **ML‑GD 精修（梯度下降型后处理）**  
   - 在 GA 找到的最优离散设计附近，引入连续变量 `M'`（例如 `M = tanh(M')`），在连续空间上用前向代理的梯度做若干步优化；  
   - 再通过惩罚项或阈值将结果重新二值化；  
   - 作为 Diffusion + GA 之后的“最后一小步”，尽可能榨干 forward 模型中可用的梯度信息。

这两条属于“进阶版 physics‑guided inverse/optimization”，目前主要停留在设计层面，未来可以在独立脚本中原型实现。

### 9.5 Z-only 前向模型与优化层的整体思路（备忘）
在当前工程中，xy 前向模型已经可以做到对 FEM R²≈0.996，而 z-only 前向模型在使用 Sobolev Loss 后仍停留在 R²≈0.94 左右；同时，GA 在闭环中可以将某些样本的位移误差压到约 5–6%，但会显著牺牲材料 acc（例如从 88% 降到 68%）。这一现象对应了两类不同的“难点”：

z 方向：弯曲/屈曲，全局耦合、对曲率敏感，单纯 MSE 或 Sobolev + 标准 UNet 的上限有限；
优化层：在“位移误差”和“设计一致性/可制造性”之间的权衡问题。
基于此，本框架在 z-only 前向模型与优化层上的整体思路如下：

1. **Z-only 前向模型**

使用 ZSobolevLoss 对 z 值与一阶梯度施加约束（value_weight=1.0, grad_weight≈10, lap_weight≈0），保证弯曲形状的平滑性和物理合理性。
后续可以在 UNet bottleneck 处加入 dilated conv / ASPP / Global Context 分支，强化全局感受野，使模型更好刻画“边界材料变化如何影响远处挠度”。
更激进的方向是“幅值‑形状解耦”的双头输出：一个标量头预测最大挠度幅值，一个 map 头预测归一化形状，通过 u_z = A_max · S_norm 合成，降低回归任务难度。
优化层（GA）

2.****
当前 GA 已包含：位移误差 + Trust Region（对 anchor）+ TV 正则 + 可选空间权重（固定端附近误差权重大），能够在多数样本上将 inverse 初值的误差显著压低。
后续将通过 tolerance‑guided mutation / tolerance‑weighted trust，把 Inverse Ensemble 输出的不确定性真正用进变异与正则中，实现“不确定性感知的软子域优化”：
在高 tolerance 区域提高变异率、降低 trust 惩罚；
在低 tolerance 区域几乎锁死结构。
在有 Ground Truth 的 benchmark 上，可以扩展为多目标优化（位移误差 + 材料距离），绘制 R²–材料距离的 Pareto 前沿，展示在响应与设计一致性之间的可控权衡。
可选地在每代 GA 后对精英个体进行局部搜索（memetic algorithm），只在高 tolerance 区域进行小范围像素翻转，以加速收敛并减少对块结构的破坏。
这些思路不会改变现有框架的核心结构（Forward / Inverse / GA 三层），而是作为未来版本中进一步提升 z 精度与优化稳定性的方向参考。