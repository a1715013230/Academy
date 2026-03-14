"""
进度可视化脚本
用法: python progress_report.py [path_to_progress.md]
输出当前学习进度的文本摘要
"""
import re
import sys
from pathlib import Path

def parse_progress(filepath: str) -> dict:
    text = Path(filepath).read_text(encoding="utf-8")

    counts = {
        "done": len(re.findall(r"- \[x\]", text)),
        "in_progress": len(re.findall(r"- \[~\]", text)),
        "blocked": len(re.findall(r"- \[!\]", text)),
        "todo": len(re.findall(r"- \[ \]", text)),
    }
    counts["total"] = sum(counts.values())

    # Extract current week
    current_week = "Unknown"
    m = re.search(r"\*\*当前周\*\*:\s*(.+)", text)
    if m:
        current_week = m.group(1).strip()

    # Extract next step
    next_step = "Unknown"
    m = re.search(r"\*\*下一步\*\*:\s*(.+)", text)
    if m:
        next_step = m.group(1).strip()

    # Extract last study date
    last_date = "Unknown"
    m = re.search(r"\*\*上次学习\*\*:\s*(.+)", text)
    if m:
        last_date = m.group(1).strip()

    return {
        "counts": counts,
        "current_week": current_week,
        "next_step": next_step,
        "last_date": last_date,
    }

def render_bar(done: int, total: int, width: int = 30) -> str:
    if total == 0:
        return "[" + " " * width + "] 0%"
    filled = int(width * done / total)
    pct = int(100 * done / total)
    return "[" + "#" * filled + "-" * (width - filled) + f"] {pct}%"

def main():
    default = str(Path(__file__).parent.parent / "assets" / "memory" / "progress.md")
    filepath = sys.argv[1] if len(sys.argv) > 1 else default

    data = parse_progress(filepath)
    c = data["counts"]

    print("=" * 50)
    print("  LLM Study Progress Report")
    print("=" * 50)
    print()
    print(f"  Current Week : {data['current_week']}")
    print(f"  Last Study   : {data['last_date']}")
    print(f"  Next Step    : {data['next_step']}")
    print()
    print(f"  Progress     : {render_bar(c['done'], c['total'])}")
    print(f"  Done: {c['done']}  In Progress: {c['in_progress']}  Blocked: {c['blocked']}  Todo: {c['todo']}")
    print()
    print("=" * 50)

if __name__ == "__main__":
    main()
