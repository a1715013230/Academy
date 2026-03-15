# Document Cleanup Audit

## Scope

- Audit date:
  - `2026-03-15`
- Projects covered:
  - `D:\Academy\SelfDriving\LLM\projects\MathOwl`
  - `D:\Academy\SelfDriving\LLM\projects\SupportOwl`
- Only audited:
  - `README.md`
  - `*.md`
  - plan / report / explanation / experience / interview / schema style docs
- Explicitly excluded from this audit:
  - `scripts/`
  - `data/`
  - `models/`
  - `outputs/`
  - binary or code files
  - training-result bodies under `logs/` other than `run_log.md`

## Audit rule

- `safe_delete` requires all four:
  - clearly duplicate
  - clearly obsolete
  - clearly temporary
  - clearly not referenced by the current line
- If uncertain:
  - do not delete
  - prefer `archive` or `manual_review`

## Keep

| File path | Current role | Why keep | Referenced by current line |
| --- | --- | --- | --- |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\README.md` | MathOwl project entry and framing doc | Current top-level entry doc; defines project scope and reading order | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\logs\run_log.md` | Core execution log | Main execution ledger and required audit trail | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\protocol_spec.md` | Output protocol contract | Current SFT data and later evaluation both depend on this protocol shell | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\tool_api_spec.md` | Tool interface contract | Defines the frozen `calculator + table_ops` tool surface | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\sft_launch_spec.md` | Frozen formal SFT spec | Current formal training route, launch template, and checkpoint policy | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\local_training_asset_manifest.md` | Asset checksum manifest | Required for remote copy integrity verification | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\rented_host_preflight.md` | Host-side preflight checklist | Frozen checklist for real rented-host validation | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\rented_host_migration_experience.md` | Migration experience note | Keeps migration pitfalls and reusable operator lessons | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\phase0_sft_smoke_error_playbook.md` | Smoke error ledger | Current error ledger and interview-ready failure playbook | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\host_to_sft_step_by_step_runbook.md` | Host-to-SFT operator runbook | Current step-by-step handoff manual from host allocation to launch-ready state | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\project_flow_for_beginners.md` | Beginner onboarding doc | Newcomer-friendly explanation of the project flow and current state | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\data_scope_note.md` | Data boundary rationale | Explains why the current dataset boundary is frozen as-is | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\dataset_inventory.md` | Dataset role inventory | Defines active / pending / evaluation roles of datasets | Yes |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\README.md` | Archive index | Explains archive purpose and prevents archive docs from being mistaken as current guidance | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\README.md` | SupportOwl project entry | Current top-level entry for SupportOwl v2 | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\plan.md` | SupportOwl main design doc | Still the primary design note for the support line | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\execution_plan_2weeks.md` | SupportOwl execution plan | Still referenced by README and plan; the subproject has not been closed | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\interview_quick.md` | SupportOwl quick pitch doc | Core explanation document that should remain available for handoff and interview use | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\interview_deep.md` | SupportOwl deep pitch doc | Core explanation document that should remain available for handoff and interview use | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\reports\support_eval_schema.md` | Support eval schema | Required schema doc for the SupportOwl line | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\retriever\README.md` | Retriever module note | Helps newcomers understand module boundaries | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\tools\README.md` | Tools module note | Explains current tool-layer intent | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\verifier\README.md` | Verifier note | Explains current verifier boundary | Yes |
| `D:\Academy\SelfDriving\LLM\projects\SupportOwl\evals\README.md` | Evaluation note | Explains metrics and eval-layer boundary | Yes |

## Archive

| File path | Current role | Why archive | Referenced by current line |
| --- | --- | --- | --- |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\experiment_record_template.md` | Old experiment-note template | Still useful as a historical template, but the active recording path is now `run_log.md` plus launch/runbook docs | No |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\tool_env_smoke_test.md` | Historical tool-env smoke report | Early tool-env report with historical value, but no longer part of the active `SpreadSheetQA -> QLoRA -> host preflight` line | No for current main line; only a legacy helper path still mentions the old report location |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\plan.md` | Already archived old root plan | Historical planning material; not current execution guidance | No |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\plan_v4.md` | Already archived old plan variant | Historical plan variant; not current execution guidance | No |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\execution_plan_2weeks.md` | Already archived old two-week plan | Historical plan; current launch route is defined elsewhere | No |

## Safe Delete

There is no file in `safe_delete` for this pass.

Reason:

- No document simultaneously met all four conditions:
  - clearly duplicate
  - clearly obsolete
  - clearly temporary
  - clearly not referenced by the current line
- The lower-risk approach is:
  - archive historical-but-still-useful docs
  - keep uncertain docs in `manual_review`
  - avoid aggressive deletion

## Manual Review

| File path | Current role | Why manual review | Referenced by current line |
| --- | --- | --- | --- |
| `D:\Academy\SelfDriving\LLM\projects\MathOwl\training_schedule_2xa100.md` | Schedule and transition doc | Parts of it are already covered by `sft_launch_spec.md` and `host_to_sft_step_by_step_runbook.md`, but it still preserves stage ordering and useful launch narrative; not safe to delete or archive yet | Indirectly yes, via `run_log.md` and the current project narrative |

## Executed low-risk actions

The following low-risk archive moves were executed in this pass:

1. `D:\Academy\SelfDriving\LLM\projects\MathOwl\experiment_record_template.md`
   - moved to `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\experiment_record_template.md`
2. `D:\Academy\SelfDriving\LLM\projects\MathOwl\reports\tool_env_smoke_test.md`
   - moved to `D:\Academy\SelfDriving\LLM\projects\MathOwl\archive\tool_env_smoke_test.md`

No file was deleted in this cleanup pass.
