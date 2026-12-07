"""Draft the four-section OpenProject description at the start of a shift."""

import argparse
from datetime import datetime, time, timedelta
import re

from draft_hourly import HEADER, read_cli, sla_lines
from oncall_automation import OPENPROJECT, current_time, task_matches_shift
from shift_schedule import TASK_URL_PREFIX, read_shift


STOCK_HEADER = re.compile(
    r"^Tồn SIM du lịch inbound theo kho đối tác \(WHN\) — (\d{2}/\d{2}) (\d{2}:\d{2})$"
)
SHIFT_HOURS = re.compile(r"\b(\d{2}/\d{2})\s+(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})\b")
OPENING_DATA_WINDOW = timedelta(minutes=30)


def ends_at(task, start):
    match = SHIFT_HOURS.search(task["subject"])
    if not match:
        return False
    day, begins, ends = match.groups()
    if ends != start.strftime("%H:%M"):
        return False
    end_day = start.date() - timedelta(days=ends < begins)
    return day == end_day.strftime("%d/%m")


def previous_task(shift, task_id):
    candidates = []
    for day in (shift.start.date(), shift.start.date() - timedelta(days=1)):
        tasks = read_cli(
            OPENPROJECT, "list", "--project", "van-hanh", "--search", day.strftime("%d/%m"),
            "--limit", "100",
        )
        candidates.extend(task for task in tasks if task["id"] != task_id
                          and "[TEST]" not in task["subject"] and ends_at(task, shift.start))
    ids = {task["id"] for task in candidates}
    if len(ids) != 1:
        return None
    return read_cli(OPENPROJECT, "get", str(ids.pop()), "--comments")


def latest_snapshot(messages, header, start):
    reports = {}
    for message in messages:
        body = message.get("text") or ""
        match = header.fullmatch(body.partition("\n")[0])
        if not match or match[1] != start.strftime("%d/%m"):
            continue
        sent = datetime.fromisoformat(message["date"][:19])
        if sent.date() != start.date() or sent > start + timedelta(minutes=5):
            continue
        cutoff = datetime.combine(start.date(), time.fromisoformat(match[2]))
        if start - OPENING_DATA_WINDOW <= cutoff <= start:
            reports.setdefault(cutoff, set()).add(body)
    if not reports:
        return None, None
    cutoff = max(reports)
    if len(reports[cutoff]) != 1:
        return cutoff, None
    return cutoff, reports[cutoff].pop()


def handover_lines(task):
    if task is None:
        return ["### 1. Bàn giao từ ca trước",
                "- Chưa xác định được duy nhất task ca trước. Cần xác nhận ID để bổ sung."]
    heading = (f"### 1. Bàn giao từ ca trước ([#{task['id']}]"
               f"({TASK_URL_PREFIX}{task['id']}/activity) — {task['subject']})")
    for activity in sorted(task["comments"], key=lambda item: item["createdAt"] or "", reverse=True):
        comment = activity.get("comment") or ""
        if not comment.startswith("### Tổng kết kết ca"):
            continue
        section = re.search(
            r"^#### 3\. [^\n]*[Bb]àn giao[^\n]*\n(.*?)(?=^#{1,4} |\Z)",
            comment, re.MULTILINE | re.DOTALL,
        )
        if section and section[1].strip():
            return [heading, section[1].strip()]
    return [heading, "- Chưa đọc được mục bàn giao cuối ca từ Activity của task này."]


def opening_draft(shift, handover_task, sla_messages, stock_messages):
    sla_at, sla = latest_snapshot(sla_messages, HEADER, shift.start)
    stock_at, stock = latest_snapshot(stock_messages, STOCK_HEADER, shift.start)
    lines = [*handover_lines(handover_task), ""]
    sla_heading = f"### 2. SLA thời điểm start ca (`{shift.start:%H:%M %d/%m}`"
    if sla:
        sla_heading += f" — mốc chốt `{sla_at:%H:%M}`, lũy kế `00:00 – {sla_at:%H:%M}`"
    lines.append(sla_heading + ")")
    if sla:
        try:
            _, _, summary = sla_lines(sla)
        except ValueError as error:
            lines.append(f"- Cần kiểm tra báo cáo SLA nguồn. {error}.")
        else:
            lines.extend(summary)
            groups = re.findall(r"^\s*(\d+)\s+\d+%\s+(NCC|WHN|SMM)\s+([^\n]+)", sla, re.MULTILINE)
            if groups:
                detail = ", ".join(f"`{count} GD` {label.strip()} ({level})"
                                   for count, level, label in groups)
                lines.append(f"- **Nhóm lỗi theo báo cáo bot:** {detail}.")
    else:
        lines.append("- Chưa có báo cáo SLA duy nhất trong 30 phút trước mốc vào ca.")
    lines.append("")

    if stock:
        lines.append(f"### 3. Tình trạng kho SIM Inbound thời điểm start ca (`{stock_at:%H:%M %d/%m}`)")
        if "Mọi ngăn kho đang bán đều đủ hàng." in stock.splitlines():
            lines.append("- Theo báo cáo WHN, mọi ngăn kho đang bán đều đủ hàng.")
            lines.append("- Báo cáo này chưa nêu số kho có ngưỡng hoặc số mục lệch đếm.")
        else:
            lines.append("- Đã tìm thấy báo cáo WHN. Cần đối chiếu chi tiết cảnh báo kho trong nguồn.")
    else:
        lines.extend(["### 3. Tình trạng kho SIM Inbound thời điểm start ca",
                      "- Chưa có báo cáo kho duy nhất trong 30 phút trước mốc vào ca."])

    lines.extend([
        "",
        f"### 4. Kế hoạch / Đầu việc theo dõi trong {shift.name.lower()} "
        f"`{shift.start:%d/%m}` (`{shift.start:%H:%M} – {shift.end:%H:%M}`)",
        "- Theo dõi SLA của `vina_data`, `sim_inbound`, `sim_outbound` và tình trạng kho SIM Inbound.",
        "- Đối chiếu và tiếp tục các việc đã xác nhận ở mục bàn giao.",
        f"- Chốt SLA và chuẩn bị bàn giao lúc `{shift.end:%H:%M %d/%m}`.",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", type=datetime.fromisoformat, help="Ngày giờ Việt Nam thuộc ca")
    parser.add_argument("--handover-task", type=int, help="ID task ca trước nếu có nhiều ứng viên")
    args = parser.parse_args()
    if args.at and args.at.tzinfo is not None:
        parser.error("--at dùng giờ Việt Nam không kèm múi giờ")
    try:
        shift = read_shift(args.at or current_time())
        task_id = shift.task_id()
        task = read_cli(OPENPROJECT, "get", str(task_id))
        if not task_matches_shift(task, shift):
            raise ValueError(f"Task #{task_id} trong lịch không khớp tác giả, dự án hoặc giờ ca")
        if args.handover_task:
            handover = read_cli(OPENPROJECT, "get", str(args.handover_task), "--comments")
            if handover["project"] != "Vận Hành" or not ends_at(handover, shift.start):
                raise ValueError("Task bàn giao không kết thúc vào giờ bắt đầu ca")
        else:
            handover = previous_task(shift, task_id)
        sla = read_cli("telegram_reader.py", "read", "--search", "SLA PQ (SMM) theo giờ", "--limit", "40")
        stock = read_cli("telegram_reader.py", "read", "--search", "Tồn SIM du lịch inbound theo kho đối tác",
                         "--limit", "40")
        print(opening_draft(shift, handover, sla["messages"], stock["messages"]))
    except (ValueError, KeyError) as error:
        parser.exit(1, f"Lỗi: {error}\n")


if __name__ == "__main__":
    main()
