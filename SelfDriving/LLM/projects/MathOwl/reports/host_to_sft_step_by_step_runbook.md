# Host To SFT Step-by-Step Runbook

## 1. 当前冻结前提

### 当前正式路线

- 模型：
  - `Qwen2.5-7B-Instruct`
- 数据：
  - `sft_train_full_build.jsonl`
  - `sft_dev_full_build.jsonl`
  - `sft_test_full_build.jsonl`
- 训练方案：
  - `QLoRA`
  - `4bit nf4`
  - `bf16`
  - `gradient_checkpointing`
- 首次正式发车形态：
  - `2xA100 80GB` 主机上的 `single A100`

### 为什么当前是 `QLoRA`

- 本地 real-target offline `QLoRA` smoke 已成功。
- 本地 `5070` 上已经先验证了这条训练链路，不需要在正式租机前重新争论 plain `LoRA`。
- 当前工程目标是把正式 `SFT` 发车前的路径冻结，而不是重新开训练路线讨论。

### 为什么当前是 `2xA100 80GB` 主机上的 `single A100` 首发

- 当前 [`05_train_sft.py`](D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py) 的 `QLoRA` 加载路径仍使用 `device_map="auto"`。
- 这条路径现在不应被当成可安全的双卡 distributed `QLoRA` 首发方案。
- 所以 v1 正式首发冻结为：
  - 在 `2xA100 80GB` 主机上运行
  - 但只用 `CUDA_VISIBLE_DEVICES=0`
  - 不切回双卡 distributed `QLoRA`

### 当前明确还不能做的事

- 不能把 distributed dual-GPU `QLoRA` 写成当前可用路径。
- 不能把模型下载链路重新带回正式发车阶段。
- 不能在 preflight 未通过前直接启动正式 `SFT`。
- 不能跳过 checksum 校验，直接假定远端拷贝正确。
- 不能把 “output-dir protection / resume protection” 当成可选项。

## 2. 启动前我需要准备什么

在开始任何 host-side 操作前，至少要拿到下面这些信息。

| 必需信息 | 示例 | 缺失会卡住哪一步 |
| --- | --- | --- |
| SSH 登录信息 | `<SSH_USER>@<SSH_HOST>` | Step 1 开始前就会卡住 |
| SSH 端口 | `22` 或供应商指定端口 | Step 1 / Step 2 / Step 3 |
| 是否需要密钥文件 | `C:\Users\Administrator\.ssh\id_rsa` | Step 1 / Step 3 |
| 远端工作根目录 | `<REMOTE_ROOT>`，例如 `/root/Academy/SelfDriving/LLM` | Step 2 以后全部会卡住 |
| 远端操作系统假设 | 默认按 Linux bash + conda 写 | Step 5 到 Step 9 |
| 是否具备从本地到远端的 `scp` 能力 | `scp` 可用 | Step 3 |
| 远端是否允许创建目录和写日志 | 远端账号有写权限 | Step 2 / Step 7 |

### 这一步的原则

- 如果上表任何一项不明确，不要直接往后做。
- 当前 runbook 默认远端是 Linux 训练机。
- 如果目标主机不是 Linux，先停下，重写 Step 2 之后的命令。

## 3. Step-by-step 执行手册

---

## Step 1：确认远端主机信息

### 目标

- 确认你真的能连上这台 `2xA100 80GB` 主机。
- 确认登录身份、端口、工作根目录和认证方式。

### 具体操作

在本地 PowerShell 执行：

```powershell
ssh -p <SSH_PORT> <SSH_USER>@<SSH_HOST> "hostname && whoami && pwd"
```

如果需要密钥文件：

```powershell
ssh -i "<KEY_PATH>" -p <SSH_PORT> <SSH_USER>@<SSH_HOST> "hostname && whoami && pwd"
```

然后确认你准备使用的远端根目录，例如：

```text
<REMOTE_ROOT> = /root/Academy/SelfDriving/LLM
```

### 预期结果

- SSH 能成功登录。
- 屏幕能看到：
  - 主机名
  - 当前远端用户名
  - 当前登录目录

### 验收标准

- 你已经明确知道：
  - `<SSH_USER>`
  - `<SSH_HOST>`
  - `<SSH_PORT>`
  - `<KEY_PATH>` 是否需要
  - `<REMOTE_ROOT>`

### 常见失败点

- `Permission denied (publickey)`：
  - 密钥不对，或目标主机不接受当前认证方式。
- `Connection timed out`：
  - IP/端口错误，或主机未真正开放。
- 只知道主机“到了”，但不知道真实登录入口：
  - 这不是小问题，Step 1 直接卡死。

### 如果失败，下一步怎么处理

- 不要继续 Step 2。
- 先向主窗口或主机提供方要完整 SSH 入口信息。

---

## Step 2：创建远端工作目录

### 目标

- 在远端创建固定的项目目录结构。
- 为后续模型、数据、脚本拷贝和日志写入做好目录准备。

### 具体操作

```bash
ssh -p <SSH_PORT> <SSH_USER>@<SSH_HOST> "
mkdir -p <REMOTE_ROOT>/models &&
mkdir -p <REMOTE_ROOT>/projects/MathOwl/data/processed/sft &&
mkdir -p <REMOTE_ROOT>/projects/MathOwl/scripts &&
mkdir -p <REMOTE_ROOT>/projects/MathOwl/reports &&
mkdir -p <REMOTE_ROOT>/projects/MathOwl/logs &&
mkdir -p <REMOTE_ROOT>/projects/MathOwl/outputs
"
```

如果需要密钥文件，把 `ssh` 换成：

```bash
ssh -i <KEY_PATH> -p <SSH_PORT> <SSH_USER>@<SSH_HOST> "..."
```

### 预期结果

- 所有目录能成功创建。
- 远端不会报权限错误。

### 验收标准

- 远端以下路径都存在：
  - `<REMOTE_ROOT>/models`
  - `<REMOTE_ROOT>/projects/MathOwl/data/processed/sft`
  - `<REMOTE_ROOT>/projects/MathOwl/scripts`
  - `<REMOTE_ROOT>/projects/MathOwl/reports`
  - `<REMOTE_ROOT>/projects/MathOwl/logs`
  - `<REMOTE_ROOT>/projects/MathOwl/outputs`

### 常见失败点

- 远端用户没有写权限。
- `<REMOTE_ROOT>` 指向了错误的磁盘或只读目录。
- 远端账号不是预期用户，写到了错误的 home 目录下。

### 如果失败，下一步怎么处理

- 不要开始 Step 3。
- 先把 `<REMOTE_ROOT>` 和目录权限问题解决。

---

## Step 3：复制模型 / 数据 / 脚本 / 关键文档

### 目标

- 把已经在本地验证过的训练资产复制到远端。
- 不在远端重开模型下载链路。

### 具体操作

在本地 PowerShell 执行：

```powershell
scp -r "D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/models/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_test_full_build.jsonl" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/scripts/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\local_training_asset_manifest.md" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\rented_host_preflight.md" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\rented_host_migration_experience.md" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\sft_launch_spec.md" <SSH_USER>@<SSH_HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
```

如果需要密钥文件，在每条 `scp` 前加 `-i "<KEY_PATH>" -P <SSH_PORT>`。

### 预期结果

- 模型目录、数据文件、训练脚本、关键文档都落到远端指定路径。
- 拷贝过程结束时没有断连或权限报错。

### 验收标准

- 远端至少应能看到：
  - `model-00001-of-00004.safetensors`
  - `model-00002-of-00004.safetensors`
  - `model-00003-of-00004.safetensors`
  - `model-00004-of-00004.safetensors`
  - `model.safetensors.index.json`
  - `tokenizer.json`
  - `tokenizer_config.json`
  - `vocab.json`
  - `sft_train_full_build.jsonl`
  - `sft_dev_full_build.jsonl`
  - `sft_test_full_build.jsonl`
  - `05_train_sft.py`

### 常见失败点

- `scp` 中途断开，导致权重分片不完整。
- 模型目录只复制了一部分，视觉上看“差不多”，实际上缺 shard。
- 目标路径打错，文件被写到 home 根目录或别的目录。

### 如果失败，下一步怎么处理

- 不要进入 Step 4。
- 只重传失败或缺失的文件，不要改走新的下载链路。

---

## Step 4：做 SHA256 校验

### 目标

- 证明远端文件内容和本地冻结资产完全一致。
- 把“文件存在”提升为“文件内容已验证”。

### 具体操作

在远端执行：

```bash
sha256sum \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00001-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00002-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00003-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00004-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model.safetensors.index.json \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/tokenizer.json \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/tokenizer_config.json \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/vocab.json \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_test_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py
```

然后把输出和 [`local_training_asset_manifest.md`](D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\local_training_asset_manifest.md) 中的 SHA256 逐项对比。

### 预期结果

- 所有关键文件的 SHA256 与 manifest 完全一致。

### 验收标准

- 只要有一个 hash 不一致，就算 Step 4 失败。
- 只有全部一致，才说明：
  - 模型分片没有损坏
  - tokenizer/config 没有被截断
  - 数据文件没有被改写
  - 远端训练脚本和本地冻结版本一致

### 常见失败点

- 远端文件大小看起来正常，但 SHA256 不一致。
- 权重分片只坏了一个文件，肉眼不容易发现。
- 传输时被中断后续传失败，但仍然留下了同名文件。

### 如果失败，下一步怎么处理

- 不要继续 Step 5。
- 只重传 hash 不一致的文件，再重复 Step 4。

---

## Step 5：重建 Python / conda 环境

### 目标

- 在远端建立和本地冻结版本一致的 Python 训练环境。
- 注意：`torch` 要选适配远端 Linux CUDA 驱动的版本，不是照抄 Windows `+cu128` 轮子。

### 具体操作

在远端执行：

```bash
python3 --version
conda --version
```

如果远端没有合适环境，示例流程如下：

```bash
conda create -n mathowl-sft python=3.9 -y
conda activate mathowl-sft
```

然后安装冻结版本：

```bash
python -m pip install "transformers==4.46.3" "accelerate==1.1.1" "peft==0.13.2" "bitsandbytes==0.48.2" "datasets==4.5.0"
```

`torch` 请按远端 Linux CUDA 版本选择可用 GPU build，再安装。

### 预期结果

- 远端有一个可用的 Python 3.9 环境。
- `transformers / accelerate / peft / bitsandbytes / datasets` 能安装到目标环境。

### 验收标准

- 远端能进入目标 conda 环境。
- 关键包版本能和冻结版本对齐。
- `torch` 是远端 GPU 可用构建，不是 CPU-only。

### 常见失败点

- 远端没有 `conda`。
- `torch` 装成 CPU 版本。
- `bitsandbytes` 装上了，但和远端 CUDA 不兼容。
- 因为直接照抄本地 Windows 环境而导致包冲突。

### 如果失败，下一步怎么处理

- 不要继续 Step 6。
- 先把远端 Python 环境真正建通，再往下做。

---

## Step 6：检查 CUDA / torch / bitsandbytes / package imports

### 目标

- 证明远端这台主机真的看得到 A100。
- 证明训练依赖不是“装上了但不能用”。

### 具体操作

先看 GPU：

```bash
nvidia-smi
```

再在目标环境里执行：

```bash
python - <<'PY'
import torch, transformers, accelerate, peft, bitsandbytes, datasets
print("torch", torch.__version__)
print("torch_cuda", torch.version.cuda)
print("cuda_available", torch.cuda.is_available())
print("cuda_device_count", torch.cuda.device_count())
if torch.cuda.is_available():
    print("cuda_device_0", torch.cuda.get_device_name(0))
print("transformers", transformers.__version__)
print("accelerate", accelerate.__version__)
print("peft", peft.__version__)
print("bitsandbytes", bitsandbytes.__version__)
print("datasets", datasets.__version__)
PY
```

### 预期结果

- `nvidia-smi` 能看到 A100。
- Python 里 `torch.cuda.is_available()` 返回 `True`。
- 能正常导入：
  - `torch`
  - `transformers`
  - `accelerate`
  - `peft`
  - `bitsandbytes`
  - `datasets`

### 验收标准

- 至少能看到 1 张 `A100`。
- `cuda_available = True`
- `cuda_device_count >= 1`
- 关键包导入不报错。
- 版本与冻结目标基本一致：
  - `transformers = 4.46.3`
  - `accelerate = 1.1.1`
  - `peft = 0.13.2`
  - `bitsandbytes = 0.48.2`
  - `datasets = 4.5.0`

### 常见失败点

- `nvidia-smi` 看得到卡，但 Python 看不到 CUDA。
- `bitsandbytes` 导入失败。
- `torch` 装错 CUDA 版本。
- 主机上其实有两张 A100，但当前环境完全没连上 GPU runtime。

### 如果失败，下一步怎么处理

- 不要继续 Step 7。
- 先把 GPU 和包导入问题排掉，再回来重跑 Step 6。

---

## Step 7：检查磁盘空间与输出目录可写

### 目标

- 确认远端有足够空间写 checkpoint / logs / adapter。
- 确认输出目录和日志目录真的可写。

### 具体操作

```bash
df -h
mkdir -p <REMOTE_ROOT>/projects/MathOwl/outputs
mkdir -p <REMOTE_ROOT>/projects/MathOwl/logs
touch <REMOTE_ROOT>/projects/MathOwl/logs/preflight_write_test.txt
test -w <REMOTE_ROOT>/projects/MathOwl/outputs
test -w <REMOTE_ROOT>/projects/MathOwl/logs
test ! -e <REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1
```

### 预期结果

- 远端剩余空间足够。
- `logs/` 和 `outputs/` 可写。
- 正式首发输出目录还不存在旧产物。

### 验收标准

- 实用角度建议剩余空间至少 `80 GB`。
- `preflight_write_test.txt` 可以成功创建。
- `sft_qwen25_7b_qlora_a10080_run1` 不能已经带着旧训练产物存在。

### 常见失败点

- 空间不够。
- `outputs/` 不可写。
- 正式输出目录已经有旧 run，后面会触发误覆盖保护。

### 如果失败，下一步怎么处理

- 不要继续 Step 8。
- 先清理或换目录，但不要绕过 output-dir protection。

---

## Step 8：核对 single-A100 首发命令

### 目标

- 确认当前冻结的首发命令在远端路径语义上是成立的。
- 但这一步仍然不真正启动训练。

### 具体操作

先确认正式首发命令模板如下：

```bash
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export CUDA_VISIBLE_DEVICES=0

python <REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py \
  --model-path <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct \
  --train-file <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl \
  --dev-file <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl \
  --output-dir <REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1 \
  --max-length 256 \
  --batch-size 8 \
  --grad-accumulation 16 \
  --use-qlora \
  --smoke-samples 0 \
  --num-train-epochs 3.0 \
  --max-steps -1 \
  --learning-rate 2e-4 \
  --weight-decay 0.0 \
  --warmup-ratio 0.03 \
  --logging-steps 10 \
  --eval-steps 50 \
  --save-steps 50 \
  --gradient-checkpointing \
  --bf16
```

然后做“只校验 parser，不启动训练”的验证：

```bash
python - <<'PY'
import importlib.util
import sys
from pathlib import Path

module_path = Path("<REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py")
spec = importlib.util.spec_from_file_location("mathowl_train_sft", module_path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

args = module.build_parser().parse_args([
    "--model-path", "<REMOTE_ROOT>/models/Qwen2.5-7B-Instruct",
    "--train-file", "<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl",
    "--dev-file", "<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl",
    "--output-dir", "<REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1",
    "--max-length", "256",
    "--batch-size", "8",
    "--grad-accumulation", "16",
    "--use-qlora",
    "--smoke-samples", "0",
    "--num-train-epochs", "3.0",
    "--max-steps", "-1",
    "--learning-rate", "2e-4",
    "--weight-decay", "0.0",
    "--warmup-ratio", "0.03",
    "--logging-steps", "10",
    "--eval-steps", "50",
    "--save-steps", "50",
    "--gradient-checkpointing",
    "--bf16",
])
print("launch_parser_ok")
print(args.output_dir)
PY
```

### 预期结果

- 输出 `launch_parser_ok`
- 说明：
  - CLI 参数集合和当前脚本一致
  - 远端路径写法与当前模板一致
  - 首发仍固定为 `CUDA_VISIBLE_DEVICES=0`

### 验收标准

- `launch_parser_ok` 出现。
- 当前模板没有出现：
  - `torchrun --nproc_per_node 2`
  - distributed dual-GPU `QLoRA`

### 常见失败点

- 路径写法不对。
- 远端脚本版本和本地冻结版本不一致。
- 误把首发命令改成双卡 distributed 版本。

### 如果失败，下一步怎么处理

- 不要继续 Step 9。
- 先修正远端脚本/路径/命令模板，再重验 Step 8。

---

## Step 9：核对 `--resume-from-checkpoint` 模板

### 目标

- 证明 resume 模板在当前远端脚本里是被显式支持的。
- 同时证明 output-dir protection 逻辑在远端脚本版本里仍然成立。
- 这一步也不真正启动训练。

### 具体操作

先确认当前冻结的 resume 命令模板如下：

```bash
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export CUDA_VISIBLE_DEVICES=0

python <REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py \
  --model-path <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct \
  --train-file <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl \
  --dev-file <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl \
  --output-dir <REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1 \
  --resume-from-checkpoint <REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1/checkpoint-200 \
  --max-length 256 \
  --batch-size 8 \
  --grad-accumulation 16 \
  --use-qlora \
  --smoke-samples 0 \
  --num-train-epochs 3.0 \
  --max-steps -1 \
  --learning-rate 2e-4 \
  --weight-decay 0.0 \
  --warmup-ratio 0.03 \
  --logging-steps 10 \
  --eval-steps 50 \
  --save-steps 50 \
  --gradient-checkpointing \
  --bf16
```

然后用一个临时 probe 目录验证远端脚本的 resume guard，不碰正式输出目录：

```bash
mkdir -p <REMOTE_ROOT>/projects/MathOwl/outputs/preflight_resume_probe/checkpoint-200
printf "{}" > <REMOTE_ROOT>/projects/MathOwl/outputs/preflight_resume_probe/checkpoint-200/trainer_state.json
```

再执行：

```bash
python - <<'PY'
import importlib.util
import sys
from pathlib import Path

module_path = Path("<REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py")
spec = importlib.util.spec_from_file_location("mathowl_train_sft", module_path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)

output_dir = Path("<REMOTE_ROOT>/projects/MathOwl/outputs/preflight_resume_probe")
resume_dir = output_dir / "checkpoint-200"
module.prepare_output_dir(output_dir, resume_dir)
print("resume_guard_ok")
PY
```

验证完后清理 probe：

```bash
rm -rf <REMOTE_ROOT>/projects/MathOwl/outputs/preflight_resume_probe
```

### 预期结果

- 输出 `resume_guard_ok`
- 说明：
  - 远端脚本确实支持 `--resume-from-checkpoint`
  - resume checkpoint 必须位于对应 `--output-dir` 下
  - resume 保护逻辑和本地冻结版本一致

### 验收标准

- `resume_guard_ok` 出现。
- 没有改动正式输出目录。
- 远端脚本没有退化回“默认覆盖输出目录”的旧状态。

### 常见失败点

- 远端脚本版本旧，没有 resume 参数。
- probe checkpoint 缺少 `trainer_state.json`。
- 错把真实正式输出目录拿来做 resume 探针。

### 如果失败，下一步怎么处理

- 不要进入 Step 10 的“通过”结论。
- 先同步正确脚本，再重做 Step 9。

---

## Step 10：给出 “preflight 通过 / 未通过” 的最终判定

### 目标

- 用一个清晰结论判断：
  - 当前是否已经进入“可以安全启动正式 `SFT`”的状态
  - 或者必须继续停下

### 具体操作

逐项回看 Step 1 到 Step 9 的结果，只按事实给出结论。

### 预期结果

你最终只能得出两种结论之一：

1. `Preflight Passed`
2. `Preflight Failed`

### 验收标准

只有以下条件全部满足，才能判为 `Preflight Passed`：

- 远端 SSH 登录入口已确认。
- 远端工作目录已创建。
- 模型 / 数据 / 脚本 / 关键文档已复制完成。
- SHA256 与 [`local_training_asset_manifest.md`](D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\local_training_asset_manifest.md) 全部一致。
- CUDA 可见且至少有 1 张 A100。
- `torch / transformers / accelerate / peft / bitsandbytes / datasets` 可导入。
- 磁盘空间足够。
- `logs/` 和 `outputs/` 可写。
- 正式输出目录不存在旧 run。
- single-A100 首发命令的 parser 校验通过。
- resume 模板校验通过。

### 常见失败点

- 只做了“能登录”，没做 checksum。
- 只看到了 GPU，没验证包导入。
- 命令模板看起来对，但远端脚本版本不是冻结版本。
- 输出目录已经脏了，仍然想继续。

### 如果失败，下一步怎么处理

- 明确记为 `Preflight Failed`。
- 不启动正式 `SFT`。
- 先修复最前面的失败点，再从对应步骤重新开始。

## 4. 每一步应该得到什么结果

| 步骤 | 应该得到什么结果 | 这个结果说明什么 |
| --- | --- | --- |
| Step 1 | 能登录远端，并明确 `SSH_USER / SSH_HOST / SSH_PORT / KEY_PATH / REMOTE_ROOT` | 主机不是“概念上到位”，而是“可操作地到位” |
| Step 2 | 远端目录结构存在，无权限报错 | 后续模型、数据、日志、输出都有落点 |
| Step 3 | 远端能看到模型分片、tokenizer、JSONL、训练脚本 | 训练资产真正落到了远端 |
| Step 4 | 所有关键文件 SHA256 对齐 manifest | 远端资产和本地冻结资产内容一致，不只是“同名文件存在” |
| Step 5 | 远端有可用 Python/conda 环境，关键包能安装 | 训练环境不是空壳 |
| Step 6 | `nvidia-smi` 能看到 A100，Python 能导入全部关键包，`cuda_available=True` | 训练 runtime 具备最低可运行条件 |
| Step 7 | 远端空间足够，目录可写，正式输出目录干净 | 不会因为磁盘/权限/旧 run 残留在启动时翻车 |
| Step 8 | `launch_parser_ok` | 当前 single-A100 首发命令口径和远端脚本一致 |
| Step 9 | `resume_guard_ok` | resume 模板与 output-dir protection 在远端也成立 |
| Step 10 | 明确的 `Passed` 或 `Failed` 结论 | 训练能不能启动，不再靠感觉判断 |

### 什么情况下仍然不能启动正式 `SFT`

- 只要 Step 1 到 Step 9 里有一项失败，就不能启动。
- 即使命令 parser 通过了，只要 checksum 没过，也不能启动。
- 即使 GPU 可见，只要 `bitsandbytes` 或 `peft` 导入失败，也不能启动。
- 即使所有环境都对，只要正式输出目录已经脏了，也不能启动。
- 即使所有 preflight 都通过，这份文档也不等于“训练已经成功启动”，它只说明：
  - 现在进入了“可以安全启动正式 `SFT`”的状态
  - 是否真正发车，还要在下一步显式执行

## 5. 最终决策表

### 只有全部满足时，才允许进入正式 `SFT`

| 条件 | 必须满足 |
| --- | --- |
| SSH 入口完整 | 是 |
| 远端根目录明确 | 是 |
| 模型/数据/脚本已复制 | 是 |
| SHA256 全部对齐 manifest | 是 |
| CUDA 可见 | 是 |
| 关键包导入通过 | 是 |
| 磁盘空间足够 | 是 |
| `logs/outputs` 可写 | 是 |
| 正式输出目录干净 | 是 |
| single-A100 首发命令校验通过 | 是 |
| `--resume-from-checkpoint` 模板校验通过 | 是 |

### 只要有一个不满足，就必须停下

| 失败条件 | 处理原则 |
| --- | --- |
| 连接不上远端 | 停下，先拿登录信息 |
| 远端目录建不起来 | 停下，先修权限/路径 |
| 资产拷贝不完整 | 停下，先补拷贝 |
| SHA256 不一致 | 停下，先重传损坏文件 |
| CUDA 不可见 | 停下，先修 GPU runtime |
| 包导入失败 | 停下，先修环境 |
| 磁盘空间不足 | 停下，先扩容或换盘 |
| 输出目录不可写 | 停下，先修权限 |
| 正式输出目录已有旧产物 | 停下，先清理策略 |
| single-A100 命令模板不成立 | 停下，先修路径/脚本版本 |
| resume 模板不成立 | 停下，先修远端脚本版本 |

### 当前最可能的 blocker

按当前项目状态，最可能的 blocker 不是算法问题，而是以下几类：

1. SSH 登录信息不完整。
2. 远端路径与本地 runbook 占位符不一致。
3. `torch / bitsandbytes / CUDA` 版本不兼容。
4. 模型拷贝耗时长，中途断开导致某个 shard hash 不一致。
5. 远端正式输出目录已经有旧 run 残留。

## 6. 经验文档要求

### 哪些步骤最容易浪费租机时间

- Step 1：
  - 主机明明“到位了”，但 SSH 入口没拿全。
- Step 4：
  - 复制完不做 checksum，后面训练阶段才发现某个 shard 坏了。
- Step 5 / Step 6：
  - `torch` 和 `bitsandbytes` 表面装上了，实际上 CUDA 不可用。
- Step 7：
  - 正式输出目录已有旧 run，但没在 preflight 阶段暴露出来。

### 哪些步骤必须在付费主机上做

- 远端 CUDA 可见性检查。
- 远端 Python 环境重建与 GPU 包导入检查。
- 远端磁盘空间与写权限检查。
- 远端路径语义下的 single-A100 / resume 命令模板校验。

### 哪些步骤应该尽量提前在本地想清楚

- 训练路线到底是 `QLoRA` 还是别的。
- 首发到底是 `single A100` 还是双卡 distributed。
- 远端要复制哪些文件，哪些文件必须做 hash 校验。
- 正式输出目录怎么命名，resume 怎么限制。
- 哪些错误是 actual blocker，哪些只是 launch debate。

## 7. 当前单一下一步

- 拿到真实主机的：
  - SSH 登录信息
  - 远端工作根目录
  - 密钥文件路径（如果需要）
- 然后从 Step 1 开始执行，不跳步，不提前启动正式 `SFT`
