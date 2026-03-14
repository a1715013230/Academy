# 项目级 Agent 规则（必须每次读取）

目的
- 统一编码与文件写入规范，彻底避免乱码与编码兼容问题。

必须遵循（优先级：用户指令 > 本文件 > 常规实践）
- 始终使用 UTF-8 编码保存与读取所有文本文件（Python/JSON/MD/CSV 等）。
- Windows 下使用 `-Encoding utf8`（PowerShell）或编辑器默认 UTF-8（推荐 VS Code）。
- Python 源文件顶部保留 `# -*- coding: utf-8 -*-`（兼容旧工具链）。
- 禁止写入私有区字符（U+E000–U+F8FF）与不可打印控制字符；发现则清理/替换。
- 注释/文档字符串允许中文；若显示异常，优先修正为标准中文或英文。
- 换行符：允许 CRLF 或 LF，但避免同文件混用；编辑器保持一致。

执行要求（Agent 必做）
- 每次对本项目进行任何“写文件”操作之前，必须读取本文件并遵守以上规则。
- 如本文件与用户最新指令冲突，以用户指令为准，但不得违反 UTF-8 编码规则。
- 发生编码相关报错（SyntaxError/IndentationError/乱码）时，优先进行：UTF-8 重存、清理私有区字符、修正缩进与换行一致性。


技能调用要求（必须遵循）
- 每次调用任意 Skill 时，必须在该回合开始重新打开并完整通读对应的 `SKILL.md`；不得依赖记忆或只读取片段。
- 默认路由：凡属论文写作任务（论文正文撰写、方法/结果/讨论写作、实验与消融分析、图表标题、学术翻译等），默认先调用 `$paper-polisher`；若用户显式指定其他 Skill，则以用户指令优先。

校验建议（可选自动/手动）
- Python 语法检查：`python -m py_compile <file.py>`
- 扫描私有区字符：正则 `[\uE000-\uF8FF]`；必要时清理。
- PowerShell 保存 UTF-8：`Set-Content -Encoding UTF8` / `Out-File -Encoding utf8`
- VS Code：`"files.encoding": "utf8"`；必要时启用 `"files.eol": "\n"` 或 `"\r\n"`。

全局规则文件
- 同时参考（如存在）：`C:\Users\搜索\.codex\AGENTS.md`。
- 若全局与项目文件冲突，按“用户指令 > 项目文件 > 全局文件”优先顺序处理。
