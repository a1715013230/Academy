# Prompt 目录说明

## 用途

本目录只存放可直接交给其他 AI 窗口或并行计算窗口执行的 prompt。  
prompt 不再放在 `00_总计划` 根目录，避免和路线图、当前状态、决策门混淆。

## 当前可用 Prompt

| 文件 | 用途 | 状态 |
|---|---|---|
| `给分析窗口的Stage0b结果分析与Demo判定Prompt.md` | 分析 Stage 0b 结果，判定 Demo 1/2/3/4/5 是否成立 | 当前下一步 |
| `给并行窗口的Stage0b并行压测与运行Prompt.md` | 交给并行窗口做 `workers × job_cpus` 压测和 Stage 0b 运行 | 当前有效 |
| `给并行窗口的Stage0b最佳组合正式运行与资料回传Prompt.md` | 压测完成后，用最佳组合正式运行并回传资料 | 当前有效 |
| `给Claude的Demo与数据集设计评审Prompt.md` | 让 Claude 评审 demo 故事线、数据集分布和样本量 | 已使用，可复用 |
| `给Claude的Stage0a前置方案评审Prompt.md` | 让 Claude 评审 Stage 0a 前置条件 | 历史评审 prompt |
| `给Claude的方案可行性评估Prompt.md` | 让 Claude 评审总体方案可行性 | 历史评审 prompt |
| `给Claude的Abaqus并行运行负责人Prompt.md` | 早期并行负责人 prompt | 已被并行窗口新版 prompt 取代 |

## 推荐执行顺序

```text
1. 给分析窗口的Stage0b结果分析与Demo判定Prompt.md
```

当前只保留下一步 prompt。D0、D1、训练、逆向设计、D2/D3 的远期 prompt 已删除，避免过早固化后续路线。

## 下一步阶段门

| 阶段 | 进入下一步的条件 |
|---|---|
| Stage 0b 分析 | Demo 1/2 至少有一个明确 Go，且失败样本不破坏主结论 |

## 使用规则

- 新 prompt 必须放到本目录。
- 文件名必须说明对象、阶段和用途。
- prompt 执行后产生的评审回应放到 `../02_评审回应/`。
- prompt 中引用大型结果时只写路径，不复制 `.odb/.cae/.npy`。
