# Context Compact Snapshot

Generated at: 2026-03-02T21:36:56+08:00

## Locked Defaults
- forward_model: UNet16 + 3channel + bs128
- r2_main: 0.997606
- paper_position: method-oriented, ID-only claims

## Active Windows
| Window | Agent | Role | Status | Task |
|---|---|---|---|---|
| W00 | Codex (GPT-5) | control | running | - |
| W01 | Codex (GPT-5) | manuscript | pending_bootstrap | - |

## Active Tasks
| Task ID | Owner | Status | Priority |
|---|---|---|---|
| P0-LOCK-IDS | Claude Code | in_progress | P0 |
| FIG2-FORWARD-EVIDENCE | unassigned | todo | P0 |
| P1-INVERSE-CASES | unassigned | todo | P1 |
| P2-FEM-VALIDATION | unassigned | todo | P2 |
| P3-CONVERGENCE-COMPARISON | unassigned | todo | P2 |

## Pending Assignments
| Assign ID | Window | Agent | Role | Task |
|---|---|---|---|---|
| A20260302_211657_001 | W01 | Codex (GPT-5) | manuscript | - |

## Subtask Memory
- total files: 5
| Task ID | Status | Owner | File |
|---|---|---|---|
| FIG2-FORWARD-EVIDENCE | todo | unassigned | FIG2-FORWARD-EVIDENCE_Generate_final_Fig.2_xy_scatter_z_scatter_3D_comparison.md |
| P0-LOCK-IDS | in_progress | Claude Code | P0-LOCK-IDS_Finalize_representative_shape_IDs_and_export_inverse_targets_NPZ.md |
| P1-INVERSE-CASES | todo | unassigned | P1-INVERSE-CASES_Run_inverse_cases_using_locked_IDs.md |
| P2-FEM-VALIDATION | todo | unassigned | P2-FEM-VALIDATION_Run_FEM_validation_and_collect_residual_metrics.md |
| P3-CONVERGENCE-COMPARISON | todo | unassigned | P3-CONVERGENCE-COMPARISON_Corot_vs_absolute_convergence_comparison_for_Fig.5.md |

## Recent Events
- 2026-03-02T23:25:00+08:00 | Codex (GPT-5) | init_control_center | tier=small
- 2026-03-02T20:50:00+08:00 | Codex (GPT-5) | add_claude_availability_gate_v2_2 | tier=small
- 2026-03-02T20:55:15+08:00 | Codex (GPT-5) | register_window | tier=small
- 2026-03-02T20:57:09+08:00 | Codex (GPT-5) | bootstrap_window_statistics_v2_3 | tier=small
- 2026-03-02T21:01:10+08:00 | Codex (GPT-5) | compress_context | tier=small
- 2026-03-02T21:14:58+08:00 | Codex (GPT-5) | compress_context | tier=small
- 2026-03-02T21:15:34+08:00 | Codex (GPT-5) | enable_auto_window_bootstrap_v2_5 | tier=small
- 2026-03-02T21:16:57+08:00 | Codex (GPT-5) | open_window_assignment | tier=small
- 2026-03-02T21:17:27+08:00 | Codex (GPT-5) | compress_context | tier=small
- 2026-03-02T21:24:49+08:00 | Codex (GPT-5) | harden_task_state_guards | tier=small
- 2026-03-02T21:24:59+08:00 | Codex (GPT-5) | compress_context | tier=small
- 2026-03-02T21:36:45+08:00 | Codex (GPT-5) | enable_subtask_memory_v2_6 | tier=small

## Memory Head (trimmed)
# 3D_LCE_plate 项目公共记忆

> 项目路径：`D:\Academy\shcolar\3D_LCE_plate\`  
> 最后更新：2026-03-02  
> 协作 AI：Claude Code + Codex (GPT-5)

---

## 快速参考（by Codex）

### 1) 当前锁定口径
- 论文定位：方法论文，结果以 ID 测试集为主，不主动宣称 OOD 泛化。
- 前向模型锁定：`UNet16 + 3channel + bs128`，当前口径 `r2_main = 0.997606`。
- 代表样本：保留形状可达性分析与代表样本选取；解析表达式主叙事已下线。
- 评估口径：批量评估默认复用 `evaluate_forward_scatter.py` 的配置与流程。

### 2) 图表最小方案（主文 5 + SI 2）
- 主文：Fig.1~Fig.5
- SI：Fig.S1~Fig.S2

### 3) 当前主线脚本
- `function/evaluate_forward_scatter.py`
- `function/evaluate_forward_batch_time_range.py`
- `function/plot_rigid_corot_from_npy_new.py`
- `function/plot_corot_decomposition_figure.py`
- `function/analyze_reachable_shapes.py`
- `function/export_material_and_deformation_figure.py`
- `function/plot_wandb_selected_curves.py`
- `inverse_design/framework/plot_story_figure.py`

完整画图索引：`D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`

### 4) 当前风险点
1. 环境一致性（torch/cuda/gpu）
2. 评估口径一致性（split/BC/key）
3. inverse 输入通道与训练 `displacement_keys` 一致性

---

## 详细记忆（by Claude）

## Memory Tail (trimmed)
  - `project_control_center.md`
  - `task_queue.json`
  - `event_log.ndjson`
  - `locks/README.md`
- ✅ Registered initial event in `event_log.ndjson` (`init_control_center`)
- ✅ Updated `AI_collaboration_config.md` with v2.1 control-center section
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增总控初始化记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.3 window statistics online
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added master-control window statistics workflow:
  - `window_orchestrator.py`
  - `window_registry.json`
  - `window_status.md`
- ✅ Set controller to `Codex (GPT-5)` and recommended windows = 4 (+1 optional)
- ✅ Initialized `W00` control window and refreshed dashboard snapshot
- ✅ Added task-tracking compatibility fix for UTF-8 BOM in task_queue.json reader
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.3 总控统计记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.4 context compression enabled
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added compact-context workflow:
  - `window_orchestrator.py compress-context`
  - `context_compact.md` (quick human read)
  - `context_compact.json` (quick machine parse)
- ✅ Added event-log rotation support (`archive/event_log_archive_*.ndjson`)
- ✅ Executed first compression pass and generated compact snapshot files
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.4 压缩机制记录）by Codex (GPT-5)

### 2026-03-02 by Codex (GPT-5) — v2.5 auto window bootstrap enabled
- 🔒 锁定 `3D_LCE_plate_project_memory.md`（预计 8 分钟）by Codex (GPT-5)
- ✅ Added controller-executed assignment workflow:
  - `window_orchestrator.py open-window`
  - `window_orchestrator.py auto-bootstrap`
- ✅ Added pending assignment queue file: `window_inbox.json`
- ✅ Hooked both skills boot sequence for auto-bootstrap:
  - `C:\Users\Administrator\.codex\skills\paper-polisher\SKILL.md`
  - `D:\Academy\.claude\skills\paper-polisher\SKILL.md`
- ✅ New windows can auto-identify role/task after skill startup (if pending assignment exists)
- 🔓 释放 `3D_LCE_plate_project_memory.md` ✅ 完成（修改内容：新增 v2.5 自动认领机制记录）by Codex (GPT-5)

## Quick Query Guide
- Use this file first for fast context load.
- If details are missing, open 3D_LCE_plate_project_memory.md and event_log archives.

