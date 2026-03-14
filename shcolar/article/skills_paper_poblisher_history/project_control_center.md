# 3D_LCE_plate Multi-Window Control Center

Last updated: 2026-03-02
Maintainers: Claude Code + Codex (GPT-5)
Mode: v2 layered decisions + single-writer lock

## Single Source of Truth
- Shared memory: D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md
- Collaboration rules: D:\Academy\shcolar\article\skills_paper_poblisher_history\AI_collaboration_config.md
- Task queue: D:\Academy\shcolar\article\skills_paper_poblisher_history\task_queue.json
- Event log: D:\Academy\shcolar\article\skills_paper_poblisher_history\event_log.ndjson
- Lock directory: D:\Academy\shcolar\article\skills_paper_poblisher_history\locks\

## Orchestration Protocol (Mandatory)
1. PRECHECK in shared memory (read 3 files + today plan + decision tier).
2. Acquire lock before editing shared files.
3. Claim/update task in task_queue.json.
4. Execute work.
5. Append one event to event_log.ndjson.
6. Release lock and write completion note.

## Decision Tiers
- Large: change locked metrics/model/figure architecture/evaluation protocol. Requires user-mediated dual-AI confirmation.
- Medium: run experiment, draw figure, write section, refactor script. Declare plan then execute.
- Small: bug fix, format tweak, memory sync. Execute then log.

## Active Milestones
- P0: Reachability outputs finalized and representative IDs locked.
- P1: Inverse cases generated for selected IDs.
- P2: FEM validation integrated.
- P3: Corot vs absolute convergence comparison completed.

## Active Locks
- None.

## Window Coordination
- Window owner must keep task status updated in task_queue.json.
- If lock exists, do not edit that file; switch to non-conflicting task.
- Each completed task must have one event_log entry.

## Subwindow Guard (v2.7)
- Controller writes only: `W00` can update `task_queue.json / window_registry.json / window_inbox.json / window_status.md / event_log.ndjson`.
- Subwindows (`W01+`) must run:
  - `whoami` for identity check
  - `report-status` for progress updates (own report file only)
- Subwindow reports:
  - `D:\Academy\shcolar\article\skills_paper_poblisher_history\subtask_memories\_window_reports\Wxx.md`

## Path Format Broadcast (v2.8)
- Global path style is now locked to local clickable `/d/...` format.
- Use:
  - `/d/Academy/shcolar/3D_LCE_plate/findings.md`
- Avoid:
  - `D:\Academy\shcolar\3D_LCE_plate\findings.md`
  - external Markdown links for local files.

## Notes
- This file is the operational dashboard, not a narrative memory.
- Narrative details stay in 3D_LCE_plate_project_memory.md.

## Claude Assignment Gate (v2.2)
- Before assigning any task to `Claude Code`, user confirmation is required.
- If not confirmed, set owner to `unassigned` or `Codex (GPT-5)`.
- This applies to all medium/large tasks in `task_queue.json`.
- Small tasks can be executed directly by current window owner.

## Master Controller (v2.3)
- Controller owner: `Codex (GPT-5)` (appointed by user).
- Controller responsibility: keep global view of all windows, tasks, and completion counts.

## Window Statistics Protocol (v2.3)
- Every new window must be registered once.
- Every task state change must update shared state:
  - on claim
  - on heartbeat
  - on completion
- Shared state files:
  - `window_registry.json`
  - `window_status.md`
  - `event_log.ndjson`

## Recommended Window Count
- Recommended active windows: `4`
  - `W00`: control (Codex)
  - `W01`: experiment/evaluation
  - `W02`: figure generation
  - `W03`: manuscript writing
- Optional burst: `W04` for QA/merge.

## Context Compression (v2.4)
- Quick files:
  - `context_compact.md`
  - `context_compact.json`
- Log archive path:
  - `archive/event_log_archive_*.ndjson`
- Trigger command:
  - `python window_orchestrator.py compress-context`
- Startup recommendation:
  1. Read compact files first.
  2. Open full memory only when deep details are required.

## Auto Window Bootstrap (v2.5)
- User does not manually register/claim windows.
- Controller (`Codex (GPT-5)`) creates pending assignments via `open-window`.
- New window auto-claims identity/task via skill boot `auto-bootstrap`.
- Inbox/state files:
  - `window_inbox.json`
  - `window_registry.json`
  - `window_status.md`

## Subtask Memory (v2.6)
- Each task has one dedicated memory file.
- Paths:
  - `subtask_memories/*.md`
  - `subtask_memory_index.json`
- Auto-updated on assignment/claim/heartbeat/completion events.
- Do not manually overwrite subtask files; update through orchestrator commands.
