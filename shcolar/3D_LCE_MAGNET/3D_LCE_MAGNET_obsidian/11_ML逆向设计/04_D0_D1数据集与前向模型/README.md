# 04_D0_D1数据集与前向模型 README

本目录管理 D0/D1 数据集、远端批跑、监督审查、数据打包和 forward surrogate 训练记录。

| 子目录/文件 | 作用 |
|---|---|
| `D0_pipeline_debug计划.md` | D0 pipeline debug 计划 |
| `D1_forward_model计划.md` | D1 forward model 计划 |
| `00_环境与服务器配置/` | 远端 Windows Abaqus、Tailscale、SSH、Python/Abaqus 环境配置 |
| `01_并行运行记录/` | 远端 Abaqus 批跑、smoke、full-run、失败样本 |
| `02_监督审查记录/` | 监督窗口只读进度审查 |
| `03_数据打包记录/` | label zip 到 ML dataset 的打包与校验 |
| `04_模型训练记录/` | forward surrogate 训练和评估 |
| `99_历史综合记录/` | 早期混合记录，保留为历史 |

规则：

- 并行窗口记录和监督窗口记录必须分开。
- 数据打包记录和模型训练记录必须分开。
- 不保存 `.npy/.npz/.zip/.odb/.cae` 等大型文件。
