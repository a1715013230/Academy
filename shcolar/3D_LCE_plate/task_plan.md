# Task Plan: 3D_LCE_plate Codebase Cleanup Audit

## Goal
Build a detailed, evidence-based cleanup report for `D:\Academy\shcolar\3D_LCE_plate`, identifying files that are likely obsolete, safe-to-delete candidates, uncertain legacy files, and code that should be merged/refactored.

## Current Phase
Phase 5

## Phases
### Phase 1: Scope & Inventory
- [x] Confirm user intent and constraints
- [x] Initialize planning files in project root
- [x] Build full code/file inventory
- **Status:** complete

### Phase 2: Usage & Dependency Analysis
- [x] Map entry points and active pipelines
- [x] Cross-reference imports/calls/file mentions
- [x] Identify never-referenced or duplicated scripts
- **Status:** complete

### Phase 3: Candidate Classification
- [x] Classify candidates: safe delete / likely legacy / keep
- [x] Attach concrete evidence (path + references)
- [x] Mark risk level for each recommendation
- **Status:** complete

### Phase 4: Merge Opportunities
- [x] Identify overlapping scripts/functions
- [x] Propose concrete fusion plans
- [x] Estimate migration effort/risk
- **Status:** complete

### Phase 5: Delivery
- [x] Deliver detailed report to user
- [x] Include prioritized next actions
- [x] Offer optional execution plan for cleanup
- **Status:** complete

## Key Questions
1. Which pipelines are currently the source of truth for training/eval/plot?
2. Which files are legacy backups, demos, or superseded alternatives?
3. Which duplicate scripts can be fused without breaking reproducibility?

## Decisions Made
| Decision | Rationale |
|----------|-----------|
| Use evidence-driven classification (not guesswork) | Avoid deleting files that are still used by scripts/docs |
| Separate "safe delete" from "needs manual confirm" | Reduce accidental regressions |

## Errors Encountered
| Error | Attempt | Resolution |
|-------|---------|------------|
| `session-catchup.py` not found at expected path | 1 | Continued with manual planning-file initialization |

## Notes
- Must not delete files in this pass; deliver audit/recommendation first.
- Prefer conservative recommendations when evidence is incomplete.
