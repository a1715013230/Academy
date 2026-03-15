# 2026-03-15 全仓目录级分类暂存

## Task
- [ ] 复核当前暂存区，清掉误入的结果图、表格和数据文件
- [ ] 按目录白名单/黑名单预统计四类可纳入文件：科研代码、LLM、投资自学、其他文档
- [ ] 重新暂存科研代码类文件，只保留代码、Markdown、LaTeX、脚本和配置
- [ ] 重新暂存 LLM 类文件，只保留技能、学习文档、脚本和配置，排除模型与缓存
- [ ] 重新暂存投资自学类文件，只保留量化脚本、文档和配置，排除 `.memory` 与数据缓存
- [ ] 重新暂存其他文档类文件，只保留教程、环境脚本和说明文档
- [ ] 按分类提交并推送到远端分支

## Rules
- 白名单后缀：`.py`、`.md`、`.tex`、`.yaml`、`.yml`、`.json`、`.toml`、`.ini`、`.cfg`、`.sh`、`.bat`、`.ps1`、`.php`、`.tcl`、`.f90`、`.gitignore`、`.gitattributes`、`LICENSE`、`README*`
- 必排目录：`go/`、`third_party/`、`tmp_skill_repos/`、`git_clone/`、`SelfDriving/git_clone/`、`models/`、`.cache/`、`__pycache__/`、`results/`、`figures/`、`predict/`
- 必排文件类型：`.pdf`、`.svg`、`.png`、`.jpg`、`.jpeg`、`.gif`、`.npz`、`.npy`、`.mat`、`.pt`、`.pth`、`.safetensors`、`.arrow`、`.zip`、`.rar`、`.7z`、`.exe`、`.odb`、`.cae`

## Review
- [ ] 每个分类暂存后复核文件数与后缀分布
- [ ] 每个分类提交前确认没有结果产物和大文件混入
- [ ] 推送后记录远端分支与提交哈希
