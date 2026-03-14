# QuantOwl Data Scope Note

> Date: `2026-03-12`
>
> Purpose: finish the Day 1 sample-level data check before claiming the QuantOwl data entry is ready.

## Checked sources

1. `GSM8K`
2. `TabMWP`
3. `WikiTableQuestions`
4. `TableBench`
5. `SpreadSheetQA`

## What was verified

### `GSM8K`

- Source currently resolves to `openai/gsm8k` with config `main`.
- Available splits are `train` and `test`.
- Sample fields are only:
  - `question`
  - `answer`
- Conclusion:
  - This is a clean fit for the `text-only baseline`.
  - No table structure is present, so it should stay out of the main tool-policy training path.

### `TabMWP`

- Current reachable sources include:
  - `sionic-ai/tabmwp`
  - `JiaerX/TabMWP`
- Real sample structure is image-first, not structured-table-first.
- Observed fields:
  - `sionic-ai/tabmwp`: `id`, `image`, `conversations`, `metadata`
  - `JiaerX/TabMWP`: `image`, `id`, `question`, `options`, `answer`
- Immediate implications:
  - The current source is multimodal in practice.
  - It does not expose a ready-to-use structured table object for `table_ops`.
  - The current `01_download_data.py` JSONL writer also cannot directly serialize the `PIL.Image` field.
- Conclusion:
  - `TabMWP` is not yet a clean match for the frozen "non-multimodal strategic tool use" boundary.
  - It is not safe to claim the main training data entry is ready.

### `WikiTableQuestions`

- Canonical Hugging Face loader `stanfordnlp/wikitablequestions` is blocked in the current environment because dataset scripts are no longer supported.
- The original upstream compact zip is still reachable:
  - `https://github.com/ppasupat/WikiTableQuestions/releases/download/v1.0.2/WikiTableQuestions-1.0.2-compact.zip`
- Verified random-split sample structure:
  - split TSV columns: `id`, `utterance`, `context`, `targetValue`
  - linked table file resolves to a TSV table with:
    - `header`
    - row matrix
- Conclusion:
  - `WTQ` remains usable as OOD eval data if we parse the original zip ourselves.
  - Its table shape is compatible with `table_ops` after normalization to `header + rows`.

### `TableBench`

- The raw source `Multilingual-Multimodal-NLP/TableBench` is reachable at file level even though `datasets.load_dataset(...)` currently fails in this environment.
- Verified raw file:
  - `TableBench.jsonl`
- Real sample fields are:
  - `id`
  - `qtype`
  - `qsubtype`
  - `table`
  - `question`
  - `answer`
- Table payload shape is:
  - `table.columns`
  - `table.data`
- Conclusion:
  - `TableBench` is structurally aligned with QuantOwl OOD eval.
  - It should be treated as `test-only` style raw JSONL input.

### `SpreadSheetQA`

- Source currently resolves to `TableQAKit/SpreadSheetQA`.
- Raw files are directly reachable:
  - `train.json`
  - `dev.json`
  - `test.json`
- Sample structure is non-multimodal and stable:
  - `table`
  - `qa.question`
  - `qa.answer`
  - `qa.program`
  - optional `qa.steps`
  - surrounding `pre_text / post_text`
- Immediate implications:
  - It is compatible with the current non-multimodal mainline.
  - It already carries table reasoning plus arithmetic supervision.
  - It is a better immediate fit for `calculator + table_ops` than the current `TabMWP` source.
- Conclusion:
  - `SpreadSheetQA` is the best current active main-training candidate for QuantOwl.
  - It can replace `TabMWP` for the current executable phase without expanding scope into SQL or multimodality.

## Final status after sample check

### Confirmed ready

- `GSM8K` as text-only baseline
- `SpreadSheetQA` as the current active main-training candidate
- `WTQ` as parsable OOD source with custom loader
- `TableBench` as parsable OOD source from raw JSONL

### Pending / blocked

- `TabMWP` as the current main-training candidate

## Frozen engineering decision

As of `2026-03-12`, QuantOwl should use this engineering conclusion:

1. `TabMWP` is **pending**, not an active main training set.
2. `SpreadSheetQA` becomes the **active main-training candidate** for the current executable phase.
3. The current non-multimodal mainline should **not** treat `TabMWP` as ready.
4. `SFT` stays paused until the training data boundary is updated end-to-end around `SpreadSheetQA`.

## Replacement decision sprint

### Final choice

- `SpreadSheetQA`

### Why this was chosen

1. It is non-multimodal.
2. It has directly reachable `train / dev / test` raw files.
3. It already contains table structure plus arithmetic-style supervision.
4. It matches the current `calculator + table_ops` mainline better than the image-first `TabMWP`.

### Why `TabMWP` was not chosen

1. Current reachable sources are image-first.
2. It conflicts with the frozen non-multimodal boundary.
3. "Saving TabMWP first" would reopen the data-boundary problem instead of closing it.

### Why `WTQ` was not chosen as main training

1. It remains more valuable as external generalization / evaluation data.
2. It is cleaner as an eval anchor than as the main training domain.
3. Its table QA signal is useful, but it is not the strongest arithmetic-training fit for the current phase.

### Why `TAT-QA` was not chosen in this sprint

1. It is a valid backup candidate.
2. But `SpreadSheetQA` has a more direct train/dev/test raw-file path and a lower immediate engineering cost.
3. The current goal is to close one executable training-data decision quickly, not keep multiple candidates alive.

## Immediate engineering consequences

1. `calculator` and `table_ops` must support both:
   - `header + rows` tables (`WTQ`)
   - `columns + data` tables (`TableBench`)
2. QuantOwl still has a real data-side blocker:
   - the current `TabMWP` source is image-first
   - the main training pipeline should not be treated as data-ready yet
3. `01_download_data.py` should now treat `SpreadSheetQA` as active and `TabMWP` as pending.
4. `dataset_inventory.md` should now reflect:
   - active main-training candidate = `SpreadSheetQA`
   - pending former candidate = `TabMWP`
5. The current next step is no longer "keep building the tool environment."
6. The current next step is:
   - freeze the training-data boundary around `SpreadSheetQA`
   - keep `TabMWP` pending
   - only then reopen the path toward `02_build_sft_data.py`
