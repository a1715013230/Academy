# TODO

## Task
- [x] 盘点当前变更区，按科研 / LLM自学 / 投资自学 / 其他文档拆分
- [x] 定义提交边界：只纳入代码、Markdown、LaTeX、配置文件，排除模型、缓存、结果图、PDF 和训练产物
- [x] 暂存并提交科研类变更
- [x] 暂存并提交 LLM 自学类变更
- [x] 暂存并提交 投资自学类变更
- [x] 暂存并提交 其他文档类变更
- [x] 将分类提交推送到远端分支并核对结果

## Category Rules
- 科研：`shcolar/` 下的代码、Markdown、LaTeX、配置文件；不含 `models/`、`predict/`、`results/`、`figures/`、`__pycache__/`、`.svg/.npz/.npy/.mat/.pth/.zip/.pdf`
- LLM自学：`SelfDriving/LLM/` 下的笔记、计划、脚本、配置；不含 `models/`、`outputs/`、`logs/`、`.cache/`、大模型权重和数据缓存
- 投资自学：`SelfDriving/quant_trading/` 与 `SelfDriving/a-投资/` 下的技能、脚本、参考文档；不含行情缓存、图片、表格和大文件
- 其他文档：`.agents/`、`.claude/`、根目录说明文件中符合“文档/脚本/配置”条件的文件

## Review
- [x] 每个分类提交前复核暂存区，确认没有大文件混入
- [x] 每个分类提交后记录 commit 哈希
- [x] 推送后确认远端分支包含全部分类提交

## Commit Log
- `5ba55c4` `feat(research): add LCE and paper workflow materials`
- `d45fd6d` `docs(llm-study): add study plans and project scaffolding`
- `db97d85` `feat(invest-study): add quant trading study assets`
- `7fa4ef1` `docs(workspace): add skills and workspace references`
