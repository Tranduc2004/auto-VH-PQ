from datetime import datetime
import unittest
from unittest.mock import patch

from draft_hourly import ActivityAlreadyExists
from oncall_automation import post_hourly, ticket_registration
from shift_schedule import Shift


class OncallAutomationTest(unittest.TestCase):
    start = datetime(2026, 12, 7, 18)
    end = datetime(2026, 12, 8, 0, 30)
    now = datetime(2026, 12, 7, 19, 5)
    task = {
        "id": 1722, "author": "Duc Tran", "project": "Vận Hành",
        "subject": "[OPERATION] Trực ca tối 1 07/12 18:00 - 00:30 - Duc Tran",
    }

    def test_registration_proposes_only_the_blank_ticket_cell(self):
        shift = Shift(self.start, self.end, "C22", "")
        with patch("oncall_automation.read_shift", return_value=shift), \
             patch("oncall_automation.read_cli", side_effect=[[self.task], self.task]):
            result = ticket_registration(self.now, None)
        self.assertEqual(result, {
            "cell": "C22",
            "task_id": 1722,
            "formula": '=HYPERLINK("https://tasks.phuongquan.vn/projects/van-hanh/work_packages/1722/activity";"#1722")',
            "already_registered": False,
        })

    def test_registration_preserves_occupied_ticket(self):
        shift = Shift(self.start, self.end, "C22", "#1234")
        with patch("oncall_automation.read_shift", return_value=shift), \
             patch("oncall_automation.read_cli", return_value=self.task):
            with self.assertRaisesRegex(ValueError, "C22 đã có dữ liệu"):
                ticket_registration(self.now, 1722)

    def test_existing_hourly_activity_never_posts(self):
        shift = Shift(self.start, self.end, "C22", "#1722")
        with patch("oncall_automation.read_shift", return_value=shift), \
             patch("oncall_automation.task_baseline", side_effect=ActivityAlreadyExists("Trùng mốc")), \
             patch("oncall_automation.read_cli") as request:
            self.assertEqual(post_hourly(self.now), "Trùng mốc")
        request.assert_not_called()

    def test_post_once_and_confirm_the_exact_activity(self):
        shift = Shift(self.start, self.end, "C22", "#1722")
        comments = {"comments": [{"id": 42, "comment": "Nội dung SLA đã xác minh"}]}
        with patch("oncall_automation.read_shift", return_value=shift), \
             patch("oncall_automation.current_time", return_value=self.now), \
             patch("oncall_automation.task_baseline", return_value=(self.task, (self.start.time(), 100, 2))), \
             patch("oncall_automation.wait_for_report", return_value="Số liệu nguồn"), \
             patch("oncall_automation.draft", return_value="Nội dung SLA đã xác minh"), \
             patch("oncall_automation.read_cli", side_effect=[{}, comments]) as request:
            self.assertIn("Activity #42", post_hourly(self.now))
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[1:], ("comment", "1722", "--file", "-"))
        self.assertEqual(request.call_args_list[1].args[1:], ("get", "1722", "--comments"))
