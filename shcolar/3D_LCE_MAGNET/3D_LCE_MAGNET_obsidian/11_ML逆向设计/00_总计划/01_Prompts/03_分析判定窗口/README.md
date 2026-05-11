# 分析判定窗口 Prompt

本目录保存读取 summary、labels 和 metrics 后进行分析判定的 Prompt。

## 职责

- 分析 Stage 0b 可控域、twist encoding pair、centerline 质量。
- 判断 demo 是否可承诺。
- 判断 D0/D1 数据集生成策略是否需要调整。

## 禁止事项

- 不启动新的 Abaqus 队列。
- 不修改远端结果。
- 不打包 heavy files。

## 记录位置

分析结论写入 `03_Stage0_姿态可控性验证/04_分析与Demo判定/`。
