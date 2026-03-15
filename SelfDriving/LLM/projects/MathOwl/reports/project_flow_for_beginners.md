# 项目总流程入门说明

## 1. 这个项目到底在做什么

先说白话版。

这套项目不是在做一个“什么都能干的大而全 AI 助手”，而是在做两件更收口、更容易讲清楚的事：

1. `QuantOwl`
   - 研究模型能不能在固定规则下，学会更稳地用工具。
   - 这里的“工具”不是泛指，而是很具体的：
     - `calculator`
     - `table_ops`
   - 重点不是模型会不会回答，而是：
     - 会不会按协议输出
     - 工具调用对不对
     - 错了以后能不能被看出来

2. `SupportOwl v2`
   - 研究模型在“版本迁移、API 变化、报错排查”这种场景里，能不能根据证据给出修复建议，再用 verifier 检查这个修复是不是真的成立。

一句话理解：

> `QuantOwl` 先把“可验证工具使用”做扎实，`SupportOwl v2` 再去做“带证据的恢复与验证”。

## 2. `QuantOwl` 和 `SupportOwl v2` 分别负责什么

### `QuantOwl`

负责主训练线。

它要解决的是：

- 数据边界怎么定
- `SFT` 数据怎么构建
- 协议格式怎么固定
- 本地 smoke 怎么做
- 正式训练前的 launch spec 和 host preflight 怎么冻结

### `SupportOwl v2`

负责副项目 benchmark 线。

它要解决的是：

- 输入一个报错和版本信息后，系统该不该检索
- 检索到的证据够不够硬
- 提出的修复能不能通过 verifier
- 整个恢复过程能不能做成最小 benchmark 闭环

## 3. 为什么先做 `QuantOwl`，再做 `SupportOwl v2`

原因很实际，不是因为 `SupportOwl v2` 不重要，而是因为 `QuantOwl` 更容易先形成一个可训练、可验证、可汇报的主线闭环。

先做 `QuantOwl` 的原因：

- 数据边界已经先收口了
- 主训练数据已经冻结到 `SpreadSheetQA`
- 协议格式已经冻结
- `05_train_sft.py` 已经打通到本地 smoke
- 正式路线已经冻结为 `QLoRA`

而 `SupportOwl v2` 还更偏 benchmark 和评测设计，虽然方向也已经冻结，但要真正跑起来，还要补检索、证据、verifier 和 eval 这整条线。

简单说就是：

- `QuantOwl` 更接近“已经能发车，只差真实主机 preflight”
- `SupportOwl v2` 更接近“设计和评测框架已经定了，后面补执行闭环”

## 4. 当前已经做到哪一步

### `QuantOwl` 已完成

- 数据边界已经冻结
- `SpreadSheetQA` 已成为当前主训练入口
- `sft_data_preview.jsonl` 和 full-build 数据链路已经打通
- 本地 real-target offline `QLoRA` smoke 已成功
- 正式路线已经冻结为 `QLoRA`
- `--resume-from-checkpoint` 和 output-dir protection 已补齐
- host-independent 的迁移包、checksum manifest、preflight pack、runbook 都已准备好

### `QuantOwl` 已冻结但还没执行

- 真实 `2xA100 80GB` 主机上的 host-side migration
- 真实 checksum verification
- 真实 environment preflight
- 正式 `SFT`

### `SupportOwl v2` 已完成

- 项目定位已冻结
- 输入定义、工具集、证据层级、verifier 边界已冻结
- eval schema 已冻结
- README、plan、interview 讲法已收口

### `SupportOwl v2` 计划中但未完成

- retrieval 最小闭环
- grounded recovery benchmark 真正执行
- verifier 闭环结果
- `Pass^1 / Pass^k` 最小结果

## 5. 当前还没做到哪一步

最关键的未完成点不是“代码不会写”，而是“正式训练还没真正发车”。

当前还没做到的是：

- 真实主机上的迁移与 preflight
- 正式 `SFT` 启动
- `SFT` 结果汇总
- 最小比较实验和后验分析
- `SupportOwl v2` 的最小 benchmark 执行闭环

## 6. 整个流程从头到尾怎么走

下面这条流程，是按当前冻结路线整理出来的“从头到尾版”。

### Step A：先定数据边界

为什么先做这个：

- 如果训练集没定，后面脚本、协议、训练路线都会反复改。

输入：

- 候选数据集列表
- 项目主线目标

输出：

- `dataset_inventory.md`
- `data_scope_note.md`
- 当前主训练集结论

状态：

- 已完成

### Step B：构建 `SFT` 数据

为什么先做这个：

- 没有合规的 `prompt -> response` 数据，就没法做训练。

输入：

- `SpreadSheetQA`
- `protocol_spec.md`
- `02_build_sft_data.py`

输出：

- `sft_data_preview.jsonl`
- `sft_train_full_build.jsonl`
- `sft_dev_full_build.jsonl`
- `sft_test_full_build.jsonl`

状态：

- 已完成

### Step C：做本地 smoke

为什么先做这个：

- 本地先把最便宜的错误排掉，不要把第一次跑脚本放到租机上。

输入：

- 本地模型路径
- `05_train_sft.py`
- 小样本数据

输出：

- 本地 smoke 跑通
- error playbook
- launch blocker 列表

状态：

- 已完成

### Step D：冻结正式路线

为什么先做这个：

- 在租机前先把路线写死，避免到了付费机器上再争论。

输入：

- smoke 结果
- 训练脚本当前能力

输出：

- `sft_launch_spec.md`
- 正式路线固定为 `QLoRA`
- 首发固定为 `single A100`

状态：

- 已完成

### Step E：准备主机迁移与 preflight

为什么先做这个：

- 主机一到位，就该按文档执行，而不是重新思考“接下来做什么”。

输入：

- 已冻结的 launch spec
- 本地模型和数据
- checksum manifest

输出：

- `local_training_asset_manifest.md`
- `rented_host_preflight.md`
- `rented_host_migration_experience.md`
- `host_to_sft_step_by_step_runbook.md`

状态：

- 已完成，但真实主机执行尚未发生

### Step F：真实主机迁移与 preflight

为什么先做这个：

- 只有当远端资产、环境、命令模板都验证通过后，正式训练才安全。

输入：

- SSH 登录信息
- 远端工作根目录
- 上一步准备好的迁移和 preflight 文档

输出：

- 远端模型/数据/脚本到位
- SHA256 对齐
- CUDA / 包导入 / 磁盘 / 写权限通过
- single-A100 命令模板成立
- resume 模板成立

状态：

- 已冻结但未执行

### Step G：正式 `SFT`

为什么这一步不能提前：

- 前面的 preflight 不通过，正式训练就容易在最贵的时候翻车。

输入：

- 真实主机 preflight 全通过
- 正式 launch command

输出：

- adapter
- checkpoint
- train / eval 日志

状态：

- 计划中未完成

### Step H：后续最小比较 / 结果分析

为什么还要做这个：

- 训练跑完不等于项目讲得清楚，还要把结果和失败样本收口。

输入：

- 正式 `SFT` 结果

输出：

- 最小对比
- failure case
- 结果分析

状态：

- 计划中未完成

### Step I：`SupportOwl v2` 的最小 benchmark 闭环

为什么放后面：

- 主项目先有一个训练闭环，再补副项目 benchmark，会更稳、更好讲。

输入：

- `SupportOwl v2` 冻结设计
- eval schema
- retrieval / verifier / route policy

输出：

- 最小 grounded recovery benchmark
- verifier 结果
- 支撑面试讲法的最小结果

状态：

- 计划中未完成

## 7. 每一步的输入是什么、输出是什么

| 步骤 | 输入 | 输出 | 当前状态 |
| --- | --- | --- | --- |
| 数据边界冻结 | 候选数据集、主线目标 | 数据角色定义和边界说明 | 已完成 |
| `SFT` 数据构建 | 主训练数据、协议格式、构建脚本 | preview/full-build 数据文件 | 已完成 |
| 本地 smoke | 本地模型、训练脚本、小样本数据 | 烟雾测试结果、错误台账 | 已完成 |
| 正式路线冻结 | smoke 结果、脚本能力 | launch spec、resume 保护、single-A100 首发结论 | 已完成 |
| 主机迁移准备 | 本地模型、数据、冻结文档 | asset manifest、preflight pack、runbook | 已完成 |
| 真实主机 preflight | SSH 信息、远端根目录、已冻结文档 | 远端资产与环境验证结果 | 已冻结但未执行 |
| 正式 `SFT` | preflight 全通过、正式命令 | adapter、checkpoint、训练日志 | 计划中未完成 |
| 结果分析 | `SFT` 产物 | 最小对比、失败样本分析 | 计划中未完成 |
| `SupportOwl v2` benchmark | SupportOwl 设计、schema、组件 | grounded recovery 最小闭环 | 计划中未完成 |

## 8. 新人应该先看哪些文档

如果你是第一次接触这个项目，建议按这个顺序看：

1. `MathOwl/README.md`
   - 先知道主项目到底在做什么
2. `MathOwl/reports/protocol_spec.md`
   - 知道输出协议长什么样
3. `MathOwl/reports/sft_launch_spec.md`
   - 知道正式路线和命令口径怎么冻结的
4. `MathOwl/reports/local_training_asset_manifest.md`
   - 知道远端要校验哪些资产
5. `MathOwl/reports/rented_host_preflight.md`
   - 知道真实主机要检查什么
6. `MathOwl/reports/host_to_sft_step_by_step_runbook.md`
   - 知道主机到位后一步一步怎么做
7. `SupportOwl/README.md`
   - 再看副项目定位
8. `SupportOwl/reports/support_eval_schema.md`
   - 知道副项目最终怎么评

## 9. 当前单一下一步是什么

当前单一下一步不是重跑本地，也不是开始正式训练。

当前单一下一步是：

- 拿到真实主机的
  - SSH 登录信息
  - 远端工作根目录
  - 密钥文件路径（如果需要）
- 然后按 `host_to_sft_step_by_step_runbook.md` 去做一次真实的 host-side migration + checksum verification + environment preflight
- 这一步做完之前，仍然不要启动正式 `SFT`

## 10. 一句给新人的提醒

这个项目最容易踩坑的地方，不是“模型太难”，而是“还没把边界冻结，就急着发车”。

所以你看完整条流程会发现，它一直在做同一件事：

> 先把数据、协议、训练路线、迁移步骤和验收标准写清楚，再去用贵机器跑真正的训练。
