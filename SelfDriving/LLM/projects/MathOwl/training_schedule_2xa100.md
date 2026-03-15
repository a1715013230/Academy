# QuantOwl 训练排期（5070 先验证，2xA100 主机正式发车）

## 当前状态

- `Phase 0` 已闭环：
  - `SpreadSheetQA -> full-build` 数据已冻结
  - `Qwen2.5-7B-Instruct` 已完整落地到本地
  - `05_train_sft.py` 的 real-target local offline `QLoRA` smoke 已成功
- 当前唯一主任务不再是重复 smoke，而是冻结正式 `SFT` 发车规格。
- 当前正式路线冻结为：
  - 模型：`Qwen2.5-7B-Instruct`
  - 数据：`full-build train/dev`
  - 训练方案：`QLoRA`

## 硬顺序

1. 先在本地 `5070` 验证真实目标模型路径、数据路径、协议输出、checkpoint 保存。
2. 再冻结正式 `SFT launch spec`，把命令、路径、日志、恢复策略写死。
3. 再检查租卡节点 preflight，不允许把首次 schema / 路径 / 日志问题留到 `2xA100`。
4. 只有 preflight 过关后，才允许在 `2xA100 80GB` 主机上启动正式 `SFT`。
5. 正式 `SFT` 跑完后，把 adapter / checkpoint 拉回本地做抽检和失败样本整理。

## 资源分工

### 本地 5070 负责

- `Phase 0` 的模型落地、脚本联通、本地 smoke 和错误台账
- 正式发车前的 launch spec 冻结
- 正式发车后的 checkpoint 抽检、轻量 eval、failure case 整理
- 不再重复模型下载重试，不再重复 real-target local smoke

### 2xA100 80GB 主机负责

- 第一版正式 `SFT`
- 后续 `RL / ablation / checkpoint` 依赖的大规模运行

## 当前冻结结论

### 结论 1：正式路线保持 `QLoRA`

- 原因：
  - 本地真实目标模型离线 smoke 已证明这条链路能跑通
  - `12GB` 本地卡优先验证的是 `QLoRA`，不是 plain `LoRA`
  - 正式训练不需要重新争论路线

### 结论 2：当前 `05_train_sft.py v1` 不应直接按“双卡 QLoRA 分布式”发车

- 现状：
  - `--use-qlora` 路径里，脚本会把模型加载成 `device_map="auto"`
  - 当前依赖栈明确不接受“带 `device_map='auto'` 的 4bit/8bit 模型在 distributed mode 里训练”
- 工程含义：
  - 现在可以冻结正式 `SFT` 规格
  - 但不能假装当前脚本已经是“可直接双卡 QLoRA DDP 发车”
- 当前更稳的发车方式：
  - 在 `2xA100 80GB` 主机上，第一版正式 `SFT` 先固定为 `单卡 A100` 启动
  - 第二张 A100 不纳入这次 v1 发车路径
  - 如果后续要吃满双卡，先本地补 `device_map/local_rank` 分布式适配，再重做 preflight

### 结论 3：恢复入口和正式输出目录保护已经补齐

- 当前状态：
  - `05_train_sft.py` 已显式暴露 `--resume-from-checkpoint`
  - 恢复路径会走 `trainer.train(resume_from_checkpoint=...)`
  - 已有训练产物的输出目录，如果没传 resume，会被脚本直接拒绝
  - `overwrite_output_dir=False` 已就位
- 工程含义：
  - “首发命令”和“恢复命令”现在都可以冻结
  - paid run 不再默认暴露在误覆盖正式输出目录的风险下
- 当前未关闭的 launch 级问题仍然只有：
  - 双卡 distributed `QLoRA` 路线尚未补齐

## Phase 1 正式 SFT 排期

### 发车目标

- 产出第一版可用 `SFT adapter/checkpoint`
- 不改数据边界
- 不改模型路径
- 不改训练路线
- 不在正式训练时回头调下载链路

### 冻结配置

- 模型路径：
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct`
- 训练数据：
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl`
  - 行数：`13568`
- 验证数据：
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl`
  - 行数：`1399`
- 测试数据：
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_test_full_build.jsonl`
  - 行数：`1761`
  - 本阶段不参与调参，只保留到后验评估
- 训练格式：
  - 用 JSONL 里的 `prompt -> response`
  - 保留 conservative `protocol_only` 行作为 `no-tool exemplar`
- 训练方案：
  - `QLoRA + bf16 + gradient_checkpointing`
- 当前冻结首发模式：
  - `2xA100 80GB` 主机上的 `单卡 A100` 首发

### 建议超参（冻结版）

- `max_length = 256`
- `batch_size = 8`
- `grad_accumulation = 16`
- 有效全局 batch：
  - `8 x 16 x 1 = 128`
- `learning_rate = 2e-4`
- `weight_decay = 0.0`
- `warmup_ratio = 0.03`
- `num_train_epochs = 3.0`
- `max_steps = -1`
- `logging_steps = 10`
- `eval_steps = 50`
- `save_steps = 50`
- `lora_r = 16`
- `lora_alpha = 32`
- `lora_dropout = 0.05`
- `seed = 42`

### 预期训练节奏

- 训练集 `13568` 行
- 有效全局 batch `128`
- 约 `106` 个 optimizer steps / epoch
- `3` 个 epoch 约 `318` steps
- 按 `save/eval every 50 steps`，预计会看到：
  - `checkpoint-50`
  - `checkpoint-100`
  - `checkpoint-150`
  - `checkpoint-200`
  - `checkpoint-250`
  - `checkpoint-300`
- 当前脚本固定 `save_total_limit = 2`
  - 所以最终通常只保留最新两个中间 checkpoint，再加一份最终 adapter 输出

## 当前推荐日程

### 今天

- [x] 冻结正式 `SFT` 路线为 `QLoRA`
- [x] 冻结模型路径、数据路径、输出路径命名规则
- [x] 冻结首发命令草案
- [x] 把“先本地验证、后租卡正式跑”的顺序写成硬规则
- [x] 补齐恢复入口和正式输出目录保护
- [x] 冻结本地迁移包与远端 preflight 模板
- [x] 冻结模型/数据/训练脚本 SHA256 资产 manifest

### 正式发车日

- [ ] 在 `2xA100 80GB` 主机上做一次 preflight
- [ ] 用冻结命令启动第一版正式 `SFT`
- [ ] 训练结束后拉回 adapter / 日志到本地

### 发车后第一时间

- [ ] 本地做 checkpoint 抽检
- [ ] 本地做协议输出审计
- [ ] 本地整理 failure cases

## 不允许的事情

- 不把首次分布式多卡 QLoRA 调试放到正式租卡时段
- 不把 checkpoint 恢复策略留到中断后再想
- 不把下载、路径、镜像、代理问题重新带回正式 `SFT`
- 不为了赶进度放松 current conservative trace gate
- 不在 `SFT` 还没稳定前同时开多条 `RL` 支线

## 当前单一步

- 等租机主机到位后，按冻结好的资产 manifest 和 preflight pack 做一次真实 host-side 迁移校验，再启动正式 `SFT`
