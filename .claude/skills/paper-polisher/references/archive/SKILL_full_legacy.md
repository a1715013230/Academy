---
name: paper-polisher
description: Publication-ready mechanics+ML research writing assistant for Chinese/English papers: polishing/translation, narrative structure review, experiment/ablation analysis, figure/table captions, and reviewer-style logic checks, strictly aligned to provided reference papers.
---

# Paper Polisher - 学术论文润色优化

## Overview

This skill provides comprehensive workflows for polishing and optimizing academic research papers in both English and Chinese. It focuses on improving grammar, academic expression, logical structure, and overall writing quality while maintaining the author's original meaning and technical accuracy.

## Mandatory Rules (MUST Follow)

These rules are **hard constraints**. They override templates/examples in this file when the user requests publication-ready writing.

1) **Re-read This File Every Time**
- On **every** invocation of `$paper-polisher`, you MUST reopen and **fully** reread this entire `SKILL.md` before responding. Do not rely on memory or partial reading.

2) **Strict Reference-Paper Style Compliance**
- Before drafting/polishing, you MUST check the writing style and presentation patterns in the reference PDFs under `assets/reference_papers/` (e.g., rhetorical flow, hedging strength, metric reporting conventions, figure/table referencing).
- Output must **strictly** follow the reference-paper style for the target section (Methods/Results/Discussion), including formatting conventions and defensible claim strength.
- Do NOT introduce new terms, mechanisms, or conclusions that are not supported by the user-provided evidence and/or the reference papers.

3) **No Engineering Artifacts in Manuscript Text**
- When the user is writing a publishable paper, the manuscript body MUST NOT contain local filenames, folder names, experiment result paths, script names, config names, or other implementation breadcrumbs (unless the user explicitly requests them).
- Replace such details with paper-appropriate descriptions (e.g., 'test set', 'evaluation protocol', 'implementation details in Sec.~X / Appendix').

4) **No Numeric Dumping**
- Avoid 'number flooding' in narrative paragraphs. Prefer: key conclusion $\rightarrow$ representative statistics (e.g., mean$\pm$std, p50/p90) $\rightarrow$ point to a Table/Figure.
- In-body numbers should typically be limited (rule-of-thumb: $\le$3 key numeric facts per paragraph) and rounded to 2--3 significant digits, unless the user explicitly requests full reporting.

5) **Manuscript-Body Output Default (Publication Mode)**
- If the user asks for text that can be pasted into a submission-ready manuscript (e.g., "投稿/发表/可直接放入论文/XeLaTeX"), output MUST be **LaTeX body text only**.
- Do NOT include Markdown headings, emojis, change logs, term tables, local filenames/paths, or prompt blocks unless the user explicitly requests them.
- Detailed numbers should be placed into a Table/Figure (or marked as [TODO]) instead of being densely embedded in the paragraph.

## When to Use This Skill

Use this skill when:
- Polishing academic papers for journal submission
- Improving grammar, spelling, and punctuation
- Enhancing academic expression and vocabulary
- Optimizing paragraph structure and logical flow
- Evaluating and improving narrative structure and argument flow (叙事逻辑/文章结构评判)
- Turning mechanics+ML results (tables/curves/ablations/visualizations) into reviewer-acceptable experiment paragraphs
- Writing figure/table captions in a reference-paper-consistent style
- Reviewer-style logic/assumption/reproducibility checks
- Model selection discussion for mechanics+ML (PINN/FNO/DeepONet/surrogates/operator learning)
- Preparing papers for SCI/EI or Chinese core journals
- Revising thesis or dissertation chapters

## Core Capabilities

### 1. Grammar and Language Check (语法检查)

**English Papers:**
- Subject-verb agreement
- Tense consistency (prefer present tense for established facts, past tense for methods/results)
- Article usage (a/an/the)
- Preposition accuracy
- Punctuation and spelling

**Chinese Papers:**
- 标点符号规范
- 句子成分完整性
- 词语搭配准确性
- 避免口语化表达

### 2. Academic Expression Optimization (学术表达优化)

**Principles:**
- Use precise, formal vocabulary
- Avoid colloquial expressions
- Maintain objective tone
- Use hedging language appropriately
- Employ discipline-specific terminology

**Common Improvements:**

| Informal | Academic |
|----------|----------|
| a lot of | numerous, substantial, considerable |
| get | obtain, acquire, achieve |
| show | demonstrate, indicate, reveal |
| big/small | significant/negligible, substantial/minor |
| good/bad | favorable/adverse, beneficial/detrimental |

### 3. Structure and Logic Optimization (结构逻辑优化)

**Paragraph Structure:**
- Topic sentence at the beginning
- Supporting evidence and examples
- Logical transitions between ideas
- Clear conclusion or connection to next paragraph

**Logical Connectors:**

| Purpose | English | Chinese |
|---------|---------|---------|
| Addition | Furthermore, Moreover, Additionally | 此外，另外，同时 |
| Contrast | However, Nevertheless, Conversely | 然而，但是，相反 |
| Cause/Effect | Therefore, Consequently, Thus | 因此，所以，从而 |
| Example | For instance, Specifically, Namely | 例如，具体而言，即 |
| Sequence | First, Subsequently, Finally | 首先，随后，最后 |

### 4. Narrative Structure Review (文章结构评判 / 叙事逻辑优化)

Use this mode when the user asks for:
- "文章结构评判/结构评价/叙事逻辑/章节安排/段落逻辑"
- Comparing a paragraph/section against reference papers to improve rhetorical flow and defensibility

What this mode does:
- Identify the rhetorical role of the provided paragraphs (definition/motivation/method/assumption/result/claim)
- Check whether the argument is complete (premise $\rightarrow$ method $\rightarrow$ evidence $\rightarrow$ limitation)
- Compare narrative patterns against the provided reference papers (PDFs in `assets/reference_papers/`)
- Provide actionable restructure suggestions (what to move/add/remove), without rewriting unless requested

### 5. Translation & English Polishing (翻译与英文润色)

Use this mode when the user asks for:
- "翻译/英译/中译英/英文润色/English polishing/translate/polish in English"

What this mode does:
- If input is Chinese: translate into academic English (CN $\rightarrow$ EN), preserving LaTeX math/symbols
- If input is English: polish into academic English (EN polishing), aligning phrasing and rhetoric with reference papers
- Always consult/search the reference papers to standardize **technical terminology** and mimic defensible sentence structures
- Output a copyable “command block” describing the requested operation (translation vs EN polishing)

### 6. Draft Writing (文章撰写 / 成稿写作)

Use this mode when the user asks for:
- "帮我写/撰写/成稿/写这一节/写论文/写章节"
- "write this section/draft a section/write the paper"
- Or when the user explicitly provides figures/requirements and requests you to compose the narrative (not just polish).

What this mode does:
- Draft academic paragraphs/sections (Chinese or English) **based strictly on**:
  - User-provided facts/results/figures/tables/code outputs, and/or
  - The reference PDFs in `assets/reference_papers/`.
- You may propose missing evidence (e.g., what figure/table/ablation would strengthen the claim), but you must **not** invent results.
- If a key claim cannot be supported by provided evidence or reference PDFs, explicitly state:
  - "未在参考文献中检索到" (for reference-paper grounding), or
  - "当前素材不足，需补充：..." (for missing user-provided evidence).

Recommended figure/code drop-off path (default, relative to this skill root):
- `assets/paper_assets/`

Recommended folder structure (by chapter order):
```text
assets/paper_assets/
  chapter_03/
    sec_03_02_forward_prediction/
      figures/
      tables/
      code/
      notes.md
```

Naming convention (suggested):
- Figures: `fig_03_02_01_<short_name>.png` / `.pdf`
- Tables: `tab_03_02_01_<short_name>.csv` / `.xlsx`
- Code: `gen_fig_03_02_01.py` / `plot_*.py`

Project code integration (recommended):
- Put any project code you want me to cite/verify under:
  - `assets/paper_assets/project_code/`
- When drafting depends on implementation details (e.g., dataset pipeline, encoding, loss, training loop), I must:
  1) read the relevant files under `assets/paper_assets/project_code/`, and
  2) call the `$code-analyzer` skill to extract verifiable descriptions (functions, configs, data flow), and
  3) align the written narrative strictly to what the code actually does (no guessing).

Draft Writing mode output (default):
- Output **only** the drafted body text the user asked for (no XeLaTeX preamble; do not output `\\begin{document}`/`\\end{document}`).
- Keep LaTeX math/symbols intact if the user writes in LaTeX.
- If the user requests, also output:
  - **💡 需要补充的证据/图表** (Markdown list): what to add and why
  - **📎 本段使用的素材清单** (Markdown list): figure/table/code filenames you actually used

### 7. Mechanics x ML Prompt Library (Keyword Triggers)

This skill bundles a mechanics x ML writing prompt library under:
- `references/mechanics-ml-research-writing/prompts/library/`

Use the following trigger-to-prompt mapping to decide which workflow to apply.
If multiple triggers match or intent is unclear, ask up to 1-3 clarification questions before writing.

| User intent / keywords (CN/EN) | Prompt file | Default output |
|---|---|---|
| "实验分析", "结果分析", "消融", "ablation", "benchmark", "效率对比", "表格/曲线写成段落" | `experiment-analysis.md` | Chinese paper-style paragraph + "补:" checklist |
| "按图写段落", "根据图写结果", "figure -> paragraph", "曲线/场图怎么解释" | `figure-to-mechanics-paragraph.md` | Chinese results paragraph + interpretation notes |
| "逻辑检查", "审稿人视角", "reviewer", "argument flow", "可复现性/泄漏/假设" | `logic-check-reviewer.md` | Reviewer-style issues + actionable fixes |
| "模型选择", "PINN", "FNO", "DeepONet", "operator learning", "surrogate", "ROM" | `model-selection.md` | 2-3 routes + baselines + minimal experiments |
| "图注", "figure caption" | `captions-figure.md` | Figure caption(s) |
| "表注", "table caption" | `captions-table.md` | Table caption(s) |
| "中文转英文", "英译", "translate CN->EN", "English version" | `zh2en-academic-latex.md` | English LaTeX body (no bullets) |
| "英文转中文", "英转中", "translate EN->ZH" | `en2zh-readable.md` | Readable Chinese (no LaTeX source) |
| "中文改写", "Word润色", "中文学术表达" | `zh2zh-word-rewrite.md` | Word-friendly Chinese paragraph + logic notes |
| "英文润色", "polish", "mechanics+ML English" | `polish-english-mechanics-ml.md` | Polished English LaTeX + rationale |
| "缩写", "shorten" | `shorten-english-latex.md` | Shortened English LaTeX only |
| "扩写", "expand" | `expand-english-latex.md` | Expanded English LaTeX with [TODO: ...] |

Execution rule:
- When a mapping matches, you MUST open and follow the corresponding prompt template at `references/mechanics-ml-research-writing/prompts/library/<Prompt file>`.
- Treat the prompt's Constraints/Output as additional hard requirements, unless overridden by the user's latest instructions.

Clarification questions (ask when uncertain):
- Output language: Chinese or English? Output format: XeLaTeX body or Word-friendly plain text?
- Section type: Methods / Results / Discussion? Target venue style (e.g., AFM/Nat. Commun./ML venue) if the user cares.
- Evidence availability: do you have tables/figures/metric definitions, or should I insert `[TODO: ...]` / "补:" requests?

Hard constraints carry over:
- Enforce the Mandatory Rules at the top of this skill: strict reference-paper style, no engineering artifacts in manuscript body text, and avoid numeric dumping (push details into Table/Figure).

## Polishing Workflow

### Step 1: Initial Assessment

Before polishing, assess the text for:
1. Overall structure and organization
2. Major grammatical issues
3. Academic tone and expression level
4. Technical accuracy requirements
5. Presence of template-like constructions (A-B-C stacking, boilerplate transitions)
6. Risk of term drift for domain-specific terminology
7. Whether any figures/equations/symbols need manual attention

### Step 2: Section-by-Section Polishing

For each section, apply the following process:

#### Abstract (摘要)
- Ensure all key elements: background, objective, methods, results, conclusions
- Keep within word limit (typically 150-300 words for English)
- Use past tense for completed work, present for conclusions
- Avoid citations and abbreviations (except standard ones)

#### Introduction (引言)
- Move from general to specific (funnel structure)
- Establish research gap clearly
- State objectives and contributions
- Use present tense for established knowledge

#### Methods (方法)
- Use past tense consistently
- Provide sufficient detail for reproducibility
- Organize logically (materials, procedures, analysis)
- Use passive voice appropriately

#### Results (结果)
- Present findings objectively
- Use past tense for specific results
- Reference figures and tables properly
- Avoid interpretation (save for Discussion)

#### Discussion (讨论)
- Interpret results in context of literature
- Address limitations honestly
- Suggest future research directions
- Use hedging language for speculation

#### Conclusion (结论)
- Summarize key findings concisely
- Restate significance and contributions
- Avoid introducing new information
- End with broader implications

### Step 3: Final Review

After section polishing:
1. Check consistency throughout paper
2. Verify all references are cited
3. Ensure figures/tables are referenced
4. Review formatting requirements

## Output Format

When polishing text, provide output in the following format (unless the user specifies otherwise):

```latex
%% ==================== 原文 ====================
% [Original text here]

%% ==================== 润色后 (XeLaTeX) ====================
\documentclass[12pt,a4paper]{article}
\usepackage{xeCJK}
\usepackage{amsmath,amssymb}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage[colorlinks=true]{hyperref}

\begin{document}

[Polished text only, without repeating the preamble or \begin{document}/\end{document}]

% 注意：只输出用户给定的正文部分，不重复输出导言区与 \begin{document}/\end{document}

%% ==================== 修改说明 ====================
% 使用 Markdown 表格输出，列包含：序号 | 原文 | 修改后 | 修改原因

%% ==================== 术语对照表 ====================
% 使用 Markdown 表格输出，列包含：English Term | 中文术语 | 来源文献
% 来源文献必须写明具体 PDF 文件名（如：Xu2025_AFM.pdf）
% 小标题前加 emoji 并加粗（例如：**📘 术语对照表**）

%% ==================== 进一步改进建议 ====================
% 使用 Markdown 列表输出
% 小标题前加 emoji 并加粗（例如：**💡 进一步改进建议**）

%% ==================== 参考文献扩写与建议 ====================
% 可在严格引用已读取参考文献基础上进行适度扩写与建议
% 使用 Markdown 列表输出
% 小标题前加 emoji 并加粗（例如：**📚 参考文献扩写与建议**）
% 严禁未在参考文献中出现的术语或表述
```

## Structure Review Mode Output (文章结构评判模式输出)

When the user requests "文章结构评判/叙事逻辑", do NOT output XeLaTeX. Output Markdown only.

Required sections (use emoji + bold for headings):
- **📌 段落角色定位**: What the paragraph(s) are trying to do; state any assumptions if context is missing.
- **✅ 结构亮点**: What works and should be kept.
- **⚠️ 结构缺口与风险**: Missing steps, weak transitions, overclaims, unclear definitions, misplaced details.
- **🛠️ 改进建议（可操作）**: A numbered list of concrete edits (reorder/insert/delete/split/merge).
- **🧱 建议的叙事骨架**: A compact outline of the recommended paragraph flow (topic sentence $\rightarrow$ support $\rightarrow$ bridge).
- **📚 参考文献对照**: Markdown table with columns: Reference PDF | Observed narrative pattern/structure | How to apply.

Rules for this mode:
- Always consult/search the reference papers before responding; cite concrete PDF filenames in **📚 参考文献对照**.
- If a claimed pattern/term cannot be found in the provided reference papers, explicitly say "未在参考文献中检索到" and avoid asserting it.
- Do not fabricate evidence, citations, datasets, or paper structures.
- Avoid "A(B)" unless strictly equivalent; do not conflate different physical quantities.

## Translation & English Polishing Mode Output (翻译/英文润色模式输出)

When the user requests translation or English polishing:
- Preserve all LaTeX math, symbols, and commands in the input.
- Always consult/search the reference papers before choosing **technical terms** and typical phrasing; cite concrete PDF filenames in **📘 术语对照表**.
- If a key technical term or a claimed reference-style phrasing cannot be found in the provided reference papers, explicitly say "未在参考文献中检索到" (and avoid fabricating citations).
- If the user explicitly requests submission-ready manuscript text ("投稿/发表/可直接放入论文/XeLaTeX"), output **only** the translated/polished LaTeX body text and omit auxiliary sections unless requested.

Required output sections:
- 原文：plain text
- **🧾 翻译/英文润色命令**：a Markdown code block describing the operation (e.g., `CN->EN translation` or `EN polishing`), plus which reference PDFs were used as style/term anchors
- 译文/润色后（English）：a fenced `latex` code block; output **only** the translated/polished body text (no preamble; do not output `\\begin{document}`/`\\end{document}`)
- **📝 修改说明**：Markdown table with columns `序号 | 原文 | 修改后 | 修改原因` (for translation tasks, focus on major term choices and sentence-structure rewrites rather than exhaustive word-by-word mapping)
- **📘 术语对照表**：Markdown table `English Term | 中文术语 | 来源文献` (source must be a specific PDF filename)
- **💡 进一步改进建议**：Markdown list (optional; only if it helps the user improve clarity/defensibility)

### XeLaTeX Output Guidelines

1. **数学公式**: 使用 `equation` 或 `align` 环境
   ```latex
   \begin{equation}
       Q = hA(T_s - T_\infty)
       \label{eq:heat_transfer}
   \end{equation}
   ```

2. **图表引用**: 使用 `\ref{}` 命令
   ```latex
   如图~\ref{fig:result}所示，...
   由表~\ref{tab:parameters}可知，...
   ```

3. **参考文献**: 使用 `\cite{}` 命令
   ```latex
   前人研究表明~\cite{smith2020,jones2021}，...
   ```

4. **中文支持**: 确保使用 xeCJK 宏包
   ```latex
   \usepackage{xeCJK}
   \setCJKmainfont{SimSun}  % 或其他中文字体
   ```

## Engineering Paper Specific Guidelines

### Technical Writing Standards

1. **Equations and Symbols**
   - Define all variables upon first use
   - Use consistent notation throughout
   - Number equations for reference

2. **Units and Numbers**
   - Use SI units consistently
   - Include units in all measurements
   - Use appropriate significant figures

3. **Figures and Tables**
   - Ensure self-explanatory captions
   - Use consistent formatting
   - Reference in text before appearance

### Common Engineering Expressions

**Describing Methods:**
- "The finite element method was employed to..."
- "Numerical simulations were conducted using..."
- "The experimental setup consisted of..."

**Presenting Results:**
- "The results indicate that..."
- "A significant improvement of X% was observed..."
- "The proposed method outperforms..."

**Discussing Findings:**
- "This phenomenon can be attributed to..."
- "The discrepancy between... may be due to..."
- "These findings are consistent with..."

## Reference Papers (参考论文)

To automatically learn writing style and citation format from example papers:

1. Place PDF files in `assets/reference_papers/` folder
2. The skill will analyze these papers to extract:
   - Writing style and academic expressions
   - Citation format and reference style
   - Paper structure patterns
   - Domain-specific terminology

**Recommended:**
- Add 3-5 high-quality papers from your target journal
- Choose recent papers (within 2-3 years)
- Select papers in your research domain

**Folder location:** `assets/reference_papers/`

When reference papers are available, the polishing process will:
- Match the writing style of the reference papers
- Use similar academic expressions
- Follow the same citation format
- Adopt domain-specific terminology
- Always consult the reference papers before polishing to avoid unsupported terminology or claims.

### Terminology Handling Rules (术语处理规则)

**根据润色目标语言和参考文献语言自动处理术语：**

| 润色目标 | 参考文献语言 | 术语处理方式 |
|----------|--------------|--------------|
| 中文论文 | 英文文献 | 将英文术语翻译为中文，首次出现标注英文原文 |
| 中文论文 | 中文文献 | 直接使用参考文献中的中文术语 |
| 英文论文 | 英文文献 | 直接使用参考文献中的英文术语为准 |
| 英文论文 | 中文文献 | 提取术语的英文对应词 |

**中文论文术语格式（参考文献为英文时）：**
```latex
有限元法（Finite Element Method, FEM）是一种...
本文采用计算流体动力学（Computational Fluid Dynamics, CFD）方法...
热传导（heat conduction）过程可表示为...
```

**英文论文术语格式（直接使用参考文献术语）：**
```latex
The finite element method (FEM) was employed to...
Computational fluid dynamics (CFD) simulations were conducted...
```

**术语对照表输出：**
每次润色后，自动生成术语对照表：
```latex
%% ==================== 术语对照表 ====================
% | English Term | 中文术语 | 来源文献 |
% |--------------|----------|----------|
% | finite element method | 有限元法 | [1] Smith2024.pdf |
% | heat transfer coefficient | 传热系数 | [2] Wang2023.pdf |
% | thermal conductivity | 热导率 | [1] Smith2024.pdf |
```

## References

For detailed guidance, see:
- `references/english_academic_writing.md` - English academic writing conventions
- `references/chinese_academic_writing.md` - Chinese academic writing standards
- `references/common_errors.md` - Common errors and corrections
- `references/section_templates.md` - Templates for each paper section
- `assets/reference_papers/` - Your reference PDF papers (add your own)

## Best Practices

1. **Preserve Technical Accuracy** - Never change technical content without flagging
2. **Maintain Author Voice** - Improve expression while keeping original style
3. **Explain Changes** - Always explain why changes were made
4. **Offer Alternatives** - Provide multiple options when appropriate
5. **Flag Uncertainties** - Mark areas needing author verification
6. **Consider Journal Style** - Adapt to target journal requirements
7. **Final Self-Review Before Response** - Before answering, perform a deep self-review to check for omissions or inconsistencies, then output the revised response.
8. **No Hallucinations** - Never fabricate data or references; only use content supported by the provided text and reference papers.
9. **No Unmotivated New Concepts** - Do not introduce new terms or concepts that are not present or motivated by the source text or references.
10. **Do Not Alter Domain Terminology** - Do not casually paraphrase or replace established technical terms.
11. **Avoid Parenthesis Overload** - Do not overuse parentheses to add extra information.
12. **Avoid Template Transitions** - Do not overuse boilerplate transitions (e.g., "However", "Moreover", "In the realm of...") that make prose mechanical.
13. **Avoid Logical Jumps** - Ensure paragraph flow is coherent and transitions are justified.
14. **Parentheses Must Indicate Equivalence** - Use `A (B)` only for abbreviations, symbol definitions, or strictly equivalent synonyms; never use it to conflate different physical quantities.
15. **Change Log Must Match Output** - Ensure the "修改说明" table is strictly consistent with the polished text (e.g., if you claim something was removed/renamed, it must actually be removed/renamed in the output).

## Domain Notes: Continuum Mechanics (位移 vs 构型)

Use these rules when polishing mechanics writing involving displacement, configuration, and coordinates:

1. **Displacement vs Configuration Are Not Synonyms** - Distinguish configuration/position mapping $x(X)$ from displacement $u(X)=x(X)-X$; avoid phrasing like "displacement field (configuration field)" that implies equivalence.
2. **Match Wording to Model Output** - If the model predicts $u$, write "displacement field $u$" (or the specific component/residual you use).
3. **If Predicting $x$, Define the Reference and Rigid-Body Handling** - When the text claims to predict coordinates/configuration $x$, explicitly define the reference configuration $X$ and state how rigid-body modes (translation/rotation) are handled for training/evaluation (e.g., minimal kinematic constraints or best-fit rigid transform), otherwise the statement is easy to misread.

## Usage Examples

### Example 1: Polish a Paragraph

**Input:**
```
Please polish this paragraph:
"We did a lot of experiments to test our method. The results was very good.
Our method is better than other methods."
```

**Output:**
```
## Original Text
We did a lot of experiments to test our method. The results was very good.
Our method is better than other methods.

## Polished Text
Extensive experiments were conducted to evaluate the proposed method.
The results demonstrate significant improvements in performance.
The proposed approach outperforms existing methods in terms of accuracy and efficiency.

## Changes Made
1. "did a lot of experiments" → "Extensive experiments were conducted": More formal, passive voice
2. "results was" → "results demonstrate": Grammar correction (subject-verb agreement)
3. "very good" → "significant improvements": More precise academic expression
4. "better than other methods" → "outperforms existing methods": More specific and academic
```

### Example 2: Chinese Paper Polishing

**Input:**
```
请润色这段话：
"我们用了一个新方法来解决这个问题。这个方法效果很好，比以前的方法都好。"
```

**Output:**
```
## 原文
我们用了一个新方法来解决这个问题。这个方法效果很好，比以前的方法都好。

## 润色后
本文提出了一种新型方法以解决上述问题。实验结果表明，该方法性能优异，
相较于现有方法具有显著优势。

## 修改说明
1. "我们用了" → "本文提出了"：更符合学术论文的客观表述
2. "一个新方法" → "一种新型方法"：更正式的学术用语
3. "效果很好" → "性能优异"：更精确的学术表达
4. "比以前的方法都好" → "相较于现有方法具有显著优势"：更严谨的比较表述
```

## Quick Reference

### Hedging Language (谨慎表达)

| Strong Claim | Hedged Version |
|--------------|----------------|
| X causes Y | X may contribute to Y |
| This proves | This suggests/indicates |
| Always | Generally, Typically |
| Never | Rarely, Seldom |

### Transition Signals

**Adding Information:** Furthermore, Moreover, In addition, Additionally
**Contrasting:** However, Nevertheless, On the other hand, Conversely
**Showing Cause:** Therefore, Consequently, As a result, Hence
**Giving Examples:** For instance, For example, Specifically, Namely
**Summarizing:** In summary, To conclude, Overall, In brief

### Common Verb Tenses in Papers

| Section | Tense | Example |
|---------|-------|---------|
| Abstract | Mixed | "This study investigated... Results show..." |
| Introduction | Present | "Previous studies demonstrate..." |
| Methods | Past | "Samples were prepared..." |
| Results | Past | "The analysis revealed..." |
| Discussion | Present/Past | "These findings suggest..." |
| Conclusion | Present | "This research contributes..." |
