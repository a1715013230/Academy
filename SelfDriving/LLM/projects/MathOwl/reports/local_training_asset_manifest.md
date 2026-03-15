# Local Training Asset Manifest

## Goal

- Freeze the exact local model, data, and script assets that have already been validated for formal `SFT`.
- Make later rented-host migration verifiable by checksum instead of by guesswork.
- Keep the current boundary explicit:
  - no new download
  - no new smoke rerun
  - no formal `SFT` start today

## Snapshot

- Snapshot date:
  - `2026-03-14`
- Local root:
  - `D:\Academy\SelfDriving\LLM`
- Frozen formal route:
  - `Qwen2.5-7B-Instruct`
  - `QLoRA`
  - first formal launch stays `single A100`
- Model directory residual marker check:
  - `.incomplete/.lock` count = `0`
- Total migration payload:
  - model + `train/dev/test` + `05_train_sft.py`
  - `14.374 GB`

## Verified model directory

- Model dir:
  - `D:\Academy\SelfDriving\LLM\models\Qwen2.5-7B-Instruct`
- Total size:
  - `15242808883` bytes
  - `14.196 GB`

## Verified data rows

- train:
  - `13568`
- dev:
  - `1399`
- test:
  - `1761`

## SHA256 manifest

| Role | Path | Bytes | SHA256 |
| --- | --- | ---: | --- |
| model_config | `models/Qwen2.5-7B-Instruct/config.json` | `663` | `7463bb0ea78315365e6c6b74de4e73bbcc8359dfb0c5a737584e077d42c0b03c` |
| model_generation_config | `models/Qwen2.5-7B-Instruct/generation_config.json` | `243` | `3a8f9087e486054c8a4a08dae2e5a3ba62e23da212b5b8c08bc42cb983c3459f` |
| tokenizer_merges | `models/Qwen2.5-7B-Instruct/merges.txt` | `1671839` | `599bab54075088774b1733fde865d5bd747cbcc7a547c5bc12610e874e26f5e3` |
| model_shard_1 | `models/Qwen2.5-7B-Instruct/model-00001-of-00004.safetensors` | `3945441440` | `a274ecd2e3d3cffe88d1d04679d8b7a78a5dd63ca9e3b8a3ad3e4acb710aadd2` |
| model_shard_2 | `models/Qwen2.5-7B-Instruct/model-00002-of-00004.safetensors` | `3864726352` | `2ed58a25ea17247fb1d2836d508518db9497dec6aeaeaa9b952466fa5afce48e` |
| model_shard_3 | `models/Qwen2.5-7B-Instruct/model-00003-of-00004.safetensors` | `3864726424` | `8efdec4c1bc12317ae1a38dc42b595ce777738a64deea3fcb8a0a91381bcdfd5` |
| model_shard_4 | `models/Qwen2.5-7B-Instruct/model-00004-of-00004.safetensors` | `3556377672` | `1a72d403cdf0c1ec3cb7f289f17b394a01e64394c2e9b3c0f94dbce3faf879bd` |
| model_index | `models/Qwen2.5-7B-Instruct/model.safetensors.index.json` | `27752` | `624bf7c47cd12468fdc16e38a47cf4f19e0415b859a223ba3c027eed2f0e1028` |
| tokenizer_json | `models/Qwen2.5-7B-Instruct/tokenizer.json` | `7031645` | `c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539` |
| tokenizer_config | `models/Qwen2.5-7B-Instruct/tokenizer_config.json` | `7305` | `5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583` |
| tokenizer_vocab | `models/Qwen2.5-7B-Instruct/vocab.json` | `2776833` | `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910` |
| sft_train | `projects/MathOwl/data/processed/sft/sft_train_full_build.jsonl` | `158470760` | `7d534667c271c3e81cfc43b4a928cc9e4aa6d02d6fc290ad9b55a8cf7687ab5a` |
| sft_dev | `projects/MathOwl/data/processed/sft/sft_dev_full_build.jsonl` | `14703809` | `3162f85db474e41aca255ac0ba63276d75e114712b5c5f4069965f49e7956ad5` |
| sft_test | `projects/MathOwl/data/processed/sft/sft_test_full_build.jsonl` | `17930115` | `d5ceae9b8caeae7fcb5d2f28031fcfac7cfa48c1c9ee95334c0764c1f0013db1` |
| train_script | `projects/MathOwl/scripts/05_train_sft.py` | `19531` | `026eb9e630c8d437b88496a9630d48673b85f7b5c4a5c900b3d8307a3bdc0558` |

## How to use this manifest later

1. Copy the local assets to the rented host without reopening download-chain debugging.
2. On the rented host, compute SHA256 for the copied shards, tokenizer files, JSONL files, and `05_train_sft.py`.
3. Compare the remote values against this document before the first formal `SFT`.
4. Only if the hashes match, continue to rented-host preflight and launch-command validation.

## Why this manifest exists

- File presence is weaker than file integrity.
- Size checks are weaker than hash checks.
- A rented host should not be the first place where missing shards or silently corrupted copies are discovered.

## Interview lessons

1. Migration readiness is not only about commands; it is also about asset integrity.
2. A good preflight pack separates:
   - environment reconstruction
   - asset transfer
   - asset verification
3. Once a local route has been proven, turning it into a checksum-backed asset contract reduces paid-node uncertainty.
