# Progress Log

## Session: 2026-03-03

### Phase 1: Scope & Inventory
- **Status:** in_progress
- **Started:** 2026-03-03
- Actions taken:
  - Read `planning-with-files` and `code-analyzer` skill rules.
  - Attempted session catchup; script path unavailable in current environment.
  - Created planning files: `task_plan.md`, `findings.md`, `progress.md`.
  - Confirmed audit scope is the whole `3D_LCE_plate` project.
  - Built first-pass full file inventory and extension distribution snapshot.
- Files created/modified:
  - `task_plan.md` (created)
  - `findings.md` (created)
  - `progress.md` (created)

### Phase 2: Usage & Dependency Analysis
- **Status:** complete
- Actions taken:
  - Mapped current active pipeline from `results/PIPELINE_DEMO_STATUS.md` and paper plans.
  - Compared script inventory against `function/plotting_scripts_index.md` mainline set.
  - Ran duplicate detection by filename and SHA256 content.
  - Checked references for legacy-name scripts and baseline backup files.
  - Ran pairwise diffs for `deal_channel_ensemble_1616` vs `dual_channel_ensemble` to evaluate merge feasibility.
- Files created/modified:
  - `findings.md` (updated)
  - `task_plan.md` (updated)

### Phase 3/4/5: Classification, Merge Plan, Delivery
- **Status:** complete
- Actions taken:
  - Produced risk-tier cleanup candidates (safe delete / archive-first / keep).
  - Identified exact duplicate file groups using SHA256.
  - Evaluated merge feasibility for major duplicated experiment directories.
  - Prepared delivery summary with actionable next steps.
- Files created/modified:
  - `findings.md` (updated)
  - `task_plan.md` (updated)
  - `progress.md` (updated)

## Test Results
| Test | Input | Expected | Actual | Status |
|------|-------|----------|--------|--------|
| Session catchup script | `python ...session-catchup.py` | Run catchup report | File not found | fallback applied |
| Inverse wandb scripts syntax | `python -m py_compile train_single_model_16x16.py train_ensemble_batch_16x16.py` | Both scripts compile | Passed | complete |

## Error Log
| Timestamp | Error | Attempt | Resolution |
|-----------|-------|---------|------------|
| 2026-03-03 | `session-catchup.py` not found | 1 | Manual planning-file initialization |

## Session: 2026-03-13

### Inverse Wandb Logging Fix
- **Status:** complete
- Actions taken:
  - Verified that `train_single_model_16x16.py` already logs epoch metrics to wandb.
  - Identified `train_ensemble_batch_16x16.py` as the real bottleneck: it created only one top-level run and did not pass wandb settings into child-model training.
  - Changed batch training to prepare ensemble wandb metadata first, run each child model in its own wandb run, then open a separate summary run after all members finish.
  - Extended single-model training to accept `wandb_group`, `wandb_tags`, `wandb_job_type`, `wandb_notes`, `wandb_reinit`, and `wandb_init_timeout`.
  - Added `wandb.define_metric('epoch')` and bound train/val metrics to `epoch` for cleaner curves.
- Files created/modified:
  - `inverse_design/experient/deal_channel_ensemble_1616/train_ensemble_batch_16x16.py`
  - `inverse_design/experient/deal_channel_ensemble_1616/train_single_model_16x16.py`
  - `tasks/todo.md`
  - `findings.md`
  - `progress.md`

## 5-Question Reboot Check
| Question | Answer |
|----------|--------|
| Where am I? | Phase 5 complete (delivery done) |
| Where am I going? | Optional execution: archive/delete + merge refactor |
| What's the goal? | Deliver detailed cleanup audit for full project |
| What have I learned? | Duplicate groups + legacy candidates + merge boundaries are identified |
| What have I done? | Completed inventory, dependency scan, classification, and delivery |

---
*Update after completing each phase or encountering errors*

## Session: 2026-03-13

### Forward Ablation Refresh
- **Status:** complete
- Actions taken:
  - Updated `function/plot_wandb_selected_curves.py` to use latest `results/plot_data/wandb_xy` data by default.
  - Replaced outdated XY run groups (`1079...`) with latest XY runs (`1074...`).
  - Added Z ablation groups for `corot_z` and `abs_z` using latest `results/plot_data/wandb_z` exports.
  - Added `function/plot_forward_eval_time_tradeoff.py` for evaluation-time vs R2 plotting from `forward_eval_r2_summary.csv`.
  - Regenerated XY, Z, and evaluation-time reference figures under `results/fig`.
  - Synced the new data sources and output filenames into `paper_revision_plan.md`.
- Files created/modified:
  - `function/plot_wandb_selected_curves.py`
  - `function/plot_forward_eval_time_tradeoff.py`
  - `paper_revision_plan.md`

### Plot Frame-Safe Tuning
- **Status:** complete
- Actions taken:
  - Adjusted legend placement in `function/plot_wandb_selected_curves.py` to keep legends inset from plot spines.
  - Added runtime-bar right-padding expansion so numeric annotations stay inside the plot frame.
  - Regenerated 6 reference SVG figures for XY and Z runtime/R2 comparisons.
  - Ran a programmatic self-check to verify runtime text and Z-figure legends remain inside the axes frame.
- Files created/modified:
  - `function/plot_wandb_selected_curves.py`
