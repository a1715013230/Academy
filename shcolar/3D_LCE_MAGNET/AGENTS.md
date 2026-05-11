# 3D_LCE_MAGNET Project Instructions

本文件是 3D_LCE_MAGNET 项目的强制执行规则。凡是在本项目内进行代码、Abaqus、数据集、机器学习、prompt、文档整理或 Git 操作，都必须遵守本文件。

## 1. 当前主线

- 当前主线：Abaqus 高保真数据 + forward surrogate + inverse design + Abaqus re-ranking。
- 当前有效生产设置：`6x4x4 C3D8H / voxel + left_clamped + NLGEOM=ON`。
- 当前复核设置：`8x4x4 C3D8H / voxel`。
- 已降级路线：Voxelyze 主数据生成、自研 voxel-FEM 主替代 Abaqus。
- 当前单一事实源：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/00_总计划/当前状态与下一步.md`。

## 2. 强制工作记录

每次完成以下任一工作后，必须同步更新记录：

- 代码修改。
- Abaqus 仿真、压测、批量运行、失败重跑。
- 数据集生成、打包、校验。
- forward surrogate 或 inverse design 训练、验证、评估。
- prompt 创建、移动、修改。
- 技术路线判断、阶段 Go/No-Go 决策。
- Git commit、branch、push 或远端同步。

必须至少更新以下一类文件：

- 阶段实验记录：对应阶段的 `实验记录.md` 或 `工作记录.md`。
- 当前状态入口：`00_总计划/当前状态与下一步.md`。
- 阶段完成时：对应阶段的 `阶段总结.md`。
- 决策变化时：`00_总计划/阶段决策门与验收标准.md`。
- prompt 变化时：`00_总计划/01_Prompts/` 下对应 prompt 或 README。

记录必须包含：

- 日期和任务。
- 输入文件或 case 列表。
- 使用脚本、命令、参数。
- 输出路径。
- 关键结果。
- 是否通过验收。
- 失败样本和失败原因。
- 对下一步的影响。

## 3. 代码修改规则

修改代码后必须记录：

- 修改文件。
- 修改目的。
- 核心逻辑、约束和边界。
- 验证命令。
- 验证结果。
- 未解决风险。

新增脚本必须放到对应目录：

- Abaqus 或 thick bar 仿真脚本：`thick_bar/scripts/`。
- ML 数据、训练、验证脚本：`thick_bar_ml/scripts/` 或后续 `thick_bar_ml/src/`。
- 临时分析脚本只能放到明确阶段目录或 `scripts/`，禁止散落在项目根目录。

## 4. Obsidian 分类规则

Obsidian 只保存人类可读知识，不保存大型原始结果。

默认目录：

- 总计划、当前状态、决策门：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/00_总计划/`。
- prompt：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/00_总计划/01_Prompts/`。
- 外部评审回应：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/00_总计划/02_评审回应/`。
- 数据结构和 label 规范：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/01_数据规范/`。
- Abaqus 鲁棒性和网格验证：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/02_Abaqus鲁棒性验证/`。
- Stage 0 姿态可控性：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/03_Stage0_姿态可控性验证/`。
- D0/D1 数据集与前向模型：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/04_D0_D1数据集与前向模型/`。
- 逆向设计：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/05_逆向设计/`。
- 文件整理和迁移记录：`3D_LCE_MAGNET_obsidian/11_ML逆向设计/99_整理记录/`。

旧结论失效时，不直接删除。必须在旧文档顶部标记“已被新结论取代”，并指向当前有效文档。

## 5. 数据和结果文件规则

禁止放入 Obsidian：

- `.odb`
- `.cae`
- `.sim`
- `.inp`
- `.npy`
- `.npz`
- `.zip`
- `__pycache__`
- 大型 `.csv`
- 大型原始结果目录

默认存放：

- Abaqus 原始结果：`thick_bar/result/`。
- 轻量设计 manifest：`thick_bar/data/`。
- ML 数据集：`thick_bar_ml/data/`。
- ML 结果：`thick_bar_ml/results/`。

轻量 summary JSON/CSV 可以进入 Git，但必须确认不是大型原始数据。

## 6. Git 规则

Git 提交前必须检查：

- 不提交 `.odb/.cae/.sim/.inp/.npy/.npz/.zip/__pycache__`。
- 不提交无关项目的大量修改。
- 只提交本次任务相关的代码、轻量 manifest、Obsidian 记录和小型 summary。
- 提交信息使用 `<type>(scope): <subject>` 格式。

涉及云端保存时，优先创建独立分支。若当前分支包含无关历史，必须从远端主分支创建干净分支再 cherry-pick 本次变更。

## 7. 输出要求

汇报时必须明确区分：

- 事实。
- 假设。
- 推断。
- 估计。
- 需验证。

不能确认的信息直接写“无确切信息”或“需验证”。不得为了推进而虚构结论。

