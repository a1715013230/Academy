# Claude Stage 0a 前置方案评审回应与修正记录

## 评审日期

2026-05-08

## 总体结论

Claude 给出的判断是 Conditional Go：项目方向可以进入 Stage 0a，但当前不能直接批量运行 30 个 demo。需要先补齐网格 anchor、失败归因、元素类型对比、边界敏感性和标签 schema。

## 接受的关键意见

| 意见 | 处理 |
|---|---|
| `6×4×4` vs `8×4×4` 只有两点比较，缺少 anchor | 新增 Stage 0a 前置补验证 P0-2 |
| `6×5×5` 未完成不能简单写成“不推荐” | 当前状态改为“状态未知，需定位失败原因” |
| C3D8H 选择依据不足 | 新增 case02 `C3D8H` vs `C3D8I` 对比 |
| `left_clamped` 可能影响标签 | 新增边界敏感性验证 |
| twist frame 未冻结风险高 | 新增 `label_schema_v1.md` 要求 |
| Stage 0a demo 分布需要更重视 twisting 和耦合 | 将分布改为 bending 4、twisting 8、coupled 8、passive 4、void 2、extreme 4 |
| 直接 inverse NN 不应完全排除 | 后续 inverse design 计划保留 inverse NN baseline 或 seed generator 的可能性 |
| 数据与代码需要版本绑定 | 后续 D0 计划需加入 pipeline hash / schema version |

## 暂未完全采纳的意见

| 意见 | 当前处理 |
|---|---|
| top 20 Abaqus re-ranking | 记录到 inverse design 阶段，等 surrogate 排序相关性出来后冻结 |
| 立即做更大规模高阶网格 | 先用 case02 anchor 判断是否必要 |
| 直接改变生产网格 | 暂不改，`6×4×4` 保持候选生产设置 |

## 已更新文件

| 文件 | 更新内容 |
|---|---|
| `当前状态与下一步.md` | 从“进入 Stage 0a”改为“Stage 0a 前置补验证” |
| `阶段决策门与验收标准.md` | 新增 Stage 0a 前置补验证决策门 |
| `Stage0a_执行计划.md` | 增加前置补验证，调整 demo 分布和标签要求 |
| `Stage0a_前置补验证清单.md` | 新建补验证任务表 |
| `label_schema_v1.md` | 新建标签 schema 初版 |

## 当前 Go/No-Go

Conditional Go。完成 P0 清单后，再允许批量运行 30 个 Stage 0a demo。
