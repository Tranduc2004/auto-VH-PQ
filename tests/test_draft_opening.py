from datetime import datetime
import unittest

from draft_opening import STOCK_HEADER, ends_at, latest_snapshot, opening_draft
from shift_schedule import Shift


class DraftOpeningTest(unittest.TestCase):
    start = datetime(2026, 12, 7, 7)
    shift = Shift(start, datetime(2026, 12, 7, 18), "C19", "#1721", "Ca hành chính")
    message = {
        "date": "2026-12-07 07:00:30",
        "text": "Tồn SIM du lịch inbound theo kho đối tác (WHN) — 07/12 07:00\n"
                "Mọi ngăn kho đang bán đều đủ hàng.",
    }

    def test_handover_at_midnight_comes_from_previous_calendar_day(self):
        task = {"subject": "Trực ca tối 1 06/12 18:00 – 00:30"}
        self.assertTrue(ends_at(task, datetime(2026, 12, 7, 0, 30)))
        self.assertFalse(ends_at(task, datetime(2026, 12, 8, 0, 30)))

    def test_conflicting_snapshots_are_not_used(self):
        conflicting = {**self.message, "text": self.message["text"] + "\nCó cảnh báo mới."}
        cutoff, report = latest_snapshot([self.message, conflicting], STOCK_HEADER, self.start)
        self.assertEqual(cutoff, self.start)
        self.assertIsNone(report)

    def test_opening_keeps_all_four_sections_and_discloses_missing_data(self):
        output = opening_draft(self.shift, None, [], [self.message])
        self.assertEqual(sum(line.startswith("### ") for line in output.splitlines()), 4)
        self.assertIn("Chưa xác định được duy nhất task ca trước", output)
        self.assertIn("Chưa có báo cáo SLA", output)
        self.assertIn("mọi ngăn kho đang bán đều đủ hàng", output)
        self.assertNotIn("0 kho", output)
