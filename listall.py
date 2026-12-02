#!/usr/bin/env python3
"""查看全部未完成作业（已截止 / 未截止分开显示）。不弹窗，不影响 done.py。"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml

from auth import AuthError, authenticate, cookie_summary
from chaoxing import HomeworkItem, collect_pending_homework
from priority import format_deadline_parts, format_remaining, split_pending

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
OUT_FILE = LOG_DIR / "all_pending.txt"


def setup_logging() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / "listall.log", encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def load_config(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(
            f"找不到配置文件: {path}\n请复制 config.example.yaml 为 config.yaml 并填写。"
        )
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError("config.yaml 格式无效")
    return data


def _format_item(idx: int, item: HomeworkItem) -> str:
    date_s, time_s = format_deadline_parts(item)
    if date_s == "未知":
        deadline_line = "截止：未知"
    else:
        deadline_line = f"截止：{date_s} {time_s}".rstrip()
    remaining = format_remaining(item)
    return (
        f"{idx}. {item.course_name}｜{item.title}\n"
        f"   {deadline_line}\n"
        f"   剩余：{remaining}"
    )


def _format_section(title: str, items: list[HomeworkItem]) -> str:
    lines = [title, "-" * len(title)]
    if not items:
        lines.append("（无）")
        return "\n".join(lines)
    for idx, item in enumerate(items, start=1):
        lines.append(_format_item(idx, item))
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_report(
    overdue: list[HomeworkItem],
    open_items: list[HomeworkItem],
    unknown: list[HomeworkItem],
) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total = len(overdue) + len(open_items) + len(unknown)
    header = (
        f"学习通全部未完成作业\n"
        f"生成时间：{now}\n"
        f"合计：{total} 项"
        f"（已截止 {len(overdue)} / 未截止 {len(open_items)} / 截止未知 {len(unknown)}）\n"
    )
    parts = [
        header,
        _format_section("一、已截止但未完成", overdue),
        "",
        _format_section("二、还未截止、仍可提交", open_items),
    ]
    if unknown:
        parts.extend(["", _format_section("三、截止时间未知", unknown)])
    parts.append("")
    parts.append("说明：本文件仅供查看；弹窗提醒请运行 done.py（只提醒未截止作业）。")
    return "\n".join(parts)


def run(config_path: Path, open_notepad: bool = True) -> int:
    setup_logging()
    log = logging.getLogger("listall")

    try:
        config = load_config(config_path)
    except Exception as exc:  # noqa: BLE001
        log.error("%s", exc)
        return 2

    delay_ms = int(config.get("request_delay_ms", 800) or 800)
    client = None
    try:
        client = authenticate(config, BASE_DIR)
        log.info("鉴权成功 (%s)", cookie_summary(client))
        pending = collect_pending_homework(client, delay_ms=delay_ms)
        overdue, open_items, unknown = split_pending(pending)
        report = build_report(overdue, open_items, unknown)

        LOG_DIR.mkdir(exist_ok=True)
        OUT_FILE.write_text(report, encoding="utf-8")
        print(report)
        log.info("已写入 %s", OUT_FILE)

        if open_notepad and OUT_FILE.exists():
            try:
                subprocess.Popen(["notepad.exe", str(OUT_FILE)], close_fds=True)
            except Exception as exc:  # noqa: BLE001
                log.warning("无法打开记事本: %s", exc)
        return 0
    except AuthError as exc:
        log.error("鉴权失败: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        log.exception("运行失败: %s", exc)
        return 1
    finally:
        if client is not None:
            client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="查看全部未完成作业（已截止/未截止分开）")
    parser.add_argument(
        "-c",
        "--config",
        default=str(BASE_DIR / "config.yaml"),
        help="配置文件路径（默认: ./config.yaml）",
    )
    parser.add_argument(
        "--no-notepad",
        action="store_true",
        help="只打印/写文件，不打开记事本",
    )
    args = parser.parse_args()
    raise SystemExit(run(Path(args.config), open_notepad=not args.no_notepad))


if __name__ == "__main__":
    main()
