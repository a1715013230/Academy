# Findings & Decisions

## Requirements
- Audit all project code under `D:\Academy\shcolar\3D_LCE_plate`.
- Identify files likely unrelated to current pipeline.
- Identify old/unused code that can potentially be deleted.
- Identify scripts/modules with overlap that can be merged.
- Provide detailed output with clear evidence and risk notes.

## Research Findings
- `planning-with-files` templates exist and were initialized manually in project root.
- Current session-catchup helper script path for this environment was unavailable.
- Repository has major functional directories: `forward/`, `function/`, `inverse_design/`, `figures/`, plus docs/results folders.
- Full file inventory count: `1681` files.
- Largest directories by file count:
  - `results/`: `909`
  - `inverse_design/`: `283`
  - `forward/`: `246`
  - `move2sever/`: `142`
  - `function/`: `72`
- Extension distribution suggests heavy generated artifacts:
  - `.svg` `306`, `.json` `293`, `.png` `212`, `.pyc` `191`, `.npz` `140`, `.npy` `128`, `.py` `170`.
- `move2sever/` contains `21` Python scripts, mostly Abaqus/control/export tooling and test folders; likely deployment/history area rather than current ML mainline.
- `function/plotting_scripts_index.md` already defines a "mainline minimal set" (7 scripts) and explicitly labels several `figures/*.py` as old-version alternatives.
- `results/PIPELINE_DEMO_STATUS.md` indicates current inverse closed-loop focus is `inverse_design/framework/run_demo.py` + `pipeline_demo.py` (16x16 diffusion + GA).
- `paper_revision_plan.md` and plotting index jointly define current paper mainline around:
  - `function/` core plot/eval scripts
  - `inverse_design/framework/` experiment orchestration
  - forward model training/eval scripts under `forward/`.
- Legacy-marked names (`*_old.py`, `*-old.py`) in `inverse_design/experient/ensemble/` have no incoming textual references from other code/docs in this repo scan.
- Exact-content duplicates found (SHA256 identical):
  - `forward/models/*` and `inverse_design/framework/models/*`:
    - `enhanced_models.py`
    - `constrained_enhanced_models.py`
    - `resnet_lite.py`
    - `resnet_model.py`
    - `unet3d.py`
    - `__init__.py`
  - `function/plot_corot_decomposition_figure.py` and `inverse_design/framework/plot_corot_decomposition_figure.py`
  - `odb_to_csv.py` appears in 4 identical copies (`function/` + `move2sever/` subfolders).
- "Old" ensemble scripts with zero incoming mentions:
  - `inverse_design/experient/ensemble/train_ensemble_batch_old.py`
  - `inverse_design/experient/ensemble/train_ensemble_single_old.py`
  - `inverse_design/experient/ensemble/single_layer_diffusion_temporal_old.py`
  - `inverse_design/experient/ensemble/ensemble_predict_dual_layer-old.py`
- `function/evaluate_forward_scatter.baseline_20260301_152417.py` is only referenced by a history markdown file, not by active code.
- Pairwise diffs between `deal_channel_ensemble_1616` and `dual_channel_ensemble` show substantial divergence (not copy-only), so direct delete is risky; better candidate is extracting shared utilities.

## Technical Decisions
| Decision | Rationale |
|----------|-----------|
| Use static analysis first (imports, references, naming patterns, docs mentions) | Fast, safe, and non-destructive |
| Treat "not referenced" as candidate, not immediate delete | Some scripts may be manually run |
| Use three-level recommendation buckets | Provide actionable cleanup while controlling risk |

## Issues Encountered
| Issue | Resolution |
|-------|------------|
| Missing session-catchup script at expected skill path | Fallback to manual initialization and continue |

## 2026-03-13 Inverse Wandb Finding
- `inverse_design/experient/deal_channel_ensemble_1616/train_single_model_16x16.py` already logged `train_loss`, `val_loss`, `val_accuracy`, and `val_iou` per validation epoch.
- The missing wandb curves problem came from `train_ensemble_batch_16x16.py`, which started one top-level ensemble run and called `train_single_model(...)` without passing `use_wandb/project/group/tags`.
- Because of that, ensemble batch training only logged final per-model scalars to the top-level run; child models did not get independent wandb runs with their own curves.
- Fix strategy used:
  - defer ensemble summary run until all child models finish
  - pass per-model wandb metadata (`run_name`, `group`, `tags`, `job_type`, `notes`) into the single-model config
  - define `epoch` as the wandb step metric in the single-model script

## Resources
- `D:\Academy\shcolar\3D_LCE_plate\task_plan.md`
- `D:\Academy\shcolar\3D_LCE_plate\paper_revision_plan.md`
- `D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`

## Visual/Browser Findings
- N/A (terminal-only analysis)

---
*Update this file after every 2 view/browser/search operations*
