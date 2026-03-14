#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Build chunked 16x16 inverse-design dataset from forward NPZ chunks.

Input:
- Forward training NPZ chunks after cross-file deduplication.

Output:
- Chunked 16x16 inverse dataset NPZ files.
- One manifest JSON for training/evaluation entrypoints.
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import numpy as np


try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


BUILD_CONFIG = {
    "input_npz_paths": [
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk000.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk001.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk002.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk003.npz",
        r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks\deduped_all_4files_cross_dedup_chunk004.npz",
    ],
    "output_dir": r"E:\data\inverse_design\lce_plate_15x15_16x16_tempall_abs&corot_chunks",
    "output_basename": "lce_plate_15x15_16x16_tempall_abs&corot",
    "manifest_name": "dataset_manifest.json",
    "output_mode": "chunked_npz",
    "chunk_samples": 120000,
    "source_height": 61,
    "source_width": 61,
    "target_height": 16,
    "target_width": 16,
    "max_samples": None,
    "copy_keys": [
        "inBinary",
        "disp_abs_x",
        "disp_abs_y",
        "disp_abs_z",
        "disp_corot_x",
        "disp_corot_y",
        "disp_corot_z",
    ],
}


def downsample_field(
    field: np.ndarray,
    source_h: int,
    source_w: int,
    target_h: int,
    target_w: int,
) -> np.ndarray:
    """Downsample a field using the same 61->16 rule used elsewhere."""
    h, w = field.shape[:2]
    if h == target_h and w == target_w:
        return field

    step_x = (source_h - 1) // (target_h - 1)
    step_y = (source_w - 1) // (target_w - 1)

    if field.ndim == 2:
        return field[::step_x, ::step_y]
    if field.ndim == 3:
        return field[::step_x, ::step_y, :]
    raise ValueError(f"Unsupported field ndim={field.ndim}")


def load_and_process_npz(npz_path: str, config: Dict) -> Dict[str, np.ndarray]:
    """Load one forward chunk and convert it to inverse-training layout."""
    path = Path(npz_path)
    print(f"\nLoading source: {path.name}")
    data = np.load(str(path), allow_pickle=True)
    print(f"  available keys: {list(data.keys())}")

    source_h = int(config["source_height"])
    source_w = int(config["source_width"])
    target_h = int(config["target_height"])
    target_w = int(config["target_width"])

    output: Dict[str, np.ndarray] = {}
    for key in config["copy_keys"]:
        if key not in data:
            print(f"  [skip] missing key: {key}")
            continue

        arr = np.asarray(data[key])
        if key == "inBinary":
            output[key] = arr.astype(np.float32, copy=False)
            print(f"  keep {key}: {arr.shape}")
            continue

        print(f"  process {key}: {arr.shape}", end="")
        if arr.ndim == 4:
            arr = np.squeeze(arr, axis=2) if arr.shape[2] == 1 else arr
        if arr.ndim != 3:
            raise ValueError(f"{key} expected 3D after squeeze, got shape={arr.shape}")

        h, w = arr.shape[:2]
        if (h, w) == (source_h, source_w):
            arr = downsample_field(arr, source_h, source_w, target_h, target_w)
            print(f" -> {arr.shape}")
        elif (h, w) == (target_h, target_w):
            print(" (already target size)")
        else:
            raise ValueError(
                f"{key} has unsupported shape {(h, w)}; expected "
                f"{(source_h, source_w)} or {(target_h, target_w)}"
            )

        output[key] = arr.astype(np.float32, copy=False)

    if "inBinary" not in output:
        raise ValueError(f"{path} missing inBinary")

    return output


def get_num_samples(dataset: Dict[str, np.ndarray]) -> int:
    return int(dataset["inBinary"].shape[-1])


def make_chunk_buffers(template: Dict[str, np.ndarray], chunk_size: int) -> Dict[str, np.ndarray]:
    buffers: Dict[str, np.ndarray] = {}
    for key, arr in template.items():
        buffers[key] = np.empty(arr.shape[:-1] + (chunk_size,), dtype=np.float32)
    return buffers


def save_chunk(
    buffers: Dict[str, np.ndarray],
    used: int,
    chunk_idx: int,
    output_dir: Path,
    output_basename: str,
) -> Path:
    chunk_path = output_dir / f"{output_basename}_chunk{chunk_idx:03d}.npz"
    payload = {key: value[..., :used] for key, value in buffers.items()}
    np.savez_compressed(str(chunk_path), **payload)
    print(f"  [OK] save chunk {chunk_idx:03d}: {chunk_path.name} ({used} samples)")
    return chunk_path


def save_dataset_chunked(input_paths: List[str], config: Dict) -> Path:
    """Read, downsample, and write chunked inverse data incrementally."""
    output_dir = Path(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    chunk_size = int(config["chunk_samples"])
    max_samples = config.get("max_samples")
    output_basename = str(config["output_basename"])

    chunk_files: List[str] = []
    fields: List[str] = []
    total_samples = 0
    chunk_idx = 0
    buffers = None
    fill = 0

    for input_path in input_paths:
        dataset = load_and_process_npz(input_path, config)
        if buffers is None:
            buffers = make_chunk_buffers(dataset, chunk_size)
            fields = list(dataset.keys())
        else:
            current_fields = list(dataset.keys())
            if current_fields != fields:
                raise ValueError(f"Field mismatch for {input_path}: {current_fields} != {fields}")

        n_samples = get_num_samples(dataset)
        start = 0
        while start < n_samples:
            if max_samples is not None and total_samples >= max_samples:
                break

            remaining_cap = chunk_size - fill
            remaining_src = n_samples - start
            remaining_global = remaining_src
            if max_samples is not None:
                remaining_global = min(remaining_global, max_samples - total_samples)

            take = min(remaining_cap, remaining_global)
            if take <= 0:
                break

            for key in fields:
                buffers[key][..., fill:fill + take] = dataset[key][..., start:start + take]

            fill += take
            start += take
            total_samples += take

            if fill == chunk_size:
                chunk_path = save_chunk(buffers, fill, chunk_idx, output_dir, output_basename)
                chunk_files.append(str(chunk_path))
                chunk_idx += 1
                fill = 0
                buffers = make_chunk_buffers(dataset, chunk_size)

        if max_samples is not None and total_samples >= max_samples:
            break

    if buffers is None:
        raise ValueError("No valid dataset was loaded.")

    if fill > 0:
        chunk_path = save_chunk(buffers, fill, chunk_idx, output_dir, output_basename)
        chunk_files.append(str(chunk_path))

    manifest = {
        "creation_time": datetime.now().isoformat(),
        "output_mode": "chunked_npz",
        "output_dir": str(output_dir),
        "output_basename": output_basename,
        "chunk_samples": chunk_size,
        "source_files": [str(p) for p in input_paths],
        "source_grid": [config["source_height"], config["source_width"]],
        "target_grid": [config["target_height"], config["target_width"]],
        "downsample_step": (config["source_height"] - 1) // (config["target_height"] - 1),
        "fields": fields,
        "num_samples_total": total_samples,
        "chunk_files": chunk_files,
    }

    manifest_path = output_dir / str(config["manifest_name"])
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    print("\nBuild completed")
    print(f"  output dir: {output_dir}")
    print(f"  chunk count: {len(chunk_files)}")
    print(f"  total samples: {total_samples}")
    print(f"  manifest: {manifest_path}")
    return manifest_path


def main():
    print("=" * 72)
    print("Build 16x16 inverse dataset")
    print("=" * 72)
    print(f"  input files: {len(BUILD_CONFIG['input_npz_paths'])}")
    print(f"  output mode: {BUILD_CONFIG['output_mode']}")
    print(f"  chunk_samples: {BUILD_CONFIG['chunk_samples']}")
    print(f"  target grid: {BUILD_CONFIG['target_height']}x{BUILD_CONFIG['target_width']}")

    manifest_path = save_dataset_chunked(BUILD_CONFIG["input_npz_paths"], BUILD_CONFIG)

    print("\nNext step")
    print("  1. Use the manifest path as the inverse train/eval data_path")
    print(f"     {manifest_path}")
    print("  2. Training example")
    print("     python train_ensemble_batch_16x16.py --num_models 5 --start_seed 42")
    print("=" * 72)


if __name__ == "__main__":
    main()
