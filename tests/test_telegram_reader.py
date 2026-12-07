"""Unit tests for telegram_reader."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import telegram_reader


class TelegramReaderTests(unittest.TestCase):
    """Test configuration validation, whitelist matching, and message formatting."""

    def test_parse_telegram_config_validates_api_id_and_hash(self) -> None:
        """Verify config parsing accepts integer api_id and rejects invalid values."""
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text(
                "TELEGRAM_API_ID=123456\nTELEGRAM_API_HASH=abc123hash\n",
                encoding="utf-8",
            )
            saved = {
                k: os.environ.pop(k, None)
                for k in (
                    "TELEGRAM_API_ID",
                    "TELEGRAM_API_HASH",
                    "TELEGRAM_ALLOWED_GROUP",
                    "TELEGRAM_ALLOWED_BOT",
                )
            }
            try:
                cfg = telegram_reader._parse_telegram_config(env_file)
                self.assertEqual(cfg["api_id"], 123456)
                self.assertEqual(cfg["api_hash"], "abc123hash")
                self.assertEqual(cfg["allowed_group"], "VH_PQ")
                self.assertEqual(cfg["allowed_bot"], "anipm_bot")

                os.environ["TELEGRAM_API_ID"] = "not-a-number"
                with self.assertRaises(telegram_reader.TelegramReaderError):
                    telegram_reader._parse_telegram_config(env_file)
            finally:
                for key, val in saved.items():
                    if val is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = val

    def test_find_allowed_dialog_strictly_enforces_whitelist(self) -> None:
        """Verify only the exact whitelisted group is returned and others are ignored."""
        dialogs = [
            SimpleNamespace(id=111, name="Personal Chat", entity=SimpleNamespace(id=111, username="alice")),
            SimpleNamespace(id=-100999, name="VH_PQ", entity=SimpleNamespace(id=999, title="VH_PQ", username=None)),
        ]
        found = telegram_reader.find_allowed_dialog(dialogs, "vh_pq")
        self.assertEqual(found.id, -100999)

        with self.assertRaises(telegram_reader.TelegramReaderError):
            telegram_reader.find_allowed_dialog(dialogs, "Other Group")

    def test_whitelist_rejects_wildcard(self) -> None:
        """Verify wildcard group names are rejected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text(
                "TELEGRAM_API_ID=123456\n"
                "TELEGRAM_API_HASH=abc123hash\n"
                "TELEGRAM_ALLOWED_GROUP=*\n",
                encoding="utf-8",
            )
            saved = {
                k: os.environ.pop(k, None)
                for k in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TELEGRAM_ALLOWED_GROUP")
            }
            try:
                with self.assertRaises(telegram_reader.TelegramReaderError):
                    telegram_reader._parse_telegram_config(env_file)
            finally:
                for key, val in saved.items():
                    if val is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = val

    def test_cli_exposes_only_supported_subcommands(self) -> None:
        """Verify the fixed SLA request is the only message-sending command."""
        parser = telegram_reader.build_parser()
        subparsers_actions = [
            action for action in parser._actions if hasattr(action, "choices") and action.choices
        ]
        commands = set(subparsers_actions[0].choices.keys())
        self.assertEqual(commands, {"check", "login", "read", "download-csv", "request-sla"})

    def test_sender_matches_bot(self) -> None:
        """Verify bot sender filtering matches username or first_name case-insensitively."""
        bot_sender = SimpleNamespace(username="anipm_bot", first_name="AniPm Ops")
        human_sender = SimpleNamespace(username="tranducbrvt2004", first_name="Duc")
        self.assertTrue(telegram_reader.sender_matches_bot(bot_sender, "@AniPm_Bot"))
        self.assertFalse(telegram_reader.sender_matches_bot(human_sender, "anipm_bot"))

    def test_format_message_converts_to_vn_timezone(self) -> None:
        """Verify message formatting renders VN (+07) timestamp and attachment name."""
        msg = SimpleNamespace(
            id=55,
            date=datetime(2026, 12, 7, 2, 15, 0, tzinfo=timezone.utc),
            raw_text="SLA 09:15",
            file=SimpleNamespace(name="sla_0712.csv"),
        )
        sender = SimpleNamespace(username="anipm_bot", first_name="AniPm Ops")
        formatted = telegram_reader.format_message(msg, sender)
        self.assertEqual(formatted["id"], 55)
        self.assertIn("2026-12-07 09:15:00", formatted["date"])
        self.assertEqual(formatted["attachmentName"], "sla_0712.csv")


if __name__ == "__main__":
    unittest.main()
