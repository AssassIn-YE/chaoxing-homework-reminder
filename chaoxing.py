"""学习通课程与未交作业拉取（只读）。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx
from bs4 import BeautifulSoup

from priority import apply_list_deadlines, parse_deadline_text, rank_pending

PENDING_STATUS = re.compile(r"未交|未提交|未完成")


@dataclass
class Course:
    name: str
    course_id: str
    class_id: str
    cpi: str


@dataclass
class HomeworkItem:
    course_name: str
    title: str
    status: str
    deadline: str = ""
    deadline_at: datetime | None = None
    detail_url: str = ""
    time_not_over: bool | None = None
    # 列表推断已截止但无可靠时刻：排序当已截止，展示写「未知」
    deadline_unreliable: bool = False


def _sleep_ms(ms: int) -> None:
    if ms > 0:
        time.sleep(ms / 1000.0)


def fetch_courses(client: httpx.Client) -> list[Course]:
    """优先 JSON 接口，失败则回退 HTML 课程列表。"""
    courses = _courses_from_json(client)
    if courses:
        return courses
    return _courses_from_html(client)


def _courses_from_json(client: httpx.Client) -> list[Course]:
    resp = client.get(
        "https://mooc1-api.chaoxing.com/mycourse/backclazzdata",
        params={"view": "json", "mcode": ""},
    )
    try:
        data = resp.json()
    except Exception:
        return []

    channel_list = data.get("channelList") or []
    courses: list[Course] = []
    for ch in channel_list:
        content = ch.get("content") or {}
        if not isinstance(content, dict):
            continue

        roletype = content.get("roletype")
        if roletype is not None:
            try:
                if int(roletype) != 3:
                    continue
            except (TypeError, ValueError):
                pass

        course_data = content.get("course") or {}
        raw_list = course_data.get("data") if isinstance(course_data, dict) else None
        course_info = raw_list[0] if isinstance(raw_list, list) and raw_list else {}
        if not isinstance(course_info, dict):
            course_info = {}

        course_id = str(course_info.get("id") or content.get("courseId") or "")
        class_id = str(content.get("id") or content.get("clazzId") or "")
        cpi = str(content.get("cpi") or course_info.get("cpi") or "")
        name = str(
            course_info.get("name")
            or content.get("name")
            or ch.get("cname")
            or "未命名课程"
        )

        if not course_id.isdigit() or not class_id.isdigit():
            continue

        courses.append(Course(name=name, course_id=course_id, class_id=class_id, cpi=cpi))

    seen: set[tuple[str, str]] = set()
    unique: list[Course] = []
    for c in courses:
        key = (c.course_id, c.class_id)
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    return unique


def _courses_from_html(client: httpx.Client) -> list[Course]:
    ts = int(time.time() * 1000)
    resp = client.get(
        "https://mooc2-ans.chaoxing.com/visit/courses/list",
        params={"v": ts, "rss": 1, "start": 0, "size": 500},
    )
    resp.encoding = "utf-8"
    html = resp.text
    soup = BeautifulSoup(html, "lxml")

    courses: list[Course] = []
    for a in soup.select('a[href*="stucoursemiddle"]'):
        href = a.get("href") or ""
        title = (a.get("title") or a.get_text(strip=True) or "未命名课程").strip()
        parsed = urlparse(href)
        qs = parse_qs(parsed.query)
        course_id = (qs.get("courseid") or qs.get("courseId") or [""])[0]
        class_id = (qs.get("clazzid") or qs.get("classId") or [""])[0]
        cpi = (qs.get("cpi") or [""])[0]
        if course_id and class_id:
            courses.append(Course(name=title, course_id=course_id, class_id=class_id, cpi=cpi))

    if not courses:
        links = re.findall(r'href="(https?://[^"]*stucoursemiddle\?[^"]+)"', html)
        titles = re.findall(r'title="([^"]+)"', html)
        for title, link in zip(titles, links):
            parsed = urlparse(link)
            qs = parse_qs(parsed.query)
            course_id = (qs.get("courseid") or qs.get("courseId") or [""])[0]
            class_id = (qs.get("clazzid") or qs.get("classId") or [""])[0]
            cpi = (qs.get("cpi") or [""])[0]
            if course_id and class_id:
                courses.append(Course(name=title, course_id=course_id, class_id=class_id, cpi=cpi))

    seen: set[tuple[str, str]] = set()
    unique: list[Course] = []
    for c in courses:
        key = (c.course_id, c.class_id)
        if key in seen:
            continue
        seen.add(key)
        unique.append(c)
    return unique


def fetch_work_enc(client: httpx.Client, course: Course) -> tuple[str, str]:
    """返回 (workEnc, pageEnc)。"""
    resp = client.get(
        "https://mooc1.chaoxing.com/visit/stucoursemiddle",
        params={
            "courseid": course.course_id,
            "clazzid": course.class_id,
            "cpi": course.cpi or "0",
            "ismooc2": "1",
            "v": "2",
        },
    )
    resp.encoding = "utf-8"
    html = resp.text
    soup = BeautifulSoup(html, "lxml")

    def hidden(eid: str) -> str:
        el = soup.find("input", id=eid) or soup.find("input", attrs={"name": eid})
        if el and el.get("value"):
            return str(el["value"])
        m = re.search(rf'(?:id|name)="{eid}"[^>]*value="([^"]*)"', html)
        if m:
            return m.group(1)
        m = re.search(rf'name="{eid}"\s+value="([^"]*)"', html)
        return m.group(1) if m else ""

    work_enc = hidden("workEnc")
    page_enc = hidden("enc")
    if not work_enc:
        m = re.search(r"workEnc['\"]?\s*[:=]\s*['\"]([a-f0-9]{32})['\"]", html, re.I)
        if m:
            work_enc = m.group(1)
    if not work_enc:
        m = re.search(r"enc=([a-f0-9]{32})", html, re.I)
        if m:
            work_enc = m.group(1)
    return work_enc, page_enc


def fetch_homework_page(
    client: httpx.Client,
    course: Course,
    work_enc: str,
    page_enc: str = "",
    page_num: int = 1,
) -> tuple[list[HomeworkItem], int]:
    ts = int(time.time() * 1000)
    params: dict[str, Any] = {
        "courseId": course.course_id,
        "classId": course.class_id,
        "cpi": course.cpi or "0",
        "enc": work_enc,
        "pageNum": page_num,
        "ut": "s",
        "t": ts,
        "isdisplaytable": "2",
    }
    if page_enc:
        params["stuenc"] = page_enc

    urls = [
        "https://mooc1.chaoxing.com/mooc-ans/mooc2/work/list",
        "https://mooc1.chaoxing.com/mooc2/work/list",
    ]
    html = ""
    for url in urls:
        resp = client.get(url, params=params, headers={"X-Requested-With": "XMLHttpRequest"})
        resp.encoding = "utf-8"
        html = resp.text
        if "无权限" not in html and html.strip():
            break

    soup = BeautifulSoup(html, "lxml")
    items: list[HomeworkItem] = []
    now = datetime.now()

    for li in soup.select("li[data]"):
        title_el = li.select_one(".overHidden2") or li.select_one(".workName")
        status_el = li.select_one(".status")
        time_el = li.select_one(".time")
        title = title_el.get_text(strip=True) if title_el else ""
        status = status_el.get_text(strip=True) if status_el else ""
        deadline = time_el.get_text(strip=True) if time_el else ""
        detail_url = (li.get("data") or "").strip()
        time_not_over = None
        if time_el is not None:
            classes = time_el.get("class") or []
            time_not_over = "notOver" in classes
        if not title:
            aria = li.get("aria-label") or ""
            parts = [p.strip() for p in aria.replace("\xa0", " ").split(";") if p.strip()]
            if parts:
                title = parts[0]
            if len(parts) > 1 and not status:
                status = parts[1]
        if title:
            item = HomeworkItem(
                course_name=course.name,
                title=title,
                status=status,
                deadline=deadline,
                detail_url=detail_url,
                time_not_over=time_not_over,
            )
            item.deadline_at = parse_deadline_text(deadline, now=now) if deadline else None
            # 有 .time 但已过期样式：标为已截止（时刻可能仍可从文案解析）
            if item.deadline_at is None and time_not_over is False:
                item.deadline_unreliable = True
                item.deadline_at = now - timedelta(days=1)
            items.append(item)

    if not items:
        for m in re.finditer(r'<li[^>]*data="([^"]*)"[^>]*aria-label="([^"]*)"', html):
            detail_url = m.group(1).strip()
            parts = [p.strip() for p in m.group(2).replace("\xa0", " ").split(";") if p.strip()]
            if not parts:
                continue
            title = parts[0]
            status = parts[1] if len(parts) > 1 else ""
            items.append(
                HomeworkItem(
                    course_name=course.name,
                    title=title,
                    status=status,
                    detail_url=detail_url,
                )
            )

    total_pages = 1
    paging = soup.find(id="page")
    if paging:
        max_page = 1
        for li in paging.find_all("li"):
            classes = " ".join(li.get("class") or [])
            if "xl-prevPage" in classes or "xl-nextPage" in classes:
                continue
            try:
                num = int(li.get_text(strip=True))
            except ValueError:
                continue
            if num > max_page:
                max_page = num
        total_pages = max_page

    return items, total_pages


def fetch_deadline_from_detail(client: httpx.Client, url: str, now: datetime | None = None) -> datetime | None:
    if not url:
        return None
    now = now or datetime.now()
    try:
        resp = client.get(url)
        resp.encoding = "utf-8"
        html = resp.text
    except Exception:
        return None

    soup = BeautifulSoup(html, "lxml")
    candidates = []
    for sel in (".hpInfo", ".workInfo", ".answerInfo", ".time", ".deadLine"):
        for el in soup.select(sel):
            candidates.append(el.get_text(" ", strip=True))
    # 全文里找「至」截止段
    candidates.append(html[:8000])
    for text in candidates:
        dt = parse_deadline_text(text, now=now)
        if dt is not None:
            return dt
    return None


def enrich_missing_deadlines(
    client: httpx.Client,
    items: list[HomeworkItem],
    delay_ms: int = 500,
    limit: int = 12,
) -> None:
    """对缺少可靠截止时间的未交项，尝试详情页补全（有上限，避免过慢/风控）。"""
    now = datetime.now()
    apply_list_deadlines(items, now=now)
    need = [
        i
        for i in items
        if i.detail_url and (i.deadline_at is None or i.deadline_unreliable)
    ]
    # 优先补「疑似已截止」的，便于把真正紧迫的排到前面
    need.sort(key=lambda i: (0 if i.deadline_unreliable else 1, i.course_name, i.title))
    need = need[: max(0, limit)]
    for idx, item in enumerate(need):
        if idx > 0:
            _sleep_ms(delay_ms)
        dt = fetch_deadline_from_detail(client, item.detail_url, now=now)
        if dt is not None:
            item.deadline_at = dt
            item.deadline = dt.strftime("%Y-%m-%d %H:%M")
            item.deadline_unreliable = False


def collect_pending_homework(
    client: httpx.Client,
    delay_ms: int = 800,
    max_courses: int | None = None,
) -> list[HomeworkItem]:
    courses = fetch_courses(client)
    if max_courses is not None:
        courses = courses[:max_courses]

    pending: list[HomeworkItem] = []
    for idx, course in enumerate(courses):
        if idx > 0:
            _sleep_ms(delay_ms)
        try:
            work_enc, page_enc = fetch_work_enc(client, course)
        except Exception:
            continue
        if not work_enc:
            continue

        page = 1
        total_pages = 1
        while page <= total_pages:
            if page > 1:
                _sleep_ms(max(300, delay_ms // 2))
            try:
                items, total_pages = fetch_homework_page(
                    client, course, work_enc, page_enc=page_enc, page_num=page
                )
            except Exception:
                break
            for item in items:
                if PENDING_STATUS.search(item.status or ""):
                    pending.append(item)
            page += 1

    enrich_missing_deadlines(client, pending, delay_ms=max(300, delay_ms // 2))
    return rank_pending(pending)
