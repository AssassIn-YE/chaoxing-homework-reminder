#!/usr/bin/env python3
"""学习通本机作业提醒：只弹「未截止、仍可提交」的未交作业。"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from auth import AuthError, authenticate, cookie_summary
from chaoxing import collect_pending_homework
from notify import notify_empty, notify_error, notify_pending
from priority import format_deadline_parts, format_remaining, split_pending

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
UNLOCK_STAMP = LOG_DIR / "last_unlock_run.txt"


def setup_logging() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / "run.log", encoding="utf-8"),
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


def unlock_in_cooldown(cooldown_minutes: int) -> bool:
    if cooldown_minutes <= 0 or not UNLOCK_STAMP.exists():
        return False
    try:
        text = UNLOCK_STAMP.read_text(encoding="utf-8").strip()
        last = datetime.fromisoformat(text)
    except Exception:
        return False
    return datetime.now() - last < timedelta(minutes=cooldown_minutes)


def touch_unlock_stamp() -> None:
    LOG_DIR.mkdir(exist_ok=True)
    UNLOCK_STAMP.write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")


def run(config_path: Path, source: str = "manual") -> int:
    setup_logging()
    log = logging.getLogger("done")
    log.info("启动 source=%s（仅提醒未截止作业）", source)

    try:
        config = load_config(config_path)
    except Exception as exc:  # noqa: BLE001
        notify_error(str(exc))
        log.error("%s", exc)
        return 2

    delay_ms = int(config.get("request_delay_ms", 800) or 800)
    max_items = int(config.get("notify_max_items", 2) or 2)
    max_items = max(1, min(max_items, 2))
    notify_when_empty = bool(config.get("notify_when_empty", False))
    cooldown = int(config.get("unlock_cooldown_minutes", 15) or 15)

    if source == "unlock" and unlock_in_cooldown(cooldown):
        log.info("解锁冷却中（%d 分钟），跳过本次检查", cooldown)
        return 0

    client = None
    try:
        client = authenticate(config, BASE_DIR)
        log.info("鉴权成功 (%s)", cookie_summary(client))
        pending = collect_pending_homework(client, delay_ms=delay_ms)
        overdue, open_items, unknown = split_pending(pending)
        log.info(
            "未交合计 %d：未截止 %d / 已截止 %d / 截止未知 %d",
            len(pending),
            len(open_items),
            len(overdue),
            len(unknown),
        )
        log.info("弹窗仅使用「未截止」列表（已截止不弹）")
        for item in open_items[:10]:
            date_s, time_s = format_deadline_parts(item)
            rem = format_remaining(item)
            log.info(
                "  [%s] %s｜%s | 截止=%s %s | %s",
                item.status,
                item.course_name,
                item.title,
                date_s,
                time_s,
                rem,
            )

        if open_items:
            notify_pending(open_items, max_items=max_items)
        else:
            # 无未截止时也给结果提示，避免以为脚本没跑
            notify_empty(overdue=len(overdue), unknown=len(unknown))

        if source == "unlock":
            touch_unlock_stamp()
        return 0
    except AuthError as exc:
        notify_error(str(exc))
        log.error("鉴权失败: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        notify_error(f"请求失败: {exc}")
        log.exception("运行失败")
        return 1
    finally:
        if client is not None:
            client.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="学习通未截止作业弹窗提醒")
    parser.add_argument(
        "-c",
        "--config",
        default=str(BASE_DIR / "config.yaml"),
        help="配置文件路径（默认: ./config.yaml）",
    )
    parser.add_argument(
        "--source",
        choices=("manual", "unlock", "schedule"),
        default="manual",
        help="触发来源：manual / unlock / schedule",
    )
    args = parser.parse_args()
    raise SystemExit(run(Path(args.config), source=args.source))


if __name__ == "__main__":
    main()
