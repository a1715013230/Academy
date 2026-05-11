---
name: 3d-lce-magnet-workflow
description: Use when working on D:\Academy\shcolar\3D_LCE_MAGNET, especially ML inverse design, Abaqus Stage 0/Stage 0b/D0/D1 workflows, Obsidian records, batch simulation scripts, dataset generation, Git cloud sync, or project status updates. Enforces project-specific recording, file classification, validation, and next-step discipline.
---

# 3D_LCE_MAGNET Workflow

Use this skill for 3D_LCE_MAGNET project work. The project-level `AGENTS.md` is the hard rule source; this skill is the execution workflow.

## Core State

- Project root: `D:\Academy\shcolar\3D_LCE_MAGNET`.
- Knowledge vault: `D:\Academy\shcolar\3D_LCE_MAGNET\3D_LCE_MAGNET_obsidian`.
- Main ML route: Abaqus high-fidelity data + forward surrogate + inverse design + Abaqus re-ranking.
- Production Abaqus setup: `6x4x4 C3D8H / voxel + left_clamped + NLGEOM=ON`.
- Review setup: `8x4x4 C3D8H / voxel`.
- Current status source: `3D_LCE_MAGNET_obsidian\11_ML逆向设计\00_总计划\当前状态与下一步.md`.

## Before Work

1. Identify task type: code, Abaqus run, data packing, ML training, prompt, Obsidian record, Git sync, or route decision.
2. Read the current status page before making route or stage decisions.
3. Place files by purpose:
   - Abaqus scripts: `thick_bar\scripts\`.
   - ML scripts: `thick_bar_ml\scripts\` or `thick_bar_ml\src\`.
   - Human-readable durable records: Obsidian.
   - Raw or generated data: `thick_bar\result\`, `thick_bar\data\`, `thick_bar_ml\data\`, or `thick_bar_ml\results\`.
4. Do not put raw simulation outputs or large generated arrays into Obsidian.

## Required Record After Work

After any meaningful task, update the matching record:

- Stage 0 work: `11_ML逆向设计\03_Stage0_姿态可控性验证\`.
- D0/D1 work: `11_ML逆向设计\04_D0_D1数据集与前向模型\`.
- Prompt work: `11_ML逆向设计\00_总计划\01_Prompts\`.
- Route decisions: `00_总计划\当前状态与下一步.md` and, when needed, `阶段决策门与验收标准.md`.
- File cleanup/migration: `11_ML逆向设计\99_整理记录\`.

Each record should include date, task, scripts/commands, inputs, outputs, key results, validation, failures, and next-step impact.

## Validation Rules

For code:

- Run syntax checks such as `python -m py_compile` for Python scripts.
- Run dry-run modes when available before real Abaqus execution.
- Record exact validation commands and results.

For Abaqus:

- Record workers, job_cpus, mesh, boundary condition, manifest, result directory, completion count, failure count, and failure signatures.
- Separate production failure from review failure.
- Never classify convergence failure as infrastructure failure unless logs support it.

For data:

- Validate shapes, finite values, material codes, label consistency, and missing cases.
- Keep heavy files out of Git and Obsidian.

For Git:

- Check staged files for `.npy`, `.npz`, `.zip`, `.odb`, `.cae`, `.inp`, `.sim`, and `__pycache__`.
- Use a clean branch based on `origin/main` when the local branch contains unrelated history.

## Final Response Checklist

State:

- What was changed.
- Where code and records were written.
- What validation ran.
- What was intentionally not changed or not committed.
- Current next step.

