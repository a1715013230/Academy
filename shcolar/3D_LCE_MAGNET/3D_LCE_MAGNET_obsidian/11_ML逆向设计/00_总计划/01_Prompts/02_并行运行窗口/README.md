# 并行运行窗口 Prompt

本目录保存远端 Abaqus 批跑、压测、轻量标签打包和结果回传 Prompt。

## 职责

- 执行远端 Abaqus 队列。
- 记录 workers、job_cpus、manifest、result root、完成数和失败数。
- 打包轻量 labels、summary、csv/json。

## 禁止事项

- 不修改 demo 设计。
- 不修改 ML 模型。
- 不打包 `.odb/.cae/.inp/.sim` 等 heavy files。

## 记录位置

并行运行记录写入 `04_D0_D1数据集与前向模型/01_并行运行记录/`，Stage 0 专项结论同步写入 Stage 0 对应记录。
