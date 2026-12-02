"""未交作业截止时间解析、排序与文案格式化。"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Sequence

# 常见：截止时间:12-03 23:59 / 2026-12-03 23:59 / 作答时间: ... 至 MM-DD HH:MM
_RE_FULL = re.compile(
    r"(?P<y>\d{4})[-/.年](?P<m>\d{1,2})[-/.月](?P<d>\d{1,2})日?"
    r"[^\d]{0,8}(?P<h>\d{1,2}):(?P<min>\d{2})"
)
_RE_MD = re.compile(
    r"(?P<m>\d{1,2})[-/.月](?P<d>\d{1,2})日?"
    r"[^\d]{0,8}(?P<h>\d{1,2}):(?P<min>\d{2})"
)
_RE_RANGE_END = re.compile(
    r"至\s*(?:(?P<y>\d{4})[-/.年])?(?P<m>\d{1,2})[-/.月](?P<d>\d{1,2})日?"
    r"[^\d]{0,8}(?P<h>\d{1,2}):(?P<min>\d{2})"
)
# 列表页常见：剩余68小时12分钟 / 剩余2天3小时 / 剩余30分钟
_RE_REMAINING = re.compile(
    r"剩余\s*(?:(?P<days>\d+)\s*天)?\s*(?:(?P<hours>\d+)\s*小时)?\s*(?:(?P<minutes>\d+)\s*分钟)?"
)


def _build_dt(year: int, month: int, day: int, hour: int, minute: int) -> datetime | None:
    try:
        return datetime(year, month, day, hour, minute)
    except ValueError:
        return None


def _infer_year(month: int, day: int, hour: int, minute: int, now: datetime) -> datetime | None:
    candidates = []
    for y in (now.year - 1, now.year, now.year + 1):
        dt = _build_dt(y, month, day, hour, minute)
        if dt is not None:
            candidates.append(dt)
    if not candidates:
        return None
    return min(candidates, key=lambda dt: abs((dt - now).total_seconds()))


def parse_deadline_text(text: str, now: datetime | None = None) -> datetime | None:
    if not text:
        return None
    now = now or datetime.now()
    cleaned = text.replace("\xa0", " ").strip()

    # 优先：剩余相对时间 → 推算截止时刻
    m = _RE_REMAINING.search(cleaned)
    if m and any(m.group(g) for g in ("days", "hours", "minutes")):
        days = int(m.group("days") or 0)
        hours = int(m.group("hours") or 0)
        minutes = int(m.group("minutes") or 0)
        return now + timedelta(days=days, hours=hours, minutes=minutes)

    m = _RE_RANGE_END.search(cleaned)
    if m:
        y = m.group("y")
        month, day = int(m.group("m")), int(m.group("d"))
        hour, minute = int(m.group("h")), int(m.group("min"))
        if y:
            return _build_dt(int(y), month, day, hour, minute)
        return _infer_year(month, day, hour, minute, now)

    m = _RE_FULL.search(cleaned)
    if m:
        return _build_dt(
            int(m.group("y")),
            int(m.group("m")),
            int(m.group("d")),
            int(m.group("h")),
            int(m.group("min")),
        )

    m = _RE_MD.search(cleaned)
    if m:
        return _infer_year(
            int(m.group("m")),
            int(m.group("d")),
            int(m.group("h")),
            int(m.group("min")),
            now,
        )
    return None


def format_deadline_parts(item_or_dt: Any, now: datetime | None = None) -> tuple[str, str]:
    """返回 (YYYY-MM-DD, HH:MM)。不可靠/未知时为 ('未知', '')。"""
    if hasattr(item_or_dt, "deadline_unreliable") and getattr(item_or_dt, "deadline_unreliable"):
        return "未知", ""
    deadline_at = item_or_dt if isinstance(item_or_dt, datetime) else getattr(item_or_dt, "deadline_at", None)
    if deadline_at is None:
        return "未知", ""
    return deadline_at.strftime("%Y-%m-%d"), deadline_at.strftime("%H:%M")


def format_remaining(item_or_dt: Any, now: datetime | None = None) -> str:
    now = now or datetime.now()
    if hasattr(item_or_dt, "deadline_unreliable") and getattr(item_or_dt, "deadline_unreliable"):
        # 列表推断已截止但无具体时刻
        return "已截止（时间未知）"
    deadline_at = item_or_dt if isinstance(item_or_dt, datetime) else getattr(item_or_dt, "deadline_at", None)
    if deadline_at is None:
        return "未知"

    delta = deadline_at - now
    overdue = delta.total_seconds() < 0
    seconds = abs(int(delta.total_seconds()))
    days, rem = divmod(seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes = rem // 60

    if days > 0 and hours > 0:
        body = f"{days}天{hours}小时"
    elif days > 0:
        body = f"{days}天"
    elif hours > 0 and minutes > 0:
        body = f"{hours}小时{minutes}分钟"
    elif hours > 0:
        body = f"{hours}小时"
    elif minutes > 0:
        body = f"{minutes}分钟"
    else:
        body = "不足1分钟"

    return f"已截止{body}" if overdue else body


def is_overdue(item: Any, now: datetime | None = None) -> bool:
    """已截止（含列表推断已截止但时刻不可靠）。"""
    now = now or datetime.now()
    if getattr(item, "deadline_unreliable", False):
        return True
    dt = getattr(item, "deadline_at", None)
    if dt is None:
        return False
    return dt <= now


def is_open(item: Any, now: datetime | None = None) -> bool:
    """未截止且仍可提交：必须有可靠截止时间，且严格晚于现在。"""
    now = now or datetime.now()
    if getattr(item, "deadline_unreliable", False):
        return False
    dt = getattr(item, "deadline_at", None)
    if dt is None:
        return False
    return dt > now


def is_deadline_unknown(item: Any) -> bool:
    """无可靠截止时间，且不能判定为已截止。"""
    if getattr(item, "deadline_unreliable", False):
        return False
    return getattr(item, "deadline_at", None) is None


def split_pending(
    items: Sequence[Any], now: datetime | None = None
) -> tuple[list[Any], list[Any], list[Any]]:
    """拆成 (已截止, 未截止可提交, 截止未知)。各组内部按紧迫度排序。"""
    now = now or datetime.now()
    overdue = [i for i in items if is_overdue(i, now=now)]
    open_items = [i for i in items if is_open(i, now=now)]
    unknown = [i for i in items if is_deadline_unknown(i)]
    return rank_pending(overdue, now=now), rank_pending(open_items, now=now), rank_pending(unknown, now=now)


def rank_pending(items: Sequence[Any], now: datetime | None = None) -> list[Any]:
    """已截止优先（越早截止越靠前），未截止按剩余升序，无截止沉底。"""
    now = now or datetime.now()

    def sort_key(item: Any) -> tuple:
        dt = getattr(item, "deadline_at", None)
        if dt is None and not getattr(item, "deadline_unreliable", False):
            return (2, 0, getattr(item, "course_name", ""), getattr(item, "title", ""))
        remaining = 0.0
        if dt is not None:
            remaining = (dt - now).total_seconds()
        if remaining < 0 or getattr(item, "deadline_unreliable", False):
            return (0, remaining, getattr(item, "course_name", ""), getattr(item, "title", ""))
        return (1, remaining, getattr(item, "course_name", ""), getattr(item, "title", ""))

    return sorted(items, key=sort_key)


def apply_list_deadlines(items: Sequence[Any], now: datetime | None = None) -> None:
    now = now or datetime.now()
    for item in items:
        if getattr(item, "deadline_at", None) is None and getattr(item, "deadline", ""):
            item.deadline_at = parse_deadline_text(item.deadline, now=now)
            item.deadline_unreliable = False
