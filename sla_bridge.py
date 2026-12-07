"""Serve a narrow, authenticated Telegram SLA bridge on the Mac loopback interface."""

import argparse
from datetime import date, time
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import subprocess
import sys
from threading import Lock
from urllib.parse import parse_qs, urlsplit

from draft_hourly import HEADER, ReportNotFound, report_at
from telegram_reader import SLA_BOT_USERNAMES

BASE_DIR = Path(__file__).resolve().parent
SUMMARY_LINE = re.compile(
    r"^(?:SLA PQ \(SMM\) theo giờ · theo dịch vụ · .*|"
    r"Tổng \d+ GD · chốt \d+ · chưa chốt \d+|"
    r"Thành công [\d.]+% · thất bại [\d.]+%|"
    r"(?:vina_data|sim_inbound|sim_outbound)\s+\d+\s+[\d.]+%\s+[\d.]+%|"
    r"GD TREO \(chưa chốt > 10 phút\): \d+|"
    r"NHÓM LỖI · \d+ GD thất bại)"
)


def reader(*arguments):
    result = subprocess.run(
        [sys.executable, "-B", str(BASE_DIR / "telegram_reader.py"), *arguments],
        cwd=BASE_DIR, capture_output=True, text=True, timeout=60,
    )
    if result.returncode:
        if result.stderr.startswith("Lỗi: Đã gửi lệnh SLA"):
            raise ReportNotFound()
        if result.stderr.startswith(("Lỗi: Vừa gửi lệnh SLA", "Lỗi: Đang có một yêu cầu SLA")):
            raise BlockingIOError()
        raise RuntimeError("Không đọc được Telegram.")
    return json.loads(result.stdout)


def read_snapshot(day, hour):
    result = reader("read", "--limit", "40", "--search", "SLA PQ (SMM) theo giờ")
    if result["groupTitle"] != "VH_PQ" or result["filteredBot"].casefold() not in SLA_BOT_USERNAMES:
        raise RuntimeError("Nguồn Telegram không khớp.")
    messages = [item for item in result["messages"]
                if (item["senderUsername"] or "").casefold() in SLA_BOT_USERNAMES]
    body = report_at(messages, day, hour)
    message = next(item for item in messages if item["text"] == body
                   and item["date"].startswith(day.isoformat()))
    return {"group": "VH_PQ", "sender": "anipm_bot", "messageId": message["id"],
            "date": day.isoformat(), "hour": hour.strftime("%H:%M"), "report": body}


def sanitize(snapshot):
    """Return aggregate lines only, leaving transaction-level details in Telegram."""
    body = snapshot["report"]
    header = HEADER.fullmatch(body.partition("\n")[0])
    if not header:
        raise RuntimeError("Báo cáo SLA sai định dạng.")
    matches = (SUMMARY_LINE.match(line) for line in body.splitlines())
    return {**snapshot, "report": "\n".join(match[0] for match in matches if match)}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.handle_sla()

    def do_POST(self):
        self.handle_sla()

    def handle_sla(self):
        authorization = self.headers.get("Authorization", "").encode()
        if not compare_digest(authorization, self.server.authorization):
            self.reply(401, {"error": "Unauthorized"})
            return
        url = urlsplit(self.path)
        if self.command == "GET" and url.path == "/health" and not url.query:
            self.reply(200, {"ready": True})
            return
        if url.path != "/sla" or (self.command == "POST" and url.query):
            self.reply(404, {"error": "Not found"})
            return
        if self.command == "GET":
            params = parse_qs(url.query)
            try:
                day = date.fromisoformat(params["date"][0])
                hour = time.fromisoformat(params["hour"][0])
                if (params != {"date": [day.isoformat()], "hour": [hour.strftime("%H:%M")]}
                        or hour.tzinfo is not None):
                    raise ValueError()
            except (KeyError, ValueError):
                self.reply(400, {"error": "Invalid date or time"})
                return

        if not self.server.telegram_lock.acquire(blocking=False):
            self.reply(429, {"error": "Request in progress"})
            return
        try:
            snapshot = reader("request-sla") if self.command == "POST" else read_snapshot(day, hour)
            response = sanitize(snapshot)
        except ReportNotFound:
            self.reply(404, {"error": "SLA not found"})
        except BlockingIOError:
            self.reply(429, {"error": "Request in progress"})
        except (ValueError, RuntimeError, subprocess.TimeoutExpired):
            self.reply(502, {"error": "Telegram unavailable"})
        else:
            self.reply(200, response)
        finally:
            self.server.telegram_lock.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8769)
    args = parser.parse_args()
    if args.token_file.stat().st_mode & 0o077:
        parser.error("File khóa phải giới hạn quyền đọc ở tài khoản hiện tại.")
    token = args.token_file.read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43,}", token):
        parser.error("Khóa cầu nối phải là chuỗi URL-safe ngẫu nhiên từ 43 ký tự.")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.authorization = ("Bearer " + token).encode()
        server.telegram_lock = Lock()
        server.serve_forever()


if __name__ == "__main__":
    main()
