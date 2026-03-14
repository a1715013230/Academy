from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "data" / "raw"
DEFAULT_CACHE_ROOT = PROJECT_ROOT / ".cache" / "hf_datasets"


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    hf_id: str
    config_name: str | None
    fallback_sources: tuple[tuple[str, str | None], ...]
    use_streaming: bool
    preferred_splits: tuple[str, ...]
    output_dir: str
    role: str
    status: str = "ready"
    pending_reason: str | None = None
    enabled_by_default: bool = True
    source_mode: str = "hf_dataset"
    raw_repo_files: tuple[tuple[str, str], ...] = ()
    allow_fallback_split: bool = True
    max_auto_splits: int = 2


DATASET_SPECS: dict[str, DatasetSpec] = {
    "gsm8k": DatasetSpec(
        key="gsm8k",
        hf_id="openai/gsm8k",
        config_name="main",
        fallback_sources=(),
        use_streaming=False,
        preferred_splits=("train", "test"),
        output_dir="gsm8k",
        role="text-only baseline and sanity check",
        status="ready",
        enabled_by_default=True,
        source_mode="hf_dataset",
    ),
    "spreadsheetqa": DatasetSpec(
        key="spreadsheetqa",
        hf_id="TableQAKit/SpreadSheetQA",
        config_name=None,
        fallback_sources=(),
        use_streaming=False,
        preferred_splits=("train", "dev", "test"),
        output_dir="spreadsheetqa",
        role="active main-training candidate for non-multimodal table + arithmetic tool use",
        status="ready",
        enabled_by_default=True,
        source_mode="repo_files",
        raw_repo_files=(
            ("train", "train.json"),
            ("dev", "dev.json"),
            ("test", "test.json"),
        ),
    ),
    "tabmwp": DatasetSpec(
        key="tabmwp",
        hf_id="sionic-ai/tabmwp",
        config_name=None,
        fallback_sources=(
            ("Arietem/tabmwp", None),
            ("JiaerX/TabMWP", None),
        ),
        use_streaming=False,
        preferred_splits=("train", "test"),
        output_dir="tabmwp",
        role="pending main-training candidate; blocked by image-first source format",
        status="pending",
        pending_reason=(
            "Current reachable TabMWP sources are image-first and conflict with "
            "the frozen non-multimodal QuantOwl mainline."
        ),
        enabled_by_default=False,
        source_mode="hf_dataset",
    ),
    "wikitablequestions": DatasetSpec(
        key="wikitablequestions",
        hf_id="TableQAKit/WTQ",
        config_name=None,
        fallback_sources=(),
        use_streaming=False,
        preferred_splits=("train", "eval", "test"),
        output_dir="wikitablequestions",
        role="external generalization eval with schema shift",
        status="ready",
        enabled_by_default=False,
        source_mode="repo_files",
        raw_repo_files=(
            ("train", "train.json"),
            ("eval", "eval.json"),
            ("test", "test.json"),
        ),
        max_auto_splits=1,
    ),
    "tablebench": DatasetSpec(
        key="tablebench",
        hf_id="Multilingual-Multimodal-NLP/TableBench",
        config_name=None,
        fallback_sources=(),
        use_streaming=False,
        preferred_splits=("test", "validation", "dev"),
        output_dir="tablebench",
        role="complex OOD evaluation only",
        status="ready",
        enabled_by_default=False,
        source_mode="repo_files",
        raw_repo_files=(
            ("test", "TableBench.jsonl"),
        ),
        max_auto_splits=1,
    ),
}

DEFAULT_DATASET_KEYS = [key for key, spec in DATASET_SPECS.items() if spec.enabled_by_default]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Download raw QuantOwl datasets from Hugging Face and persist each "
            "selected split as JSONL."
        )
    )
    parser.add_argument(
        "--datasets",
        nargs="+",
        choices=tuple(DATASET_SPECS.keys()),
        default=DEFAULT_DATASET_KEYS,
        help="Dataset keys to download. Default: active baseline + active main-training candidate.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=DEFAULT_OUTPUT_ROOT,
        help="Root directory for raw JSONL outputs. Default: %(default)s",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing split files instead of skipping them.",
    )
    parser.add_argument(
        "--cache-root",
        type=Path,
        default=DEFAULT_CACHE_ROOT,
        help="Project-local Hugging Face cache root. Default: %(default)s",
    )
    parser.add_argument(
        "--list-sources",
        action="store_true",
        help="Print configured dataset sources and exit.",
    )
    return parser


def require_load_dataset():
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency `datasets`. Install it with "
            "`python -m pip install datasets` before running downloads."
        ) from exc
    return load_dataset


def list_sources() -> None:
    print("Configured QuantOwl dataset sources:")
    for spec in DATASET_SPECS.values():
        config_text = spec.config_name or "<default>"
        split_text = ", ".join(spec.preferred_splits)
        print(
            f"- {spec.key}: hf_id={spec.hf_id}, config={config_text}, "
            f"preferred_splits=[{split_text}], streaming={spec.use_streaming}, "
            f"output_dir={spec.output_dir}, role={spec.role}, "
            f"status={spec.status}, default_enabled={spec.enabled_by_default}, "
            f"source_mode={spec.source_mode}"
        )
        for fallback_id, fallback_config in spec.fallback_sources:
            fallback_config_text = fallback_config or "<default>"
            print(f"  fallback -> hf_id={fallback_id}, config={fallback_config_text}")
        if spec.pending_reason:
            print(f"  pending_reason -> {spec.pending_reason}")


def ensure_dataset_is_active(spec: DatasetSpec) -> None:
    if spec.status != "pending":
        return
    reason = spec.pending_reason or "No pending reason recorded."
    raise SystemExit(
        f"Dataset `{spec.key}` is marked pending and excluded from the current "
        f"QuantOwl training-data boundary.\nReason: {reason}"
    )


def require_hf_hub_download():
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        raise SystemExit(
            "Missing dependency `huggingface_hub`. Install it with "
            "`python -m pip install huggingface_hub` before downloading repo-file datasets."
        ) from exc
    return hf_hub_download


def dataset_num_rows(split_dataset) -> int:
    num_rows = getattr(split_dataset, "num_rows", None)
    if num_rows is not None:
        return int(num_rows)
    try:
        return int(len(split_dataset))
    except TypeError:
        return -1


def count_jsonl_rows(path: Path) -> int:
    with path.open("r", encoding="utf-8") as handle:
        return sum(1 for _ in handle)


def write_json_list_as_jsonl(rows: list, destination: Path) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_suffix(destination.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    row_count = 0
    with tmp_path.open("w", encoding="utf-8") as handle:
        for row_count, row in enumerate(rows, start=1):
            handle.write(json.dumps(row, ensure_ascii=False, default=str))
            handle.write("\n")

    tmp_path.replace(destination)
    return row_count


def write_jsonl(split_dataset, destination: Path) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = destination.with_suffix(destination.suffix + ".tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    row_count = 0
    with tmp_path.open("w", encoding="utf-8") as handle:
        for row_count, row in enumerate(split_dataset, start=1):
            handle.write(json.dumps(row, ensure_ascii=False, default=str))
            handle.write("\n")
            if row_count % 50000 == 0:
                print(f"  progress: wrote {row_count:_} rows -> {destination}")

    tmp_path.replace(destination)
    return row_count


def load_dataset_with_fallback(spec: DatasetSpec, load_dataset, cache_root: Path):
    candidate_sources = ((spec.hf_id, spec.config_name),) + spec.fallback_sources
    errors: list[str] = []
    dataset_cache_dir = cache_root / spec.output_dir
    dataset_cache_dir.mkdir(parents=True, exist_ok=True)

    for hf_id, config_name in candidate_sources:
        load_kwargs = {
            "cache_dir": str(dataset_cache_dir),
            "streaming": spec.use_streaming,
        }
        if config_name:
            load_kwargs["name"] = config_name
        try:
            dataset_dict = load_dataset(hf_id, **load_kwargs)
            return hf_id, config_name, dataset_dict
        except Exception as exc:
            config_text = config_name or "<default>"
            errors.append(f"{hf_id} [{config_text}] -> {exc}")

    joined_errors = "\n".join(errors)
    raise RuntimeError(f"Unable to load dataset for key `{spec.key}`.\n{joined_errors}")


def resolve_splits(spec: DatasetSpec, available_splits: tuple[str, ...]) -> tuple[str, ...]:
    selected: list[str] = []

    for split in spec.preferred_splits:
        if split in available_splits and split not in selected:
            selected.append(split)

    if selected:
        return tuple(selected)

    if spec.allow_fallback_split:
        fallback_order = ("test", "validation", "dev", "eval", "train")
        for split in fallback_order:
            if split in available_splits and split not in selected:
                selected.append(split)
            if len(selected) >= spec.max_auto_splits:
                break

    if not selected and available_splits:
        selected.append(available_splits[0])

    if not selected:
        raise RuntimeError(f"No usable splits resolved for dataset key `{spec.key}`.")

    return tuple(selected)


def download_dataset(
    spec: DatasetSpec,
    output_root: Path,
    cache_root: Path,
    overwrite: bool,
    load_dataset,
) -> dict:
    ensure_dataset_is_active(spec)
    if spec.source_mode == "repo_files":
        return download_repo_file_dataset(spec, output_root, cache_root, overwrite)
    resolved_hf_id, resolved_config_name, dataset_dict = load_dataset_with_fallback(
        spec,
        load_dataset,
        cache_root,
    )

    available_splits = tuple(dataset_dict.keys())
    selected_splits = resolve_splits(spec, available_splits)

    config_text = resolved_config_name or "<default>"
    print(f"\n==> {spec.key}: {resolved_hf_id} [{config_text}]")
    print(f"  selected splits: {', '.join(selected_splits)}")
    manifest_entry = {
        "key": spec.key,
        "requested_hf_id": spec.hf_id,
        "requested_config_name": spec.config_name,
        "resolved_hf_id": resolved_hf_id,
        "resolved_config_name": resolved_config_name,
        "use_streaming": spec.use_streaming,
        "role": spec.role,
        "status": spec.status,
        "pending_reason": spec.pending_reason,
        "available_splits": list(available_splits),
        "selected_splits": list(selected_splits),
        "files": [],
    }

    for split in selected_splits:
        split_dataset = dataset_dict[split]
        output_path = output_root / spec.output_dir / f"{split}.jsonl"
        row_count = dataset_num_rows(split_dataset)

        if output_path.exists() and not overwrite:
            status = "skipped_existing"
            if row_count < 0:
                row_count = count_jsonl_rows(output_path)
            print(f"  [{status}] {split}: {row_count:_} rows -> {output_path}")
        else:
            written_rows = write_jsonl(split_dataset, output_path)
            status = "written"
            row_count = written_rows
            print(f"  [{status}] {split}: {written_rows:_} rows -> {output_path}")

        manifest_entry["files"].append(
            {
                "split": split,
                "rows": row_count,
                "output_path": str(output_path),
                "status": status,
            }
        )

    return manifest_entry


def download_repo_file_dataset(
    spec: DatasetSpec,
    output_root: Path,
    cache_root: Path,
    overwrite: bool,
) -> dict:
    hf_hub_download = require_hf_hub_download()
    dataset_cache_dir = cache_root / spec.output_dir
    dataset_cache_dir.mkdir(parents=True, exist_ok=True)
    selected_splits = [split for split, _ in spec.raw_repo_files]

    print(f"\n==> {spec.key}: {spec.hf_id} [repo_files]")
    print(f"  selected splits: {', '.join(selected_splits)}")
    manifest_entry = {
        "key": spec.key,
        "requested_hf_id": spec.hf_id,
        "requested_config_name": spec.config_name,
        "resolved_hf_id": spec.hf_id,
        "resolved_config_name": spec.config_name,
        "use_streaming": spec.use_streaming,
        "role": spec.role,
        "status": spec.status,
        "pending_reason": spec.pending_reason,
        "available_splits": list(selected_splits),
        "selected_splits": list(selected_splits),
        "source_mode": spec.source_mode,
        "files": [],
    }

    for split, filename in spec.raw_repo_files:
        cached_path = Path(
            hf_hub_download(
                repo_id=spec.hf_id,
                repo_type="dataset",
                filename=filename,
                cache_dir=str(dataset_cache_dir),
            )
        )
        output_path = output_root / spec.output_dir / f"{split}.jsonl"

        if output_path.exists() and not overwrite:
            status = "skipped_existing"
            row_count = count_jsonl_rows(output_path)
            print(f"  [{status}] {split}: {row_count:_} rows -> {output_path}")
        else:
            if cached_path.suffix == ".jsonl":
                output_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(cached_path, output_path)
                row_count = count_jsonl_rows(output_path)
            elif cached_path.suffix == ".json":
                rows = json.load(cached_path.open("r", encoding="utf-8"))
                if not isinstance(rows, list):
                    raise RuntimeError(
                        f"Repo file dataset `{spec.key}` expected a top-level list in `{filename}`."
                    )
                row_count = write_json_list_as_jsonl(rows, output_path)
            else:
                raise RuntimeError(
                    f"Unsupported repo-file extension for dataset `{spec.key}`: {cached_path.suffix}"
                )
            status = "written"
            print(f"  [{status}] {split}: {row_count:_} rows -> {output_path}")

        manifest_entry["files"].append(
            {
                "split": split,
                "rows": row_count,
                "repo_filename": filename,
                "output_path": str(output_path),
                "status": status,
            }
        )

    return manifest_entry


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_sources:
        list_sources()
        return 0

    requested_specs = [DATASET_SPECS[key] for key in args.datasets]
    load_dataset = require_load_dataset() if any(spec.source_mode == "hf_dataset" for spec in requested_specs) else None
    output_root = args.output_root.resolve()
    cache_root = args.cache_root.resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    cache_root.mkdir(parents=True, exist_ok=True)

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "output_root": str(output_root),
        "cache_root": str(cache_root),
        "datasets": [],
    }

    for spec in requested_specs:
        manifest["datasets"].append(
            download_dataset(
                spec=spec,
                output_root=output_root,
                cache_root=cache_root,
                overwrite=args.overwrite,
                load_dataset=load_dataset,
            )
        )

    manifest_path = output_root / "download_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\nSaved manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
