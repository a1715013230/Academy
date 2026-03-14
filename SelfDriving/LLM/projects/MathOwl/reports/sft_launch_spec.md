# QuantOwl 正式 SFT Launch Spec（冻结版）

## 1. 当前边界

- 本文档只冻结正式 `SFT` 发车规格，不直接启动训练。
- `Phase 0` 已完成并通过：
  - `Qwen2.5-7B-Instruct` 已完整落地到本地目录
  - real-target local offline `QLoRA` smoke 已成功
  - 当前正式路线冻结为 `QLoRA`
- 今天不再做：
  - 模型下载重试
  - 代理切换
  - 重复本地 smoke
  - 正式 `SFT` 发车

## 2. 冻结的输入与目标

### 模型路径

- `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct`

### 数据路径

- train:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl`
  - 行数：`13568`
- dev:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl`
  - 行数：`1399`
- test:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_test_full_build.jsonl`
  - 行数：`1761`
  - 本阶段不用于调参

### 训练目标

- 用冻结后的 `full-build train/dev` 做 cold-start `SFT`
- 学到稳定的协议壳输出，而不是只学到自由文本回答
- 保留 conservative `protocol_only` 行作为 `no-tool exemplar`
- 明确不在线调用工具，不在本阶段做 `RL`

## 3. 冻结的训练配置

### 路线

- 方案：`QLoRA`
- 量化：`4bit nf4`
- 精度：`bf16`
- checkpointing：`gradient_checkpointing = on`

### 超参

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
- `lora_r = 16`
- `lora_alpha = 32`
- `lora_dropout = 0.05`
- `seed = 42`

### 这些值为什么先这样冻结

- `max_length = 256`：
  - 和已通过的本地 real-target smoke 保持一致
  - 不在正式租卡阶段再引入新的序列长度变量
- 有效全局 batch `128`：
  - 对 `13568` 行训练集来说，约 `106` steps / epoch，`3` epoch 约 `318` steps
  - 既不把优化步数压得太低，也不让第一版正式 `SFT` 拖太长
- `lr = 2e-4`：
  - 保持 `QLoRA` 第一版冷启动的保守区间
  - 不因为本地 smoke 使用 `5e-4` 就直接照搬到正式发车

## 4. 输出目录与日志策略

### 正式输出目录

- 第一版正式发车目录固定为：
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\outputs\sft_qwen25_7b_qlora_a10080_run1`

### logging / eval / save

- `logging_steps = 10`
- `eval_steps = 50`
- `save_steps = 50`
- `save_total_limit = 2`
  - 这是当前 `05_train_sft.py` 内部固定值
- 预期文件：
  - `trainer_state.json`
  - `train_results.json`
  - `eval_results.json`
  - `all_results.json`
  - `checkpoint-*`
  - 最终 adapter / tokenizer 输出

### 命名规则

- 首发只允许使用一个全新输出目录
- 不允许把正式 run1 和后续重试混写到同一个新目录里
- 如果后续有 run2 / rerun，单独新建目录：
  - `..._run2`
  - `..._run3`

## 5. 正式发车命令草案

### 可直接执行的 v1 首发命令

说明：
- 这条命令是“在 `2xA100 80GB` 主机上可直接执行”的正式 `SFT` 首发命令
- 当前先固定成 `单卡 A100` 首发，不直接上双卡
- 原因不是算力不够，而是当前 `05_train_sft.py` 的 `QLoRA` 加载路径还不适合直接做双卡 distributed launch

```powershell
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:CUDA_VISIBLE_DEVICES='0'

& 'D:\program\miniconda3\envs\DL\python.exe' `
  'D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py' `
  --model-path 'D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct' `
  --train-file 'D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl' `
  --dev-file 'D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl' `
  --output-dir 'D:\Academy\SelfDriving\LLM\projects\MathOwl\outputs\sft_qwen25_7b_qlora_a10080_run1' `
  --max-length 256 `
  --batch-size 8 `
  --grad-accumulation 16 `
  --use-qlora `
  --smoke-samples 0 `
  --num-train-epochs 3.0 `
  --max-steps -1 `
  --learning-rate 2e-4 `
  --weight-decay 0.0 `
  --warmup-ratio 0.03 `
  --logging-steps 10 `
  --eval-steps 50 `
  --save-steps 50 `
  --gradient-checkpointing `
  --bf16
```

### 当前不要直接用的命令

- 不要直接用 `torchrun --nproc_per_node 2 ... --use-qlora`
- 原因：
  - 当前脚本在 `--use-qlora` 时会把模型加载成 `device_map="auto"`
  - 现有 `accelerate` 依赖明确不接受这种模型在 distributed mode 里训练
- 这不是今天要修的代码问题，但它必须被写入 launch spec

## 6. Checkpoint 恢复策略

### 当前恢复目标

- 正式 run 中断时，不允许盲目重开新命令覆盖原输出目录
- 恢复必须基于最新 `checkpoint-*`
- 恢复动作必须和“首次首发命令”区分开

### 当前已知事实

- `05_train_sft.py` 现在已经显式支持：
  - `--resume-from-checkpoint`
- 当传入该参数时：
  - 脚本会走 `trainer.train(resume_from_checkpoint=...)`
- 脚本现在也已经加上正式输出目录保护：
  - 如果 `--output-dir` 已存在训练产物，但没有传 `--resume-from-checkpoint`
  - 则会在模型加载前直接 fail fast
- 当前脚本已经改为：
  - `overwrite_output_dir=False`

### 冻结的恢复策略

1. 首次正式发车只允许使用全新输出目录。
2. 一旦正式 run 被中断：
   - 先保留原输出目录和所有 `checkpoint-*`
   - 不允许直接把“首次首发命令”再对着同一个目录重跑
3. 恢复时必须显式传入：
   - `--resume-from-checkpoint <checkpoint_dir>`
4. 恢复 checkpoint 必须和 `--output-dir` 对齐：
   - 不允许混用其他 run 的 checkpoint
5. 如果输出目录里已经有训练产物，但没有传 resume：
   - 脚本会直接拒绝执行

### 结论

- 首发命令今天已经冻结
- 恢复策略今天也已经冻结
- “恢复入口未显式暴露”这个 blocker 现在已经补齐
- 当前剩余未处理的 launch 级限制是：
  - 双卡 distributed `QLoRA` 路线仍未处理

### 恢复命令草案

```powershell
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:CUDA_VISIBLE_DEVICES='0'

& 'D:\program\miniconda3\envs\DL\python.exe' `
  'D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py' `
  --model-path 'D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct' `
  --train-file 'D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl' `
  --dev-file 'D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl' `
  --output-dir 'D:\Academy\SelfDriving\LLM\projects\MathOwl\outputs\sft_qwen25_7b_qlora_a10080_run1' `
  --resume-from-checkpoint 'D:\Academy\SelfDriving\LLM\projects\MathOwl\outputs\sft_qwen25_7b_qlora_a10080_run1\checkpoint-200' `
  --max-length 256 `
  --batch-size 8 `
  --grad-accumulation 16 `
  --use-qlora `
  --smoke-samples 0 `
  --num-train-epochs 3.0 `
  --max-steps -1 `
  --learning-rate 2e-4 `
  --weight-decay 0.0 `
  --warmup-ratio 0.03 `
  --logging-steps 10 `
  --eval-steps 50 `
  --save-steps 50 `
  --gradient-checkpointing `
  --bf16
```

## 7. Preflight Checklist

### 已完成

- [x] 本地模型目录完整：
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct`
- [x] 模型目录没有残留 `.incomplete/.lock`
- [x] `full-build train/dev/test` 文件存在
- [x] train/dev/test 行数已经核对
- [x] real-target local offline `QLoRA` smoke 已通过
- [x] 正式路线已冻结为 `QLoRA`
- [x] 首发输出目录命名规则已冻结

### 发车前必须再确认

- [ ] 租卡主机能访问相同模型路径，或已完成一一对应的路径映射
- [ ] 租卡主机的 `DL` 环境依赖完整：
  - `torch`
  - `transformers`
  - `accelerate`
  - `peft`
  - `bitsandbytes`
  - `datasets`
- [ ] 正式输出目录不存在旧 run 残留
- [ ] 日志目录可写
- [x] 恢复入口已经补齐到 `05_train_sft.py`
- [ ] 确认本次 run 按冻结口径执行：
  - `2xA100 80GB` 主机上的 `单卡 A100` 首发
  - 不临时切回双卡 distributed `QLoRA`

## 8. 5070 与 2xA100 的职责边界

### 本地 5070

- 已完成：
  - 模型落地
  - 路线确认
  - real-target smoke
  - 错误台账
- 后续负责：
  - 正式 run 后的 adapter / checkpoint 拉回抽检
  - 轻量 eval / audit / failure case 整理

### 2xA100 80GB 主机

- 当前只负责：
  - 第一版正式 `SFT`
- 当前不负责：
  - 再次调下载链路
  - 第一次发现路径错误
  - 第一次发现 resume 策略缺口

## 9. 当前单一步

- 先在正式租卡主机上确认恢复命令和输出目录保护都按预期工作，再继续保持当前冻结口径的 `单卡 A100` 首发，不在今天直接启动 `SFT`
