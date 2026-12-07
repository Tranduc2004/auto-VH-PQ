"""Read the duty roster and resolve the OpenProject ticket for a report."""

import csv
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import io
import re
from urllib.error import URLError
from urllib.request import urlopen


OPERATOR = "Duc Tran"
TASK_URL_PREFIX = "https://tasks.phuongquan.vn/projects/van-hanh/work_packages/"
SCHEDULE_URL = (
    "https://docs.google.com/spreadsheets/d/"
    "1aU5HmF0M7qHzBqK0jALrATTEHVsdPSVPCGb8yhNf7L4/export?format=csv&gid=616345323"
)


class NoScheduledShift(ValueError):
    """No primary shift for the operator covers the requested time."""


@dataclass(frozen=True)
class Shift:
    start: datetime
    end: datetime
    ticket_cell: str
    ticket: str
    name: str = "Ca trực"

    def task_id(self):
        if not self.ticket:
            raise ValueError(f"Ô Ticket {self.ticket_cell} trống. Hãy điền #ID của task trực ca.")
        match = re.fullmatch(r"#?([1-9]\d*)", self.ticket)
        if not match:
            match = re.fullmatch(re.escape(TASK_URL_PREFIX) + r"([1-9]\d*)/activity", self.ticket)
        if not match:
            raise ValueError(f"Ô Ticket {self.ticket_cell} cần ID hoặc URL task Vận Hành")
        return int(match[1])


def cell(row, column):
    return row[column].strip() if column < len(row) else ""


def day_columns(row, month, year):
    days = {}
    for column in range(2, 9):
        header = re.search(r"\((\d{2})/(\d{2})\)$", cell(row, column))
        if not header:
            raise ValueError("Thiếu ngày ở dòng tiêu đề tuần trong lịch trực")
        day, day_month = map(int, header.groups())
        day_year = year + (month - day_month > 6) - (day_month - month > 6)
        days[column] = date(day_year, day_month, day)
    return days


def shift_for(csv_text, when):
    rows = list(csv.reader(io.StringIO(csv_text)))
    heading = re.search(r"THÁNG\s+(\d{1,2})/(\d{4})", cell(rows[0], 0)) if rows else None
    if not heading:
        raise ValueError("CSV không có tiêu đề tháng của lịch trực")
    month, year = map(int, heading.groups())
    days = {}
    matches = []
    for index, row in enumerate(rows):
        label = cell(row, 0)
        if label.startswith("Tuần ") and cell(row, 1) == "Mục":
            days = day_columns(row, month, year)
        if cell(row, 1) != "Người trực":
            continue
        for column, day in days.items():
            if day not in (when.date(), when.date() - timedelta(days=1)):
                continue
            if cell(row, column).casefold() != OPERATOR.casefold():
                continue
            hours = re.search(r"(\d{2}:\d{2})\s*[–-]\s*(\d{2}:\d{2})", label)
            if not hours:
                raise ValueError(f"Thiếu giờ ca ở dòng {index + 1} của lịch trực")
            start, end = (datetime.combine(day, time.fromisoformat(hour)) for hour in hours.groups())
            if end < start:
                end += timedelta(days=1)
            if not start <= when < end:
                continue
            ticket_index = index + 2
            if ticket_index >= len(rows) or cell(rows[ticket_index], 1) != "Ticket":
                raise ValueError(f"Thiếu dòng Ticket cho ca ở dòng {index + 1}")
            ticket_cell = f"{chr(ord('A') + column)}{ticket_index + 1}"
            matches.append(Shift(start, end, ticket_cell, cell(rows[ticket_index], column),
                                 label.splitlines()[0]))

    if not matches:
        raise NoScheduledShift(f"Không tìm thấy ca của {OPERATOR} lúc {when:%H:%M %d/%m/%Y}")
    if len(matches) > 1:
        raise ValueError(f"Tìm thấy nhiều ca trùng giờ của {OPERATOR} lúc {when:%H:%M %d/%m/%Y}")
    return matches[0]


def read_shift(when):
    try:
        with urlopen(SCHEDULE_URL, timeout=20) as response:
            csv_text = response.read().decode("utf-8-sig")
    except (URLError, TimeoutError, UnicodeError) as error:
        raise ValueError(f"Không đọc được CSV lịch trực: {error}") from error
    return shift_for(csv_text, when)
