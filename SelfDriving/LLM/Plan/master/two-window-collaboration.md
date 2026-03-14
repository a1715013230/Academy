# Two-Window Collaboration

> Purpose: split the `D:\Academy\LLM` study workflow into a main window and an execution window

---

## Main Window Responsibilities

The main window handles:

- strategic direction and priority
- changes to the 50-day plan and weekly plan
- scope control for the main and secondary projects
- cross-day continuity
- memory-file maintenance
- judging whether execution-window outputs are good enough

The main window does not handle by default:

- today's detailed problem-by-problem teaching
- today's tiny execution steps
- continuous daily drilling

---

## Execution Window Responsibilities

The execution window handles:

- today's lesson
- today's LeetCode explanations and corrections
- today's note cleanup
- today's smallest project steps
- today's local file updates

The execution window does not handle by default:

- changing the 50-day master plan
- changing long-horizon priorities
- editing the memory files

---

## Memory File Ownership

These files are owned by the main window by default:

- `C:\Users\Administrator\.codex\skills\llm-study-workflow\assets\memory\learner_profile.md`
- `C:\Users\Administrator\.codex\skills\llm-study-workflow\assets\memory\progress.md`
- `C:\Users\Administrator\.codex\skills\llm-study-workflow\assets\memory\session_log.md`

---

## Default Write Targets for the Execution Window

- `Plan/days/DayX/`
- `Notes/review/`
- `Notes/leetcode/`
- `Notes/interview/`
- `projects/MathOwl/logs/`
- `projects/MathOwl/reports/`

---

## Current Default Split

- `QuantOwl` is the formal main project name
- `SupportOwl v2` is the formal secondary project name
- repo paths remain `projects/MathOwl/` and `projects/SupportOwl/`
- the main window controls direction
- the execution window pushes today's tasks

---

## Conflict Rule

1. The main window's direction and priority win by default.
2. The execution window should not expand project scope on its own.
3. If today's task conflicts with the master plan, hand the decision back to the main window.
