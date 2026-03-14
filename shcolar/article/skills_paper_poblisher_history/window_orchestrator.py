#!/usr/bin/env python
"""
Window orchestration helper for paper-polisher multi-window collaboration.

Usage examples:
  python window_orchestrator.py open-window --role manuscript --agent "Codex (GPT-5)" --task-id FIG2-FORWARD-EVIDENCE
  python window_orchestrator.py auto-bootstrap --agent "Codex (GPT-5)"
  python window_orchestrator.py register --window-id W01 --agent "Codex (GPT-5)" --role figure
  python window_orchestrator.py claim-task --window-id W01 --task-id FIG2-FORWARD-EVIDENCE --owner "Codex (GPT-5)"
  python window_orchestrator.py complete-task --window-id W01 --task-id FIG2-FORWARD-EVIDENCE --summary "scatter exported"
  python window_orchestrator.py heartbeat --window-id W01 --note "waiting for eval finish"
  python window_orchestrator.py summary
  python window_orchestrator.py compress-context
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


ROOT = Path(__file__).resolve().parent
REG_PATH = ROOT / "window_registry.json"
TASK_QUEUE_PATH = ROOT / "task_queue.json"
INBOX_PATH = ROOT / "window_inbox.json"
STATUS_PATH = ROOT / "window_status.md"
EVENT_LOG_PATH = ROOT / "event_log.ndjson"
SHARED_MEMORY_PATH = ROOT / "3D_LCE_plate_project_memory.md"
CONTROL_CENTER_PATH = ROOT / "project_control_center.md"
COMPACT_MD_PATH = ROOT / "context_compact.md"
COMPACT_JSON_PATH = ROOT / "context_compact.json"
ARCHIVE_DIR = ROOT / "archive"
SUBTASK_DIR = ROOT / "subtask_memories"
SUBTASK_INDEX_PATH = ROOT / "subtask_memory_index.json"
REPORTS_DIR = SUBTASK_DIR / "_window_reports"
CONTROL_WINDOW_ID = "W00"


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _load_json(path: Path, default: Dict[str, Any]) -> Dict[str, Any]:
    if not path.exists():
        return default
    try:
        # Use utf-8-sig to tolerate BOM files created by different editors/tools.
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return default


def _save_json(path: Path, obj: Dict[str, Any]) -> None:
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _append_event(actor: str, event: str, details: Dict[str, Any], tier: str = "small") -> None:
    payload = {
        "ts": _now_iso(),
        "actor": actor,
        "event": event,
        "tier": tier,
        "details": details,
    }
    with EVENT_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _read_text(path: Path, default: str = "") -> str:
    if not path.exists():
        return default
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return default


def _load_event_records() -> List[Dict[str, Any]]:
    if not EVENT_LOG_PATH.exists():
        return []
    out: List[Dict[str, Any]] = []
    for raw in EVENT_LOG_PATH.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def _archive_and_trim_events(max_lines: int, keep_lines: int) -> Dict[str, int]:
    if not EVENT_LOG_PATH.exists():
        return {"before": 0, "archived": 0, "after": 0}

    lines = EVENT_LOG_PATH.read_text(encoding="utf-8-sig").splitlines()
    before = len(lines)
    if before <= max_lines:
        return {"before": before, "archived": 0, "after": before}

    keep_lines = max(1, min(keep_lines, before))
    to_archive = lines[: before - keep_lines]
    to_keep = lines[before - keep_lines :]

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_path = ARCHIVE_DIR / f"event_log_archive_{ts}.ndjson"
    archive_path.write_text("\n".join(to_archive) + "\n", encoding="utf-8")
    EVENT_LOG_PATH.write_text("\n".join(to_keep) + "\n", encoding="utf-8")

    return {"before": before, "archived": len(to_archive), "after": len(to_keep)}


def _default_registry() -> Dict[str, Any]:
    return {
        "version": "1.0",
        "project": "3D_LCE_plate",
        "controller": "Codex (GPT-5)",
        "last_updated": _now_iso(),
        "window_policy": {
            "recommended_total_windows": 4,
            "max_windows": 5,
            "topology": [
                {"window_id": "W00", "role": "control", "owner": "Codex (GPT-5)", "required": True},
                {"window_id": "W01", "role": "experiment", "owner": "unassigned", "required": True},
                {"window_id": "W02", "role": "figure", "owner": "unassigned", "required": True},
                {"window_id": "W03", "role": "manuscript", "owner": "unassigned", "required": True},
                {"window_id": "W04", "role": "qa_optional", "owner": "unassigned", "required": False},
            ],
        },
        "metrics": {
            "total_window_opens": 0,
            "active_windows": 0,
            "total_tasks_completed": 0,
        },
        "windows": {},
    }


def _load_registry() -> Dict[str, Any]:
    reg = _load_json(REG_PATH, _default_registry())
    reg.setdefault("windows", {})
    reg.setdefault("metrics", {})
    reg["metrics"].setdefault("total_window_opens", 0)
    reg["metrics"].setdefault("active_windows", 0)
    reg["metrics"].setdefault("total_tasks_completed", 0)
    return reg


def _load_task_queue() -> Dict[str, Any]:
    return _load_json(TASK_QUEUE_PATH, {"tasks": []})


def _default_inbox() -> Dict[str, Any]:
    return {
        "version": "1.0",
        "project": "3D_LCE_plate",
        "last_updated": _now_iso(),
        "assignments": [],
    }


def _load_inbox() -> Dict[str, Any]:
    inbox = _load_json(INBOX_PATH, _default_inbox())
    inbox.setdefault("assignments", [])
    inbox.setdefault("last_updated", _now_iso())
    return inbox


def _task_by_id(task_queue: Dict[str, Any], task_id: str) -> Dict[str, Any] | None:
    for t in task_queue.get("tasks", []):
        if t.get("id") == task_id:
            return t
    return None


def _next_window_id(reg: Dict[str, Any], inbox: Dict[str, Any]) -> str:
    used = set(reg.get("windows", {}).keys())
    for a in inbox.get("assignments", []):
        if a.get("status") == "pending":
            wid = a.get("window_id")
            if wid:
                used.add(wid)
    for i in range(1, 100):
        wid = f"W{i:02d}"
        if wid not in used:
            return wid
    raise SystemExit("No available window id (W01-W99 exhausted)")


def _next_assignment_id(inbox: Dict[str, Any]) -> str:
    base = datetime.now().strftime("%Y%m%d_%H%M%S")
    idx = len(inbox.get("assignments", [])) + 1
    return f"A{base}_{idx:03d}"


def _slug_text(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", text or "")
    slug = re.sub(r"_+", "_", slug).strip("._-")
    return slug or "task"


def _default_subtask_index() -> Dict[str, Any]:
    return {
        "version": "1.0",
        "project": "3D_LCE_plate",
        "last_updated": _now_iso(),
        "tasks": {},
    }


def _load_subtask_index() -> Dict[str, Any]:
    idx = _load_json(SUBTASK_INDEX_PATH, _default_subtask_index())
    idx.setdefault("tasks", {})
    idx.setdefault("last_updated", _now_iso())
    return idx


def _save_subtask_index(idx: Dict[str, Any]) -> None:
    idx["last_updated"] = _now_iso()
    _save_json(SUBTASK_INDEX_PATH, idx)


def _append_subtask_event(
    task_queue: Dict[str, Any],
    task_id: str,
    event: str,
    owner: str,
    window_id: str,
    role: str,
    details: str = "",
) -> str:
    task = _task_by_id(task_queue, task_id)
    if task is None:
        raise SystemExit(f"Task not found for subtask memory: {task_id}")

    SUBTASK_DIR.mkdir(parents=True, exist_ok=True)
    idx = _load_subtask_index()
    task_map = idx.setdefault("tasks", {})
    record = task_map.get(task_id)

    if record and record.get("path"):
        path = Path(record["path"])
    else:
        safe_title = _slug_text(str(task.get("title", "")))[:80]
        filename = f"{task_id}_{safe_title}.md"
        path = SUBTASK_DIR / filename
        header = []
        header.append(f"# Subtask Memory: {task_id}")
        header.append("")
        header.append("## Task Info")
        header.append(f"- id: {task_id}")
        header.append(f"- title: {task.get('title','')}")
        header.append(f"- tier: {task.get('tier','')}")
        header.append(f"- priority: {task.get('priority','')}")
        header.append(f"- created_at: {_now_iso()}")
        header.append("")
        header.append("## Event Timeline")
        header.append("")
        path.write_text("\n".join(header) + "\n", encoding="utf-8")

    line = (
        f"- {_now_iso()} | event={event} | owner={owner} | window={window_id} | "
        f"role={role} | status={task.get('status','')} | details={details}"
    )
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

    task_map[task_id] = {
        "path": str(path),
        "title": task.get("title", ""),
        "owner": task.get("owner", owner),
        "status": task.get("status", ""),
        "window_id": window_id,
        "updated_at": _now_iso(),
    }
    _save_subtask_index(idx)
    return str(path)


def _ensure_subtask_file(task_queue: Dict[str, Any], task_id: str) -> str:
    task = _task_by_id(task_queue, task_id)
    if task is None:
        raise SystemExit(f"Task not found for subtask file: {task_id}")

    SUBTASK_DIR.mkdir(parents=True, exist_ok=True)
    idx = _load_subtask_index()
    task_map = idx.setdefault("tasks", {})
    record = task_map.get(task_id)

    if record and record.get("path"):
        path = Path(record["path"])
        if path.exists():
            record["owner"] = task.get("owner", "")
            record["status"] = task.get("status", "")
            record["updated_at"] = _now_iso()
            _save_subtask_index(idx)
            return str(path)

    safe_title = _slug_text(str(task.get("title", "")))[:80]
    filename = f"{task_id}_{safe_title}.md"
    path = SUBTASK_DIR / filename
    header = []
    header.append(f"# Subtask Memory: {task_id}")
    header.append("")
    header.append("## Task Info")
    header.append(f"- id: {task_id}")
    header.append(f"- title: {task.get('title','')}")
    header.append(f"- tier: {task.get('tier','')}")
    header.append(f"- priority: {task.get('priority','')}")
    header.append(f"- created_at: {_now_iso()}")
    header.append("")
    header.append("## Event Timeline")
    header.append("")
    header.append(
        f"- {_now_iso()} | event=initialized_from_task_queue | owner={task.get('owner','')} | "
        f"status={task.get('status','')}"
    )
    path.write_text("\n".join(header) + "\n", encoding="utf-8")

    task_map[task_id] = {
        "path": str(path),
        "title": task.get("title", ""),
        "owner": task.get("owner", ""),
        "status": task.get("status", ""),
        "window_id": "",
        "updated_at": _now_iso(),
    }
    _save_subtask_index(idx)
    return str(path)


def _sync_subtask_index_from_queue(task_queue: Dict[str, Any]) -> int:
    created = 0
    for t in task_queue.get("tasks", []):
        task_id = t.get("id")
        if not task_id:
            continue
        idx = _load_subtask_index()
        existing = idx.get("tasks", {})
        rec = existing.get(task_id)
        rec_path = Path(rec["path"]) if rec and rec.get("path") else None
        if rec_path and rec_path.exists():
            rec["owner"] = t.get("owner", "")
            rec["status"] = t.get("status", "")
            rec["updated_at"] = _now_iso()
            _save_subtask_index(idx)
        else:
            _ensure_subtask_file(task_queue, task_id)
            created += 1
    return created


def _ensure_window(reg: Dict[str, Any], window_id: str) -> Dict[str, Any]:
    windows = reg.setdefault("windows", {})
    if window_id not in windows:
        windows[window_id] = {
            "window_id": window_id,
            "agent": "unassigned",
            "role": "unassigned",
            "skill": "paper-polisher",
            "status": "idle",
            "current_task": None,
            "opened_at": _now_iso(),
            "last_seen": _now_iso(),
            "session_opens": 0,
            "completed_tasks": 0,
            "task_history": [],
            "note": "",
        }
    return windows[window_id]


def _task_bound_window_id(
    reg: Dict[str, Any], task_id: str, exclude_window_id: Optional[str] = None
) -> Optional[str]:
    """Return window_id that currently binds task_id as current_task."""
    if not task_id:
        return None
    for wid, win in reg.get("windows", {}).items():
        if exclude_window_id and wid == exclude_window_id:
            continue
        if win.get("current_task") == task_id and win.get("status") in {"running", "idle", "pending_bootstrap"}:
            return wid
    return None


def _refresh_active_window_count(reg: Dict[str, Any]) -> None:
    count = 0
    for w in reg.get("windows", {}).values():
        if w.get("status") in {"running", "blocked", "idle"}:
            count += 1
    reg["metrics"]["active_windows"] = count


def _resolve_operator_window(args: argparse.Namespace) -> str:
    op = str(getattr(args, "operator_window", "") or "").strip()
    if op:
        return op
    env_op = os.environ.get("ORCH_OPERATOR_WINDOW_ID", "").strip()
    if env_op:
        return env_op
    arg_wid = str(getattr(args, "window_id", "") or "").strip()
    if arg_wid:
        return arg_wid
    return "UNKNOWN"


def _require_control_operator(args: argparse.Namespace, cmd_name: str) -> str:
    operator = _resolve_operator_window(args)
    if operator != CONTROL_WINDOW_ID:
        raise SystemExit(
            f"{cmd_name} is control-only. operator={operator}. "
            f"Subwindows must use report-status/whoami instead of modifying controller files."
        )
    return operator


def _window_identity(reg: Dict[str, Any], window_id: str) -> Dict[str, Any]:
    w = _ensure_window(reg, window_id)
    return {
        "window_id": w.get("window_id", window_id),
        "agent": w.get("agent", "unassigned"),
        "role": w.get("role", "unassigned"),
        "current_task": w.get("current_task"),
        "status": w.get("status", "idle"),
        "is_control": window_id == CONTROL_WINDOW_ID,
        "allowed_commands": (
            ["open-window", "register", "auto-bootstrap", "claim-task", "complete-task", "heartbeat", "summary", "compress-context"]
            if window_id == CONTROL_WINDOW_ID
            else ["whoami", "report-status"]
        ),
    }


def _write_status(reg: Dict[str, Any], task_queue: Dict[str, Any], inbox: Dict[str, Any] | None = None) -> None:
    now = _now_iso()
    metrics = reg.get("metrics", {})
    policy = reg.get("window_policy", {})
    windows = list(reg.get("windows", {}).values())
    windows.sort(key=lambda x: x.get("window_id", ""))

    lines = []
    lines.append("# Window Status Dashboard")
    lines.append("")
    lines.append(f"Last updated: {now}")
    lines.append("")
    lines.append("## Window Plan")
    lines.append(f"- Recommended total windows: {policy.get('recommended_total_windows', 4)}")
    lines.append(f"- Max windows: {policy.get('max_windows', 5)}")
    lines.append("")
    lines.append("## Global Metrics")
    lines.append(f"- Total window opens: {metrics.get('total_window_opens', 0)}")
    lines.append(f"- Active windows: {metrics.get('active_windows', 0)}")
    lines.append(f"- Total tasks completed: {metrics.get('total_tasks_completed', 0)}")
    lines.append("")
    lines.append("## Windows")
    lines.append("| Window | Agent | Role | Status | Current Task | Completed | Last Seen |")
    lines.append("|---|---|---|---|---|---:|---|")
    for w in windows:
        lines.append(
            f"| {w.get('window_id','')} | {w.get('agent','')} | {w.get('role','')} | "
            f"{w.get('status','')} | {w.get('current_task') or '-'} | {w.get('completed_tasks',0)} | {w.get('last_seen','')} |"
        )
    lines.append("")
    lines.append("## Task Queue Snapshot")
    lines.append("| Task ID | Owner | Status | Priority |")
    lines.append("|---|---|---|---|")
    for t in task_queue.get("tasks", []):
        lines.append(
            f"| {t.get('id','')} | {t.get('owner','unassigned')} | {t.get('status','todo')} | {t.get('priority','-')} |"
        )
    lines.append("")
    owner_counter = Counter()
    for t in task_queue.get("tasks", []):
        owner_counter[t.get("owner", "unassigned")] += 1
    lines.append("## Task Distribution by Owner")
    for owner, count in sorted(owner_counter.items(), key=lambda x: x[0]):
        lines.append(f"- {owner}: {count}")

    if inbox is not None:
        pending = [a for a in inbox.get("assignments", []) if a.get("status") == "pending"]
        lines.append("")
        lines.append("## Pending Window Assignments")
        lines.append("| Assign ID | Window | Agent | Role | Task | Created At |")
        lines.append("|---|---|---|---|---|---|")
        if pending:
            for a in pending:
                lines.append(
                    f"| {a.get('assign_id','')} | {a.get('window_id','')} | {a.get('target_agent','')} | "
                    f"{a.get('role','')} | {a.get('task_id') or '-'} | {a.get('created_at','')} |"
                )
        else:
            lines.append("| - | - | - | - | - | - |")

    sub_idx = _load_subtask_index()
    sub_tasks = sub_idx.get("tasks", {})
    lines.append("")
    lines.append("## Subtask Memory")
    lines.append(f"- total files: {len(sub_tasks)}")
    if sub_tasks:
        lines.append("| Task ID | Status | Owner | File |")
        lines.append("|---|---|---|---|")
        for tid in sorted(sub_tasks.keys()):
            rec = sub_tasks.get(tid, {})
            lines.append(
                f"| {tid} | {rec.get('status','')} | {rec.get('owner','')} | {Path(rec.get('path','')).name} |"
            )
    else:
        lines.append("- (none)")
    lines.append("")
    STATUS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_compact_context(
    reg: Dict[str, Any],
    task_queue: Dict[str, Any],
    inbox: Dict[str, Any],
    recent_events: List[Dict[str, Any]],
    memory_head_lines: int,
    memory_tail_lines: int,
) -> None:
    windows = list(reg.get("windows", {}).values())
    windows.sort(key=lambda x: x.get("window_id", ""))

    tasks = task_queue.get("tasks", [])
    active_tasks = [t for t in tasks if t.get("status") not in {"done", "cancelled"}]
    done_tasks = [t for t in tasks if t.get("status") == "done"]
    pending_assignments = [a for a in inbox.get("assignments", []) if a.get("status") == "pending"]
    sub_idx = _load_subtask_index()
    sub_tasks = sub_idx.get("tasks", {})

    compact = {
        "generated_at": _now_iso(),
        "controller": reg.get("controller", "unknown"),
        "window_plan": reg.get("window_policy", {}),
        "metrics": reg.get("metrics", {}),
        "locked_defaults": task_queue.get("locked_defaults", {}),
        "active_windows": [
            {
                "window_id": w.get("window_id"),
                "agent": w.get("agent"),
                "role": w.get("role"),
                "status": w.get("status"),
                "current_task": w.get("current_task"),
                "last_seen": w.get("last_seen"),
            }
            for w in windows
        ],
        "active_tasks": [
            {
                "id": t.get("id"),
                "owner": t.get("owner"),
                "status": t.get("status"),
                "priority": t.get("priority"),
            }
            for t in active_tasks
        ],
        "done_task_count": len(done_tasks),
        "subtask_memory_count": len(sub_tasks),
        "pending_assignments": [
            {
                "assign_id": a.get("assign_id"),
                "window_id": a.get("window_id"),
                "target_agent": a.get("target_agent"),
                "role": a.get("role"),
                "task_id": a.get("task_id"),
                "created_at": a.get("created_at"),
            }
            for a in pending_assignments
        ],
        "recent_events": recent_events,
    }
    COMPACT_JSON_PATH.write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    memory_text = _read_text(SHARED_MEMORY_PATH, default="")
    memory_lines = memory_text.splitlines()
    mem_head = memory_lines[: max(0, memory_head_lines)]
    mem_tail = memory_lines[-max(0, memory_tail_lines) :] if memory_tail_lines > 0 else []

    lines = []
    lines.append("# Context Compact Snapshot")
    lines.append("")
    lines.append(f"Generated at: {_now_iso()}")
    lines.append("")
    lines.append("## Locked Defaults")
    locked = task_queue.get("locked_defaults", {})
    if locked:
        for k, v in locked.items():
            lines.append(f"- {k}: {v}")
    else:
        lines.append("- (none)")

    lines.append("")
    lines.append("## Active Windows")
    lines.append("| Window | Agent | Role | Status | Task |")
    lines.append("|---|---|---|---|---|")
    for w in windows:
        lines.append(
            f"| {w.get('window_id','')} | {w.get('agent','')} | {w.get('role','')} | "
            f"{w.get('status','')} | {w.get('current_task') or '-'} |"
        )

    lines.append("")
    lines.append("## Active Tasks")
    lines.append("| Task ID | Owner | Status | Priority |")
    lines.append("|---|---|---|---|")
    for t in active_tasks:
        lines.append(
            f"| {t.get('id','')} | {t.get('owner','unassigned')} | {t.get('status','todo')} | {t.get('priority','-')} |"
        )

    lines.append("")
    lines.append("## Pending Assignments")
    lines.append("| Assign ID | Window | Agent | Role | Task |")
    lines.append("|---|---|---|---|---|")
    if pending_assignments:
        for a in pending_assignments:
            lines.append(
                f"| {a.get('assign_id','')} | {a.get('window_id','')} | {a.get('target_agent','')} | "
                f"{a.get('role','')} | {a.get('task_id') or '-'} |"
            )
    else:
        lines.append("| - | - | - | - | - |")

    lines.append("")
    lines.append("## Subtask Memory")
    lines.append(f"- total files: {len(sub_tasks)}")
    if sub_tasks:
        lines.append("| Task ID | Status | Owner | File |")
        lines.append("|---|---|---|---|")
        for tid in sorted(sub_tasks.keys()):
            rec = sub_tasks.get(tid, {})
            lines.append(
                f"| {tid} | {rec.get('status','')} | {rec.get('owner','')} | {Path(rec.get('path','')).name} |"
            )
    else:
        lines.append("- (none)")

    lines.append("")
    lines.append("## Recent Events")
    if recent_events:
        for ev in recent_events:
            lines.append(
                f"- {ev.get('ts','')} | {ev.get('actor','')} | {ev.get('event','')} | tier={ev.get('tier','')}"
            )
    else:
        lines.append("- (none)")

    lines.append("")
    lines.append("## Memory Head (trimmed)")
    lines.extend(mem_head if mem_head else ["(empty)"])
    lines.append("")
    lines.append("## Memory Tail (trimmed)")
    lines.extend(mem_tail if mem_tail else ["(empty)"])
    lines.append("")
    lines.append("## Quick Query Guide")
    lines.append("- Use this file first for fast context load.")
    lines.append("- If details are missing, open 3D_LCE_plate_project_memory.md and event_log archives.")
    lines.append("")
    COMPACT_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_whoami(args: argparse.Namespace) -> None:
    reg = _load_registry()
    ident = _window_identity(reg, args.window_id)
    ident["operator_window"] = _resolve_operator_window(args)
    ident["policy"] = {
        "control_only_writes": [
            str(TASK_QUEUE_PATH),
            str(REG_PATH),
            str(INBOX_PATH),
            str(STATUS_PATH),
            str(EVENT_LOG_PATH),
        ],
        "subwindow_write_scope": [
            str(REPORTS_DIR / f"{args.window_id}.md"),
        ],
    }
    print(json.dumps(ident, ensure_ascii=False, indent=2))


def cmd_report_status(args: argparse.Namespace) -> None:
    reg = _load_registry()
    operator = _resolve_operator_window(args)
    if operator not in {args.window_id, CONTROL_WINDOW_ID}:
        raise SystemExit(
            f"operator-window mismatch: operator={operator}, target={args.window_id}. "
            "Subwindow report can only target itself."
        )

    ident = _window_identity(reg, args.window_id)
    task_id = (args.task_id or ident.get("current_task") or "").strip()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"{args.window_id}.md"

    progress_text = ""
    if args.progress >= 0:
        progress = max(0, min(100, int(args.progress)))
        progress_text = f" | progress={progress}%"
    status_text = args.status or "running"
    outputs_text = args.outputs.strip()
    outputs_inline = f" | outputs={outputs_text}" if outputs_text else ""

    line = (
        f"- {_now_iso()} | role={ident.get('role','unassigned')} | task={task_id or '-'} | "
        f"status={status_text}{progress_text}{outputs_inline} | note={args.note.strip()}"
    )
    with report_path.open("a", encoding="utf-8") as f:
        if report_path.stat().st_size == 0:
            f.write(f"# Window Report: {args.window_id}\n\n")
            f.write("## Timeline\n\n")
        f.write(line + "\n")

    print(
        json.dumps(
            {
                "ok": True,
                "window_id": args.window_id,
                "role": ident.get("role", "unassigned"),
                "current_task": ident.get("current_task"),
                "report_path": str(report_path),
                "policy": "subwindow wrote only own report file",
            },
            ensure_ascii=False,
        )
    )


def cmd_register(args: argparse.Namespace) -> None:
    _require_control_operator(args, "register")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)
    w = _ensure_window(reg, args.window_id)
    w["agent"] = args.agent
    w["role"] = args.role
    w["skill"] = args.skill
    w["status"] = args.status
    w["last_seen"] = _now_iso()
    w["session_opens"] = int(w.get("session_opens", 0)) + 1
    if args.note:
        w["note"] = args.note

    reg["metrics"]["total_window_opens"] = int(reg["metrics"].get("total_window_opens", 0)) + 1
    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    _append_event(args.agent, "register_window", {"window_id": args.window_id, "role": args.role, "status": args.status})


def cmd_open_window(args: argparse.Namespace) -> None:
    _require_control_operator(args, "open-window")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)

    target_agent = args.agent
    if target_agent.lower().startswith("claude") and not args.confirm_claude:
        raise SystemExit("Assignment to Claude requires --confirm-claude true")
    if args.task_id:
        task = _task_by_id(tq, args.task_id)
        if task is None:
            raise SystemExit(f"Task not found in task_queue.json: {args.task_id}")

    window_id = args.window_id or _next_window_id(reg, inbox)
    assign_id = _next_assignment_id(inbox)

    # Pre-create/update window slot so dashboard can show ownership and role before bootstrap.
    w = _ensure_window(reg, window_id)
    w["agent"] = target_agent
    w["role"] = args.role
    w["skill"] = args.skill
    w["status"] = "pending_bootstrap"
    w["note"] = args.note or "pending auto-bootstrap"
    w["last_seen"] = _now_iso()

    assign = {
        "assign_id": assign_id,
        "window_id": window_id,
        "target_agent": target_agent,
        "role": args.role,
        "skill": args.skill,
        "task_id": args.task_id or "",
        "note": args.note or "",
        "status": "pending",
        "created_by": args.created_by,
        "created_at": _now_iso(),
        "claude_confirmed": bool(args.confirm_claude),
        "claimed_at": "",
        "claimed_by": "",
    }
    inbox.setdefault("assignments", []).append(assign)
    inbox["last_updated"] = _now_iso()

    subtask_file = ""
    if args.task_id:
        subtask_file = _append_subtask_event(
            task_queue=tq,
            task_id=args.task_id,
            event="assigned_pending",
            owner=target_agent,
            window_id=window_id,
            role=args.role,
            details=args.note or "",
        )

    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)
    _save_json(REG_PATH, reg)
    _save_json(INBOX_PATH, inbox)
    _write_status(reg, tq, inbox)
    _append_event(
        args.created_by,
        "open_window_assignment",
        {
            "assign_id": assign_id,
            "window_id": window_id,
            "target_agent": target_agent,
            "task_id": args.task_id or "",
            "subtask_file": subtask_file,
        },
        tier="small",
    )
    print(
        json.dumps(
            {
                "assign_id": assign_id,
                "window_id": window_id,
                "target_agent": target_agent,
                "role": args.role,
                "task_id": args.task_id or "",
                "status": "pending",
            },
            ensure_ascii=False,
        )
    )


def cmd_auto_bootstrap(args: argparse.Namespace) -> None:
    _require_control_operator(args, "auto-bootstrap")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)

    pending = [a for a in inbox.get("assignments", []) if a.get("status") == "pending"]
    if args.window_id:
        pending = [a for a in pending if a.get("window_id") == args.window_id]
    pending = [a for a in pending if a.get("target_agent") == args.agent]

    if not pending:
        _write_status(reg, tq, inbox)
        print(f"[info] no pending assignment for agent: {args.agent}")
        return

    pending.sort(key=lambda x: x.get("created_at", ""))
    assign = pending[0]
    window_id = assign.get("window_id")
    if not window_id:
        raise SystemExit("Malformed assignment: missing window_id")

    w = _ensure_window(reg, window_id)
    w["agent"] = args.agent
    w["role"] = assign.get("role", "unassigned")
    w["skill"] = args.skill
    w["status"] = "running"
    w["last_seen"] = _now_iso()
    w["session_opens"] = int(w.get("session_opens", 0)) + 1
    w["note"] = assign.get("note", "")

    task_id = assign.get("task_id", "")
    subtask_file = ""
    if task_id:
        task = _task_by_id(tq, task_id)
        if task is not None:
            bound_wid = _task_bound_window_id(reg, task_id, exclude_window_id=window_id)
            if bound_wid:
                raise SystemExit(
                    f"Task already bound to another window ({bound_wid}): {task_id}"
                )
            if task.get("status") in {"done", "cancelled"}:
                raise SystemExit(
                    f"Task is not claimable via bootstrap (status={task.get('status')}): {task_id}"
                )
            if task.get("status") == "in_progress":
                existing_owner = task.get("owner", "unassigned")
                if existing_owner != args.agent:
                    raise SystemExit(
                        f"Task already in_progress by another owner ({existing_owner}): {task_id}"
                    )
            task["owner"] = args.agent
            task["status"] = "in_progress"
            task["claimed_at"] = _now_iso()
            task.pop("completed_at", None)
            w["current_task"] = task_id
            w.setdefault("task_history", []).append(
                {"task_id": task_id, "event": "claimed_by_bootstrap", "ts": _now_iso(), "owner": args.agent}
            )
            subtask_file = _append_subtask_event(
                task_queue=tq,
                task_id=task_id,
                event="claimed_by_bootstrap",
                owner=args.agent,
                window_id=window_id,
                role=w.get("role", ""),
                details=assign.get("note", ""),
            )
        else:
            w["current_task"] = None
    else:
        w["current_task"] = None

    assign["status"] = "claimed"
    assign["claimed_at"] = _now_iso()
    assign["claimed_by"] = window_id

    inbox["last_updated"] = _now_iso()
    tq["last_updated"] = _now_iso()
    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)

    _save_json(TASK_QUEUE_PATH, tq)
    _save_json(REG_PATH, reg)
    _save_json(INBOX_PATH, inbox)
    _write_status(reg, tq, inbox)

    _append_event(
        args.agent,
        "auto_bootstrap_window",
        {
            "assign_id": assign.get("assign_id", ""),
            "window_id": window_id,
            "task_id": task_id,
            "subtask_file": subtask_file,
        },
        tier="small",
    )
    print(
        json.dumps(
            {
                "assign_id": assign.get("assign_id", ""),
                "window_id": window_id,
                "role": w.get("role", ""),
                "task_id": task_id,
                "status": "claimed",
            },
            ensure_ascii=False,
        )
    )


def cmd_claim_task(args: argparse.Namespace) -> None:
    _require_control_operator(args, "claim-task")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)
    w = _ensure_window(reg, args.window_id)
    owner = args.owner or w.get("agent", "unassigned")

    if owner.lower().startswith("claude") and not args.confirm_claude:
        raise SystemExit("Assignment to Claude requires --confirm-claude true")

    task = _task_by_id(tq, args.task_id)
    if task is None:
        raise SystemExit(f"Task not found in task_queue.json: {args.task_id}")
    if task.get("status") in {"done", "cancelled"}:
        raise SystemExit(f"Task is not claimable (status={task.get('status')}): {args.task_id}")
    if task.get("status") == "in_progress":
        current_owner = task.get("owner", "unassigned")
        if current_owner != owner:
            raise SystemExit(
                f"Task already in_progress by another owner ({current_owner}): {args.task_id}"
            )
    bound_wid = _task_bound_window_id(reg, args.task_id, exclude_window_id=args.window_id)
    if bound_wid:
        raise SystemExit(
            f"Task already bound to another window ({bound_wid}): {args.task_id}"
        )

    task["owner"] = owner
    task["status"] = "in_progress"
    task["claimed_at"] = _now_iso()
    task.pop("completed_at", None)

    w["status"] = "running"
    w["current_task"] = args.task_id
    w["last_seen"] = _now_iso()
    if args.note:
        w["note"] = args.note
    w.setdefault("task_history", []).append(
        {"task_id": args.task_id, "event": "claimed", "ts": _now_iso(), "owner": owner}
    )
    subtask_file = _append_subtask_event(
        task_queue=tq,
        task_id=args.task_id,
        event="claimed",
        owner=owner,
        window_id=args.window_id,
        role=w.get("role", ""),
        details=args.note or "",
    )

    tq["last_updated"] = _now_iso()
    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)
    _save_json(TASK_QUEUE_PATH, tq)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    _append_event(
        owner,
        "claim_task",
        {"window_id": args.window_id, "task_id": args.task_id, "subtask_file": subtask_file},
        tier="medium",
    )


def cmd_complete_task(args: argparse.Namespace) -> None:
    _require_control_operator(args, "complete-task")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)
    w = _ensure_window(reg, args.window_id)

    task = _task_by_id(tq, args.task_id)
    if task is None:
        raise SystemExit(f"Task not found in task_queue.json: {args.task_id}")
    if task.get("status") != "in_progress":
        raise SystemExit(f"Task is not in_progress, cannot complete: {args.task_id}")
    task_owner = task.get("owner", "")
    window_agent = w.get("agent", "")
    if task_owner and window_agent and task_owner != window_agent:
        raise SystemExit(
            f"Task owner mismatch: task owned by {task_owner}, window agent is {window_agent}"
        )

    task["status"] = "done"
    task["completed_at"] = _now_iso()

    w["status"] = "idle"
    w["current_task"] = None
    w["last_seen"] = _now_iso()
    w["completed_tasks"] = int(w.get("completed_tasks", 0)) + 1
    if args.note:
        w["note"] = args.note
    w.setdefault("task_history", []).append(
        {"task_id": args.task_id, "event": "completed", "ts": _now_iso(), "summary": args.summary}
    )
    subtask_file = _append_subtask_event(
        task_queue=tq,
        task_id=args.task_id,
        event="completed",
        owner=w.get("agent", ""),
        window_id=args.window_id,
        role=w.get("role", ""),
        details=args.summary,
    )

    reg["metrics"]["total_tasks_completed"] = int(reg["metrics"].get("total_tasks_completed", 0)) + 1
    tq["last_updated"] = _now_iso()
    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)
    _save_json(TASK_QUEUE_PATH, tq)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    _append_event(
        w.get("agent", "unknown"),
        "complete_task",
        {
            "window_id": args.window_id,
            "task_id": args.task_id,
            "summary": args.summary,
            "subtask_file": subtask_file,
        },
        tier="medium",
    )


def cmd_heartbeat(args: argparse.Namespace) -> None:
    _require_control_operator(args, "heartbeat")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)
    w = _ensure_window(reg, args.window_id)
    if args.status:
        w["status"] = args.status
    if args.note:
        w["note"] = args.note
    w["last_seen"] = _now_iso()
    subtask_file = ""
    current_task = w.get("current_task")
    if current_task:
        try:
            subtask_file = _append_subtask_event(
                task_queue=tq,
                task_id=current_task,
                event="heartbeat",
                owner=w.get("agent", ""),
                window_id=args.window_id,
                role=w.get("role", ""),
                details=args.note or "",
            )
        except SystemExit:
            subtask_file = ""
    reg["last_updated"] = _now_iso()
    _refresh_active_window_count(reg)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    _append_event(
        w.get("agent", "unknown"),
        "heartbeat",
        {"window_id": args.window_id, "status": w.get("status"), "note": args.note, "subtask_file": subtask_file},
    )


def cmd_summary(_: argparse.Namespace) -> None:
    # summary regenerates controller-owned status files.
    _require_control_operator(_, "summary")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)
    _refresh_active_window_count(reg)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    print(f"[ok] wrote: {STATUS_PATH}")
    print(f"[ok] registry: {REG_PATH}")


def cmd_compress_context(args: argparse.Namespace) -> None:
    _require_control_operator(args, "compress-context")
    reg = _load_registry()
    tq = _load_task_queue()
    inbox = _load_inbox()
    _sync_subtask_index_from_queue(tq)

    trim_stats = _archive_and_trim_events(
        max_lines=args.max_event_lines,
        keep_lines=args.keep_event_lines,
    )

    events = _load_event_records()
    recent = events[-max(1, args.recent_events) :] if events else []
    _refresh_active_window_count(reg)
    _save_json(REG_PATH, reg)
    _write_status(reg, tq, inbox)
    _write_compact_context(
        reg=reg,
        task_queue=tq,
        inbox=inbox,
        recent_events=recent,
        memory_head_lines=args.memory_head_lines,
        memory_tail_lines=args.memory_tail_lines,
    )

    _append_event(
        actor=reg.get("controller", "Codex (GPT-5)"),
        event="compress_context",
        details={
            "trim_stats": trim_stats,
            "compact_md": str(COMPACT_MD_PATH),
            "compact_json": str(COMPACT_JSON_PATH),
        },
        tier="small",
    )
    print(f"[ok] compact snapshot: {COMPACT_MD_PATH}")
    print(f"[ok] compact json: {COMPACT_JSON_PATH}")
    print(f"[ok] trim stats: {trim_stats}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Multi-window orchestration for paper-polisher.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_open = sub.add_parser("open-window", help="Create pending window assignment for auto-bootstrap.")
    p_open.add_argument("--role", required=True, help="Window role, e.g., experiment/figure/manuscript")
    p_open.add_argument("--agent", required=True, help="Target agent")
    p_open.add_argument("--task-id", default="", help="Optional task id in task_queue.json")
    p_open.add_argument("--window-id", default="", help="Optional fixed window id; otherwise auto-alloc")
    p_open.add_argument("--skill", default="paper-polisher")
    p_open.add_argument("--note", default="")
    p_open.add_argument("--created-by", default="Codex (GPT-5)")
    p_open.add_argument("--confirm-claude", default="false", choices=["true", "false"])
    p_open.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_open.set_defaults(func=cmd_open_window)

    p_auto = sub.add_parser("auto-bootstrap", help="Claim pending assignment for this agent on window startup.")
    p_auto.add_argument("--agent", required=True, help="Current agent")
    p_auto.add_argument("--skill", default="paper-polisher")
    p_auto.add_argument("--window-id", default="", help="Optional specific window id")
    p_auto.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_auto.set_defaults(func=cmd_auto_bootstrap)

    p_register = sub.add_parser("register", help="Register/open a new window session.")
    p_register.add_argument("--window-id", required=True, help="Window id, e.g., W01")
    p_register.add_argument("--agent", required=True, help="Agent name")
    p_register.add_argument("--role", required=True, help="Window role")
    p_register.add_argument("--skill", default="paper-polisher", help="Skill name")
    p_register.add_argument("--status", default="idle", choices=["idle", "running", "blocked"])
    p_register.add_argument("--note", default="")
    p_register.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_register.set_defaults(func=cmd_register)

    p_claim = sub.add_parser("claim-task", help="Claim a task for a window and mark in_progress.")
    p_claim.add_argument("--window-id", required=True)
    p_claim.add_argument("--task-id", required=True)
    p_claim.add_argument("--owner", default="")
    p_claim.add_argument("--confirm-claude", default="false", choices=["true", "false"])
    p_claim.add_argument("--note", default="")
    p_claim.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_claim.set_defaults(func=cmd_claim_task)

    p_done = sub.add_parser("complete-task", help="Mark a task done and update window stats.")
    p_done.add_argument("--window-id", required=True)
    p_done.add_argument("--task-id", required=True)
    p_done.add_argument("--summary", required=True)
    p_done.add_argument("--note", default="")
    p_done.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_done.set_defaults(func=cmd_complete_task)

    p_beat = sub.add_parser("heartbeat", help="Update last_seen/status/note for a window.")
    p_beat.add_argument("--window-id", required=True)
    p_beat.add_argument("--status", choices=["idle", "running", "blocked"], default="")
    p_beat.add_argument("--note", default="")
    p_beat.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_beat.set_defaults(func=cmd_heartbeat)

    p_summary = sub.add_parser("summary", help="Regenerate window_status.md from current registry and queue.")
    p_summary.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_summary.set_defaults(func=cmd_summary)

    p_compact = sub.add_parser(
        "compress-context",
        help="Compact long context: rotate event log and generate compact snapshot files.",
    )
    p_compact.add_argument("--max-event-lines", type=int, default=400)
    p_compact.add_argument("--keep-event-lines", type=int, default=200)
    p_compact.add_argument("--recent-events", type=int, default=20)
    p_compact.add_argument("--memory-head-lines", type=int, default=40)
    p_compact.add_argument("--memory-tail-lines", type=int, default=40)
    p_compact.add_argument("--operator-window", default="", help="Caller window id; must be W00 for controller writes.")
    p_compact.set_defaults(func=cmd_compress_context)

    p_who = sub.add_parser("whoami", help="Print window identity and allowed commands.")
    p_who.add_argument("--window-id", required=True)
    p_who.add_argument("--operator-window", default="", help="Optional caller window id (for diagnostics).")
    p_who.set_defaults(func=cmd_whoami)

    p_report = sub.add_parser(
        "report-status",
        help="Subwindow-safe reporting (writes only to its own report file).",
    )
    p_report.add_argument("--window-id", required=True)
    p_report.add_argument("--task-id", default="", help="Optional; defaults to window current_task.")
    p_report.add_argument("--status", default="running", choices=["running", "blocked", "waiting", "done"])
    p_report.add_argument("--progress", type=int, default=-1, help="0-100, -1 means not set")
    p_report.add_argument("--note", default="", help="Short progress note")
    p_report.add_argument("--outputs", default="", help="Comma-separated output file paths")
    p_report.add_argument("--operator-window", default="", help="Caller window id; must match target window or W00.")
    p_report.set_defaults(func=cmd_report_status)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    if hasattr(args, "confirm_claude"):
        args.confirm_claude = str(args.confirm_claude).lower() == "true"
    args.func(args)


if __name__ == "__main__":
    main()
