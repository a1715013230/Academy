"""Build the minimal QuantOwl tool environment: calculator + table_ops."""

from __future__ import annotations

import argparse
from pathlib import Path

from tool_env_lib import (
    DEFAULT_MANIFEST_PATH,
    DEFAULT_REPORT_PATH,
    ToolEnvironment,
    build_demo_registry,
    build_manifest,
    run_smoke_tests,
    write_manifest,
    write_smoke_report,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build the minimal QuantOwl tool environment and run smoke tests."
    )
    parser.add_argument(
        "--manifest-path",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help="Where to write the tool environment manifest JSON.",
    )
    parser.add_argument(
        "--report-path",
        type=Path,
        default=DEFAULT_REPORT_PATH,
        help="Where to write the smoke-test markdown report.",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    registry = build_demo_registry()
    env = ToolEnvironment(registry=registry)
    smoke_tests = run_smoke_tests(env)
    manifest = build_manifest(smoke_tests=smoke_tests, registry=registry)

    write_manifest(manifest, args.manifest_path.resolve())
    write_smoke_report(smoke_tests, args.report_path.resolve())

    total = len(smoke_tests)
    passed = sum(1 for item in smoke_tests if item["passed"])
    print(f"Wrote manifest to {args.manifest_path.resolve()}")
    print(f"Wrote smoke-test report to {args.report_path.resolve()}")
    print(f"Smoke tests: {passed}/{total} passed")

    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
