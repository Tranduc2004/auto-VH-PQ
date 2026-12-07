#!/usr/bin/env python3
"""Read AniPmBot reports and optionally request an SLA snapshot in VH_PQ."""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from openproject_cli import load_dotenv

VN_TZ = timezone(timedelta(hours=7))
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SESSION_PATH = BASE_DIR / "telegram_vhpq.session"
SLA_BOT_USERNAMES = frozenset({"anipmbot", "anipm_bot"})


class TelegramReaderError(RuntimeError):
    """Raised when Telegram configuration, authorization, or whitelist checks fail."""


def _parse_telegram_config(env_path: Optional[Path] = None) -> dict[str, Any]:
    """Load and validate Telegram API configuration without exposing secret values."""
    load_dotenv(env_path)
    raw_id = os.environ.get("TELEGRAM_API_ID", "").strip()
    api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
    allowed_group = os.environ.get("TELEGRAM_ALLOWED_GROUP", "VH_PQ").strip()
    allowed_bot = os.environ.get("TELEGRAM_ALLOWED_BOT", "anipm_bot").strip().lstrip("@")

    if not raw_id:
        raise TelegramReaderError("Thiếu TELEGRAM_API_ID trong file .env.")
    try:
        api_id = int(raw_id)
    except ValueError as exc:
        raise TelegramReaderError("TELEGRAM_API_ID phải là một dãy số nguyên hợp lệ.") from exc
    if api_id <= 0:
        raise TelegramReaderError("TELEGRAM_API_ID phải lớn hơn 0.")
    if not api_hash:
        raise TelegramReaderError("Thiếu TELEGRAM_API_HASH trong file .env.")
    if not allowed_group or allowed_group.casefold() in ("*", "all", "any"):
        raise TelegramReaderError(
            "TELEGRAM_ALLOWED_GROUP phải là tên hoặc ID của một group cụ thể (ví dụ: VH_PQ)."
        )

    return {
        "api_id": api_id,
        "api_hash": api_hash,
        "allowed_group": allowed_group,
        "allowed_bot": allowed_bot,
    }


def find_allowed_dialog(dialogs: Iterable[Any], allowed_group: str) -> Any:
    """Return ONLY the dialog strictly matching allowed_group by ID, username, or title."""
    needle = allowed_group.strip()
    if not needle:
        raise TelegramReaderError("TELEGRAM_ALLOWED_GROUP không được để trống.")
    lowered = needle.lstrip("@").casefold()

    for dialog in dialogs:
        entity = getattr(dialog, "entity", None)
        dialog_id = str(getattr(dialog, "id", "") or "")
        entity_id = str(getattr(entity, "id", "") or "")
        title = str(getattr(dialog, "name", "") or getattr(entity, "title", "") or "").strip()
        username = str(getattr(entity, "username", "") or "").strip().lstrip("@")

        if needle in (dialog_id, entity_id):
            return dialog
        if title.casefold() == lowered or (username and username.casefold() == lowered):
            return dialog

    raise TelegramReaderError(
        f"Không tìm thấy group/kênh whitelist '{allowed_group}' trong danh sách hội thoại."
    )


def sender_matches_bot(sender: Any, allowed_bot: str) -> bool:
    """Check whether a message sender matches the configured bot username/name."""
    if not allowed_bot:
        return True
    target = allowed_bot.strip().lstrip("@").casefold()
    username = str(getattr(sender, "username", "") or "").strip().lstrip("@").casefold()
    first_name = str(getattr(sender, "first_name", "") or "").strip().casefold()
    return username == target or first_name == target


def format_message(msg: Any, sender: Any = None) -> dict[str, Any]:
    """Serialize a Telegram message into concise JSON fields."""
    msg_date = getattr(msg, "date", None)
    if msg_date is not None and msg_date.tzinfo is not None:
        date_str = msg_date.astimezone(VN_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    elif msg_date is not None:
        date_str = msg_date.strftime("%Y-%m-%d %H:%M:%S")
    else:
        date_str = None

    sender_obj = sender or getattr(msg, "sender", None)
    sender_username = getattr(sender_obj, "username", None)
    sender_name = (
        getattr(sender_obj, "first_name", None)
        or getattr(sender_obj, "title", None)
        or sender_username
    )

    file_obj = getattr(msg, "file", None)
    file_name = getattr(file_obj, "name", None) if file_obj else None

    return {
        "id": getattr(msg, "id", None),
        "date": date_str,
        "sender": sender_name,
        "senderUsername": sender_username,
        "text": getattr(msg, "raw_text", None) or getattr(msg, "message", None) or "",
        "attachmentName": file_name,
    }


def _lock_session_permissions(session_path: Path) -> None:
    """Restrict session file permissions to owner read/write (0600)."""
    for candidate in (session_path, Path(f"{session_path}-journal")):
        if candidate.exists():
            candidate.chmod(0o600)


def _create_client(cfg: dict[str, Any], session_path: Path) -> Any:
    """Lazily import Telethon and construct TelegramClient."""
    try:
        from telethon import TelegramClient
    except ImportError as exc:
        raise TelegramReaderError(
            "Chưa cài đặt thư viện telethon. Hãy dùng Python trong .venv (.venv/bin/python)."
        ) from exc
    return TelegramClient(str(session_path), cfg["api_id"], cfg["api_hash"])


async def _run_check(cfg: dict[str, Any], session_path: Path) -> dict[str, Any]:
    """Verify .env configuration, session authorization, and whitelist group access."""
    result: dict[str, Any] = {
        "envConfigured": True,
        "allowedGroup": cfg["allowed_group"],
        "allowedBot": cfg["allowed_bot"],
        "sessionExists": session_path.is_file(),
        "authorized": False,
        "groupFound": False,
    }
    if not session_path.is_file():
        return result

    client = _create_client(cfg, session_path)
    await client.connect()
    try:
        authorized = await client.is_user_authorized()
        result["authorized"] = bool(authorized)
        if authorized:
            me = await client.get_me()
            result["accountName"] = getattr(me, "first_name", None)
            result["accountUsername"] = getattr(me, "username", None)
            dialogs = await client.get_dialogs()
            target = find_allowed_dialog(dialogs, cfg["allowed_group"])
            result["groupFound"] = True
            result["groupTitle"] = getattr(target, "name", None)
            result["groupId"] = getattr(target, "id", None)
    finally:
        await client.disconnect()
    return result


async def _run_login(cfg: dict[str, Any], session_path: Path) -> dict[str, Any]:
    """Run interactive one-time login to create the local .session file."""
    client = _create_client(cfg, session_path)
    await client.start()
    try:
        me = await client.get_me()
        dialogs = await client.get_dialogs()
        target = find_allowed_dialog(dialogs, cfg["allowed_group"])
        return {
            "authorized": True,
            "accountName": getattr(me, "first_name", None),
            "accountUsername": getattr(me, "username", None),
            "groupFound": True,
            "groupTitle": getattr(target, "name", None),
            "groupId": getattr(target, "id", None),
        }
    finally:
        await client.disconnect()
        _lock_session_permissions(session_path)


async def _fetch_allowed_messages(
    cfg: dict[str, Any],
    session_path: Path,
    limit: int,
    search: Optional[str],
    all_senders: bool,
) -> tuple[Any, Any, list[dict[str, Any]]]:
    """Connect and read messages strictly from the whitelisted group."""
    if not session_path.is_file():
        raise TelegramReaderError(
            "Chưa có phiên đăng nhập Telegram (.session). "
            "Hãy chạy '.venv/bin/python telegram_reader.py login' trong Terminal một lần để đăng nhập."
        )

    client = _create_client(cfg, session_path)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        raise TelegramReaderError(
            "Phiên đăng nhập Telegram chưa xác thực hoặc đã hết hạn. "
            "Hãy chạy lại '.venv/bin/python telegram_reader.py login' trong Terminal."
        )

    dialogs = await client.get_dialogs()
    target = find_allowed_dialog(dialogs, cfg["allowed_group"])

    items: list[dict[str, Any]] = []
    fetch_limit = max(limit * 3, 50)
    async for msg in client.iter_messages(target.entity, limit=fetch_limit, search=search):
        sender = await msg.get_sender()
        if not all_senders and not sender_matches_bot(sender, cfg["allowed_bot"]):
            continue
        items.append(format_message(msg, sender))
        if len(items) >= limit:
            break

    return client, target, items


async def _run_read(
    cfg: dict[str, Any],
    session_path: Path,
    limit: int,
    search: Optional[str],
    all_senders: bool,
) -> dict[str, Any]:
    """Read recent messages from the whitelisted group and return JSON summary."""
    client, target, items = await _fetch_allowed_messages(
        cfg, session_path, limit=limit, search=search, all_senders=all_senders
    )
    await client.disconnect()
    return {
        "groupTitle": getattr(target, "name", None),
        "groupId": getattr(target, "id", None),
        "filteredBot": None if all_senders else cfg["allowed_bot"],
        "count": len(items),
        "messages": items,
    }


async def _run_download_csv(
    cfg: dict[str, Any],
    session_path: Path,
    limit: int,
    out_dir: Path,
    all_senders: bool,
) -> dict[str, Any]:
    """Download recent .csv attachments from the whitelisted group into out_dir."""
    if not session_path.is_file():
        raise TelegramReaderError(
            "Chưa có phiên đăng nhập Telegram (.session). "
            "Hãy chạy '.venv/bin/python telegram_reader.py login' trong Terminal."
        )

    client = _create_client(cfg, session_path)
    await client.connect()
    try:
        if not await client.is_user_authorized():
            raise TelegramReaderError(
                "Phiên đăng nhập Telegram chưa xác thực. Hãy chạy lại lệnh 'login' trong Terminal."
            )
        dialogs = await client.get_dialogs()
        target = find_allowed_dialog(dialogs, cfg["allowed_group"])

        out_dir.mkdir(parents=True, exist_ok=True)
        downloaded: list[dict[str, Any]] = []
        async for msg in client.iter_messages(target.entity, limit=max(limit * 5, 50)):
            file_obj = getattr(msg, "file", None)
            file_name = getattr(file_obj, "name", None) if file_obj else None
            if not file_name or not file_name.lower().endswith(".csv"):
                continue
            sender = await msg.get_sender()
            if not all_senders and not sender_matches_bot(sender, cfg["allowed_bot"]):
                continue
            saved_path = await msg.download_media(file=str(out_dir / file_name))
            downloaded.append(
                {
                    "messageId": getattr(msg, "id", None),
                    "date": format_message(msg, sender)["date"],
                    "fileName": file_name,
                    "savedPath": saved_path,
                }
            )
            if len(downloaded) >= limit:
                break

        return {
            "groupTitle": getattr(target, "name", None),
            "downloadedCount": len(downloaded),
            "files": downloaded,
        }
    finally:
        await client.disconnect()


async def _request_sla(cfg, session_path):
    """Send one fixed command and return a fresh report with its original cutoff."""
    if not session_path.is_file():
        raise TelegramReaderError("Chưa có phiên Telegram trên Mac.")
    if (cfg["allowed_group"].casefold(), cfg["allowed_bot"].casefold()) != ("vh_pq", "anipm_bot"):
        raise TelegramReaderError("Lệnh SLA chỉ được bật cho VH_PQ và @anipm_bot.")

    client = _create_client(cfg, session_path)
    async with client:
        if not await client.is_user_authorized():
            raise TelegramReaderError("Phiên Telegram chưa xác thực hoặc đã hết hạn.")
        dialogs = await client.get_dialogs()
        groups = [dialog for dialog in dialogs if dialog.is_group and dialog.name == "VH_PQ"]
        if len(groups) != 1:
            raise TelegramReaderError("Không xác định được duy nhất group VH_PQ.")
        target = groups[0].entity
        command = "pq/sla service"
        minute_ago = datetime.now(timezone.utc) - timedelta(minutes=1)
        async for message in client.iter_messages(target, search=command, from_user="me", limit=10):
            if message.raw_text.strip() == command and message.date >= minute_ago:
                raise TelegramReaderError("Vừa gửi lệnh SLA trong VH_PQ. Hãy chờ bot trả kết quả.")

        sent = await client.send_message(target, command)
        deadline = asyncio.get_running_loop().time() + 45
        while asyncio.get_running_loop().time() < deadline:
            async for message in client.iter_messages(target, min_id=sent.id, limit=50):
                sender = await message.get_sender()
                username = (getattr(sender, "username", None) or "").casefold()
                if not getattr(sender, "bot", False) or username not in SLA_BOT_USERNAMES:
                    continue
                header = re.fullmatch(
                    r"SLA PQ \(SMM\) theo giờ · theo dịch vụ · (\d{2}/\d{2}) \(tính đến (\d{2}:\d{2})\)",
                    (message.raw_text or "").partition("\n")[0],
                )
                if not header or (message.reply_to_msg_id and message.reply_to_msg_id != sent.id):
                    continue
                received = message.date.astimezone(VN_TZ)
                if header[1] != received.strftime("%d/%m"):
                    continue
                try:
                    cutoff = datetime.fromisoformat(received.date().isoformat() + "T" + header[2]).replace(tzinfo=VN_TZ)
                except ValueError:
                    continue
                sent_minute = sent.date.astimezone(VN_TZ).replace(second=0, microsecond=0)
                if sent_minute <= cutoff <= received:
                    return {
                        "group": "VH_PQ", "sender": "anipm_bot", "messageId": message.id,
                        "date": cutoff.date().isoformat(), "hour": header[2], "report": message.raw_text,
                    }
            await asyncio.sleep(3)
    raise TelegramReaderError("Đã gửi lệnh SLA nhưng chưa thấy báo cáo mới phù hợp. Hãy xem trong VH_PQ.")


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser for telegram_reader."""
    parser = argparse.ArgumentParser(
        description="Đọc báo cáo AniPmBot từ VH_PQ và yêu cầu SLA theo dịch vụ."
    )
    parser.add_argument("--env-file", help="Đường dẫn file .env tuỳ chỉnh")
    parser.add_argument(
        "--session-file",
        default=str(DEFAULT_SESSION_PATH),
        help="Đường dẫn file .session (mặc định: telegram_vhpq.session)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("check", help="Kiểm tra cấu hình .env, session và quyền đọc group whitelist")
    sub.add_parser("login", help="Đăng nhập Telegram lần đầu trong Terminal để tạo .session")
    sub.add_parser("request-sla", help="Gửi pq/sla service một lần trong VH_PQ và chờ phản hồi mới")

    read_p = sub.add_parser("read", help="Đọc tin nhắn gần nhất trong group whitelist")
    read_p.add_argument("--limit", type=int, default=15, help="Số tin nhắn tối đa (mặc định 15)")
    read_p.add_argument("--search", help="Từ khoá lọc nội dung tin nhắn")
    read_p.add_argument(
        "--all-senders",
        action="store_true",
        help="Đọc cả tin nhắn của thành viên trong group (mặc định chỉ lọc bot whitelist)",
    )

    dl_p = sub.add_parser("download-csv", help="Tải các file .csv mới nhất từ bot trong group")
    dl_p.add_argument("--limit", type=int, default=3, help="Số file tối đa cần tải (mặc định 3)")
    dl_p.add_argument(
        "--out-dir",
        default=str(BASE_DIR / "downloads"),
        help="Thư mục lưu file CSV tải về",
    )
    dl_p.add_argument(
        "--all-senders",
        action="store_true",
        help="Tải file .csv từ bất kỳ người gửi nào trong group whitelist",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    env_path = Path(args.env_file) if args.env_file else None
    session_path = Path(args.session_file)

    try:
        cfg = _parse_telegram_config(env_path)
        _lock_session_permissions(session_path)
        if args.command == "check":
            out = asyncio.run(_run_check(cfg, session_path))
        elif args.command == "login":
            out = asyncio.run(_run_login(cfg, session_path))
        elif args.command == "request-sla":
            lock_path = session_path.with_suffix(".sla.lock")
            with os.fdopen(os.open(lock_path, os.O_CREAT | os.O_WRONLY, 0o600), "w") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as exc:
                    raise TelegramReaderError("Đang có một yêu cầu SLA chạy.") from exc
                out = asyncio.run(_request_sla(cfg, session_path))
        elif args.command == "read":
            out = asyncio.run(
                _run_read(
                    cfg,
                    session_path,
                    limit=args.limit,
                    search=args.search,
                    all_senders=args.all_senders,
                )
            )
        elif args.command == "download-csv":
            out = asyncio.run(
                _run_download_csv(
                    cfg,
                    session_path,
                    limit=args.limit,
                    out_dir=Path(args.out_dir),
                    all_senders=args.all_senders,
                )
            )
        else:
            parser.error(f"Lệnh không hợp lệ: {args.command}")
            return 2

        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    except TelegramReaderError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
