from contextlib import redirect_stderr
from datetime import date, time
import io
import unittest
from unittest.mock import patch

from draft_hourly import ReportNotFound, wait_for_report


class WaitForReportTest(unittest.TestCase):
    day = date(2026, 12, 7)
    hour = time(10)
    body = "SLA PQ (SMM) theo giờ · theo dịch vụ · 07/12 (tính đến 10:00)"

    def test_returns_late_report_after_retry(self):
        responses = [
            {"messages": []},
            {"messages": [{"date": "2026-12-07 10:01:00", "text": self.body}]},
        ]
        with patch("draft_hourly.read_cli", side_effect=responses) as read, \
             patch("draft_hourly.sleep") as pause, redirect_stderr(io.StringIO()):
            result = wait_for_report(self.day, self.hour, 60, 30)
        self.assertEqual(result, self.body)
        self.assertEqual(read.call_count, 2)
        pause.assert_called_once_with(30)

    def test_stops_when_wait_expires(self):
        with patch("draft_hourly.read_cli", return_value={"messages": []}) as read, \
             patch("draft_hourly.monotonic", side_effect=[0, 0, 3]), \
             patch("draft_hourly.sleep") as pause, redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(ReportNotFound, "sau khi chờ 3s"):
                wait_for_report(self.day, self.hour, 3, 30)
        self.assertEqual(read.call_count, 2)
        pause.assert_called_once_with(3)

    def test_does_not_retry_conflicting_reports(self):
        responses = {"messages": [
            {"date": "2026-12-07 10:01:00", "text": self.body + "\nA"},
            {"date": "2026-12-07 10:02:00", "text": self.body + "\nB"},
        ]}
        with patch("draft_hourly.read_cli", return_value=responses) as read, \
             patch("draft_hourly.sleep") as pause:
            with self.assertRaisesRegex(ValueError, "nhiều báo cáo SLA khác nhau"):
                wait_for_report(self.day, self.hour, 60, 30)
        read.assert_called_once()
        pause.assert_not_called()
