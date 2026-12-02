"""Windows Toast 通知。"""

from __future__ import annotations

import subprocess
import sys
from typing import Sequence

from chaoxing import HomeworkItem
from priority import format_deadline_parts, format_remaining


def _toast_winotify(title: str, message: str, duration: str = "long") -> bool:
    try:
        from winotify import Notification, audio

        toast = Notification(
            app_id="学习通作业提醒",
            title=title,
            msg=message,
            duration=duration,
        )
        toast.set_audio(audio.Default, loop=False)
        toast.show()
        return True
    except Exception:
        return False


def _toast_powershell(title: str, message: str) -> bool:
    """回退：系统托盘气球提示（不依赖额外模块）。"""
    safe_title = title.replace("'", "''")
    safe_msg = message.replace("'", "''")
    script = f"""
Add-Type -AssemblyName System.Windows.Forms
$n = New-Object System.Windows.Forms.NotifyIcon
$n.Icon = [System.Drawing.SystemIcons]::Information
$n.Visible = $true
$n.BalloonTipTitle = '{safe_title}'
$n.BalloonTipText = '{safe_msg}'
$n.ShowBalloonTip(8000)
Start-Sleep -Seconds 9
$n.Dispose()
"""
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            timeout=20,
        )
        return True
    except Exception:
        return False


def notify(title: str, message: str) -> None:
    if _toast_winotify(title, message):
        return
    if _toast_powershell(title, message):
        return
    print(f"[{title}] {message}", file=sys.stderr)


def format_pending_message(items: Sequence[HomeworkItem], max_items: int = 2) -> str:
    """格式化弹窗；items 应为「未截止可提交」列表（已排序），只展示前 max_items 条。"""
    if not items:
        return "当前没有未截止的未交作业。"

    max_items = max(1, min(int(max_items), 2))
    show = list(items[:max_items])
    blocks: list[str] = []
    for idx, item in enumerate(show, start=1):
        date_s, time_s = format_deadline_parts(item)
        if date_s == "未知":
            deadline_line = "截止：未知"
        else:
            deadline_line = f"截止：{date_s} {time_s}".rstrip()
        remaining = format_remaining(item)
        blocks.append(
            f"{idx}. {item.course_name}｜{item.title}\n"
            f"{deadline_line}\n"
            f"剩余：{remaining}"
        )

    body = "\n\n".join(blocks)
    rest = len(items) - len(show)
    if rest > 0:
        body += f"\n\n另有 {rest} 项未完成"
    return body


def notify_pending(items: Sequence[HomeworkItem], max_items: int = 2) -> None:
    body = format_pending_message(items, max_items=max_items)
    notify("学习通作业提醒", body)


def notify_empty(overdue: int = 0, unknown: int = 0) -> None:
    parts = ["当前没有未截止、仍可提交的作业。"]
    if overdue or unknown:
        parts.append(f"已截止 {overdue} 项，截止未知 {unknown} 项。")
        parts.append("请运行 listall.cmd 查看全部。")
    notify("学习通作业提醒", "\n".join(parts))


def notify_error(reason: str) -> None:
    notify("学习通检查失败", reason[:180])
