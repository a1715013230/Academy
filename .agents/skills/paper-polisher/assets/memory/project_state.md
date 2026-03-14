# Paper-Polisher 项目记忆：3D-LCE 逆向设计论文

> 最后更新：2026-03-02 by Claude Code
> 论文文件：`\\wsl.localhost\Ubuntu\home\asou\my_overleaf\overleaf-toolkit\article\main\main.tex`
> 修订计划：`D:\Academy\shcolar\3D_LCE_plate\paper_revision_plan.md`
> 项目详细记忆：`D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md`
> 画图脚本索引：`D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`
> AI 协作配置：`D:\Academy\shcolar\article\skills_paper_poblisher_history\AI_collaboration_config.md`

---

## 一、论文基本信息

- **标题**：基于物理解耦的液晶弹性体深度学习生成式逆向设计
- **语言**：中文正文（投稿语言待定）
- **材料系统**：双层 15×15 二值 LCE 板，设计空间 2^450 ≈ 10^135
- **核心方法**：U-Net 前向预测器（共回转表征）+ 条件扩散生成 + G+D 闭环优化
- **参考文献**：Sun 2022 (Adv Funct Mater), Sun 2024 (JMPS), Xu 2025 (Adv Funct Mater)

## 二、当前进度（2026-03-02 更新）

| 阶段 | 状态 |
|------|------|
| 修订计划文档 | ✅ 已完成（paper_revision_plan.md 精简版） |
| 前向模型定版 | ✅ 已完成（UNet16 + 3channel + bs128，R²=0.9976） |
| 代码修改 | ✅ 已完成（共回转分解、逆向框架） |
| 画图脚本优化 | ✅ 已完成（plot_rigid_corot_from_npy_new.py 论文级样式） |
| 画图脚本索引 | ✅ 已完成（plotting_scripts_index.md，17 个主脚本） |
| 项目记忆整理 | ✅ 已完成（迁移到 skills_paper_poblisher_history/） |
| AI 协作机制 | ✅ 已完成（与 Codex GPT-5 建立协作规则） |
| 跑可达形状统计数据 | ⏳ 待确认 P0 产出 |
| 写 LaTeX 正文 | ⏳ main_v2.tex 草稿 528 行，待完善 |
| 制图 | ⏳ 等 P0-P3 实验数据 |

## 三、已确认的关键决策（不可偏离）

### 决策 1：逆向目标用真实 FEM 样本
- 逆向展示（§3.4）的目标直接取自测试集 FEM 位移场
- 解析拟合只作为"形状空间的数学描述"（§3.2），不作为逆向目标
- Tab.3 解析表达式移到 Supplementary，主文一句话引用

### 决策 2：同分布问题主动声明
- 训练/验证/测试集共享同一随机生长机制，论文中主动说明
- 结论限定为 in-distribution 泛化，不主张 OOD
- §4 讨论加入局限性段落（LaTeX 已起草，见 plan §11.2）

### 决策 3：验证集/测试集分工
- 验证集 → §3.3 消融对比（100 个随机目标）
- 测试集 → §3.4 代表形状逆向展示

### 决策 4：Fig.6 布局
- 主文 3行×3列（每类 3 个），剩余放 Supplementary
- 公式不放图内，由 Tab.3 统一列出

### 决策 5：解析拟合定位
- "锦上添花"（证明形状简单），不是"必经之路"（生成逆向目标）

## 四、审稿人视角检查发现的问题（需落实）

### Major Issues
| 编号 | 问题 | 修正 | 状态 |
|------|------|------|------|
| M1 | §2.4 和 §3.2 方法/结果边界不清 | §2.4 不出现数字，§3.2 不重复公式 | 已落实(plan L387,L396) |
| M2 | 验证集/测试集指标不可直接比较 | §3.4 加百分位声明 | 已落实(plan L406,Tab.5 L336) |
| M3 | Fig.7 缺材料分布展示 | 改为 5 列布局含材料分布 | 已落实(plan L188) |
| M4 | Tab.3 篇幅过大 | 主文缩略版+Supplementary完整版 | 已落实(plan L269-307) |
| M5 | 缺设计空间覆盖率讨论 | §4 加"局部平滑性假设"段落 | 已落实(plan L415) |

### Minor Issues
| 编号 | 问题 | 修正 | 状态 |
|------|------|------|------|
| m1 | Fig.8 单栏宽可能不够 | 改双栏宽推荐 | 已落实(plan L202) |
| m2 | Tab.1 缺"z 重构"行 | 加第四行 z_corot+rigid | 已落实(plan L225-226) |
| m3 | git 基线不干净 | 先 commit 再建 revision 分支 | 已落实(plan L450) |
| m4 | caption 语言不统一 | 统一规范已加说明 | 已落实(plan L70) |
| m5 | FEM 一致性指标未定义 | Tab.5 定义 η_MF 公式 | 已落实(plan L337) |

## 五、配图配表总览（2026-03-02 精简版）

### 主文图（5 张）
| 编号 | 内容 | 脚本 | 数据状态 |
|------|------|------|----------|
| Fig.1 | 问题定义 + 闭环框架 | 手绘/PPT | 待画 |
| Fig.2 | 前向模型证据（2×2）| plot_rigid_corot_from_npy_new.py + evaluate_forward_scatter.py + plot_corot_decomposition_figure.py | 脚本就绪，数据已有 |
| Fig.3 | 可达形状分布 + 代表样本 | analyze_reachable_shapes.py | 需跑 P0 |
| Fig.4 | 逆向设计案例（3×5）| export_material_and_deformation_figure.py | 需跑 P1+P2 |
| Fig.5 | 策略对比与收敛（1×3）| plot_story_figure.py | 部分已有，需跑 P1+P3 |

### 补充材料图（2 张）
| 编号 | 内容 | 脚本 | 数据状态 |
|------|------|------|----------|
| Fig.S1 | 前向模型选型依据 | plot_wandb_selected_curves.py | 数据已有 |
| Fig.S2 | 训练稳定性 | plot_wandb_selected_curves.py | 数据已有 |

### 表（主文 3 张 + Supp 2 张）
| 编号 | 内容 | 位置 | 数据状态 |
|------|------|------|----------|
| Tab.1 | 前向预测器性能 | 主文 | 数据已有（R²=0.9976） |
| Tab.2 | 形状类别统计 | Supp | 需跑 P0 |
| Tab.3 | 解析表达式（已移除）| - | 不再使用 |
| Tab.4 | 消融对比 | 主文 | 数据已有 |
| Tab.5 | FEM 验证 | 主文 | 需跑 P2 |

## 六、analyze_reachable_shapes.py 修改记录

### 已完成的代码修改（2026-02-10）
1. **_classify_shape 函数**：弱双曲（opp_curv_ratio ≤ 0.25）归入 bending 而非 other；saddle 判定收紧（ratio ≥ 0.35, neg_gauss ≥ 0.12, quad_r2 ≥ 0.90）
2. **SHAPE_ANALYSIS_CONFIG**：bend_like_opp_curv_ratio_max=0.25, saddle_min_opp_curv_ratio=0.35, saddle_min_neg_gauss_norm=0.12, saddle_min_quad_r2=0.90, fit_show_max_terms=6, cosine_simplify_coef_digits=3, cosine_simplify_min_r2=0.99, cosine_simplify_max_terms_hard=6, representative_min_r2=0.995, representatives_per_class=5, display_classes=[bending_x, bending_y, saddle]
3. **R2 标注**：输出统一为 R2_vs_orig（相对原始形状）

## 七、下一步行动

1. 跑 `analyze_reachable_shapes.py` → 拿到 Fig.5/6, Tab.2/3 数据
2. 跑逆向 pipeline（P1）→ 拿到 Fig.7 逆向案例 R² 值
3. 跑 FEM 验证（P2）→ 回填 Tab.5 的 FEM 误差
4. 跑共回转 vs 绝对对比（P3）→ 拿到 Fig.8 收敛对比误差值
5. 回填摘要 [TBD]（预测精度 + 加速倍数）
6. 制作所有图表，替换 placeholder，写 Fig.1/Fig.2 caption
7. 终审：删剩余 [TODO]、统一图注/术语

## 八、2026-02-16 新增：paper-polisher SKILL.md 重写

- SKILL.md 已从零重写（246 行），结构化为 §0-§9
- 新增 Mode A/B/C 输出模式、§4 Draft Writing、§6 按需读取表、§7 跨 skill 调用
- legacy 版本保留在 `references/archive/SKILL_full_legacy.md`

## 九、2026-02-16 新增：main_v2.tex 创建完成

- 路径：`\\wsl.localhost\Ubuntu\home\asou\my_overleaf\overleaf-toolkit\article\main\main_v2.tex`
- 528 行，按修订计划目标结构从零重写
- 结构：§1 引言 → §2 方法(2.1-2.4) → §3 结果(3.1-3.5) → §4 讨论 → §5 结论
- 旧版 6 个硬伤全部消除：无重复小节、无路径名、无空壳段落、无 AI 痕迹、方法/结果边界清晰、新增可达形状分析
- 修订计划 9 条硬约束全部通过（7/9 完全通过，2/9 因数据未跑为 [TODO] 状态）
- 14 个参考文献（仅保留正文实际引用的条目）
- 8 个图占位符 + 5 个表框架已就位
- 泛化边界声明在引言、讨论、结论三处一致
- 待回填：所有 [TODO] 标记的数据（需跑 P0-P3 实验）