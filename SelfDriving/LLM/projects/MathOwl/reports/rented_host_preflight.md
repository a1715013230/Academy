# Rented Host Preflight Pack

## Status

- Current date: `2026-03-14`
- Remote `2xA100 80GB` host status:
  - not yet provisioned
- Therefore:
  - this document is a frozen preflight pack and migration checklist
  - it is not a record of a completed remote run yet

## Goal

Once the rented host is available, use this document to complete three things before any formal `SFT`:

1. recreate the verified training environment
2. move the validated local training assets onto the host
3. verify that the frozen first-launch and resume commands are host-compatible

## Frozen local baseline

### Verified local environment

- Local env path:
  - `D:\program\miniconda3\envs\DL`
- Python:
  - `3.9.25`
- Packages:
  - `torch = 2.8.0+cu128`
  - `transformers = 4.46.3`
  - `accelerate = 1.1.1`
  - `peft = 0.13.2`
  - `bitsandbytes = 0.48.2`
  - `datasets = 4.5.0`
- Local CUDA baseline:
  - GPU = `NVIDIA GeForce RTX 5070`
  - VRAM = `12227 MiB`
  - driver = `591.74`

### Verified local training assets

- model dir:
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct`
  - size = `14.196 GB`
- train file:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl`
  - size = `0.148 GB`
  - rows = `13568`
- dev file:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl`
  - size = `0.014 GB`
  - rows = `1399`
- test file:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_test_full_build.jsonl`
  - size = `0.017 GB`
  - rows = `1761`
- training script:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py`
- total migration payload for model + data + script:
  - `14.374 GB`

## Recommended migration strategy

### What to move

- Copy the verified local model directory to the rented host.
- Copy the verified `train/dev/test` JSONL files to the rented host.
- Copy or sync the latest project code that includes:
  - `scripts/05_train_sft.py`
  - `reports/sft_launch_spec.md`
  - `reports/local_training_asset_manifest.md`
  - this preflight document

### What not to do

- do not redownload the model on the rented host by default
- do not reopen proxy / mirror / HF troubleshooting
- do not attempt dual-GPU distributed `QLoRA`
- do not copy the full Windows conda environment to a likely Linux rented host

## Remote path mapping template

Replace `<REMOTE_ROOT>` with the actual rented-host workspace root once the host exists.

- remote root:
  - `<REMOTE_ROOT>`
- remote model dir:
  - `<REMOTE_ROOT>/models/Qwen2.5-7B-Instruct`
- remote project root:
  - `<REMOTE_ROOT>/projects/MathOwl`
- remote data dir:
  - `<REMOTE_ROOT>/projects/MathOwl/data/processed/sft`
- remote output root:
  - `<REMOTE_ROOT>/projects/MathOwl/outputs`
- remote first-launch output dir:
  - `<REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1`

## Remote migration command templates

### Copy verified model

```powershell
scp -r "D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct" <USER@HOST>:<REMOTE_ROOT>/models/
```

### Copy verified train/dev/test data

```powershell
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_train_full_build.jsonl" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_dev_full_build.jsonl" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\data\processed\sft\sft_test_full_build.jsonl" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/data/processed/sft/
```

### Copy training script and launch spec

```powershell
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\scripts\05_train_sft.py" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/scripts/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\sft_launch_spec.md" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
scp "D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\local_training_asset_manifest.md" <USER@HOST>:<REMOTE_ROOT>/projects/MathOwl/reports/
```

### Verify copied assets against the frozen local manifest

Use `reports/local_training_asset_manifest.md` as the source of truth.

```bash
sha256sum \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00001-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00002-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00003-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model-00004-of-00004.safetensors \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/model.safetensors.index.json \
  <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/tokenizer.json \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_test_full_build.jsonl \
  <REMOTE_ROOT>/projects/MathOwl/scripts/05_train_sft.py
```

## Remote environment bootstrap checklist

### 1. Python / conda

```bash
python3 --version
conda --version
```

Expected:

- Python is available
- conda is available

### 2. CUDA visibility

```bash
nvidia-smi
python - <<'PY'
import torch
print("torch", torch.__version__)
print("torch_cuda", torch.version.cuda)
print("cuda_available", torch.cuda.is_available())
print("cuda_device_count", torch.cuda.device_count())
if torch.cuda.is_available():
    print("cuda_device_0", torch.cuda.get_device_name(0))
PY
```

Expected:

- host sees A100 GPUs
- the first formal launch still uses only `CUDA_VISIBLE_DEVICES=0`

### 3. Disk space

```bash
df -h
```

Expected:

- enough free space for:
  - model dir `14.196 GB`
  - data and script `~0.178 GB`
  - outputs, checkpoints, logs, plus safety margin
- recommended practical free space:
  - at least `80 GB`

### 4. Package imports

Install a Linux GPU build of `torch` compatible with the rented-host CUDA driver, then verify:

```bash
python - <<'PY'
import transformers, accelerate, peft, bitsandbytes, datasets, torch
print("torch", torch.__version__)
print("transformers", transformers.__version__)
print("accelerate", accelerate.__version__)
print("peft", peft.__version__)
print("bitsandbytes", bitsandbytes.__version__)
print("datasets", datasets.__version__)
PY
```

Target versions for the Python stack:

- `transformers = 4.46.3`
- `accelerate = 1.1.1`
- `peft = 0.13.2`
- `bitsandbytes = 0.48.2`
- `datasets = 4.5.0`

Note:

- `torch` should match the rented-host Linux CUDA stack
- do not force the Windows `+cu128` wheel assumption onto the rented host

### 5. Path existence and writeability

```bash
mkdir -p <REMOTE_ROOT>/models
mkdir -p <REMOTE_ROOT>/projects/MathOwl/data/processed/sft
mkdir -p <REMOTE_ROOT>/projects/MathOwl/outputs
mkdir -p <REMOTE_ROOT>/projects/MathOwl/logs

test -r <REMOTE_ROOT>/models/Qwen2.5-7B-Instruct/config.json
test -r <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl
test -r <REMOTE_ROOT>/projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl
test -w <REMOTE_ROOT>/projects/MathOwl/outputs
test -w <REMOTE_ROOT>/projects/MathOwl/logs
```

### 6. Output directory policy

Before the first formal launch:

```bash
test ! -e <REMOTE_ROOT>/projects/MathOwl/outputs/sft_qwen25_7b_qlora_a10080_run1
```

Expected:

- first-launch output dir does not already contain old run artifacts

## Frozen command validation

### First formal launch

- still pinned to `single A100`
- do not switch back to distributed dual-GPU `QLoRA`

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

### Resume template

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

## Execution checklist

### Already completed locally

- [x] verified local model directory
- [x] verified local train/dev/test assets
- [x] frozen launch spec
- [x] explicit resume entry
- [x] anti-overwrite output-dir protection
- [x] migration payload size estimated
- [x] local SHA256 asset manifest frozen

### Pending until host exists

- [ ] host allocated
- [ ] SSH login verified
- [ ] Linux `torch` build chosen to match host CUDA
- [ ] remote package imports verified
- [ ] remote model/data copied
- [ ] copied assets hash-verified against `local_training_asset_manifest.md`
- [ ] remote output root writable
- [ ] first-launch output dir confirmed clean
- [ ] launch and resume commands validated against real remote paths

## Single blocker

- The only blocker preventing a real rented-host preflight right now is:
  - the rented `2xA100 80GB` host has not been provisioned yet
