from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import unittest
from unittest.mock import patch

import draft_hourly
from shift_schedule import shift_for


ROSTER = """LỊCH TRỰC CA — TEAM VẬN HÀNH L1 (THÁNG 12/2026)
Tuần 50 (07/12 – 13/12),Mục,T2 (07/12),T3 (08/12),T4 (09/12),T5 (10/12),T6 (11/12),T7 (12/12),CN (13/12)
"Ca tối 1
(18:00 – 00:30)",Người trực,Duc Tran,,Duc Tran
,Người back-up,,,,Duc Tran
,Ticket,#1722
"Ca đêm
(00:30 – 07:00)",Người trực,,Duc Tran
,Người back-up
,Ticket,,#1730
"""


class ShiftScheduleTest(unittest.TestCase):
    def test_overnight_causes_next_day_boundary_to_use_the_next_ticket(self):
        self.assertEqual(shift_for(ROSTER, datetime(2026, 12, 8, 0)).task_id(), 1722)
        self.assertEqual(shift_for(ROSTER, datetime(2026, 12, 8, 0, 30)).task_id(), 1730)

    def test_blank_ticket_names_the_exact_cell(self):
        shift = shift_for(ROSTER, datetime(2026, 12, 9, 19))
        with self.assertRaisesRegex(ValueError, "Ô Ticket E5 trống"):
            shift.task_id()

    def test_backup_does_not_count_as_duty(self):
        with self.assertRaisesRegex(ValueError, "Không tìm thấy ca"):
            shift_for(ROSTER, datetime(2026, 12, 10, 19))

    def test_schedule_mode_uses_start_of_shift_when_no_activity_exists(self):
        task = {
            "id": 1722,
            "author": "Duc Tran",
            "subject": "Trực ca tối",
            "comments": [],
            "description": (
                "### 2. SLA thời điểm start ca (`18:00 07/12` — mốc chốt `17:51`, "
                "lũy kế `00:00 – 17:51`)\n"
                "- **Tổng hệ thống:** `100 GD` — Thất bại **`10,0%`** (`10 GD`)."
            ),
        }
        body = """SLA PQ (SMM) theo giờ · theo dịch vụ · 07/12 (tính đến 19:00)
Tổng 200 GD · chốt 200 · chưa chốt 0
Thành công 94.0% · thất bại 6.0%
vina_data 198 93.9% 6.1%
sim_inbound 1 100.0% 0.0%
sim_outbound 1 100.0% 0.0%
GD TREO (chưa chốt > 10 phút): 0
NHÓM LỖI · 12 GD thất bại (NCC 12)
"""
        argv = ["draft_hourly.py", "--schedule", "--date", "2026-12-07", "--at", "19:00"]
        output = io.StringIO()
        with patch("sys.argv", argv), \
             patch("draft_hourly.read_shift", side_effect=lambda when: shift_for(ROSTER, when)), \
             patch("draft_hourly.read_cli", return_value=task) as read, \
             patch("draft_hourly.wait_for_report", return_value=body), \
             redirect_stdout(output), redirect_stderr(io.StringIO()):
            draft_hourly.main()
        read.assert_called_once_with("openproject_cli.py", "get", "1722", "--comments")
        self.assertIn("So với mốc `17:51`: `+100 GD`, `+2` lỗi", output.getvalue())
