---
name: notebooklm
description: "本地版 NotebookLM：从 PDF、文本、网页中提取知识，生成闪卡（Anki 格式）、Mermaid 脑图、研究报告。This skill should be used when the user wants to generate flashcards, mind maps, research reports, or study materials from PDFs, papers, text files, or web content."
---

# NotebookLM Skill — 本地知识提取与学习材料生成

从 PDF / 文本 / 网页中提取核心知识，输出闪卡、脑图、研究报告。
不依赖 Google NotebookLM，纯本地运行。

---

## §1 Hard Rules

R1: **忠于原文**
- 所有输出必须基于用户提供的源材料
- 不编造数据、结论、术语
- 不确定的内容标注 `[TODO: 需确认]`

R2: **闪卡质量**
- 闪卡考的是理解，不是填空
- 正面是问题/场景，背面是解释+关键细节
- 每张卡只考一个知识点
- 避免"是什么"类简单定义题，优先"为什么"和"怎么用"

R3: **脑图可读性**
- 使用 Mermaid mindmap 语法
- 层级不超过 4 层
- 每个节点文字不超过 15 个字
- 同级节点不超过 7 个（Miller's Law）

R4: **语言跟随**
- 英文源材料 → 默认中文输出（帮助理解）
- 中文源材料 → 中文输出
- 用户可指定输出语言

---

## §2 When to Use This Skill

用户说了以下任何一种：
- "生成闪卡"、"做闪卡"、"flashcard"、"Anki"
- "画脑图"、"思维导图"、"mind map"、"mindmap"
- "研究报告"、"研究笔记"、"research report"、"总结这篇论文"
- "帮我消化这个"、"提取要点"、"extract key points"
- "NotebookLM"、"notebooklm"
- 或者用户提供了 PDF/文本并要求生成学习材料

---

## §3 Core Workflow

### Step 0: 确认输入源

```
用户提供了什么？
├── PDF 文件路径 → 用 Read 工具读取（academic-paper-analyzer 可辅助）
├── 文本文件路径 → 用 Read 工具读取
├── 网页 URL → 用 WebFetch 抓取
├── 直接粘贴的文本 → 直接使用
└── 什么都没给 → 问用户要源材料
```

如果是 PDF 学术论文，优先调用 `$academic-paper-analyzer` 提取结构化内容。

### Step 1: 确认输出需求

问用户想要什么（如果没明确说）：

| 输出类型 | 关键词 | 默认数量 |
|---------|--------|---------|
| 闪卡 | flashcard, 闪卡, Anki | 20 张 |
| 脑图 | mindmap, 脑图, 思维导图 | 1 张总览 |
| 研究报告 | report, 报告, 总结 | 1 份 |
| 全套 | "帮我消化", "全部来一份" | 闪卡+脑图+报告 |

### Step 2: 内容提取

从源材料中提取：
1. **核心论点** — 这篇文章/材料在说什么？（1-2 句）
2. **关键概念** — 有哪些重要术语/概念？（列表）
3. **因果链** — 概念之间的逻辑关系是什么？
4. **方法/技术** — 用了什么方法？为什么选这个？
5. **关键数据** — 重要的数字、实验结果
6. **与已有知识的差异** — 这篇和常规认知有什么不同？

详细提取策略见 `references/extraction_strategies.md`。

### Step 3: 生成输出

根据用户需求，按以下格式生成。详细模板见 `references/output_templates.md`。

---

## §4 输出模式

### Mode A: 闪卡（Flashcards）

**格式**：Markdown 表格，兼容 Anki 导入

```markdown
| 正面（问题） | 背面（答案） | 标签 |
|-------------|-------------|------|
| 为什么 Transformer 用 Scaled Dot-Product 而不是普通点积？ | 点积值随维度 d_k 增大而增大，经过 softmax 后梯度趋近于 0（梯度消失）。除以 √d_k 把方差拉回 1，保持梯度健康。 | transformer, attention |
```

**闪卡类型分布**（20 张为例）：
- 概念理解题 × 6（"为什么 X 要这样设计？"）
- 对比辨析题 × 4（"X 和 Y 的核心区别是什么？"）
- 应用场景题 × 4（"什么情况下应该用 X？"）
- 因果推理题 × 3（"如果去掉 X 会怎样？"）
- 数据/公式题 × 3（"X 的计算公式是什么？关键参数含义？"）

**质量检查**：
- 每张卡背面必须有"为什么"或"怎么理解"
- 不能出现"请参考第 X 页"这种无意义答案
- 答案长度：2-5 句话，不超过 100 字

### Mode B: 脑图（Mind Map）

**格式**：Mermaid mindmap 语法

```mermaid
mindmap
  root((论文标题))
    核心问题
      子问题1
      子问题2
    方法
      技术A
        细节
      技术B
    实验结果
      指标1: 数值
      指标2: 数值
    贡献与局限
      主要贡献
      局限性
```

**层级规则**：
- L1: 论文/材料标题（根节点）
- L2: 3-5 个主题分支（问题、方法、结果、贡献）
- L3: 每个主题下 2-5 个子节点
- L4: 仅在必要时展开关键细节

### Mode C: 研究报告（Research Report）

**格式**：结构化 Markdown

```markdown
# 📄 研究报告：[标题]

## 一句话总结
[用一句大白话说清楚这篇文章干了什么]

## 核心问题
[这篇文章要解决什么问题？为什么这个问题重要？]

## 方法概述
[怎么做的？关键技术选择及其理由]

## 关键发现
- 发现 1：[具体数据支撑]
- 发现 2：[具体数据支撑]
- 发现 3：[具体数据支撑]

## 与现有研究的关键差异
[这篇和之前的工作有什么本质不同？]

## 局限性与未来方向
[作者承认的局限 + 你的判断]

## 对我的启发
[这篇文章对当前项目/学习有什么用？]
```

### Mode D: 全套输出

按顺序生成：研究报告 → 脑图 → 闪卡

---

## §5 文件保存

生成的内容保存到 `assets/outputs/` 下：

```
assets/outputs/
├── flashcards/
│   └── {source_name}_flashcards.md
├── mindmaps/
│   └── {source_name}_mindmap.md
└── reports/
    └── {source_name}_report.md
```

`{source_name}` 取自文件名或用户指定的名称，去掉空格用下划线连接。

---

## §6 Cross-Skill Calls

### $academic-paper-analyzer
- 调用时机：用户提供 PDF 学术论文
- 用途：提取元数据、摘要、表格、参考文献

### $code-analyzer
- 调用时机：源材料涉及代码实现
- 用途：提取代码逻辑、函数签名、数据流

---

## §7 Quick Reference

| 用户说 | 做什么 |
|--------|--------|
| "这篇论文帮我做 20 张闪卡" | Mode A，20 张 |
| "画个脑图" | Mode B |
| "总结一下这篇" | Mode C |
| "帮我消化这个 PDF" | Mode D（全套） |
| "闪卡要英文的" | Mode A，输出语言切英文 |
| "再多来 10 张难的" | 追加 10 张，侧重因果推理和对比辨析 |
