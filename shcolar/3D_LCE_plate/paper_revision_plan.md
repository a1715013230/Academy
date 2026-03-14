# 3D_LCE_plate 论文图表修订计划（2026-03-04 锁定版）

> 本文件为当前图表方案唯一清单基准。  
> 目标：在控制主文篇幅的前提下，保证“方法-证据-结论”闭环完整，且逆向模型创新点可审稿复核。

---

## 1) 已锁定决策

- 前向主模型口径：`UNet16 + 3channel + bs128`
- 主文图表：**5 图（Fig.1-Fig.5）**
- 补充图表：**3 图（Fig.S1-Fig.S3）**
- 原“可达形状分布图（旧 Fig.3）”不再作为主文主线图
- 术语统一：
  - `Designed material`
  - `GDA optimization loop`
  - `Gradient update`
  - `Discrete greedy update`
  - `Converged?`

## 绘图窗口执行规范（固定）

- 绘图时必须遵守配色协调性，优先与已有已定版图片保持同一视觉语言。
- 调色前先参考同组历史图片的特征：主色关系、饱和度、明度、对比度、网格线强度与边框风格。
- 调整采用小步迭代，不允许盲目大幅改色；每次只改少量参数并进行对比确认。
- 若无用户明确指令，不得主动切换整套配色风格。

---

## 2) 主文图表计划（Fig.1-Fig.5）

## Fig.1 问题定义与闭环框架

- (a) Problem setup：3D 板示意（材料分布 -> 变形）
- (b) Closed-loop framework：`Target shape -> Inverse model -> Candidate materials -> Forward model -> Top-K selection -> GDA optimization loop -> Designed material`
- 主要脚本/工具：
  - `function/make_svg_problem_plates_3d_grid.py`
  - `function/make_inverse_framework_demo_figs.py`
  - 流程框图使用 Visio/drawio 手绘
- 状态：进行中

## Fig.2 前向模型证据

- (a) Corotational decomposition 示意
- (b) XY displacement scatter（pred vs true）
- (c) Z displacement scatter（pred vs true）
- (d) 2-3 个样本的 3D 对比（target vs pred）
- 主要脚本：
  - `function/plot_rigid_corot_from_npy_new.py`
  - `function/evaluate_forward_scatter.py`
  - `function/evaluate_corot_decomposition.py`
  - `function/plot_corot_decomposition_figure.py`
- 状态：可执行（部分数据待重跑对齐）

## Fig.3 策略对比与收敛

- (a) Accuracy-efficiency trade-off（误差 vs 迭代/耗时）
- (b) Convergence curves（不同策略误差随迭代变化）
- (c) Error distribution（box 或 CDF）
- 主要脚本/数据：
  - `inverse_design/framework/run_demo_xyz.py`
  - `inverse_design/framework/plot_story_figure.py`
  - `results/pipeline_xyz_ensemble/.../strategy_summary.json`
  - `per_sample_metrics.csv`
- 状态：部分可做；(b) 依赖 P3

## Fig.4 逆向模型架构与验证（新增）

- (a) Inverse architecture（简化版）
  - 输入：`Target shape (16x16x3)`
  - 输出：`Material distribution (15x15x2)`
  - 主干：Encoder(4) -> Bottleneck -> Decoder(4) -> Dual-layer head
- (b) Training curves（双Y轴）
  - `Material accuracy (train/val)` + `Shape reconstruction error (train/val)`
- (c) Validation accuracy summary（3柱）
  - `Layer0 / Layer1 / Overall`
- 说明：逐样本结果放 Fig.S3(c)，主文仅保留 summary
- 状态：待补逆向日志提取与绘图脚本

## Fig.5 逆向设计案例（原逆向案例图）

- 建议布局：3行 x 5列（每行1个案例）
  - Target shape | Designed material L0 | Designed material L1 | ML prediction | FEM validation
- 主要脚本/数据：
  - `inverse_design/framework/run_inverse_cases.py`
  - P1/P2 产出目录
- 状态：待 P1 + P2

---

## 3) 补充图表计划（Fig.S1-Fig.S3）

## Fig.S1 前向模型选型依据

- Backbone 对比（精度、成本、训练时间）
- Accuracy-cost 散点
- 脚本：`function/plot_wandb_selected_curves.py`
- 数据：`results/plot_data/lce-forward-sweep/run_results.csv`

## Fig.S2 定版前向模型训练稳定性

- 训练曲线、稳定性统计、消融结果
- 脚本：
  - `function/evaluate_forward_batch_time_range.py`
  - `function/plot_wandb_selected_curves.py`

## Fig.S3 逆向模型详细架构与消融（新增）

- (a) Detailed inverse architecture（含通道数/核大小/激活）
- (b) Inverse ablation（仅保留实际跑过的对比）
- (c) Per-sample validation（13样本条形图，Layer0/Layer1）

---

## 4) 脚本可用性校验（当前）

- 已存在：
  - `function/make_svg_problem_plates_3d_grid.py`
  - `function/make_inverse_framework_demo_figs.py`
  - `function/evaluate_forward_scatter.py`
  - `function/evaluate_corot_decomposition.py`
  - `function/plot_rigid_corot_from_npy_new.py`
  - `function/plot_wandb_selected_curves.py`
  - `inverse_design/framework/run_inverse_cases.py`
  - `inverse_design/framework/run_demo_xyz.py`
- 不存在（已从方案中移除）：
  - `function/make_svg_problem_plates_real_data.py`

---

## 5) 执行顺序（依赖）

1. 固化 Fig.1 文字标签与术语（当前可立即完成）
2. 完成 Fig.2 前向证据图的定版导出
3. 执行 P3，补齐 Fig.3(b) 收敛曲线
4. 提取逆向训练与验证日志，完成 Fig.4(b)(c)
5. 执行 P1/P2，完成 Fig.5 案例与 FEM 对照
6. 输出 Fig.S1-S3，并统一 caption 与正文图号引用

---

## 6) 一致性检查

- 图号引用与正文一致：Fig.1-Fig.5 + Fig.S1-S3
- Fig.4(c) 为 summary，不与 Fig.S3(c) 逐样本统计重复
- 全文术语不再出现 `refinement loop`/`Stop` 等旧词
- 所有主文图数据口径与锁定模型口径一致
- 所有新生成图与既有图保持配色协调性（按“绘图窗口执行规范”执行）

---

## 7) 2026-03-13 前向消融数据源更新

- `function/plot_wandb_selected_curves.py` 默认数据源已切换到：
  - `results/plot_data/wandb_xy/val_loss.csv`
  - `results/plot_data/wandb_xy/val_r2.csv`
  - `results/plot_data/wandb_xy/run_results.csv`
- XY 已重画：
  - `results/fig/encoding_ablation_unet16_bs256_val_r2_ref.svg`
  - `results/fig/model_ablation_3channel_bs256_runtime_ref.svg`
- Z 消融参考图新增并使用：
  - `results/plot_data/wandb_z/val_r2.csv`
  - `results/plot_data/wandb_z/run_results.csv`
- Z 新增输出：
  - `results/fig/z_model_ablation_corot_3channel_bs128_val_r2_ref.svg`
  - `results/fig/z_model_ablation_corot_3channel_bs128_runtime_ref.svg`
  - `results/fig/z_model_ablation_abs_3channel_bs128_val_r2_ref.svg`
  - `results/fig/z_model_ablation_abs_3channel_bs128_runtime_ref.svg`
- 评估时间-精度图新增：
  - 数据：`results/eval_model_results/batch_time_range/forward_eval_r2_summary.csv`
  - 脚本：`function/plot_forward_eval_time_tradeoff.py`
  - 输出：`results/fig/forward_eval_r2_vs_eval_time_ref.svg`
