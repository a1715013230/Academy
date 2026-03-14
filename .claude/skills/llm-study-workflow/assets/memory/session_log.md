# 对话记录

> 每次对话结束前追加一条记录。不要覆盖旧记录。

---

### 2026-02-09 (初始化)
- 学习内容：完成项目方案设计（PaperOwl + PaperAgent）、所有文档体系
- 完成状态：方案完成，代码未开始
- 关键决策：
  - 教学方式从"抄写式"升级为"引导式"
  - 确定 Qwen2.5-7B-Instruct 作为基座
  - 确定 SFT -> GRPO -> DPO(消融) -> 飞轮 的训练路径
- 遇到的问题：文档齐全但代码落地为零
- 下次继续：创建 llm-study-workflow skill，然后开始 Week 1 数据工程

---

### 2026-02-09 (Week 1 Day 1)
- 学习内容：
  - 概念：预训练 vs 后训练、BPE Tokenizer
  - 编码：完成 01_download_pwc.py（PWC API 数据下载）
- 完成状态：
  - 概念笔记 2 份（week01_pretrain_vs_posttrain.md, week01_bpe_tokenizer.md）
  - 编码笔记 1 份（week01_code_01_download_pwc.md）
  - 代码验收通过（分页下载、错误处理、延时保护）
- 关键收获：
  - 理解了预训练（学语言）vs 后训练（学任务）的本质区别
  - 理解了 BPE 的 trade-off（词表大小 vs 序列长度）
  - 学会了分页 API 的标准处理模式（while url）
  - 踩坑：f-string 中文括号、函数忘记 return、save_data 忘记参数
- 工作流优化：
  - 确定了三层笔记体系（概念笔记、编码笔记、对话日志）
  - 更新了 teaching_rules.md 的笔记规则
- 下次继续：02_build_ground_truth.py（从原始数据构建 ground truth）

---

### 2026-02-13 (Week 1 Day 2)
- 学习内容：
  - 运行 01_download_pwc.py，发现 PWC API 已 302 重定向到 HuggingFace
  - Debug 过程：JSONDecodeError → 打印响应内容 → 发现返回 HTML → 确认 API 迁移
  - 改用 HuggingFace datasets 库，但 `paperswithcode/evaluations` 数据集不存在
- 关键收获：
  - API 迁移/下线是真实工作中常见的坑
  - debug 三步法：看错误信息 → 打印中间结果 → 定位根因
  - try-except 的 break 位置很重要，否则后续代码仍会执行
  - UnboundLocalError：except 里没 break 导致 data 变量未赋值就被引用
- 遇到的问题：PWC API 不可用，需要找替代数据源
- 后续进展：
  - 调查发现 PWC 已被 HuggingFace 收购，网站关闭，数据存档在 `pwc-archive` 组织下
  - 正确的数据集 ID：`pwc-archive/evaluation-tables`（2254 条，含 task/categories/datasets/subtasks 等字段）
  - 修复了脚本：`load_dataset("pwc-archive/evaluation-tables", split="train")` + `ds.to_json()` 保存
  - 踩坑：`split="train"` 后 ds 是 Dataset 不是 DatasetDict，不能用 `.keys()`
  - 踩坑：`ds.to_list()` 对嵌套结构很慢会卡住，改用 `ds.to_json()` 直接导出
- 下次继续：运行修复后的脚本确认输出，然后进入 02_build_ground_truth.py

---

### 2026-02-14 ~ 2026-02-15（项目重构 + 文档完成）
- 项目变更：
  - PaperOwl → MathOwl（数学推理后训练，含金量更高）
  - PaperAgent → AgentOwl（通用工具 Agent 训练）
- MathOwl 文档完成：
  - plan.tex(9.5/10)：完整训练路线、reward 函数（含 is_equivalent + 防 hacking 四条硬规则 + 格式 gating + 答案段长度上限）、消融表（含 G=4 和 1.0 correctness 消融行）、3 seeds 评测、解码参数固定
  - interview_quick.tex(9.5/10)
  - interview_deep.tex(9.5/10)：同步 plan.tex 所有改动
- AgentOwl 文档完成：
  - plan.tex(9.5/10)：BFCL V3 版本固定、seen/unseen 拆分、AgentInstruct 改为 THUDM/AgentInstruct
  - interview_quick.tex(9.5/10)
  - interview_deep.tex(9.5/10)
- 记忆文件更新：learner_profile.md / progress.md / session_log.md 全部更新到新项目
- 下次继续：基础概念学习（Self-Attention 复杂度等 P0 概念）→ Week 1 数据工程脚本

---

### 2026-02-15（学习体系重建）

- 学习内容：
  - 重建 curriculum.md：新增 Phase 0（Transformer 基础速通 2 周）+ Phase 1（后训练理论 2 周），概念学习独立于代码周
  - 24 个概念按学习顺序编号，每个三层深度（白话→公式→面试话术）
  - 同步更新全部 skill 文件：SKILL.md / interview_knowledge_map.md / learner_profile.md / progress.md / MEMORY.md
- 完成状态：体系重建完成，准备开始 Phase 0 概念 01
- 关键决策：
  - 旧路线把概念散在代码周里不够系统，新路线先打基础再写代码
  - Phase 0 纯概念不写代码，Phase 2 开始才写代码
- 下次继续：概念 01 — Transformer 整体架构（Layer 1 白话 + Layer 2 公式 + Layer 3 面试话术）

---

### 2026-02-16（Phase 0 概念 01）

- 学习内容：
  - 概念 01：Transformer 整体架构
  - 纠正了"Transformer 解决梯度消失"的误解 → 实际解决长距离依赖
  - 纠正了"causal mask 防梯度消失"的误解 → 实际是防止看到未来 token
  - 理解了三种架构对比：Encoder-Only / Decoder-Only / Encoder-Decoder
  - 理解了 Decoder-Only 的内部结构：Embedding → 28 × (Attention + FFN) → 输出概率
- 完成状态：
  - 概念笔记 1 份（week0a_01_transformer_architecture.md）
  - 三个验收问题回答通过（第 3 题 causal mask 有修正）
- 关键收获：
  - Transformer 核心贡献是解决长距离依赖，不是梯度消失
  - Decoder-Only 的原因：自回归任务输入输出同一序列，不需要 Encoder
  - causal mask = 防作弊（下三角矩阵，上三角设负无穷）
- 下次继续：概念 02 — Embedding + Positional Encoding

---

### 2026-02-22（Phase 0 概念 02 + 手撕标记更新）

- 学习内容：
  - 概念 02：Embedding + Positional Encoding
  - Token Embedding = V×d 查找表，位置信息通过加法注入
  - 正弦编码公式手算（d=4, 2 token）
  - 正弦编码 vs RoPE：绝对位置外推差 → 相对位置更优
  - Qwen2.5-7B Embedding 参数量 ≈ 5.4 亿（~7%），SFT 时冻结
  - 更新 curriculum.md / progress.md / MEMORY.md 加入手撕代码标记（P0-P3 分级）
- 完成状态：
  - 概念笔记 1 份（week0a_02_embedding_positional_encoding.md）
  - 手撕标记更新完成（curriculum + progress + MEMORY）
- 关键收获：
  - 加法注入位置信息不改变维度，比拼接更高效
  - 正弦编码的时钟类比：不同维度 = 不同频率的指针
  - weight tying：Embedding 和 LM Head 共享权重
- 下次继续：概念 03 — Self-Attention 机制 + 🔥手撕 scaled_dot_product_attention


---

### 2026-03-13 23:32

- 学习内容：非课程会话，整理 Git 暂存区
- 完成状态：完成
- 关键决策：仅保留代码、Markdown、源码模板类文件在暂存区，先移出 PDF、SVG、NPZ、模型权重等大文件和结果产物
- 遇到的问题：原暂存区混入大量结果图与二进制文件；另有 4 个早先暂存的学习示例文件当前工作区已不存在，因此未重新加入暂存
- 下次继续：如需提交，可直接基于当前暂存区 commit/push；若还想更聚焦，可继续缩窄到单个项目目录
