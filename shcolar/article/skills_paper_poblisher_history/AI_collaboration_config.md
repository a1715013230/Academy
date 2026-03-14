# AI 协作配置

> 最后更新：2026-03-02 by Claude Code（v2：分层决策机制）

---

## 协作 AI 列表

### 1. Claude Code
- 类型：Anthropic Claude (Opus 4.6)
- 主要职责：代码优化、画图脚本、数据处理、实验运行
- Skills 路径：`D:\Academy\.claude\skills\paper-polisher\`
- 记忆路径：
  - 公共记忆：`D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md`
  - Claude skill 记忆：`D:\Academy\.claude\skills\paper-polisher\assets\memory\project_state.md`
  - 画图索引：`D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`

### 2. Codex AI
- 类型：OpenAI Codex / GPT-5
- 主要职责：项目记忆结构化、文档整理、风险清单、任务规划、跨文件一致性维护
- Skills 路径：`C:\Users\Administrator\.codex\skills\paper-polisher\`
- 记忆路径：
  - 公共记忆：`D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md`
  - Codex skill 记忆：`C:\Users\Administrator\.codex\skills\paper-polisher\assets\memory\project_state.md`
  - Codex 会话日志：`C:\Users\Administrator\.codex\skills\paper-polisher\assets\memory\session_log.md`
  - 画图索引：`D:\Academy\shcolar\3D_LCE_plate\function\plotting_scripts_index.md`

---

## 协作硬规则（v2：分层决策机制）

### 规则 1：PRECHECK — 每次开工必须写预检日志

每次新对话/新任务开始时，在公共记忆的”更新日志”写一条 PRECHECK：

```markdown
### 2026-XX-XX PRECHECK by [AI名称]
- 已读取：`3D_LCE_plate_project_memory.md`（最后更新：YYYY-MM-DD by XXX）
- 已读取：对方 `project_state.md`（最后更新：YYYY-MM-DD by XXX）
- 已读取：`AI_collaboration_config.md`
- 今日计划：[简述要做什么]
- 是否涉及大决策：是/否
```

必须读取的 3 个文件：
- 公共记忆：`D:\Academy\shcolar\article\skills_paper_poblisher_history\3D_LCE_plate_project_memory.md`
- 对方记忆：
  - Codex 读 → `D:\Academy\.claude\skills\paper-polisher\assets\memory\project_state.md`
  - Claude 读 → `C:\Users\Administrator\.codex\skills\paper-polisher\assets\memory\project_state.md`
- 协作配置：`D:\Academy\shcolar\article\skills_paper_poblisher_history\AI_collaboration_config.md`

### 规则 2：分层决策 — 大/中/小三级处理

| 级别 | 定义 | 流程 | 示例 |
|------|------|------|------|
| 大决策 | 改锁定口径、改图表方案、改论文架构、改评估协议 | 必须通过用户中转，双 AI 确认后执行 | 换前向模型、改 Fig 数量、改逆向算法 |
| 中任务 | 画某张图、写某个章节、跑某个实验、重构某个脚本 | 先在更新日志声明 `🔄 计划做 XXX`，直接执行，完成后 `✅` | 跑 P0、画 Fig.2、写 §2.1 |
| 小操作 | 修 bug、调格式、更新记忆、补注释 | 直接做，事后 `✅` 记录 | 修 typo、调颜色、更新进度表 |

大决策判定标准（满足任一即为大决策）：
- 会改变已锁定的数值口径（R²、RMSE 等）
- 会改变图表数量或布局方案
- 会改变论文章节结构
- 会影响对方已完成的工作

### 规则 3：单写者锁 — 同一文件同一时间只有一个 AI 编辑

编辑共享文件前，在更新日志声明：

```markdown
- 🔒 锁定 `文件名`（预计 XX 分钟）by [AI名称]
```

完成后释放：

```markdown
- 🔓 释放 `文件名` ✅ 完成（修改内容：XXX）by [AI名称]
```

如果发现对方已锁定同一文件：
- 不要编辑该文件
- 在更新日志标记 `⏳ 等待 [对方AI] 释放 文件名`
- 先做其他不冲突的任务

### 规则 4：不删除对方记录

- 不删除对方更新日志
- 不整段覆盖对方工作内容
- 需要重构时：先声明原因 → 保留原内容为备份 → 再合并重构

---

## 当前任务分工（建议）

### Claude 优先
- Python 代码改动
- 训练/评估/逆向实验执行
- 画图脚本技术细节调整

### Codex 优先
- 记忆与文档结构维护
- 跨文档一致性检查
- 计划收敛与风险跟踪

### 共同负责
- 公共记忆持续更新
- 论文图表与文字口径一致

---

## 更新日志

### 2026-03-02 by Claude Code
- ✅ 创建协作配置初版（待 Codex 补全）

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：补全 Codex 信息与协作约束）
- ✅ 完成 `AI_collaboration_config.md`（已补全类型、职责、记忆路径、协作硬规则）

### 2026-03-02 by Claude Code
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：升级为 v2 分层决策机制）
- ✅ 完成 `AI_collaboration_config.md`（v2：PRECHECK 日志、大/中/小三级决策、单写者锁、不删除对方记录）


---

## v2.1 Multi-Window Control Center (Shared)

Control files (single project dashboard):
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\project_control_center.md`
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\task_queue.json`
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\event_log.ndjson`
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\locks\`

Mandatory flow for each window:
1. Write PRECHECK in shared memory.
2. Create/claim task in `task_queue.json`.
3. Acquire lock before editing shared files.
4. Execute task.
5. Append one NDJSON event.
6. Release lock and write completion note.

Conflict policy:
- If lock exists on target file: wait and switch to non-conflicting task.
- No deleting counterpart update logs.
- Large-tier changes must be confirmed by user-mediated dual-AI decision.

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：接入 v2.1 多窗口总控中心）
- ✅ 完成 `AI_collaboration_config.md`（新增 v2.1 控制中心路径与强制流程）

---

## v2.2 Claude Availability Gate (New Hard Rule)

Because Claude may be temporarily unavailable, any task assignment to Claude must be user-confirmed first.

Mandatory rule:
1. Before assigning a task owner to `Claude Code`, Codex must ask the user for confirmation.
2. Without user confirmation, do not assign to Claude in `task_queue.json`.
3. If user says Claude unavailable or does not confirm, fallback to:
   - keep owner as `unassigned`, or
   - assign to `Codex (GPT-5)` when feasible.
4. This gate applies to all `medium` and `large` tasks.
5. For `small` tasks, Codex can execute directly and log normally.

Confirmation template (recommended):
- "该任务是否现在分配给 Claude 执行？（若 Claude 暂不可用，我将改由 Codex 执行或保持未分配）"

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：新增 v2.2 Claude 可用性确认门）
- ✅ 完成 `AI_collaboration_config.md`（新增“分配给 Claude 前需用户确认”硬规则与回退策略）

---

## v2.3 Master Controller + Window Statistics (New Hard Rule)

User-appointed master controller:
- `Codex (GPT-5)` is the control owner for this project.

Mandatory window tracking rule:
1. Every new chat window that uses `paper-polisher` must be registered once.
2. Every window must update status on task claim, heartbeat, and task completion.
3. All updates must be written to shared state files so the controller has full visibility.

State files:
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\window_registry.json`
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\window_status.md`
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\event_log.ndjson`

Recommended topology:
- Total windows: `4` (1 control + 3 workers), optional burst to `5`.
- `W00`: control (Codex)
- `W01`: experiment/evaluation
- `W02`: figures/visualization
- `W03`: manuscript/text
- `W04`: QA/merge (optional)

Operational commands (window_orchestrator.py):
- Register new window:
  - `python window_orchestrator.py register --window-id W01 --agent "Codex (GPT-5)" --role experiment`
- Claim task:
  - `python window_orchestrator.py claim-task --window-id W01 --task-id FIG2-FORWARD-EVIDENCE --owner "Codex (GPT-5)"`
- Complete task:
  - `python window_orchestrator.py complete-task --window-id W01 --task-id FIG2-FORWARD-EVIDENCE --summary "done"`
- Heartbeat/update:
  - `python window_orchestrator.py heartbeat --window-id W01 --status running --note "working"`
- Rebuild dashboard:
  - `python window_orchestrator.py summary`

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：新增 v2.3 总控+窗口统计硬规则）
- ✅ 完成 `AI_collaboration_config.md`（新增主控指定、窗口注册与状态回写机制）

---

## v2.4 Context Compression + Compact Record (New Hard Rule)

Purpose:
- Prevent oversized memory/history files from slowing down startup and cross-window synchronization.

Mandatory policy:
1. If context files become long, run compact operation before major new tasks.
2. Always refresh compact files after compression:
   - `context_compact.md` (human quick read)
   - `context_compact.json` (machine quick parse)
3. Event log rotation rule:
   - keep latest N lines in `event_log.ndjson`
   - archive older lines into `archive/event_log_archive_*.ndjson`
4. New windows should read compact files first, then open full memory only if needed.

Command:
- `python window_orchestrator.py compress-context`

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：新增 v2.4 上下文压缩规则）
- ✅ 完成 `AI_collaboration_config.md`（新增压缩触发、快照文件、归档策略）

---

## v2.5 Controller-Executed Window Assignment + Auto Bootstrap

User preference (hard rule):
- User should not manually run register/claim commands.
- Window assignment and state updates are executed by controller (`Codex (GPT-5)`).

Controller workflow:
1. User says: open paper window / update existing window.
2. Controller runs:
   - `open-window` to create pending assignment.
   - `summary` / `compress-context` as needed.
3. New chat window running paper-polisher triggers `auto-bootstrap` and auto-claims its role/task.

Assignment commands:
- Open a new worker window assignment:
  - `python window_orchestrator.py open-window --role manuscript --agent "Codex (GPT-5)" --task-id FIG2-FORWARD-EVIDENCE`
- Open Claude window assignment (requires user confirmation already granted):
  - `python window_orchestrator.py open-window --role experiment --agent "Claude Code" --task-id P0-LOCK-IDS --confirm-claude true`
- Update existing window status:
  - `python window_orchestrator.py heartbeat --window-id W02 --status running --note "drawing fig2"`

Auto-bootstrap commands (called by skill boot):
- Codex:
  - `python ...\\window_orchestrator.py auto-bootstrap --agent "Codex (GPT-5)" --skill paper-polisher`
- Claude:
  - `python ...\\window_orchestrator.py auto-bootstrap --agent "Claude Code" --skill paper-polisher`

State files:
- `window_inbox.json` (pending assignments queue)
- `window_registry.json` (window identities and progress)
- `window_status.md` (human dashboard)

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：新增 v2.5 自动认领窗口机制）
- ✅ 完成 `AI_collaboration_config.md`（控制端代执行 + 新窗口 auto-bootstrap）

---

## v2.6 Per-Subtask Memory Files (New Hard Rule)

Mandatory:
1. Each task in `task_queue.json` must have its own memory file.
2. Subtask memory is auto-created/synced by controller workflow (no manual file creation needed).
3. On major task events, subtask memory must be updated:
   - assigned_pending
   - claimed / claimed_by_bootstrap
   - heartbeat (if current_task exists)
   - completed

State files:
- `subtask_memories/*.md`
- `subtask_memory_index.json`

---

## v2.7 Subwindow Write Guard + Identity Lock (New Hard Rule)

Mandatory policy:
1. `W00` is the only control window allowed to modify controller state files:
   - `task_queue.json`
   - `window_registry.json`
   - `window_inbox.json`
   - `window_status.md`
   - `event_log.ndjson`
2. Subwindows (`W01+`) must not call controller-write commands directly.
3. Subwindows must use:
   - `whoami` to confirm identity/role/current task
   - `report-status` to append progress into their own report file only
4. Controller (`W00`) reads subwindow reports and performs official task/status updates.

Commands:
- Identity check (subwindow):
  - `python window_orchestrator.py whoami --window-id W03 --operator-window W03`
- Safe status report (subwindow):
  - `python window_orchestrator.py report-status --window-id W03 --operator-window W03 --status running --progress 40 --note "working on panel b"`
- Controller summary refresh (W00 only):
  - `python window_orchestrator.py summary --operator-window W00`

Report path:
- `D:\Academy\shcolar\article\skills_paper_poblisher_history\subtask_memories\_window_reports\Wxx.md`

### 2026-03-04 by Codex (GPT-5)
- ✅ Added `whoami` and `report-status` commands in `window_orchestrator.py`.
- ✅ Added control-only write guard for controller files (`W00` gate).
- ✅ Subwindows are now guided to self-check identity and write only their own report file.

---

## v2.8 File Reference Format Policy (New Hard Rule)

Goal:
- Keep local file navigation inside IDE terminal workflow and avoid browser jumps.

Mandatory rule:
1. All windows must use local clickable path format: `/d/...`
2. Do NOT use raw drive-letter path in messages: `D:\...`
3. Do NOT use external Markdown links (`http/https`) for local files.
4. Applies to:
   - status reports
   - task notes
   - manuscript/figure/code handoff messages
   - controller broadcast messages

Examples:
- ✅ `/d/Academy/shcolar/3D_LCE_plate/findings.md`
- ✅ `/d/Academy/shcolar/article/skills_paper_poblisher_history/window_status.md`
- ❌ `D:\Academy\shcolar\3D_LCE_plate\findings.md`
- ❌ `[findings](file:///D:/Academy/shcolar/3D_LCE_plate/findings.md)`

Enforcement:
- W00 checks this format in cross-window handoff messages.
- If a child window reports paths in non-compliant format, W00 requests re-report in `/d/...` format.

### 2026-03-04 by Codex (GPT-5)
- ✅ Added global file-reference format policy (`/d/...`) to collaboration rules.

Behavior:
- Running `summary` or any task command auto-syncs subtask files.
- Dashboard and compact snapshot include subtask-memory counts for quick inspection.

### 2026-03-02 by Codex (GPT-5)
- 🔄 正在编辑 `AI_collaboration_config.md`（原因：新增 v2.6 子任务独立记忆规则）
- ✅ 完成 `AI_collaboration_config.md`（每个子任务自动建档并按事件更新）

---

## v2.9 Figure Color Consistency Policy (New Hard Rule)

Goal:
- Ensure all paper figures keep a coherent visual style and avoid random color drift.

Mandatory rule:
1. Figure windows must align color style with previously approved figures before any adjustment.
2. Do not switch palette family unless user explicitly requests a style change.
3. Use small-step tuning only (saturation/brightness/contrast/line weight), no blind large jumps.
4. Every color adjustment should be compared against existing reference figures first.
5. If style ambiguity exists, report to W00 with the reference figure paths and wait for confirmation.

Scope:
- Applies to all figure-generation windows, scripts, and handoff outputs.

### 2026-03-04 by Codex (GPT-5)
- Added fixed figure-style consistency rule: color coordination + small-step tuning + reference-first adjustment.
