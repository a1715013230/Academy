# Paper-Polisher 会话日志

---

## 2026-02-10 会话：修订计划制定 + 代码修改 + 审稿人检查

### 完成的工作

1. **analyze_reachable_shapes.py 代码修改**
   - 收紧 bend vs saddle 分类判据
   - 弱双曲样本归入 bending 而非 other
   - saddle 增加三重判据（曲率比 + 负高斯曲率 + 二次拟合 R²）
   - R2 输出统一为 R2_vs_orig
   - py_compile 验证通过

2. **论文结构诊断**
   - 读取完整 main.tex（532 行）
   - 识别 6 个硬伤（缺可达形状分析、§3 混乱、路径名、空壳、AI 痕迹、重复）
   - 盘点现有图表（6 个占位符）和缺失图表（7 类）

3. **修订计划文档 paper_revision_plan.md**
   - 完成 §一到§十一 + 交付前核对清单
   - 8 张图详细规格（布局/数据源/工具/caption）
   - 5 张表详细规格（列定义/LaTeX 框架）
   - 10 步执行顺序
   - 关键论文话术

4. **关键决策讨论**
   - 逆向目标用真实 FEM 样本（不用解析拟合目标）
   - 同分布问题主动声明
   - 验证集做消融、测试集做展示
   - Fig.6 主文 3×3，剩余放 Supplementary
   - 解析拟合定位为"形状描述"非"逆向目标"

5. **审稿人视角检查**
   - 5 个 Major issues（方法/结果边界、指标不可比、Fig.7 缺材料分布、Tab.3 篇幅、设计空间覆盖率）
   - 5 个 Minor issues（Fig.8 尺寸、Tab.1 缺行、git 基线、caption 语言、FEM 指标定义）

### 未完成 / 下次继续

- [ ] 跑 analyze_reachable_shapes.py 拿数据
- [ ] 确认消融数据用哪一套
- [ ] 写 §2.4 和 §3.2 LaTeX 正文
- [ ] 将 M1-M5 和 m1-m5 的修正写入 paper_revision_plan.md
- [ ] 制作第一批图表（Fig.3, Fig.4, Tab.1, Tab.4）

---

## 2026-02-16 会话：SKILL.md 重写 + 论文改写启动

### 完成的工作

1. **paper-polisher SKILL.md 从零重写**
   - 诊断旧版 6 个问题：Draft Writing 模式丢失、输出模式边界模糊、references/ 辅助文件未被引用、跨 skill 调用规则不明确、Prompt Library 与自身功能重叠、legacy 大量冗余
   - 新版结构：§0 Boot Sequence → §1 Hard Rules (R1-R6) → §2 Modes & Routing (A/B/C) → §3 Prompt Library → §4 Draft Writing → §5 Structure Review → §6 Reference Files → §7 Cross-Skill Calls → §8 Memory Update → §9 Terminology
   - 新增 Mode A/B/C 明确触发词和输出规则
   - 新增 §4 Draft Writing 完整流程（触发词、输入要求、执行步骤、输出格式）
   - 新增 §6 按需读取表（chinese/english_academic_writing.md 等何时读取）
   - 新增 §7 跨 skill 调用规则（$code-analyzer / $academic-paper-analyzer / $humanizer-zh）
   - 文件从 112 行 → 246 行，legacy 保留在 references/archive/

2. **论文当前状态确认**
   - main.tex 531 行，正文各章节有内容，约 95% 框架完成
   - 关键缺口：摘要 2 处 [TBD]、§3.2 重复小节、4 个空占位图、1 个空占位表
   - 同分布问题讨论：确认不是硬伤，修订计划 §九 9.2 已处理

3. **论文改写启动**
   - 读取完整 main.tex（531 行）和 paper_revision_plan.md（617 行）
   - 按修订计划目标结构准备从零创建 main_v2.tex
   - 用户中断，要求先更新记忆后重开窗口

### 未完成 / 下次继续

- [ ] 创建 main_v2.tex（按修订计划目标结构从零重写）
- [ ] 目标结构：§1 引言 → §2 方法(2.1-2.4) → §3 结果(3.1-3.5) → §4 讨论 → §5 结论
- [ ] 图表位置空着，正文语言按参考文献风格重写
- [ ] 消除旧版 6 个硬伤（重复小节、路径名、空壳段落、AI 痕迹、方法/结果重复、缺可达形状分析）
- [ ] 跑 analyze_reachable_shapes.py 拿数据（仍未开始）

---

## 2026-02-16 会话（续）：main_v2.tex 从零重写完成

### 完成的工作

1. **main_v2.tex 创建完成（528 行）**
   - 按修订计划目标结构从零重写：§1 引言 → §2 方法(2.1-2.4) → §3 结果(3.1-3.5) → §4 讨论 → §5 结论
   - 旧版 6 个硬伤全部消除
   - 修订计划 9 条硬约束全部通过
   - 14 个参考文献（仅保留正文实际引用的条目）
   - 8 个图占位符 + 5 个表框架已就位
   - 泛化边界声明在引言、讨论、结论三处一致

2. **新增章节**
   - §2.4 可达形状分析与代表目标选取（仅方法，不出数字）
   - §3.2 可达形状空间统计（新增）
   - §3.4 代表形状逆向设计展示（含 [p25,p75] 声明）
   - §3.5 有限元验证（含 η_MF 定义与百分位列）

3. **关键改进**
   - 引言精简为三段式（背景+挑战+贡献），删除宣传词
   - §4 讨论压缩为四段（协同机制、设计空间覆盖率、泛化边界、局限性）
   - §5 结论以 enumerate 列出四条主要结论，末尾限定泛化边界
   - 方法/结果边界严格执行：§2 无性能数字，§3 不重复公式

### 未完成 / 下次继续

- [ ] 跑 analyze_reachable_shapes.py（P0）→ 回填 Fig.5/6, Tab.2/3
- [ ] 确认消融数据用哪一套 → 回填 Tab.4
- [ ] 回填 Tab.1 的 RMSE 和推断速度
- [ ] 跑逆向 pipeline（P1）→ Fig.7, Tab.5
- [ ] 跑 FEM 验证（P2）→ Tab.5 FEM 误差和百分位
- [ ] 跑共回转 vs 绝对对比（P3）→ Fig.8
- [ ] 制作所有图表，替换 placeholder
- [ ] 写摘要（中英文）
- [ ] 终审：删 [TODO]、统一图注/术语