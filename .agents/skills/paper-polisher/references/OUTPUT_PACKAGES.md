# Output Packages (Paper Polisher)

This file documents optional output packages. The default behavior is controlled by the Mandatory Rules in `../SKILL.md`.

## Package A: Manuscript Body (Submission-Ready)

Use when the user says: "投稿/发表/可直接放入论文/XeLaTeX/正文".

Output requirements:
- LaTeX body text only.
- No `\documentclass`, no preamble, no `\begin{document}` / `\end{document}`.
- No Markdown headings, no checklists, no change logs, no term tables.
- No local filenames/paths/run IDs unless explicitly requested.
- Avoid dense numeric lists; move details to a Table/Figure or mark as `[TODO: ...]`.

## Package B: Review / Debug Bundle

Use only when the user explicitly asks for review-style output:
- "结构评判/叙事逻辑/审稿人视角/逻辑检查/缺失项清单/可复现性检查"

Recommended structure (Markdown):
- Major issues (ordered by severity)
- Minor issues
- Actionable fixes
- Missing evidence (tables/figures/settings) as "补: ..."

Note:
- If the user still asks for "可直接放入论文", do NOT use this package unless they request the checklist explicitly.

