# TODO

## Task
- [x] Check inverse single-model and batch-training wandb behavior
- [x] Update batch training so each ensemble member uses its own wandb run
- [x] Update single-model training so batch script can pass run/group/tags/job_type
- [x] Run syntax validation on modified scripts

## Review
- [x] Batch script now opens a summary run only after child runs finish
- [x] Single-model script now defines `epoch` as the step metric for train/val curves
