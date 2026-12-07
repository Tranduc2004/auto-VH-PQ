"""Render an OpenProject Activity draft from telegram_reader.py JSON."""
import argparse
from datetime import date, datetime, time
import json
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic, sleep

from shift_schedule import OPERATOR, read_shift


HEADER = re.compile(
    r"^SLA PQ \(SMM\) theo giờ · theo dịch vụ · (\d{2}/\d{2}) "
    r"\(tính đến (\d{2}:\d{2})\)$"
)
ACTIVITY_HEADING = re.compile(
    r"^### (?:\[TEST\] )?Cập nhật tình trạng hệ thống lúc "
    r"`(\d{2}:\d{2}) (\d{2}/\d{2})(?:/(\d{4}))?`"
    r" \(lũy kế `00:00 [–-] \1`\)", re.MULTILINE
)
BASE_DIR = Path(__file__).resolve().parent
SERVICES = ("vina_data", "sim_inbound", "sim_outbound")


class ReportNotFound(ValueError):
    """The Telegram read succeeded but the requested report is absent."""


class ActivityAlreadyExists(ValueError):
    """The task already has an hourly Activity for the requested report."""


def number(value):
    return format(value, ",").replace(",", ".")


def report_at(messages, day, hour):
    label = (day.strftime("%d/%m"), hour.strftime("%H:%M"))
    candidates = []
    for message in messages:
        body = message.get("text") or ""
        header = HEADER.fullmatch(body.partition("\n")[0])
        if header and header.groups() == label and message["date"].startswith(day.isoformat()):
            candidates.append(body)

    if not candidates:
        raise ReportNotFound(f"Thiếu báo cáo SLA cho {label[1]} {label[0]}")
    if len(set(candidates)) > 1:
        raise ValueError(f"Có nhiều báo cáo SLA khác nhau cho {label[1]} {label[0]}")
    return candidates[0]


def required_match(pattern, body, field):
    match = re.search(pattern, body, re.MULTILINE)
    if match is None:
        raise ValueError(f"Báo cáo thiếu trường {field}")
    return match.groups()


def totals(body):
    total, closed, pending = map(int, required_match(
        r"^Tổng (\d+) GD · chốt (\d+) · chưa chốt (\d+)\s*$", body, "tổng GD"
    ))
    failed, = required_match(
        r"^NHÓM LỖI · (\d+) GD thất bại\b", body, "số GD thất bại"
    )
    failed = int(failed)
    if total != closed + pending or failed > closed:
        raise ValueError("Số liệu tổng, đã chốt, chưa chốt hoặc thất bại không khớp")
    return total, closed, pending, failed


def activity_totals(body, field):
    total, failed = required_match(
        r"^- \*\*Tổng hệ thống:\*\* `([\d.]+) GD`[^\n]*?"
        r"Thất bại \*\*`[\d,.]+%`\*\* \(`([\d.]+)(?: GD)?`",
        body, field,
    )
    return int(total.replace(".", "")), int(failed.replace(".", ""))


def start_of_shift(task, shift, at):
    description = task.get("description") or ""
    section = re.search(
        r"^### 2\. SLA thời điểm start ca \(`"
        + re.escape(shift.start.strftime("%H:%M %d/%m"))
        + r"`[^\n]*lũy kế `00:00 [–-] (\d{2}:\d{2})`[^\n]*\n"
        r"(.*?)(?=^### |\Z)",
        description, re.MULTILINE | re.DOTALL,
    )
    if section:
        cutoff = time.fromisoformat(section[1])
        if cutoff <= shift.start.time() and cutoff < at:
            return (cutoff, *activity_totals(section[2], "tổng GD và số lỗi đầu ca"))
    raise ValueError(f"Task #{task['id']} chưa có mốc SLA đầu ca phù hợp trong mô tả")


def previous_activity(task, day, at, shift=None):
    candidates = []
    for activity in task["comments"]:
        body = activity.get("comment") or ""
        heading = ACTIVITY_HEADING.search(body)
        if not heading:
            continue
        hour, calendar_day, year = heading.groups()
        if calendar_day != day.strftime("%d/%m"):
            continue
        if (year or activity["createdAt"][:4]) != str(day.year):
            continue
        moment = time.fromisoformat(hour)
        if moment == at:
            raise ActivityAlreadyExists(f"Task #{task['id']} đã có Activity lúc {hour} {calendar_day}")
        if moment < at and (shift is None or datetime.combine(day, moment) >= shift.start):
            candidates.append((moment, body))
    if not candidates:
        if shift is not None and shift.start.date() == day:
            return start_of_shift(task, shift, at)
        raise ValueError(f"Task #{task['id']} thiếu Activity trước {at:%H:%M} cùng ngày")

    previous = max(moment for moment, _ in candidates)
    matching = {body for moment, body in candidates if moment == previous}
    if len(matching) != 1:
        raise ValueError(f"Task #{task['id']} có Activity khác nhau cùng mốc {previous:%H:%M}")
    return (previous, *activity_totals(matching.pop(), "tổng GD và số lỗi của Activity trước"))


def task_baseline(task_id, day, at, shift):
    task = read_cli("openproject_cli.py", "get", str(task_id), "--comments")
    if shift is not None and task["author"] != OPERATOR:
        raise ValueError(f"Task #{task_id} trong ô {shift.ticket_cell} không do {OPERATOR} tạo")
    return task, previous_activity(task, day, at, shift)


def read_cli(script, *arguments, input_text=None):
    result = subprocess.run(
        [sys.executable, "-B", str(BASE_DIR / script), *arguments],
        cwd=BASE_DIR, capture_output=True, text=True, timeout=30, input=input_text,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip() or f"{script} không đọc được dữ liệu")
    return json.loads(result.stdout)


def wait_for_report(day, at, wait_seconds, poll_seconds):
    deadline = monotonic() + wait_seconds
    announced = False
    while True:
        source = read_cli("telegram_reader.py", "read", "--limit", "40",
                          "--search", "SLA PQ (SMM) theo giờ")
        try:
            return report_at(source["messages"], day, at)
        except ReportNotFound as error:
            remaining = deadline - monotonic()
            if remaining <= 0:
                if wait_seconds:
                    raise ReportNotFound(f"{error} sau khi chờ {wait_seconds}s") from error
                raise
            if not announced:
                print(f"{error}. Đang chờ tối đa {wait_seconds}s.", file=sys.stderr)
                announced = True
            sleep(min(poll_seconds, remaining))


def sla_lines(body):
    total, closed, pending, failed = totals(body)
    success_rate, failure_rate = required_match(
        r"^Thành công ([\d.]+%) · thất bại ([\d.]+%)\s*$", body, "tỷ lệ SLA"
    )
    if not closed or abs(float(failure_rate.rstrip("%")) - failed * 100 / closed) > 0.051:
        raise ValueError("Số lỗi trên bảng nhóm lỗi không khớp tỷ lệ SLA đã chốt")

    lines = [
        f"- **Tổng hệ thống:** `{number(total)} GD` · đã chốt `{number(closed)} GD` "
        f"· chưa chốt `{number(pending)} GD`. Thành công **`{success_rate.replace('.', ',')}`** "
        f"(`{number(closed - failed)} GD`) | Thất bại **`{failure_rate.replace('.', ',')}`** "
        f"(`{number(failed)} GD`).",
    ]
    for service in SERVICES:
        count, success, failure = required_match(
            rf"^{service}[ \t]+(\d+)[ \t]+([\d.]+%)[ \t]+([\d.]+%)",
            body, service,
        )
        lines.append(
            f"- **`{service}`:** `{number(int(count))} GD` · thành công "
            f"`{success.replace('.', ',')}` · thất bại `{failure.replace('.', ',')}`."
        )
    stalled, = required_match(
        r"^GD TREO \(chưa chốt > 10 phút\): (\d+)\b", body, "GD treo"
    )
    lines.append(f"- **GD treo trên 10 phút:** `{stalled} GD`.")
    return total, failed, lines


def draft(body, day, at, previous, old_total, old_failed, *, test=False):
    total, failed, lines = sla_lines(body)
    lines[0] += (f" So với mốc `{previous:%H:%M}`: "
                 f"`{total - old_total:+d} GD`, `{failed - old_failed:+d}` lỗi.")
    hour = at.strftime("%H:%M")
    heading = (f"### {'[TEST] ' if test else ''}Cập nhật tình trạng hệ thống lúc "
               f"`{hour} {day:%d/%m/%Y}` (lũy kế `00:00 – {hour}`)")
    return "\n".join([heading, *lines])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", required=True, type=date.fromisoformat)
    parser.add_argument("--at", required=True, type=time.fromisoformat)
    baseline = parser.add_mutually_exclusive_group(required=True)
    baseline.add_argument("--task", type=int, help="Đọc Activity trước đó trên OpenProject")
    baseline.add_argument("--schedule", action="store_true",
                          help="Tra ca Duc Tran và lấy ID task từ ô Ticket trên Google Sheets")
    baseline.add_argument("--previous", type=time.fromisoformat,
                          help="Đọc cả hai mốc Telegram từ JSON trên stdin")
    parser.add_argument("--wait-seconds", type=int, default=0,
                        help="Số giây thử lại khi báo cáo chưa xuất hiện (--task hoặc --schedule)")
    parser.add_argument("--poll-seconds", type=int, default=30,
                        help="Số giây giữa các lần đọc lại Telegram (mặc định 30)")
    args = parser.parse_args()
    if args.wait_seconds < 0 or args.poll_seconds <= 0:
        parser.error("--wait-seconds phải >= 0 và --poll-seconds phải > 0")
    if args.wait_seconds and args.previous is not None:
        parser.error("--wait-seconds cần --task hoặc --schedule để đọc lại Telegram")
    try:
        shift = None
        task_id = args.task
        if args.schedule:
            if args.at.tzinfo is not None:
                parser.error("--at dùng giờ Việt Nam dạng HH:MM")
            shift = read_shift(datetime.combine(args.date, args.at))
            task_id = shift.task_id()
            print(f"Ca {shift.start:%H:%M %d/%m} – {shift.end:%H:%M %d/%m}, "
                  f"ô {shift.ticket_cell}, task #{task_id}.", file=sys.stderr)
        if task_id is not None:
            task, (previous, old_total, old_failed) = task_baseline(task_id, args.date, args.at, shift)
            body = wait_for_report(args.date, args.at, args.wait_seconds, args.poll_seconds)
            if args.wait_seconds:
                task, (previous, old_total, old_failed) = task_baseline(task_id, args.date, args.at, shift)
            test = "[TEST]" in task["subject"]
        else:
            previous = args.previous
            if previous >= args.at:
                raise ValueError("--previous phải trước --at trong cùng ngày")
            source = json.load(sys.stdin)
            old_total, _, _, old_failed = totals(report_at(source["messages"], args.date, previous))
            body = report_at(source["messages"], args.date, args.at)
            test = False
        print(draft(body, args.date, args.at, previous, old_total, old_failed, test=test))
    except subprocess.TimeoutExpired as error:
        parser.exit(1, f"Lỗi: Hết thời gian đọc dữ liệu từ {Path(error.cmd[2]).name}\n")
    except (ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Lỗi: {error}\n")


if __name__ == "__main__":
    main()
