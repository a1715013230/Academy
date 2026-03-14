from __future__ import annotations

import argparse

from huggingface_hub import snapshot_download


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download a Hugging Face snapshot to a local directory.")
    parser.add_argument("--repo-id", required=True, help="HF repo id, e.g. Qwen/Qwen2.5-7B-Instruct")
    parser.add_argument("--local-dir", required=True, help="Target local directory")
    parser.add_argument("--max-workers", type=int, default=1, help="Concurrent download workers")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    path = snapshot_download(
        repo_id=args.repo_id,
        local_dir=args.local_dir,
        resume_download=True,
        max_workers=args.max_workers,
    )
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
