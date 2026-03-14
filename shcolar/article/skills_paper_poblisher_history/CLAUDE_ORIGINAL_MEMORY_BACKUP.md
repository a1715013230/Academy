# Claude 原始记忆备份（供 Codex 恢复使用）

> 创建时间：2026-03-02 by Claude Code
> 用途：Codex 重建项目记忆时删除了这些内容，此文件作为恢复参考

---

## 项目概况

### 基本信息
- **论文语言**：中文
- **材料系统**：15×15 双层 LCE 板（active/passive 材料）
- **边界条件**：对角两点约束
- **核心方法**：前向 U-Net（材料→位移）+ 逆向 GDA（目标位移→材料）
- **主要贡献**：共回转分解 + 梯度-离散混合优化 + 集成不确定性引导

### 当前状态（2026-03-02）
- ✅ 修订计划完成（`paper_revision_plan.md`）
- ✅ 前向模型定版：`UNet16 + 3channel + bs128`（R²=0.9976）
- ✅ 代码修复完成（共回转分解、逆向框架）
- ✅ 画图脚本优化完成（`plot_rigid_corot_from_npy_new.py`）
- ⏳ 主文 LaTeX 待重写（`main_v2.tex` 已有 528 行草稿）
- ⏳ 图表待生成（等 P0-P3 实验数据）

---

## 已锁定决策

### 1. 前向模型口径
- **定版模型**：`UNet16 + 3channel + bs128`
- **评估指标**：
  - R² = 0.997606
  - RMSE = 0.591587 mm
  - MAE = 0.341404 mm
- **训练数据**：160k 样本（90% train / 10% val）
- **BC 强制**：对角两点约束（训练时不强制，推理时强制）

### 2. 共回转分解
- **公式**：$u_z = u_z^{\mathrm{rig}} + u_z^{\mathrm{res}}$
- **方法**：Kabsch 最佳刚体对齐
- **优势**：去除刚体平移/旋转，只保留变形分量
- **应用**：前向模型预测 $u_z^{\mathrm{res}}$，复原时加回 $u_z^{\mathrm{rig}}$

### 3. 逆向设计框架（GDA）
- **全称**：Gradient-Discrete Algorithm
- **核心机制**：
  1. 梯度优化（连续松弛）
  2. 离散化（Gumbel-Softmax + 温度退火）
  3. 集成采样（50 候选 × 5 模型）
  4. 不确定性引导翻转（Flip-Vote）
- **对比基线**：GA（遗传算法）、Random（随机搜索）

### 4. 形状分析
- **分类方法**：FFT + 二次曲面拟合 + 曲率分析
- **形状类别**：bending_x, bending_y, saddle, twist, checker_ripple, other
- **代表样本选择**：光滑度排序（median_then_smooth）
- **不再使用**：解析表达式拟合（余弦级数）

### 5. ID 边界声明
- **位置**：摘要末句 + 引言贡献末句 + 结论末句
- **统一句式**：结果在独立同分布测试集上验证，不构成 OOD 泛化结论

---

## 实验依赖关系

### P0: 形状分析（当前阻塞点）
- **脚本**：`function/analyze_reachable_shapes.py`
- **输入**：验证集 NPZ（disp_corot_z, disp_abs_z）
- **输出**：
  - `reach_corot_reachability_scatter.svg`
  - `reach_corot_shape_features.csv`
  - `reach_corot_shape_summary.json`
  - 代表样本 SVG（每类 5 个）
- **状态**：需确认产出文件是否完整

### P1: 逆向设计案例
- **脚本**：`inverse_design/framework/run_inverse_cases.py`
- **输入**：代表样本编号（来自 P0）
- **输出**：
  - 优化材料分布（L0/L1）
  - ML 预测位移
  - `summary.json`（策略统计）
- **依赖**：P0 完成后锁定代表编号

### P2: FEM 验证
- **工具**：Abaqus
- **输入**：P1 输出的材料分布
- **输出**：FEM 验证位移、残差图
- **依赖**：P1 完成

### P3: 收敛对比
- **脚本**：`inverse_design/framework/run_demo_xyz.py`（加 hook 记录每步误差）
- **对比**：corot 指导 vs absolute 指导
- **输出**：收敛曲线数据
- **依赖**：独立（可与 P1/P2 并行）

---

## 关键文件路径

### 代码
- 前向训练：`forward/train_with_orientation_xy.py`, `forward/train_orientation_z.py`
- 前向评估：`function/evaluate_forward_scatter.py`
- 形状分析：`function/analyze_reachable_shapes.py`
- 逆向框架：`inverse_design/framework/run_demo_xyz.py`, `run_inverse_cases.py`
- 画图脚本索引：`function/plotting_scripts_index.md`

### 数据
- 训练数据：`E:\data\deduplicate\deduped_test_materials_abs&corot_1210_160k.npz`（已不存在）
- 前向模型：`E:\results\checkpoints\1158.*\best_model.pth`（XY 模型）
- 前向模型：`E:\results\checkpoints\1145.*\best_model.pth`（Z 模型）
- 验证集索引：`results/model_results/xy/*/val_indices.npz`

### 文档
- 修订计划：`paper_revision_plan.md`
- 审阅报告：`paper_review_strict_sun_xu.md`
- 主文草稿：`\\wsl.localhost\Ubuntu\home\asou\my_overleaf\overleaf-toolkit\article\main\main_v2.tex`

---

## 写作规则（从用户更正中积累）

### 1. 禁止使用 `\paragraph{}` 加粗小标题
- ❌ `\paragraph{材料编码}`
- ✅ 直接用正文叙述或 `\subsubsection{}`

### 2. 禁止单独的错误汇总表
- ❌ 表格列出所有样本误差
- ✅ 用箱线图/CDF 展示分布

### 3. 案例驱动叙事（参考 Xu 2025 / Sun 2022）
- 先讲一个完整案例（目标→优化→验证）
- 再推广到统计结果

### 4. 算法命名统一
- ❌ "G+D"、"Gradient+Discrete"、"梯度-离散"
- ✅ "GDA"（Gradient-Discrete Algorithm）

### 5. 逆向目标来源
- ❌ "从 FEM 数据集中选取目标，再用 FEM 验证"（循环论证）
- ✅ "从前向模型预测的可达形状空间中选取目标，用 FEM 验证 ML 预测的材料分布"

---

## 术语对照表

| 中文 | 英文 | LaTeX 符号 |
|------|------|-----------|
| 绝对位移 | Absolute displacement | $u_z$ |
| 刚体位移 | Rigid-body displacement | $u_z^{\mathrm{rig}}$ |
| 共回转位移 | Corotational displacement | $u_z^{\mathrm{res}}$ |
| 材料分布 | Material distribution | $\mathbf{m}$ |
| 取向角 | Orientation angle | $\theta$ |
| 主动材料 | Active material | - |
| 被动材料 | Passive material | - |
| 梯度-离散算法 | Gradient-Discrete Algorithm | GDA |
| 遗传算法 | Genetic Algorithm | GA |
| 集成采样 | Ensemble sampling | - |
| 不确定性引导 | Uncertainty-guided | - |

---

## 参考论文风格

### Xu 2025 (AFM)
- 案例驱动：先展示一个完整的逆向设计案例
- 图表密集：每个机制都有对应的可视化
- 消融实验：逐步移除模块，展示每个模块的贡献

### Sun 2022 (Adv Funct Mater)
- 方法-结果分离：方法节只写"做了什么"，结果节只写"得到什么"
- 定量对比：所有声称都有数字支撑
- 误差分析：不只报平均值，还报分布（箱线图/CDF）

### Sun 2024 (Perspective)
- 简洁叙事：避免重复描述
- 术语统一：全文使用相同的符号和缩写
- ID 边界声明：明确说明结果的适用范围

---

## 常见错误与修正

### 1. 过度宣传
- ❌ "显著提升"、"鲁棒性强"、"高效"、"广泛适用"
- ✅ "reduced error from A to B under the same budget"
- ✅ "showed lower variance across n targets"
- ✅ "required fewer forward evaluations"
- ✅ "validated on in-distribution targets"

### 2. 重复叙事
- ❌ 引言讲一遍方法，方法节再讲一遍
- ✅ 引言只讲"为什么需要这个方法"，方法节讲"怎么做"

### 3. 图表不一致
- ❌ Fig.2 用的模型 vs Tab.1 用的模型不一致
- ✅ 全文统一使用 `UNet16 + 3channel + bs128`

### 4. 缺少 ID 边界声明
- ❌ "本方法可以广泛应用于各种材料系统"
- ✅ "结果在独立同分布测试集上验证，不构成 OOD 泛化结论"

---

## 下一步行动（按优先级）

### 高优先级
1. ✅ 优化画图脚本（plot_rigid_corot_from_npy_new.py）— 已完成
2. ⏳ 确认 P0 产出（analyze_reachable_shapes.py）
3. ⏳ 画 Fig.2 + Fig.S1 + Fig.S2

### 中优先级
4. ⏳ 跑 P1（run_inverse_cases.py）— 等 P0 确认代表编号
5. ⏳ 跑 P2（Abaqus FEM）— 等 P1 完成
6. ⏳ 跑 P3（收敛对比）— 可与 P1/P2 并行

### 低优先级
7. ⏳ 重写 main_v2.tex（方法/结果分离）
8. ⏳ 回填 TODO/TBD
9. ⏳ 措辞打磨（去除宣传性语言）

---

## 版本历史

- **2026-02-10**：项目启动，修订计划完成
- **2026-02-16**：SKILL.md 重写，main_v2.tex 草稿完成
- **2026-02-28**：修订计划精简，图表方案确定
- **2026-03-02**：画图脚本优化，项目记忆整理

---

## Claude 的更新日志（2026-03-02）

### 2026-03-02 by Claude Code
- ✅ 优化 `plot_rigid_corot_from_npy_new.py`（论文级样式：SVG 矢量输出、LaTeX 公式标注、无刻度边框）
- ✅ 创建 `plotting_scripts_index.md`（17 个主脚本索引，含用途/输入/输出/配置说明）
- ✅ 创建 `3D_LCE_plate_project_memory.md`（项目完整记忆，迁移到公共历史路径）
- ✅ 更新 `paper-polisher/assets/memory/project_state.md`（添加记忆文件链接，更新进度表）
- ✅ 创建 `AI_collaboration_config.md`（协作配置文件）

---

## 联系人与资源

- **用户**：Administrator
- **项目路径**：`D:\Academy\shcolar\3D_LCE_plate\`
- **Overleaf 路径**：`\\wsl.localhost\Ubuntu\home\asou\my_overleaf\overleaf-toolkit\article\main\`
- **数据备份**：E 盘（已不可用，需从本地 results/ 重建）
- **参考论文**：`.claude/skills/paper-polisher/assets/reference_papers/`
