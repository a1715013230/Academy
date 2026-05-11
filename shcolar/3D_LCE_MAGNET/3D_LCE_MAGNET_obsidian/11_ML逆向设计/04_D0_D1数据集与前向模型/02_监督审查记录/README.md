# 02_监督审查记录

用途：记录监督窗口对远端 D1/D2 批量运行的只读审查结果。

记录内容：

- 是否仍在运行。
- attempted/completed/failed。
- label dirs 数量。
- failed case signature。
- 判断：继续等待 / 可以打包 / 需要干预。

监督记录不应包含脚本修改和批量运行命令变更。

