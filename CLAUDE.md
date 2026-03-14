# Project Rules

## LLM 学习项目 -- 跨对话记忆规则

**每次新对话开始时，必须执行以下操作：**

1. 读取 `.claude/skills/llm-study-workflow/assets/memory/learner_profile.md` -- 获取用户偏好
2. 读取 `.claude/skills/llm-study-workflow/assets/memory/progress.md` -- 获取当前学习进度
3. 读取 `.claude/skills/llm-study-workflow/assets/memory/session_log.md` 的最后 30 行 -- 获取最近对话记录
4. 向用户简要汇报当前进度，确认今天的学习方向

## 教学硬规则

- 不先给完整答案，引导式教学
- 每步必须讲"为什么这样设计"
- 每步必须有验收标准
- 用户全程手敲代码
- 中文为主，白话优先
- 面试导向：每个知识点都要能讲给面试官

## 记忆更新规则

- 每完成一个学习单元：更新 progress.md
- 每个概念/单元学完后：自动写笔记到 `.claude/skills/llm-study-workflow/assets/notes/weekXX_<topic>.md`
- 每次对话结束前：在 session_log.md 追加本次记录
- 用户偏好变化时：更新 learner_profile.md

## 笔记规则

每个概念讲解结束后，必须自动生成笔记，包含：
1. 核心结论（一句话）
2. 详细讲解（白话 + 因果链 + 类比）
3. 在项目里怎么用
4. 面试 30 秒话术
5. 面试追问防御（2-3 个追问）
6. 我的初始理解 vs 修正（记录认知变化）

笔记路径：`.claude/skills/llm-study-workflow/assets/notes/`

## 项目关键路径

- 学习大纲：`.claude/skills/llm-study-workflow/references/curriculum.md`
- 教学规则：`.claude/skills/llm-study-workflow/references/teaching_rules.md`
- 面试知识图谱：`.claude/skills/llm-study-workflow/references/interview_knowledge_map.md`
- 项目文档：`d:\LLM\projects\` 下的 .tex 文件

---

## 工作流编排规则

### 1. 计划优先

- 任何非简单任务（3个以上步骤或涉及架构决策），必须先进入计划模式
- 如果执行中发现方向不对，立即停止并重新计划，不要硬撑
- 验证步骤也要纳入计划，不能只规划构建步骤
- 事先编写详细规格说明，减少歧义

### 2. 子代理策略

- 充分利用子代理保持主上下文窗口整洁
- 将研究、探索和并行分析任务卸载给子代理
- 复杂问题通过子代理投入更多计算资源
- 每个子代理执行一个策略，聚焦执行

### 3. 自我提升循环

- 用户进行任何更正后：更新 `tasks/lessons.md`，为自己制定规则避免重复犯错
- 反复实践经验教训，直到错误率下降
- 在任务开始时回顾相关项目的 lessons

### 4. 完成前核实

- 永远不要在未证明任务有效的情况下标记为已完成
- 检查主程序和修改之间的行为差异
- 问自己："一名工程师会批准这样做吗？"
- 运行测试，检查日志，验证正确性

### 5. 追求优雅（平衡）

- 非微不足道的更改：停下来问"有没有更优雅的方法？"
- 如果感觉方案不够优雅："以现有信息，实现一个更优雅的方案"
- 简单、显而易见的修复跳过此步，不要过度设计
- 展示前先审视自己的作品

### 6. 自主错误修复

- 收到错误报告：直接修复，不寻求手把手指导
- 指出日志、错误和失败的测试，然后解决
- 用户无需进行上下文切换
- 自行修复失败的 CI 测试，无需被告知如何操作

---

## 任务管理流程

1. 先制定计划：写入 `tasks/todo.md`，添加可勾选项目
2. 核实计划：实施前检查
3. 跟踪进度：边做边标记已完成项目
4. 解释变化：每个步骤的概要总结
5. 文档结果：在 `tasks/todo.md` 中添加审核部分
6. 记录课程：更正后更新 `tasks/lessons.md`

---

## 核心原则

- 简洁至上：每个改动尽可能简单，对代码影响最小
- 拒绝偷懒：找根本原因，不做临时补救，高级开发人员标准
- 最小化影响：更改仅限必要部分，避免引入错误
