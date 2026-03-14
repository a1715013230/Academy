from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch
from datasets import Dataset
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    BitsAndBytesConfig,
    Trainer,
    TrainingArguments,
    set_seed,
)

try:
    from peft import LoraConfig, TaskType, get_peft_model, prepare_model_for_kbit_training
except ImportError:  # pragma: no cover - handled at runtime
    LoraConfig = None
    TaskType = None
    get_peft_model = None
    prepare_model_for_kbit_training = None


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TRAIN_FILE = PROJECT_ROOT / "data" / "processed" / "sft" / "sft_train_full_build.jsonl"
DEFAULT_DEV_FILE = PROJECT_ROOT / "data" / "processed" / "sft" / "sft_dev_full_build.jsonl"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs" / "sft_smoke"
TRAINER_STATE_NAME = "trainer_state.json"
TRAINING_ARTIFACT_FILES = {
    "all_results.json",
    "adapter_config.json",
    "adapter_model.safetensors",
    "eval_results.json",
    "pytorch_model.bin",
    "smoke_summary.json",
    "train_results.json",
    "training_args.bin",
    TRAINER_STATE_NAME,
}

MODEL_TYPE_TARGETS = {
    "gpt2": ["c_attn", "c_proj", "c_fc"],
    "gpt_neox": ["query_key_value", "dense", "dense_h_to_4h", "dense_4h_to_h"],
    "llama": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "mistral": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "mixtral": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "qwen2": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    "phi3": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_up_proj", "down_proj"],
    "gemma": ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
}


@dataclass
class JsonlDatasetStats:
    path: Path
    rows_read: int
    rows_kept: int
    rows_dropped: int


@dataclass
class CausalDataCollator:
    pad_token_id: int
    pad_to_multiple_of: int | None = None

    def __call__(self, features: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        max_len = max(len(feature["input_ids"]) for feature in features)
        if self.pad_to_multiple_of:
            max_len = int(math.ceil(max_len / self.pad_to_multiple_of) * self.pad_to_multiple_of)

        input_ids: list[list[int]] = []
        attention_mask: list[list[int]] = []
        labels: list[list[int]] = []

        for feature in features:
            pad_len = max_len - len(feature["input_ids"])
            input_ids.append(feature["input_ids"] + [self.pad_token_id] * pad_len)
            attention_mask.append(feature["attention_mask"] + [0] * pad_len)
            labels.append(feature["labels"] + [-100] * pad_len)

        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Train the QuantOwl SFT cold-start model.")
    parser.add_argument("--model-path", required=True, help="Local path or HF model id.")
    parser.add_argument("--train-file", type=Path, required=True, help="Train JSONL file.")
    parser.add_argument("--dev-file", type=Path, required=True, help="Dev JSONL file.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Output directory.")
    parser.add_argument(
        "--resume-from-checkpoint",
        type=Path,
        default=None,
        help="Resume training from a specific checkpoint directory inside --output-dir.",
    )
    parser.add_argument("--max-length", type=int, required=True, help="Max sequence length.")
    parser.add_argument("--batch-size", type=int, required=True, help="Per-device batch size.")
    parser.add_argument(
        "--grad-accumulation",
        type=int,
        required=True,
        help="Gradient accumulation steps.",
    )
    parser.add_argument("--use-lora", action="store_true", help="Enable LoRA adapters.")
    parser.add_argument("--use-qlora", action="store_true", help="Enable QLoRA (implies LoRA).")
    parser.add_argument(
        "--smoke-samples",
        type=int,
        default=0,
        help="Limit both train and dev to this many samples for a local smoke run.",
    )
    parser.add_argument("--num-train-epochs", type=float, default=1.0, help="Training epochs.")
    parser.add_argument("--max-steps", type=int, default=-1, help="Override optimizer steps if > 0.")
    parser.add_argument("--learning-rate", type=float, default=5e-4, help="Learning rate.")
    parser.add_argument("--weight-decay", type=float, default=0.0, help="Weight decay.")
    parser.add_argument("--warmup-ratio", type=float, default=0.03, help="Warmup ratio.")
    parser.add_argument("--logging-steps", type=int, default=1, help="Logging frequency.")
    parser.add_argument("--eval-steps", type=int, default=8, help="Eval frequency.")
    parser.add_argument("--save-steps", type=int, default=8, help="Checkpoint frequency.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument("--lora-r", type=int, default=16, help="LoRA rank.")
    parser.add_argument("--lora-alpha", type=int, default=32, help="LoRA alpha.")
    parser.add_argument("--lora-dropout", type=float, default=0.05, help="LoRA dropout.")
    parser.add_argument("--trust-remote-code", action="store_true", help="Allow remote code loading.")
    parser.add_argument("--gradient-checkpointing", action="store_true", help="Enable gradient checkpointing.")
    parser.add_argument("--fp16", action="store_true", help="Enable fp16 mixed precision.")
    parser.add_argument("--bf16", action="store_true", help="Enable bf16 mixed precision.")
    return parser


def ensure_file(path: Path) -> Path:
    if not path.exists():
        raise SystemExit(f"Required file not found: {path}")
    return path


def find_training_artifacts(output_dir: Path) -> list[str]:
    if not output_dir.exists():
        return []

    artifacts: list[str] = []
    checkpoint_dirs = sorted(path.name for path in output_dir.glob("checkpoint-*") if path.is_dir())
    artifacts.extend(checkpoint_dirs)
    for file_name in sorted(TRAINING_ARTIFACT_FILES):
        if (output_dir / file_name).exists():
            artifacts.append(file_name)
    return artifacts


def prepare_output_dir(output_dir: Path, resume_from_checkpoint: Path | None) -> Path | None:
    artifacts = find_training_artifacts(output_dir)
    checkpoint_path: Path | None = None

    if resume_from_checkpoint is not None:
        checkpoint_path = resume_from_checkpoint.expanduser()
        if not checkpoint_path.exists() or not checkpoint_path.is_dir():
            raise SystemExit(f"Resume checkpoint directory not found: {checkpoint_path}")
        if checkpoint_path.parent.resolve() != output_dir.resolve():
            raise SystemExit(
                "Refusing to resume from a checkpoint outside --output-dir. "
                "Keep the checkpoint and output directory aligned to avoid mixing runs."
            )
        if not (checkpoint_path / TRAINER_STATE_NAME).exists():
            raise SystemExit(
                f"Resume checkpoint is missing {TRAINER_STATE_NAME}: {checkpoint_path}"
            )
    elif artifacts:
        joined = ", ".join(artifacts[:6])
        if len(artifacts) > 6:
            joined = f"{joined}, ..."
        raise SystemExit(
            "Output directory already contains training artifacts. "
            f"Found: {joined}. "
            "Refusing to overwrite. Pass --resume-from-checkpoint <checkpoint_dir> or use a fresh --output-dir."
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    return checkpoint_path


def read_jsonl_rows(path: Path, limit: int) -> list[dict[str, Any]]:
    ensure_file(path)
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if limit > 0 and index >= limit:
                break
            rows.append(json.loads(line))
    return rows


def ensure_pad_token(tokenizer: Any) -> bool:
    if tokenizer.pad_token_id is not None:
        return False
    if tokenizer.eos_token is not None:
        tokenizer.pad_token = tokenizer.eos_token
        return False
    if tokenizer.unk_token is not None:
        tokenizer.pad_token = tokenizer.unk_token
        return False
    tokenizer.add_special_tokens({"pad_token": "<|pad|>"})
    return True


def format_example(row: dict[str, Any], tokenizer: Any, max_length: int) -> dict[str, list[int]] | None:
    prompt = str(row.get("prompt", "")).strip()
    response = str(row.get("response", "")).strip()
    if not prompt or not response:
        return None

    eos_text = tokenizer.eos_token or ""
    prompt_ids = tokenizer(
        prompt,
        add_special_tokens=False,
        return_attention_mask=False,
        verbose=False,
    )["input_ids"]
    response_ids = tokenizer(
        f"\n{response}{eos_text}",
        add_special_tokens=False,
        return_attention_mask=False,
        verbose=False,
    )["input_ids"]
    if not response_ids:
        return None

    if len(response_ids) >= max_length:
        response_ids = response_ids[-max_length:]
        prompt_ids = []
    else:
        keep_prompt = max_length - len(response_ids)
        prompt_ids = prompt_ids[-keep_prompt:]

    input_ids = prompt_ids + response_ids
    labels = ([-100] * len(prompt_ids)) + response_ids.copy()
    if not input_ids or all(label == -100 for label in labels):
        return None

    return {
        "input_ids": input_ids,
        "attention_mask": [1] * len(input_ids),
        "labels": labels,
    }


def build_dataset(path: Path, tokenizer: Any, max_length: int, limit: int) -> tuple[Dataset, JsonlDatasetStats]:
    raw_rows = read_jsonl_rows(path=path, limit=limit)
    processed: list[dict[str, list[int]]] = []
    dropped = 0
    for row in raw_rows:
        item = format_example(row=row, tokenizer=tokenizer, max_length=max_length)
        if item is None:
            dropped += 1
            continue
        processed.append(item)

    if not processed:
        raise SystemExit(f"No valid training rows were produced from {path}")

    stats = JsonlDatasetStats(
        path=path,
        rows_read=len(raw_rows),
        rows_kept=len(processed),
        rows_dropped=dropped,
    )
    return Dataset.from_list(processed), stats


def infer_lora_targets(model: Any) -> list[str]:
    model_type = getattr(model.config, "model_type", "")
    if model_type in MODEL_TYPE_TARGETS:
        return MODEL_TYPE_TARGETS[model_type]

    discovered: set[str] = set()
    preferred: set[str] = set()
    for name, module in model.named_modules():
        if module.__class__.__name__ not in {"Linear", "Linear4bit", "Linear8bitLt"}:
            continue
        suffix = name.split(".")[-1]
        if suffix == "lm_head":
            continue
        discovered.add(suffix)
        if any(
            key in suffix
            for key in (
                "q_proj",
                "k_proj",
                "v_proj",
                "o_proj",
                "gate_proj",
                "up_proj",
                "down_proj",
                "query_key_value",
                "c_attn",
                "c_proj",
                "c_fc",
                "dense",
            )
        ):
            preferred.add(suffix)
    targets = sorted(preferred or discovered)
    if not targets:
        raise SystemExit("Could not infer LoRA target modules from the model.")
    return targets


def load_model_and_tokenizer(args: argparse.Namespace) -> tuple[Any, Any]:
    tokenizer = AutoTokenizer.from_pretrained(
        args.model_path,
        trust_remote_code=args.trust_remote_code,
    )
    added_pad_token = ensure_pad_token(tokenizer)

    quantization_config = None
    model_kwargs: dict[str, Any] = {
        "trust_remote_code": args.trust_remote_code,
    }

    if args.use_qlora:
        try:
            import bitsandbytes  # noqa: F401
        except ImportError as exc:  # pragma: no cover - runtime-guarded
            raise SystemExit(
                "QLoRA was requested but `bitsandbytes` is not installed in the current env."
            ) from exc

        compute_dtype = torch.bfloat16 if args.bf16 else torch.float16
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=compute_dtype,
        )
        model_kwargs["device_map"] = "auto"
        model_kwargs["quantization_config"] = quantization_config

    model = AutoModelForCausalLM.from_pretrained(args.model_path, **model_kwargs)
    if added_pad_token:
        model.resize_token_embeddings(len(tokenizer))

    if args.gradient_checkpointing:
        model.gradient_checkpointing_enable()
    model.config.use_cache = False

    if args.use_lora or args.use_qlora:
        if not all((LoraConfig, TaskType, get_peft_model)):
            raise SystemExit("LoRA was requested but `peft` is not installed in the current env.")
        if args.use_qlora:
            if prepare_model_for_kbit_training is None:
                raise SystemExit("QLoRA requested, but `prepare_model_for_kbit_training` is unavailable.")
            model = prepare_model_for_kbit_training(model)

        target_modules = infer_lora_targets(model)
        lora_config = LoraConfig(
            task_type=TaskType.CAUSAL_LM,
            r=args.lora_r,
            lora_alpha=args.lora_alpha,
            lora_dropout=args.lora_dropout,
            bias="none",
            target_modules=target_modules,
            fan_in_fan_out=getattr(model.config, "model_type", "") == "gpt2",
        )
        model = get_peft_model(model, lora_config)
        model.print_trainable_parameters()

    return model, tokenizer


def extract_loss_trend(log_history: list[dict[str, Any]]) -> dict[str, Any]:
    losses = [entry["loss"] for entry in log_history if "loss" in entry]
    if not losses:
        return {
            "num_logged_losses": 0,
            "first_loss": None,
            "last_loss": None,
            "loss_trend": "unknown",
        }

    return {
        "num_logged_losses": len(losses),
        "first_loss": losses[0],
        "last_loss": losses[-1],
        "loss_trend": "down" if losses[-1] < losses[0] else "flat_or_up",
    }


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)


def stats_to_dict(stats: JsonlDatasetStats) -> dict[str, Any]:
    return {
        "path": str(stats.path),
        "rows_read": stats.rows_read,
        "rows_kept": stats.rows_kept,
        "rows_dropped": stats.rows_dropped,
    }


def main() -> int:
    args = build_parser().parse_args()
    set_seed(args.seed)

    if args.use_qlora:
        args.use_lora = True
    if args.fp16 and args.bf16:
        raise SystemExit("Choose only one mixed precision mode: --fp16 or --bf16.")

    train_file = ensure_file(args.train_file)
    dev_file = ensure_file(args.dev_file)
    output_dir = args.output_dir
    resume_checkpoint = prepare_output_dir(output_dir, args.resume_from_checkpoint)

    model, tokenizer = load_model_and_tokenizer(args)
    train_dataset, train_stats = build_dataset(
        path=train_file,
        tokenizer=tokenizer,
        max_length=args.max_length,
        limit=args.smoke_samples,
    )
    dev_dataset, dev_stats = build_dataset(
        path=dev_file,
        tokenizer=tokenizer,
        max_length=args.max_length,
        limit=args.smoke_samples,
    )

    collator = CausalDataCollator(
        pad_token_id=tokenizer.pad_token_id,
        pad_to_multiple_of=8 if torch.cuda.is_available() else None,
    )

    training_args = TrainingArguments(
        output_dir=str(output_dir),
        overwrite_output_dir=False,
        do_train=True,
        do_eval=True,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accumulation,
        num_train_epochs=args.num_train_epochs,
        max_steps=args.max_steps,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        warmup_ratio=args.warmup_ratio,
        lr_scheduler_type="cosine",
        logging_strategy="steps",
        logging_steps=args.logging_steps,
        eval_strategy="steps",
        eval_steps=args.eval_steps,
        save_strategy="steps",
        save_steps=args.save_steps,
        save_total_limit=2,
        dataloader_num_workers=0,
        remove_unused_columns=False,
        report_to=[],
        gradient_checkpointing=args.gradient_checkpointing,
        fp16=args.fp16,
        bf16=args.bf16,
        optim="paged_adamw_32bit" if args.use_qlora else "adamw_torch",
        seed=args.seed,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=dev_dataset,
        data_collator=collator,
    )

    train_result = trainer.train(
        resume_from_checkpoint=str(resume_checkpoint) if resume_checkpoint is not None else None
    )
    trainer.save_model()
    tokenizer.save_pretrained(output_dir)

    train_metrics = dict(train_result.metrics)
    eval_metrics = trainer.evaluate()
    trainer.save_metrics("train", train_metrics)
    trainer.save_metrics("eval", eval_metrics)
    trainer.save_state()

    checkpoint_dirs = sorted(path.name for path in output_dir.glob("checkpoint-*") if path.is_dir())
    loss_summary = extract_loss_trend(trainer.state.log_history)
    smoke_summary = {
        "model_path": args.model_path,
        "train_file": str(train_file),
        "dev_file": str(dev_file),
        "output_dir": str(output_dir),
        "resume_from_checkpoint": str(resume_checkpoint) if resume_checkpoint is not None else None,
        "max_length": args.max_length,
        "batch_size": args.batch_size,
        "grad_accumulation": args.grad_accumulation,
        "use_lora": bool(args.use_lora),
        "use_qlora": bool(args.use_qlora),
        "smoke_samples": args.smoke_samples,
        "train_dataset": stats_to_dict(train_stats),
        "dev_dataset": stats_to_dict(dev_stats),
        "train_metrics": train_metrics,
        "eval_metrics": eval_metrics,
        "loss_summary": loss_summary,
        "checkpoint_dirs": checkpoint_dirs,
        "trainer_state_path": str(output_dir / "trainer_state.json"),
    }
    write_json(output_dir / "smoke_summary.json", smoke_summary)

    print(f"Train rows kept: {train_stats.rows_kept}/{train_stats.rows_read}")
    print(f"Dev rows kept: {dev_stats.rows_kept}/{dev_stats.rows_read}")
    print(f"First logged loss: {loss_summary['first_loss']}")
    print(f"Last logged loss: {loss_summary['last_loss']}")
    print(f"Loss trend: {loss_summary['loss_trend']}")
    print(f"Checkpoints: {checkpoint_dirs}")
    print(f"Smoke summary: {output_dir / 'smoke_summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
