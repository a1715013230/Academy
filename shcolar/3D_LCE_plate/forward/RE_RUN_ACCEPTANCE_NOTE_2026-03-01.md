# Re-run Acceptance Note (XY + Z)

Date: 2026-03-01  
Project root: `D:\Academy\shcolar\3D_LCE_plate\forward`

## 1) Goal

- Re-run with the 1158k dataset scope for paper-consistent reporting.
- XY: keep model/encoding ablation, fixed `batch_size=256`.
- Z: compare `disp_corot_z` vs `disp_abs_z`, compare `unet16` vs `unet16_z_light`, fixed `material_encoding_type=3channel`, fixed `batch_size=256`.

## 2) Current sweep configs

- XY sweep: [`wandb_sweep_config.yaml`](./wandb_sweep_config.yaml)
  - `model_type`: `['resnet', 'unet16_resse_attn_medium', 'unet16']`
  - `material_encoding_type`: `['2channel', '3channel', '3channel_no_is', 'simple_shift']`
  - `batch_size`: `256`
  - Total runs expected: `3 x 4 = 12`

- Z sweep: [`wandb_sweep_config_z.yaml`](./wandb_sweep_config_z.yaml)
  - `model_type`: `['unet16', 'unet16_z_light']`
  - `displacement_keys`: `['disp_corot_z', 'disp_abs_z']`
  - `material_encoding_type`: `'3channel'`
  - `batch_size`: `256`
  - Total runs expected: `2 x 2 = 4`

## 3) Pre-run checklist (required)

- [ ] In `train_orientation_z.py`, set `TRAINING_CONFIG['resume_from_checkpoint'] = None`.
- [ ] In `train_orientation_z.py`, set `TRAINING_CONFIG['load_optimizer_state'] = False` (recommended).
- [ ] Confirm XY script is not resuming from old checkpoints.
- [ ] Confirm wandb account is correct: `wandb login --relogin`.
- [ ] Confirm GPU and disk space are sufficient.

## 4) Launch commands

Run in `D:\Academy\shcolar\3D_LCE_plate\forward`:

```powershell
# XY sweep (12 runs)
wandb sweep wandb_sweep_config.yaml
wandb agent <entity>/lce-forward-sweep-xy/<sweep_id_xy>

# Z sweep (4 runs)
wandb sweep wandb_sweep_config_z.yaml
wandb agent <entity>/lce-forward-sweep-z/<sweep_id_z>
```

Use multiple agents only if you have enough GPUs.

## 5) Fill after run (for acceptance)

### 5.1 Basic info

- XY sweep_id: `________________`
- Z sweep_id: `________________`
- XY run count (expected 12): `________________`
- Z run count (expected 4): `________________`

### 5.2 Best results table

| Task | Best run name | model_type | encoding | displacement_keys | best val_r2 | best epoch |
|---|---|---|---|---|---:|---:|
| XY |  |  |  | N/A |  |  |
| Z  |  |  | 3channel |  |  |  |

### 5.3 Final comparison summary

- XY best encoding: `__________`
- XY best model: `__________`
- Z better output target (`disp_corot_z` vs `disp_abs_z`): `__________`
- Z better model (`unet16` vs `unet16_z_light`): `__________`

### 5.4 Failure log (if any)

- [ ] No failure
- [ ] Failure exists (paste run link and error):
  - `________________________________________`

## 6) Acceptance criteria

- [ ] XY has all 12 combinations; Z has all 4 combinations.
- [ ] Same 1158k data scope is used in all final comparisons.
- [ ] No checkpoint resume contamination.
- [ ] Final numbers are ready to write into paper tables/figures.
