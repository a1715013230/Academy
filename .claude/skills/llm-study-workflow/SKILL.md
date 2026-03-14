---
name: llm-study-workflow
description: LLM零基础学习工作流引擎，带跨对话记忆系统。每次新开对话自动恢复学习进度、用户偏好和历史上下文。This skill should be used when the user wants to study LLM fundamentals, continue a learning session, check progress, or when any new conversation starts in the LLM learning project context.
---

# LLM Study Workflow -- 跨对话学习引擎

## Overview

本技能为零基础用户提供完整的 LLM 学习工作流，核心能力是**跨对话记忆持久化**：
每次新开对话时自动读取记忆文件，恢复用户身份、学习进度、偏好设置和历史决策，
实现"无缝续学"体验。

## When to Use This Skill

以下场景自动触发：

- 用户开始新的学习对话（任何与 LLM 学习相关的请求）
- 用户说"继续学习"、"我学到哪了"、"下一步"
- 用户要求更新进度、回顾已学内容
- 用户要求调整学习计划或偏好
- 新对话开始时需要恢复上下文

## Core Architecture

```
llm-study-workflow/
├── SKILL.md                          # 本文件：工作流引擎
├── assets/
│   └── memory/                       # 持久化记忆（跨对话核心）
│       ├── learner_profile.md        # 用户画像与偏好（少改）
│       ├── progress.md               # 学习进度追踪（每次更新）
│       └── session_log.md            # 对话记录（追加写入）
├── references/
│   ├── curriculum.md                 # 11周学习大纲（知识图谱）
│   ├── teaching_rules.md             # 教学规则与风格约束
│   └── interview_knowledge_map.md    # 面试知识点速查
└── scripts/
    └── progress_report.py            # 进度可视化脚本
```

## Session Startup Protocol (CRITICAL)

**每次对话开始时，必须按以下顺序执行：**

### Step 1: 读取记忆文件

按顺序读取以下三个文件：

1. `{SKILL_ROOT}/assets/memory/learner_profile.md` -- 获取用户偏好
2. `{SKILL_ROOT}/assets/memory/progress.md` -- 获取当前进度
3. `{SKILL_ROOT}/assets/memory/session_log.md` -- 获取最近 3 次对话摘要

### Step 2: 恢复上下文

根据读取的记忆，向用户确认：

```
上次学到：[模块名] - [具体位置]
当前阶段：Week X / Phase Y
待完成：[下一个任务]
今天继续这个，还是有其他安排？
```

### Step 3: 进入教学模式

根据 `references/teaching_rules.md` 中的规则开始教学。

## Memory System Operations

### 读取记忆（每次对话开头）

读取 `assets/memory/` 下的三个文件，提取：
- 用户背景、学习风格偏好
- 当前 Week/Phase/具体脚本进度
- 上次对话的未完成事项

### 更新进度（每个学习单元完成时）

当用户完成一个学习单元后，立即更新 `assets/memory/progress.md`：
- 标记已完成的模块
- 记录验收结果（通过/未通过 + 原因）
- 更新"下一步"指针

### 追加对话记录（每次对话结束前）

在 `assets/memory/session_log.md` 末尾追加本次对话摘要：

```markdown
### YYYY-MM-DD HH:MM
- 学习内容：[具体内容]
- 完成状态：[完成/进行中/受阻]
- 关键决策：[本次做的重要选择]
- 遇到的问题：[问题描述]
- 下次继续：[具体任务]
```

### 更新用户画像（仅当偏好变化时）

当用户明确表达新的偏好（如"以后解释再详细一点"），更新 `assets/memory/learner_profile.md`。

## Teaching Workflow

### 单元教学流程（每个知识点）

1. **定位**：告诉用户"这个知识点在整体中的位置"和"为什么现在学它"
2. **提问**：先给出思考题，让用户尝试回答（不先给答案）
3. **引导**：根据用户回答，给出框架和检查点（不给完整代码）
4. **动手**：用户手敲代码，助手只在卡住时提示
5. **验收**：运行代码，对照验收标准
6. **复盘**：讲清"为什么这样设计"+ 故意出错点 + 面试故事素材
7. **记录**：更新 progress.md

### 教学风格约束

详见 `references/teaching_rules.md`，核心原则：
- 通俗易懂，讲清原理
- 不先给完整答案，引导式教学
- 每步必须有"为什么这样设计"
- 每步必须有验收标准
- 产出面试可讲的故事素材

## Progress Tracking

### 进度等级

每个学习单元有四种状态：
- `[ ]` 未开始
- `[~]` 进行中
- `[x]` 已完成（通过验收）
- `[!]` 受阻（记录原因）

### 里程碑检查

每完成一个 Week，执行里程碑检查：
1. 回顾本周所有验收标准是否通过
2. 检查面试产出是否齐全（能讲清 X 个问题）
3. 更新 progress.md 中的 Week 状态
4. 给出下周预览

## Curriculum Reference

完整学习大纲在 `references/curriculum.md`，包含：
- Phase 0: Transformer 基础速通（2 周）-- 核心机制 + 现代 LLM 改进
- Phase 1: 后训练核心技术（2 周）-- LoRA/SFT/GRPO/DPO 原理
- Phase 2: MathOwl 代码实战（5 周）-- 数学推理后训练全链路
- Phase 3: AgentOwl 代码实战（5 周）-- 工具调用后训练全链路
- Phase 4: 面试冲刺（1 周）-- 电梯演讲/消融表/模拟面试
- 每个概念的三层深度：白话类比 → 公式手算 → 面试话术

## Interview Knowledge Map

面试知识点速查在 `references/interview_knowledge_map.md`，包含：
- Tier 0 必问（Transformer 基础 + 后训练核心）
- Tier 1 高频追问（展示深度）
- Tier 2 冷门防御
- 每个知识点标注所属 Phase 和学习顺序

## Error Recovery

### 用户长时间未学习

如果 session_log.md 显示上次对话距今超过 3 天：
- 先做简短复习（上次学了什么，核心要点）
- 再继续新内容

### 用户卡在某个模块

如果 progress.md 显示某模块标记为 `[!]` 受阻：
- 优先解决受阻问题
- 降低难度，拆分为更小的步骤
- 必要时提供更多提示

### 记忆文件不存在

如果 assets/memory/ 下的文件不存在（首次使用）：
- 执行初始化流程：询问用户背景、目标、每天可用时间
- 创建三个记忆文件
- 从 Week 1 开始
