#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Cross-file deduplication for NPZ/NPY datasets.

Default behavior:
- Input: 4 deduped_temp*.npz files
- Dedup key: hash(inBinary[..., i] > 0)
- Output mode: per_file (write 4 new files after global cross-file dedup)
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import gc
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np


# -----------------------------------------------------------------------------
# Config
# -----------------------------------------------------------------------------

INPUT_FILES = [
    r"E:\data\deduplicate\deduped_temp1_materials_abs&corot.npz",
    r"E:\data\deduplicate\deduped_temp2_materials_corot&abs.npz",
    r"E:\data\deduplicate\deduped_temp3_materials_abs&corot.npz",
    r"E:\data\deduplicate\deduped_temp4_materials_corot&abs.npz",
]

MATERIAL_KEY = "inBinary"
COPY_KEYS = [
    "disp_corot_x",
    "disp_abs_x",
    "disp_abs_y",
    "disp_corot_y",
    "disp_abs_z",
    "disp_corot_z",
    "inBinary",
]

OUTPUT_CONFIG = {
    # 'per_file' or 'merged' or 'merged_chunked'
    "mode": "merged_chunked",
    # used when mode == 'merged'
    "merged_output_path": r"E:\data\deduplicate\deduped_all_4files_cross_dedup.npz",
    # used when mode == 'merged_chunked'
    "merged_chunk_output_dir": r"E:\data\deduplicate\deduped_all_4files_cross_dedup_chunks",
    "merged_chunk_prefix": "deduped_all_4files_cross_dedup",
    "merged_chunk_samples": 120000,
    # used when mode == 'per_file'
    "per_file_output_dir": r"E:\data\deduplicate\cross_file_rededup",
    "per_file_suffix": "",
    "overwrite_existing": True,
    "write_report_json": True,
    "verify_outputs": False,
    "save_mapping": True,
    # Chunked save config (for per_file npz output)
    "save_chunk_size": 4096,
    "use_memmap_staging": True,
    "temp_dir": "",
    "cleanup_temp": True,
}

HASH_CONFIG = {
    "binarize_material": True,
    "keep_first": True,
}

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# -----------------------------------------------------------------------------
# Core utilities
# -----------------------------------------------------------------------------


def _normalize_mode(mode: str) -> str:
    m = str(mode).strip().lower()
    if m in {"per_file", "split"}:
        return "per_file"
    if m in {"merged_chunked", "merged_chunks", "chunked"}:
        return "merged_chunked"
    if m in {"merged", "single", "single_file"}:
        return "merged"
    raise ValueError(f"Unknown output mode: {mode}")


def _compute_material_hash(material_sample: np.ndarray) -> str:
    if HASH_CONFIG.get("binarize_material", True):
        data = (np.asarray(material_sample) > 0).astype(np.uint8, copy=False)
    else:
        data = np.asarray(material_sample, dtype=np.uint8)
    data = np.ascontiguousarray(data)
    h = hashlib.sha256()
    h.update(memoryview(data))
    return h.hexdigest()


def _load_materials_array(file_path: str) -> np.ndarray:
    p = Path(file_path)
    suffix = p.suffix.lower()
    if suffix == ".npy":
        return np.load(str(p), mmap_mode="r")
    if suffix == ".npz":
        with np.load(str(p), allow_pickle=False) as data:
            if MATERIAL_KEY not in data.files:
                raise KeyError(f"{p} missing MATERIAL_KEY='{MATERIAL_KEY}'. available={list(data.files)}")
            return np.asarray(data[MATERIAL_KEY])
    raise ValueError(f"Unsupported input suffix: {p.suffix}")


def _slice_last_axis(arr: np.ndarray, indices: np.ndarray) -> np.ndarray:
    if indices.size == 0:
        return np.empty(arr.shape[:-1] + (0,), dtype=arr.dtype)
    return arr[..., indices]


def _copy_last_axis_in_chunks(
    src: np.ndarray,
    dst: np.ndarray,
    src_indices: np.ndarray,
    chunk_size: int,
    dst_start: int = 0,
) -> None:
    n = int(src_indices.size)
    if n == 0:
        return
    if chunk_size <= 0:
        chunk_size = n
    write_pos = 0
    for start in range(0, n, chunk_size):
        idx = src_indices[start:start + chunk_size]
        width = int(idx.size)
        dst[..., dst_start + write_pos:dst_start + write_pos + width] = src[..., idx]
        write_pos += width


def _make_staging_dir(out_path: Path) -> Path:
    temp_dir_cfg = str(OUTPUT_CONFIG.get("temp_dir", "")).strip()
    if temp_dir_cfg:
        base = Path(temp_dir_cfg)
    else:
        base = out_path.parent
    run_tag = f"_{out_path.stem}_stage"
    staging_dir = base / run_tag
    staging_dir.mkdir(parents=True, exist_ok=True)
    return staging_dir


# -----------------------------------------------------------------------------
# Pass 1: global cross-file dedup index selection
# -----------------------------------------------------------------------------


def scan_pass_1_collect_keep_indices() -> Tuple[Dict[int, List[int]], Dict]:
    print("[pass1] scanning materials and collecting unique indices...")
    print("=" * 72)

    seen_hashes = set()
    keep_indices_per_file: Dict[int, List[int]] = defaultdict(list)

    stats = {
        "total_samples": 0,
        "unique_samples": 0,
        "duplicate_samples": 0,
        "files_processed": 0,
        "files_skipped": 0,
    }

    keep_first = bool(HASH_CONFIG.get("keep_first", True))
    if not keep_first:
        raise NotImplementedError("keep_first=False is not implemented in this script version")

    for file_idx, file_path in enumerate(INPUT_FILES):
        p = Path(file_path)
        if not p.exists():
            print(f"[SKIP] missing file: {p}")
            stats["files_skipped"] += 1
            continue

        materials = _load_materials_array(file_path)
        n_samples = int(materials.shape[-1])
        stats["total_samples"] += n_samples

        print(f"\n[file {file_idx+1}/{len(INPUT_FILES)}] {p.name}")
        print(f"  materials shape: {materials.shape}")
        print(f"  samples: {n_samples}")

        local_unique = 0
        for i in range(n_samples):
            key = _compute_material_hash(materials[..., i])
            if key in seen_hashes:
                stats["duplicate_samples"] += 1
            else:
                seen_hashes.add(key)
                keep_indices_per_file[file_idx].append(i)
                stats["unique_samples"] += 1
                local_unique += 1

            if (i + 1) % 10000 == 0 or i == n_samples - 1:
                print(f"    progress: {i+1}/{n_samples}, local_unique={local_unique}, local_dup={(i+1)-local_unique}")

        stats["files_processed"] += 1
        print(f"  kept in this file: {local_unique}/{n_samples} ({local_unique/max(1, n_samples):.2%})")

    print("\n" + "=" * 72)
    print("[pass1] summary")
    print(f"  files processed: {stats['files_processed']}")
    print(f"  files skipped:   {stats['files_skipped']}")
    print(f"  total samples:   {stats['total_samples']:,}")
    print(f"  unique samples:  {stats['unique_samples']:,}")
    print(f"  duplicates:      {stats['duplicate_samples']:,}")
    if stats["total_samples"] > 0:
        print(f"  unique ratio:    {stats['unique_samples']/stats['total_samples']:.2%}")

    return keep_indices_per_file, stats


# -----------------------------------------------------------------------------
# Save outputs
# -----------------------------------------------------------------------------


def _build_per_file_output_path(input_path: str) -> Path:
    src = Path(input_path)
    out_dir = Path(str(OUTPUT_CONFIG.get("per_file_output_dir", "")))
    suffix = str(OUTPUT_CONFIG.get("per_file_suffix", ""))
    if not out_dir:
        out_dir = src.parent / "cross_file_rededup"
    return out_dir / f"{src.stem}{suffix}{src.suffix}"


def save_outputs_per_file(keep_indices_per_file: Dict[int, List[int]]) -> Dict:
    out_dir = Path(str(OUTPUT_CONFIG.get("per_file_output_dir", "")))
    if not out_dir:
        out_dir = Path(INPUT_FILES[0]).parent / "cross_file_rededup"
    out_dir.mkdir(parents=True, exist_ok=True)

    overwrite = bool(OUTPUT_CONFIG.get("overwrite_existing", False))
    save_mapping = bool(OUTPUT_CONFIG.get("save_mapping", True))

    items = []
    print("\n[save] per_file mode")
    print("=" * 72)

    for file_idx, file_path in enumerate(INPUT_FILES):
        src = Path(file_path)
        if not src.exists():
            items.append({"file_idx": file_idx, "input_file": file_path, "status": "missing"})
            continue

        keep_idx = np.asarray(keep_indices_per_file.get(file_idx, []), dtype=np.int64)
        out_path = _build_per_file_output_path(file_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        if out_path.exists() and not overwrite:
            print(f"[SKIP] exists: {out_path}")
            items.append({"file_idx": file_idx, "input_file": file_path, "output_file": str(out_path), "status": "exists_skipped"})
            continue

        if src.suffix.lower() == ".npy":
            arr = np.load(str(src), mmap_mode="r")
            total_n = int(arr.shape[-1])
            if keep_idx.size and int(keep_idx.max()) >= total_n:
                raise IndexError(f"indices out of range for {src}: max={int(keep_idx.max())}, n={total_n}")
            out_arr = _slice_last_axis(arr, keep_idx)
            np.save(str(out_path), out_arr)
            kept_n = int(out_arr.shape[-1])
        else:
            chunk_size = int(OUTPUT_CONFIG.get("save_chunk_size", 4096))
            use_memmap_staging = bool(OUTPUT_CONFIG.get("use_memmap_staging", True))
            cleanup_temp = bool(OUTPUT_CONFIG.get("cleanup_temp", True))
            staging_dir: Path | None = None
            with np.load(str(src), allow_pickle=False) as data:
                keys_to_copy = [k for k in COPY_KEYS if k in data.files]
                if not keys_to_copy:
                    raise KeyError(f"No COPY_KEYS found in {src}. available={list(data.files)}")

                if MATERIAL_KEY in data.files:
                    total_n = int(np.asarray(data[MATERIAL_KEY]).shape[-1])
                else:
                    total_n = int(np.asarray(data[keys_to_copy[0]]).shape[-1])

                if keep_idx.size and int(keep_idx.max()) >= total_n:
                    raise IndexError(f"indices out of range for {src}: max={int(keep_idx.max())}, n={total_n}")

                payload = {}
                if use_memmap_staging:
                    staging_dir = _make_staging_dir(out_path)
                    for key in keys_to_copy:
                        src_arr = np.asarray(data[key])
                        dst_shape = src_arr.shape[:-1] + (int(keep_idx.size),)
                        stage_file = staging_dir / f"{key}.npy"
                        stage_arr = np.lib.format.open_memmap(
                            str(stage_file),
                            mode="w+",
                            dtype=src_arr.dtype,
                            shape=dst_shape,
                        )
                        _copy_last_axis_in_chunks(src_arr, stage_arr, keep_idx, chunk_size)
                        stage_arr.flush()
                        payload[key] = stage_arr
                        del src_arr
                else:
                    for key in keys_to_copy:
                        payload[key] = _slice_last_axis(np.asarray(data[key]), keep_idx)

                if save_mapping:
                    if keep_idx.size:
                        payload["source_mapping"] = np.column_stack([
                            np.full(keep_idx.shape[0], file_idx, dtype=np.int32),
                            keep_idx.astype(np.int32, copy=False),
                        ])
                    else:
                        payload["source_mapping"] = np.empty((0, 2), dtype=np.int32)

            np.savez_compressed(str(out_path), **payload)
            if use_memmap_staging:
                for v in payload.values():
                    if hasattr(v, "flush"):
                        try:
                            v.flush()
                        except Exception:
                            pass
                for k in list(payload.keys()):
                    if k != "source_mapping":
                        del payload[k]
                gc.collect()
                if staging_dir is not None and cleanup_temp and staging_dir.exists():
                    for f in staging_dir.glob("*.npy"):
                        try:
                            f.unlink()
                        except Exception:
                            pass
                    try:
                        staging_dir.rmdir()
                    except Exception:
                        pass
            kept_n = int(keep_idx.size)

        print(f"[OK] {src.name}: {total_n} -> {kept_n}")
        items.append({
            "file_idx": file_idx,
            "input_file": file_path,
            "output_file": str(out_path),
            "status": "written",
            "input_samples": int(total_n),
            "output_samples": int(kept_n),
            "removed_samples": int(total_n - kept_n),
            "removed_ratio": float((total_n - kept_n) / max(1, total_n)),
        })

    report = {
        "mode": "per_file",
        "material_key": MATERIAL_KEY,
        "copy_keys": COPY_KEYS,
        "items": items,
    }

    if bool(OUTPUT_CONFIG.get("write_report_json", True)):
        report_path = out_dir / "cross_file_dedup_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        report["report_path"] = str(report_path)
        print(f"[OK] report: {report_path}")

    return report


def save_outputs_merged(keep_indices_per_file: Dict[int, List[int]]) -> str:
    print("\n[save] merged mode")
    print("=" * 72)

    out_path = Path(str(OUTPUT_CONFIG.get("merged_output_path", "")))
    if not out_path:
        raise ValueError("OUTPUT_CONFIG['merged_output_path'] is empty")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    parts_by_key: Dict[str, List[np.ndarray]] = {k: [] for k in COPY_KEYS}

    for file_idx, file_path in enumerate(INPUT_FILES):
        src = Path(file_path)
        if not src.exists():
            continue
        keep_idx = np.asarray(keep_indices_per_file.get(file_idx, []), dtype=np.int64)
        if keep_idx.size == 0:
            continue

        with np.load(str(src), allow_pickle=False) as data:
            keys_to_copy = [k for k in COPY_KEYS if k in data.files]
            for key in keys_to_copy:
                parts_by_key[key].append(_slice_last_axis(np.asarray(data[key]), keep_idx))

    payload = {}
    for key, parts in parts_by_key.items():
        if not parts:
            continue
        payload[key] = np.concatenate(parts, axis=-1)
        print(f"  {key}: {payload[key].shape}")

    np.savez_compressed(str(out_path), **payload)
    print(f"[OK] merged output: {out_path}")
    return str(out_path)


def save_outputs_merged_chunked(keep_indices_per_file: Dict[int, List[int]]) -> Dict:
    print("\n[save] merged_chunked mode")
    print("=" * 72)

    out_dir = Path(str(OUTPUT_CONFIG.get("merged_chunk_output_dir", "")).strip())
    if not out_dir:
        out_dir = Path(OUTPUT_CONFIG["merged_output_path"]).with_suffix("")
        out_dir = Path(str(out_dir) + "_chunks")
    out_dir.mkdir(parents=True, exist_ok=True)

    chunk_samples = int(OUTPUT_CONFIG.get("merged_chunk_samples", 120000))
    if chunk_samples <= 0:
        raise ValueError("merged_chunk_samples must be > 0")

    copy_chunk_size = int(OUTPUT_CONFIG.get("save_chunk_size", 4096))
    save_mapping = bool(OUTPUT_CONFIG.get("save_mapping", True))
    cleanup_temp = bool(OUTPUT_CONFIG.get("cleanup_temp", True))

    total_kept = int(sum(len(v) for v in keep_indices_per_file.values()))
    if total_kept <= 0:
        raise ValueError("No kept samples to export")

    # Discover keys present in every existing input file, then limit to COPY_KEYS
    existing_paths = [Path(p) for p in INPUT_FILES if Path(p).exists()]
    if not existing_paths:
        raise ValueError("No existing input files")

    common_keys = None
    for p in existing_paths:
        with np.load(str(p), allow_pickle=False) as data:
            keys = set(data.files)
            common_keys = keys if common_keys is None else (common_keys & keys)
    keys_to_copy = [k for k in COPY_KEYS if k in (common_keys or set())]
    if not keys_to_copy:
        raise KeyError("No common COPY_KEYS across input files")

    print(f"  total_kept={total_kept:,}")
    print(f"  chunk_samples={chunk_samples:,}")
    print(f"  keys={keys_to_copy}")

    staging_dir = _make_staging_dir(out_dir / f"{OUTPUT_CONFIG.get('merged_chunk_prefix', 'merged')}_stage.npz")
    mmap_arrays: Dict[str, np.ndarray] = {}
    source_mapping = None

    try:
        # Build memmap arrays for merged dedup dataset
        ref_shapes: Dict[str, Tuple[int, ...]] = {}
        ref_dtypes: Dict[str, np.dtype] = {}
        for key in keys_to_copy:
            for p in existing_paths:
                with np.load(str(p), allow_pickle=False) as data:
                    if key in data.files:
                        arr = np.asarray(data[key])
                        ref_shapes[key] = arr.shape[:-1] + (total_kept,)
                        ref_dtypes[key] = arr.dtype
                        break

        for key in keys_to_copy:
            mm_path = staging_dir / f"{key}.npy"
            mmap_arrays[key] = np.lib.format.open_memmap(
                str(mm_path),
                mode="w+",
                dtype=ref_dtypes[key],
                shape=ref_shapes[key],
            )

        if save_mapping:
            source_mapping = np.empty((total_kept, 2), dtype=np.int32)

        write_pos = 0
        for file_idx, file_path in enumerate(INPUT_FILES):
            src = Path(file_path)
            if not src.exists():
                continue

            keep_idx = np.asarray(keep_indices_per_file.get(file_idx, []), dtype=np.int64)
            n = int(keep_idx.size)
            if n == 0:
                continue

            with np.load(str(src), allow_pickle=False) as data:
                for key in keys_to_copy:
                    if key not in data.files:
                        raise KeyError(f"{src} missing key '{key}' during merged export")
                    src_arr = np.asarray(data[key])
                    _copy_last_axis_in_chunks(
                        src=src_arr,
                        dst=mmap_arrays[key],
                        src_indices=keep_idx,
                        chunk_size=copy_chunk_size,
                        dst_start=write_pos,
                    )
                    del src_arr

            if source_mapping is not None:
                source_mapping[write_pos:write_pos + n, 0] = file_idx
                source_mapping[write_pos:write_pos + n, 1] = keep_idx.astype(np.int32, copy=False)
            write_pos += n
            print(f"  merged fill: {src.name} -> write_pos={write_pos}/{total_kept}")

        if write_pos != total_kept:
            raise RuntimeError(f"Merged staging incomplete: {write_pos}/{total_kept}")

        for mm in mmap_arrays.values():
            mm.flush()

        # Export chunks
        prefix = str(OUTPUT_CONFIG.get("merged_chunk_prefix", "deduped_merged"))
        chunk_files: List[str] = []
        n_chunks = (total_kept + chunk_samples - 1) // chunk_samples

        for chunk_idx in range(n_chunks):
            s = chunk_idx * chunk_samples
            e = min(total_kept, (chunk_idx + 1) * chunk_samples)
            payload = {}
            for key, mm in mmap_arrays.items():
                payload[key] = np.asarray(mm[..., s:e])
            if source_mapping is not None:
                payload["source_mapping"] = np.asarray(source_mapping[s:e])

            out_path = out_dir / f"{prefix}_chunk{chunk_idx:03d}.npz"
            np.savez_compressed(str(out_path), **payload)
            chunk_files.append(str(out_path))
            print(f"  [OK] chunk {chunk_idx+1}/{n_chunks}: {out_path.name} ({e - s} samples)")

        report = {
            "mode": "merged_chunked",
            "output_dir": str(out_dir),
            "chunk_samples": chunk_samples,
            "total_samples": total_kept,
            "num_chunks": n_chunks,
            "chunk_files": chunk_files,
            "keys": keys_to_copy,
        }
        if bool(OUTPUT_CONFIG.get("write_report_json", True)):
            report_path = out_dir / "merged_chunked_report.json"
            with open(report_path, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
            report["report_path"] = str(report_path)
            print(f"[OK] report: {report_path}")

        return report
    finally:
        # release mmap references first
        for k in list(mmap_arrays.keys()):
            try:
                mmap_arrays[k].flush()
            except Exception:
                pass
            del mmap_arrays[k]
        gc.collect()

        if cleanup_temp and staging_dir.exists():
            for f in staging_dir.glob("*.npy"):
                try:
                    f.unlink()
                except Exception:
                    pass
            try:
                staging_dir.rmdir()
            except Exception:
                pass


# -----------------------------------------------------------------------------
# Optional verification
# -----------------------------------------------------------------------------


def verify_npz_uniqueness(npz_path: str) -> Dict:
    with np.load(str(npz_path), allow_pickle=False) as data:
        if MATERIAL_KEY not in data.files:
            raise KeyError(f"{npz_path} missing MATERIAL_KEY='{MATERIAL_KEY}'")
        mats = np.asarray(data[MATERIAL_KEY])

    n = int(mats.shape[-1])
    seen = set()
    dup = 0
    for i in range(n):
        h = _compute_material_hash(mats[..., i])
        if h in seen:
            dup += 1
        else:
            seen.add(h)
    result = {
        "path": str(npz_path),
        "samples": n,
        "duplicates_found": int(dup),
        "unique_ratio": float((n - dup) / max(1, n)),
    }
    print(f"[verify] {npz_path}: samples={n}, duplicates_found={dup}")
    return result


# -----------------------------------------------------------------------------
# Main
# -----------------------------------------------------------------------------


def main() -> None:
    print("Cross-file dedup for NPZ/NPY datasets")
    print("=" * 72)

    mode = _normalize_mode(str(OUTPUT_CONFIG.get("mode", "per_file")))
    start = time.time()

    existing = [f for f in INPUT_FILES if Path(f).exists()]
    if not existing:
        print("[ERROR] no input files found")
        return

    print(f"mode: {mode}")
    if mode == "per_file":
        print(
            "per_file save: chunk_size="
            f"{int(OUTPUT_CONFIG.get('save_chunk_size', 4096))}, "
            f"memmap_staging={bool(OUTPUT_CONFIG.get('use_memmap_staging', True))}"
        )
    elif mode == "merged_chunked":
        print(
            "merged_chunked save: chunk_samples="
            f"{int(OUTPUT_CONFIG.get('merged_chunk_samples', 120000))}, "
            f"copy_chunk_size={int(OUTPUT_CONFIG.get('save_chunk_size', 4096))}"
        )
    print(f"input files found: {len(existing)}/{len(INPUT_FILES)}")
    for f in existing:
        size_mb = Path(f).stat().st_size / 1024 / 1024
        print(f"  - {Path(f).name} ({size_mb:.1f} MB)")

    keep_indices_per_file, scan_stats = scan_pass_1_collect_keep_indices()
    if scan_stats["unique_samples"] <= 0:
        print("[ERROR] no unique samples found")
        return

    if mode == "per_file":
        report = save_outputs_per_file(keep_indices_per_file)

        if bool(OUTPUT_CONFIG.get("verify_outputs", False)):
            for item in report.get("items", []):
                if item.get("status") == "written" and str(item.get("output_file", "")).lower().endswith(".npz"):
                    verify_npz_uniqueness(str(item["output_file"]))
    elif mode == "merged_chunked":
        report = save_outputs_merged_chunked(keep_indices_per_file)
        if bool(OUTPUT_CONFIG.get("verify_outputs", False)):
            for chunk_file in report.get("chunk_files", []):
                if str(chunk_file).lower().endswith(".npz"):
                    verify_npz_uniqueness(str(chunk_file))
    else:
        merged_path = save_outputs_merged(keep_indices_per_file)
        if bool(OUTPUT_CONFIG.get("verify_outputs", False)) and merged_path.lower().endswith(".npz"):
            verify_npz_uniqueness(merged_path)

    elapsed = time.time() - start
    print("\n" + "=" * 72)
    print("Done")
    print(f"elapsed: {elapsed:.1f} s")
    print(f"total input samples: {scan_stats['total_samples']:,}")
    print(f"unique samples kept: {scan_stats['unique_samples']:,}")
    print(f"duplicates removed:  {scan_stats['duplicate_samples']:,}")
    print(f"keep ratio:          {scan_stats['unique_samples']/max(1, scan_stats['total_samples']):.2%}")


if __name__ == "__main__":
    main()
