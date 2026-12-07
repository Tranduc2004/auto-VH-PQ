"""Prepare a clickable Ticket-cell task ID or post the current hourly Activity."""

import argparse
from datetime import datetime
import fcntl
import json
from pathlib import Path
import re
from subprocess import TimeoutExpired
from tempfile import gettempdir
from zoneinfo import ZoneInfo

from draft_hourly import ActivityAlreadyExists, draft, read_cli, task_baseline, wait_for_report
from shift_schedule import NoScheduledShift, OPERATOR, TASK_URL_PREFIX, read_shift


VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")
OPENPROJECT = "openproject_cli.py"


def current_time():
    return datetime.now(VIETNAM).replace(tzinfo=None)


def task_matches_shift(task, shift):
    hours = (
        rf"\b{shift.start:%d/%m}\s+{shift.start:%H:%M}"
        rf"\s*[–-]\s*{shift.end:%H:%M}\b"
    )
    return (
        task["author"] == OPERATOR
        and task["project"] == "Vận Hành"
        and re.search(hours, task["subject"]) is not None
    )


def ticket_registration(when, task_id):
    shift = read_shift(when)
    if task_id is None:
        tasks = read_cli(
            OPENPROJECT, "list", "--project", "van-hanh", "--search",
            shift.start.strftime("%d/%m"), "--limit", "100",
        )
        tasks = [task for task in tasks if task_matches_shift(task, shift)]
        if len(tasks) != 1:
            raise ValueError(f"Tìm thấy {len(tasks)} task phù hợp. Cần ID hoặc link task bạn vừa tạo.")
        task_id = tasks[0]["id"]
    task = read_cli(OPENPROJECT, "get", str(task_id))
    if not task_matches_shift(task, shift):
        raise ValueError(f"Task #{task_id} phải do {OPERATOR} tạo trong Vận Hành và có đúng giờ ca")
    if shift.ticket:
        try:
            existing_id = shift.task_id()
        except ValueError as error:
            raise ValueError(f"Ô Ticket {shift.ticket_cell} đã có dữ liệu") from error
        if existing_id != task_id:
            raise ValueError(f"Ô Ticket {shift.ticket_cell} đã có dữ liệu")
    url = f"{TASK_URL_PREFIX}{task_id}/activity"
    return {
        "cell": shift.ticket_cell,
        "task_id": task_id,
        "formula": f'=HYPERLINK("{url}";"#{task_id}")',
        "already_registered": bool(shift.ticket),
    }


def post_hourly(now):
    mark = now.replace(minute=0, second=0, microsecond=0)
    if mark.hour == 0:
        return "Bỏ qua 00:00 vì mốc này dùng mẫu chốt SLA toàn ngày."
    try:
        shift = read_shift(now)
    except NoScheduledShift as error:
        return str(error)
    if not shift.start < mark < shift.end:
        return "Mốc hiện tại nằm ngoài các mốc cập nhật trong ca."
    if not shift.ticket:
        return f"Bỏ qua vì ô Ticket {shift.ticket_cell} trống."

    task_id = shift.task_id()
    day, at = mark.date(), mark.time()
    try:
        task, _ = task_baseline(task_id, day, at, shift)
        if not task_matches_shift(task, shift):
            raise ValueError(f"Task #{task_id} có tác giả, dự án hoặc giờ ca không khớp lịch")
        body = wait_for_report(day, at, wait_seconds=180, poll_seconds=30)
        # The roster and comments can change while the bot is preparing its report.
        if current_time() >= shift.end or read_shift(now) != shift:
            raise ValueError("Ca đã kết thúc hoặc ô Ticket đã thay đổi trong lúc chờ")
        task, baseline = task_baseline(task_id, day, at, shift)
        if not task_matches_shift(task, shift):
            raise ValueError(f"Task #{task_id} không còn khớp ca trực")
    except ActivityAlreadyExists as error:
        return str(error)

    comment = draft(body, day, at, *baseline, test="[TEST]" in task["subject"])
    post_error = None
    try:
        read_cli(OPENPROJECT, "comment", str(task_id), "--file", "-", input_text=comment)
    except (ValueError, TimeoutExpired) as error:
        post_error = error
    observed = read_cli(OPENPROJECT, "get", str(task_id), "--comments")
    posted = [item["id"] for item in observed["comments"] if (item["comment"] or "").strip() == comment]
    if len(posted) != 1:
        if post_error:
            raise ValueError(f"Chưa xác nhận được Activity trên task #{task_id}: {post_error}")
        raise ValueError(f"Không xác minh được duy nhất một Activity mới trên task #{task_id}")
    return f"Đã đăng và xác minh Activity #{posted[0]} trên task #{task_id} cho mốc {mark:%H:%M %d/%m}."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--register", nargs="?", const=0, type=int, metavar="ID",
                      help="Xác minh task và in ô Ticket cùng công thức liên kết cần ghi")
    mode.add_argument("--post-hourly", action="store_true", help="Đăng mốc giờ hiện tại nếu đủ dữ liệu")
    parser.add_argument("--at", type=datetime.fromisoformat,
                        help="Chọn ngày giờ Việt Nam của ca khi xác minh ticket")
    args = parser.parse_args()
    if args.at is not None and (args.post_hourly or args.at.tzinfo is not None):
        parser.error("--at chỉ dùng với --register và giờ Việt Nam không kèm múi giờ")
    try:
        if args.post_hourly:
            lock_path = Path(gettempdir()) / "openproject-assistant-hourly.lock"
            with lock_path.open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                print(post_hourly(current_time()))
        else:
            result = ticket_registration(args.at or current_time(), args.register or None)
            print(json.dumps(result, ensure_ascii=False))
    except (ValueError, TimeoutExpired) as error:
        parser.exit(1, f"Lỗi: {error}\n")


if __name__ == "__main__":
    main()
