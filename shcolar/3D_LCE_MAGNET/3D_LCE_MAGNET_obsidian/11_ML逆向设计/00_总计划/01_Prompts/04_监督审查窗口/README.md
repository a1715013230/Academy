# 监督审查窗口 Prompt

本目录保存远端运行进度只读审查 Prompt。

## 职责

- 查看远端 Abaqus 进程、queue summary、failed cases 和 label 目录数量。
- 判断是否继续等待、可以打包或需要干预。
- 记录事实、失败 signature 和风险。

## 禁止事项

- 不启动新的 full-run。
- 不 kill 进程，除非用户明确要求。
- 不复制大型结果回本地。

## 记录位置

监督审查记录写入 `04_D0_D1数据集与前向模型/02_监督审查记录/`。
