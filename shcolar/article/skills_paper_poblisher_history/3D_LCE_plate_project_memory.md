# 3D_LCE_plate 项目公共记忆

> 项目路径：`D:\Academy\shcolar\3D_LCE_plate\`  
> 最后更新：2026-03-05
> 协作 AI：Claude Code + Codex (GPT-5)

---

## 快速参考（by Codex）

### 1) 当前锁定口径
- 论文定位：方法论文，结果以 ID 测试集为主，不主动宣称 OOD 泛化。
- 前向模型锁定：`UNet16 + 3channel + bs128`，当前口径 `r2_main = 0.997606`。
- 代表样本：保留形状可达性分析与代表样本选取；解析表达式主叙事已下线。
- 评估口径：批量评估默认复用 `evaluate_forward_scatter.py` 的配置与流程。

### 2) 图表最小方案（主文 5 + SI 3）— 2026-03-04 锁定
- 主文：Fig.1~Fig.5（新增 Fig.4 逆向模型架构与验证）
- SI：Fig.S1~Fig.S3（新增 Fig.S3 逆向详细架构与消融）

### 3) 当前主线脚本
- `function/evaluate_forward_scatter.py`
- `function/evaluate_forward_batch_time_range.py`
- `function/plot_rigid_corot_from_npy_new.py`
- `function/plot_corot_decomposition_figure.py`
- `function/analyze_reachable_shapes.py`
- `function/export_material_and_deformation_figure.py`
- `function/plot_wandb_selected_curves.py`
- `inverse_design/framework/plot_story_figure.py`

完整画图索引：`D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`

### 4) 当前风险点
1. 环境一致性（torch/cuda/gpu）
2. 评估口径一致性（split/BC/key）
3. inverse 输入通道与训练 `displacement_keys` 一致性

---

## 详细记忆（by Claude）

### 项目概况

#### 基本信息
- 论文语言：中文
- 材料系统：15×15 双层 LCE 板（active/passive 材料）
- 边界条件：对角两点约束
- 核心方法：前向 U-Net（材料→位移）+ 逆向 GDA（目标位移→材料）
- 主要贡献：共回转分解 + 梯度-离散混合优化 + 集成不确定性引导

#### 当前状态（2026-03-05）
- 修订计划完成（`paper_revision_plan.md`）
- 前向模型定版（`UNet16 + 3channel + bs128`，R²≈0.9976）
- 逆向模型确认（条件扩散模型，DDPM + UNet2DTemporal）
- 代码修复完成（共回转分解、逆向框架）
- 画图脚本优化完成（前向验证、3D 板可视化、逆向流程素材）
- 逆向架构图绘制中（Visio，条件扩散 U-Net）
- 主文待重写与图表回填（等实验数据）

### 已锁定决策

#### 1. 前向模型口径
- 定版模型：`UNet16 + 3channel + bs128`
- 评估指标：
  - R² = 0.997606
  - RMSE = 0.591587 mm
  - MAE = 0.341404 mm
- 训练数据：160k（90% train / 10% val）
- BC：训练不强制，推理/评估按约束执行

#### 2. 共回转分解
- 公式：`u_z = u_z^{rig} + u_z^{res}`
- 方法：Kabsch 最佳刚体对齐
- 作用：分离刚体分量与真实变形分量

#### 3. 逆向设计框架（GDA + 条件扩散模型）
- 全称：Gradient-Discrete Algorithm
- 逆向模型：**条件扩散模型**（DDPM）
  - 类名：`DualChannelConditionalDiffusionTemporal`
  - 代码路径：`inverse_design/experient/deal_channel_ensemble_1616/single_layer_diffusion_temporal_dual_channel.py`
  - 架构：UNet2DTemporal + Sinusoidal Time Embedding
  - 输入：噪声材料 x_t (2×15×15) + 目标位移条件 [u'_x, u'_y, u''_z] (3×16×16) + 时间步 t ∈ [0,1000]
  - 输出：去噪材料 x_0 (2×15×15)，Channel 0=Layer0 ∈{0,1}，Channel 1=Layer1 ∈{0,1}（需×2恢复为{0,2}）
  - 时间步编码：Sinusoidal Embedding (128-dim) → MLP → 加法注入到 UNet 特征图
  - 扩散过程：cosine beta schedule，T=1000 步
  - 训练损失：BCE loss（支持 Layer0/Layer1 加权）
  - 推理采样：DDPM 50 步 → threshold 0.5 二值化
  - 集成策略：5 模型 Deep Ensemble（不同随机种子）
- GDA 核心机制：
  1. 梯度连续优化
  2. 离散化（Gumbel-Softmax + 温度退火）
  3. 集成采样（多候选）
  4. 不确定性引导翻转（Flip-Vote）
- 对比基线：GA / Random

#### 4. 形状分析
- 分类方法：FFT + 二次曲面拟合 + 曲率分析
- 类别：`bending_x`, `bending_y`, `saddle`, `twist`, `checker_ripple`, `other`
- 代表样本：`median_then_smooth` 光滑度排序
- 解析表达式：不再作为主流程

#### 5. ID 边界声明
- 位置：摘要末句 + 引言贡献末句 + 结论末句
- 口径：仅 in-distribution 验证，不构成 OOD 泛化结论

### 图表方案（详细）

#### 主文（5 图）— 2026-03-04 锁定

1. Fig.1 问题定义 + 闭环框架（Visio 手绘）
2. Fig.2 前向证据：
   - (a) 共回转分解示意
   - (b) XY 散点
   - (c) Z 散点
   - (d) 2~3 个 3D 对比
3. Fig.3 策略对比与收敛（误差-效率 + 曲线 + 分布）
4. Fig.4 逆向模型架构与验证（新增）：
   - (a) Inverse architecture（简化版条件扩散 U-Net，Visio 手绘）
   - (b) Training curves（Material accuracy + Shape error，双 Y 轴）
   - (c) Validation accuracy（Layer0/Layer1/Overall 三柱汇总）
5. Fig.5 逆向设计案例（3行×5列：目标/材料L0/材料L1/ML预测/FEM验证）

~~原 Fig.3 可达形状分布 + 代表样本~~ — 已砍掉（用户确认没必要）

#### 补充材料（3 图）

1. Fig.S1 前向模型选型依据
2. Fig.S2 定版模型训练稳定性
3. Fig.S3 逆向模型详细架构与消融（新增）：
   - (a) Detailed architecture（完整结构图，带通道数/卷积核/激活函数）
   - (b) Ablation study（仅保留实际跑过的对比）
   - (c) Per-sample validation（13 样本逐个条形图，Layer0/Layer1 分色）

#### 术语锁定（2026-03-04）

- Designed material（不是 Target material）
- GDA optimization loop（不是 refinement loop）
- Gradient update / Discrete greedy update（不是 refine）
- Converged?（不是 Stop）

### 实验依赖关系（P0~P3）— 2026-03-03 更新

#### ~~P0 形状分析~~ — 已取消
- ~~脚本：`function/analyze_reachable_shapes.py`~~
- ~~产物：shape scatter + feature csv/json + 代表样本~~
- 取消原因：可达形状分析没必要，逆向目标直接用已选样本（paper_inverse_targets_16x16.npz，13 个样本）

#### P1 逆向案例
- 脚本：`inverse_design/framework/run_inverse_cases.py`
- 依赖：无（P0 依赖已解除）

#### P2 FEM 验证
- 工具：Abaqus
- 依赖：P1 输出材料分布

#### P3 收敛对比
- 脚本：`inverse_design/framework/run_demo_xyz.py`
- 对比：corot 引导 vs absolute 引导

### 关键文件路径

#### 代码
- 前向训练：`forward/train_with_orientation_xy.py`, `forward/train_orientation_z.py`
- 前向评估：`function/evaluate_forward_scatter.py`
- 形状分析：`function/analyze_reachable_shapes.py`
- 逆向框架：`inverse_design/framework/run_demo_xyz.py`, `run_inverse_cases.py`
- 画图索引：`function/plotting_scripts_index.md`

#### 文档
- 修订计划：`paper_revision_plan.md`
- 严格审阅：`paper_review_strict_sun_xu.md`
- 主文草稿：`main_v2.tex`（Overleaf 路径）

### 写作规则（用户更正沉淀）
1. 不使用 `\paragraph{}` 作为正文加粗小标题
2. 不做“单独错误汇总表”，优先箱线图/CDF
3. 案例驱动叙事（先案例后统计）
4. 算法命名统一为 `GDA`
5. 逆向目标来源叙述避免循环论证

### 术语对照（核心）
- 绝对位移：Absolute displacement (`u_z`)
- 刚体位移：Rigid-body displacement (`u_z^{rig}`)
- 共回转位移：Corotational displacement (`u_z^{res}`)
- 材料分布：Material distribution (`m`)
- 梯度-离散算法：Gradient-Discrete Algorithm (`GDA`)

### 参考论文风格
- Xu 2025：案例驱动 + 图表密集 + 模块贡献清晰
- Sun 2022：方法/结果分离 + 全部结论有量化支持
- Sun 2024：措辞收敛 + 术语统一 + 边界声明明确

### 常见错误与修正
1. 过度宣传词（显著提升/广泛适用）→ 改成量化事实
2. 重复叙事（引言与方法重复）→ 引言讲动机，方法讲流程
3. 图表口径不一致 → 全文统一锁定模型与评估协议
4. 缺少 ID 边界声明 → 在摘要/讨论/结论都写清

### 下一步行动（优先级）— 2026-03-05 更新

1. 完成逆向架构图（Visio）→ Fig.4(a) 素材
2. 等新一轮实验跑完（定版模型重跑前向评估、逆向案例、收敛对比）
3. 实验完成后：画 Fig.2 + Fig.S1 + Fig.S2（前向数据）
4. 跑 P1/P2 生成 Fig.5 与 Tab.5
5. 跑 P3 生成 Fig.3 收敛/效率证据
6. 提取逆向训练日志 → Fig.4(b-c)
7. 回填主文与 SI

---

## 更新日志（AI 协作记录）

### 2026-03-02 by Claude Code
- ✅ 优化 `plot_rigid_corot_from_npy_new.py`（论文级样式，SVG 输出）
- ✅ 创建 `plotting_scripts_index.md`（画图脚本索引）
- ✅ 创建 `3D_LCE_plate_project_memory.md`（详细项目记忆）
- ✅ 更新 `.claude/skills/paper-polisher/assets/memory/project_state.md`
- ✅ 创建 `AI_collaboration_config.md`（协作文档）

### 2026-03-02 by Codex (GPT-5)
- ✅ 重写 `plotting_scripts_index.md`（结构化索引）
- ✅ 重建 `3D_LCE_plate_project_memory.md`（快速参考版）
- ⚠️ 说明：重建时覆盖了 Claude 的部分详细内容，现已按协作规则恢复并合并。

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `3D_LCE_plate_project_memory.md`（原因：按协作规则恢复”快速参考+详细记忆”合并版，保留双方日志）
- ✅ 完成 `3D_LCE_plate_project_memory.md`（已恢复 Claude 详细内容并保留 Codex 快速参考）
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：补全 Codex 信息与协作约束）
- ✅ 完成 `AI_collaboration_config.md`（已补全 Codex 类型/职责/记忆路径/工作规则）

### 2026-03-02 by Claude Code — 协作机制 v2

- ✅ 确认协作机制建立完成（双层记忆结构、更新日志规范、协作硬规则）
- ✅ 更新 `.claude/skills/paper-polisher/assets/memory/project_state.md`（添加协作机制完成状态）
- ✅ 升级协作规则为 v2（分层决策机制）：
  - 规则 1：PRECHECK 日志（每次开工必须写预检，明确已读取哪 3 个文件）
  - 规则 2：大/中/小三级决策（大决策必须双 AI 通过用户确认；中任务先声明再执行；小操作直接做后记录）
  - 规则 3：单写者锁（🔒 锁定 / 🔓 释放，同一文件同一时间只有一个 AI 编辑）
  - 规则 4：不删除对方记录


### 2026-03-03 MAJOR DECISION by User + Claude Code

**决策**：砍掉 Fig.3（可达形状分布），主文从 5 图改为 4 图

**理由**：用户确认可达形状分析没必要，逆向展示直接用已选样本（paper_inverse_targets_16x16.npz，13 个样本）

**影响**：
- ✅ P0-LOCK-IDS 标记为 done（逆向目标已有，不再需要跑 analyze_reachable_shapes.py）
- ✅ P1-INVERSE-CASES 依赖解除（不再等 P0）
- ✅ Fig 编号顺移：原 Fig.5 → Fig.3（策略对比），原 Fig.4 → Fig.4（逆向案例）
- ✅ `analyze_reachable_shapes.py` 不再需要跑
- ✅ 更新 task_queue.json 和公共记忆

**决策类型**：大决策（改图表方案）

**确认人**：User + Claude Code（监督角色）

---

### 2026-03-03 PRECHECK by Claude Code

- 已读取：`3D_LCE_plate_project_memory.md`（最后更新：2026-03-02 by Codex v2.6）
- 已读取：`C:\Users\Administrator\.codex\skills\paper-polisher\assets\memory\project_state.md`（v2.6 子任务记忆已接入）
- 已读取：`AI_collaboration_config.md`（v2.6 完整协作机制已生效）
- 今日计划：等待 Codex 通过 open-window 分配任务（P0 或 FIG2）
- 是否涉及大决策：否
- ⚠️ 修正：刚才错误地直接认领了 P0-LOCK-IDS，已撤销，现在等待正式分配流程
- 已读取：`D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md`（最后更新：2026-03-02 by Claude Code）
- 已读取：`D:\Academy\.claude\skills\paper-polisher\assets\memory\project_state.md`
- 已读取：`D:\Academy\shcolar\article\skills_paper_poblisher_history\AI_collaboration_config.md`
- 今日计划：确认 v2 协作机制已生效，并按新规写入首条 PRECHECK 执行记录
- 是否涉及大决策：否
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 PRECHECK+锁机制执行记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — Control Center v2.1 bootstrap
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 10 分钟）by Codex (GPT-5)
- ✅ Created shared control files:
  - `project_control_center.md`
  - `task_queue.json`
  - `event_log.ndjson`
  - `locks/README.md`
- ✅ Registered initial event in `event_log.ndjson` (`init_control_center`)
- ✅ Updated `AI_collaboration_config.md` with v2.1 control-center section
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增总控初始化记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.3 window statistics online
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added master-control window statistics workflow:
  - `window_orchestrator.py`
  - `window_registry.json`
  - `window_status.md`
- ✅ Set controller to `Codex (GPT-5)` and recommended windows = 4 (+1 optional)
- ✅ Initialized `W00` control window and refreshed dashboard snapshot
- ✅ Added task-tracking compatibility fix for UTF-8 BOM in task_queue.json reader
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.3 总控统计记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.4 context compression enabled
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added compact-context workflow:
  - `window_orchestrator.py compress-context`
  - `context_compact.md` (quick human read)
  - `context_compact.json` (quick machine parse)
- ✅ Added event-log rotation support (`archive/event_log_archive_*.ndjson`)
- ✅ Executed first compression pass and generated compact snapshot files
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.4 压缩机制记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.5 auto window bootstrap enabled
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added controller-executed assignment workflow:
  - `window_orchestrator.py open-window`
  - `window_orchestrator.py auto-bootstrap`
- ✅ Added pending assignment queue file: `window_inbox.json`
- ✅ Hooked both skills boot sequence for auto-bootstrap:
  - `C:\Users\Administrator\.codex\skills\paper-polisher\SKILL.md`
  - `D:\Academy\.claude\skills\paper-polisher\SKILL.md`
- ✅ New windows can auto-identify role/task after skill startup (if pending assignment exists)
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.5 自动认领机制记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) - three-session memory merge
- Source sessions merged to avoid omission:
  - `C:\Users\Administrator\.codex\sessions\2026\02\27\rollout-2026-02-27T13-14-27-019c9d85-0b0b-7902-83a6-d069ee0ff031.jsonl`
  - `C:\Users\Administrator\.codex\sessions\2026\02\28\rollout-2026-02-28T16-07-29-019ca349-d1b8-7e72-a767-297ba6385ef9.jsonl`
  - `C:\Users\Administrator\.codex\sessions\2026\03\01\rollout-2026-03-01T17-44-32-019ca8c9-04d5-71d2-a028-75422dd49f60.jsonl`
- Consolidated decisions kept:
  - Writing anchors remain `paper_revision_plan.md` + `paper_review_strict_sun_xu.md`.
  - Pipeline dependency remains `P0 -> P1 -> P2 -> P3` with Fig.2/S1/S2 parallelizable.
  - Forward evaluation baseline uses batch-eval-aligned metric path when conflict appears.
  - Inverse visualization keeps overlay mainline; non-mainline Xu-style standalone views removed.
  - `plot_wandb_selected_curves.py` includes `accuracy_cost` for Fig.S1.
  - `plot_forward_val9_nonoverlap.py` remains forward-only display support.
- Window planning decision:
  - For memory merge only: open `0` new windows.
  - For immediate parallel execution: keep controller + 2 executors (total 3 windows).

### 2026-03-03 by Codex (GPT-5) - major decision sync to paper structure
- Applied confirmed major decision (User + Claude): remove reachable-shape figure from main text.
- Main-text figures are now locked to 4:
  - Fig.1 problem definition + framework
  - Fig.2 forward evidence
  - Fig.3 strategy comparison + convergence (old Fig.5)
  - Fig.4 inverse cases (old Fig.4)
  - Fig.S1/S2 unchanged
- Updated files:
  - `D:\Academy\shcolar\3D_LCE_plate\paper_revision_plan.md`
  - `D:\Academy\shcolar\3D_LCE_plate\paper_review_strict_sun_xu.md`
- Planning logic synced:
  - `P0-LOCK-IDS` considered done
  - `P1` no longer depends on `P0`
  - `analyze_reachable_shapes.py` removed from required run path

### 2026-03-03 by Codex (GPT-5) - figure order adjustment (latest)
- User confirmed main-text display order should be: strategy first, then inverse cases.
- Final locked order:
  - Fig.1 problem definition + framework
  - Fig.2 forward evidence
  - Fig.3 strategy comparison + convergence
  - Fig.4 inverse cases
  - Fig.S1/S2 unchanged
- Synced references in:
  - `D:\Academy\shcolar\3D_LCE_plate\paper_revision_plan.md`
  - `D:\Academy\shcolar\3D_LCE_plate\paper_review_strict_sun_xu.md`

### 2026-03-03 画图指导 by User + Claude Code (最终版)

**任务**：优化 Fig.1 问题定义的 3D 立体板可视化

**需求**：
1. 网格状材料分布（不是随机色块，而是规则网格线）
2. 完全封闭的盒子（6个面全部可见）
3. 平滑的变形（网格线跟随曲面）

**最终方案**：使用 Plotly 的 Surface + Scatter3d 组合

**脚本**：`function/make_svg_problem_plates_3d_grid.py`（2026-03-03 定版）

**关键特性**：
1. 网格状材料分布：绿色底面 + 紫色网格线（8×8 规则网格）
2. 完全封闭盒子：6 个面全部渲染（顶、底、前、后、左、右）
3. 平滑变形：网格线跟随曲面变化
4. 独立厚度控制：材料板 0.08，变形板 0.08
5. 输出格式：SVG + PNG 预览（2倍分辨率）

**使用方法**：
```bash
# 默认参数（8×8 网格）
python function/make_svg_problem_plates_3d_grid.py

# 自定义网格密度和厚度
python function/make_svg_problem_plates_3d_grid.py --n-cells 10 --thickness-flat 0.06 --thickness-deformed 0.08

# 更换配色主题
python function/make_svg_problem_plates_3d_grid.py --theme nature_mineral
```

**输出文件**：
- `plate_material_distribution_3d.svg` - 材料分布（平板，网格状）
- `plate_deformed_shape_3d.svg` - 变形形状（弯曲，网格跟随）
- 对应的 `.png` 预览文件

**技术细节**：
- 使用 Plotly `go.Surface` 渲染主表面
- 使用 `go.Scatter3d` 绘制网格线（略高于表面 0.001）
- 6 个侧面用独立 `go.Surface` 封闭
- 光照：ambient=0.5, diffuse=0.7, specular=0.3
- 相机：eye=(1.5, 1.3, 1.1)，俯视角度

**状态**：✅ 已完成，用户确认满意

### 2026-03-05 by Codex (GPT-5) - forward scatter style sync
- Synced plotting style updates for forward batch evaluation pipeline:
  - `/d/Academy/shcolar/3D_LCE_plate/function/evaluate_forward_scatter.py`
  - `/d/Academy/shcolar/3D_LCE_plate/function/evaluate_forward_batch_time_range.py`
- Added configurable text size controls:
  - `annotate_r2_fontsize`
  - `annotate_metrics_fontsize`
- Updated batch default style (`plot_eval_overrides`):
  - `cmap: magma`
  - `annotate_r2_box: False`
  - `annotate_r2_fontsize: 18`
  - `annotate_metrics_fontsize: 12`
- In no-box mode, removed residual rounded bbox around R² text in `plot_scatter_with_density`.
- Generated demo figures (new style):
  - `/d/Academy/shcolar/3D_LCE_plate/results/fig/demo_batch_style/demo_eval_batch_style_scatter_magma_r2big.svg`
  - `/d/Academy/shcolar/3D_LCE_plate/results/fig/demo_batch_style/demo_eval_batch_style_scatter_magma_r2xlarge_nobox.svg`
- Validation: `py_compile` passed for both scripts.
