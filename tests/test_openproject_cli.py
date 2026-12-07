"""Unit tests for openproject_cli."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

import openproject_cli


class FakeTransport:
    """In-memory HTTP transport recording requests and returning stubbed payloads."""

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.routes: dict[tuple[str, str], dict[str, Any]] = {}

    def register(self, method: str, path_prefix: str, response: dict[str, Any]) -> None:
        """Register a canned JSON response for a (method, path) pair."""
        self.routes[(method.upper(), path_prefix)] = response

    def __call__(
        self,
        url: str,
        method: str,
        headers: dict[str, str],
        body: bytes | None,
        timeout: int,
    ) -> tuple[int, dict[str, Any]]:
        path = url.split("?", 1)[0].replace("https://op.example.com", "", 1)
        payload = json.loads(body.decode("utf-8")) if body else None
        self.calls.append(
            {
                "url": url,
                "method": method,
                "path": path,
                "headers": headers,
                "payload": payload,
                "timeout": timeout,
            }
        )
        key = (method.upper(), path)
        if key not in self.routes:
            raise AssertionError(f"Unexpected request: {key} ({url})")
        return 200, self.routes[key]


class OpenProjectCliTests(unittest.TestCase):
    """Test .env loading, authentication headers, and API operations."""

    def test_load_dotenv_parses_quotes_and_respects_existing_env(self) -> None:
        """Verify .env parsing handles comments, export, quotes, and existing vars."""
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text(
                "\n".join(
                    [
                        "# comment",
                        "OPENPROJECT_URL='https://op.example.com/'",
                        'export OPENPROJECT_API_TOKEN="tok=123"',
                        "EXISTING_KEY=from_file",
                    ]
                ),
                encoding="utf-8",
            )
            os.environ["EXISTING_KEY"] = "already_set"
            try:
                os.environ.pop("OPENPROJECT_URL", None)
                os.environ.pop("OPENPROJECT_API_TOKEN", None)
                loaded = openproject_cli.load_dotenv(env_file)
                self.assertEqual(loaded["OPENPROJECT_URL"], "https://op.example.com/")
                self.assertEqual(loaded["OPENPROJECT_API_TOKEN"], "tok=123")
                self.assertEqual(os.environ["OPENPROJECT_URL"], "https://op.example.com/")
                self.assertEqual(os.environ["OPENPROJECT_API_TOKEN"], "tok=123")
                self.assertEqual(os.environ["EXISTING_KEY"], "already_set")
            finally:
                for key in ("OPENPROJECT_URL", "OPENPROJECT_API_TOKEN", "EXISTING_KEY"):
                    os.environ.pop(key, None)

    def test_auth_header_uses_basic_apikey(self) -> None:
        """Verify HTTP Basic header encodes literal 'apikey:<token>'."""
        transport = FakeTransport()
        transport.register("GET", "/api/v3/users/me", {"id": 7, "name": "Huyen"})
        client = openproject_cli.OpenProjectClient(
            "https://op.example.com/", "secret-token", transport=transport
        )
        user = client.whoami()
        self.assertEqual(user["name"], "Huyen")
        expected = "Basic " + base64.b64encode(b"apikey:secret-token").decode("ascii")
        self.assertEqual(transport.calls[0]["headers"]["Authorization"], expected)

    def test_create_work_package_resolves_project_and_type(self) -> None:
        """Verify create resolves project slug and type name into _links hrefs."""
        transport = FakeTransport()
        transport.register(
            "GET",
            "/api/v3/projects",
            {"_embedded": {"elements": [{"id": 12, "identifier": "oncall", "name": "On-call"}]}},
        )
        transport.register(
            "GET",
            "/api/v3/projects/12/types",
            {"_embedded": {"elements": [{"id": 1, "name": "Task"}, {"id": 2, "name": "Bug"}]}},
        )
        transport.register(
            "POST",
            "/api/v3/work_packages",
            {"id": 99, "subject": "Check alert", "lockVersion": 0, "_links": {}},
        )

        client = openproject_cli.OpenProjectClient(
            "https://op.example.com", "secret-token", transport=transport
        )
        created = client.create_work_package(
            subject="Check alert",
            project_ref="oncall",
            description="## Details\nRestarted worker",
            type_ref="task",
        )
        self.assertEqual(created["id"], 99)
        post_call = [c for c in transport.calls if c["method"] == "POST"][0]
        self.assertEqual(
            post_call["payload"]["_links"],
            {
                "project": {"href": "/api/v3/projects/12"},
                "type": {"href": "/api/v3/types/1"},
            },
        )
        self.assertEqual(post_call["payload"]["description"]["format"], "markdown")

    def test_update_work_package_appends_description_with_lock_version(self) -> None:
        """Verify update fetches lockVersion and appends to existing Markdown description."""
        transport = FakeTransport()
        transport.register(
            "GET",
            "/api/v3/users/me",
            {"id": 34, "name": "Duc Tran", "_links": {"self": {"href": "/api/v3/users/34"}}},
        )
        transport.register(
            "GET",
            "/api/v3/work_packages/45",
            {
                "id": 45,
                "lockVersion": 3,
                "description": {"raw": "Initial note"},
                "_links": {"author": {"href": "/api/v3/users/34", "title": "Duc Tran"}},
            },
        )
        transport.register(
            "GET",
            "/api/v3/statuses",
            {"_embedded": {"elements": [{"id": 7, "name": "In progress"}]}},
        )
        transport.register(
            "PATCH",
            "/api/v3/work_packages/45",
            {
                "id": 45,
                "lockVersion": 4,
                "description": {"raw": "Initial note\n\nFollow-up note"},
                "_links": {"status": {"title": "In progress"}},
            },
        )

        client = openproject_cli.OpenProjectClient(
            "https://op.example.com", "secret-token", transport=transport
        )
        updated = client.update_work_package(
            wp_id=45,
            append_description="Follow-up note",
            status_ref="in progress",
        )
        self.assertEqual(updated["lockVersion"], 4)
        patch_call = [c for c in transport.calls if c["method"] == "PATCH"][0]
        self.assertEqual(patch_call["payload"]["lockVersion"], 3)
        self.assertEqual(
            patch_call["payload"]["description"]["raw"],
            "Initial note\n\nFollow-up note",
        )
        self.assertEqual(
            patch_call["payload"]["_links"]["status"]["href"],
            "/api/v3/statuses/7",
        )

    def test_add_comment_posts_to_activities(self) -> None:
        """Verify comment posts Markdown payload to /activities."""
        transport = FakeTransport()
        transport.register(
            "GET",
            "/api/v3/users/me",
            {"id": 34, "name": "Duc Tran", "_links": {"self": {"href": "/api/v3/users/34"}}},
        )
        transport.register(
            "GET",
            "/api/v3/work_packages/45",
            {
                "id": 45,
                "lockVersion": 1,
                "_links": {"author": {"href": "/api/v3/users/34", "title": "Duc Tran"}},
            },
        )
        transport.register(
            "POST",
            "/api/v3/work_packages/45/activities",
            {"id": 301, "comment": {"raw": "Done"}},
        )
        client = openproject_cli.OpenProjectClient(
            "https://op.example.com", "secret-token", transport=transport
        )
        res = client.add_comment(45, "Done")
        self.assertEqual(res["id"], 301)
        post_calls = [c for c in transport.calls if c["method"] == "POST"]
        self.assertEqual(post_calls[0]["payload"], {"comment": {"raw": "Done"}})

    def test_update_blocks_other_author_task(self) -> None:
        """Verify update refuses to modify a task created by another user."""
        transport = FakeTransport()
        transport.register(
            "GET",
            "/api/v3/users/me",
            {"id": 34, "name": "Duc Tran", "_links": {"self": {"href": "/api/v3/users/34"}}},
        )
        transport.register(
            "GET",
            "/api/v3/work_packages/1702",
            {
                "id": 1702,
                "lockVersion": 4,
                "description": {"raw": "Original"},
                "_links": {"author": {"href": "/api/v3/users/10", "title": "Khang Tran"}},
            },
        )
        client = openproject_cli.OpenProjectClient(
            "https://op.example.com", "secret-token", transport=transport
        )
        with self.assertRaises(openproject_cli.OpenProjectError):
            client.update_work_package(1702, append_description="Should fail")
        self.assertFalse(any(c["method"] == "PATCH" for c in transport.calls))

    def test_comment_blocks_other_author_task(self) -> None:
        """Verify add_comment refuses to post on a task created by another user."""
        transport = FakeTransport()
        transport.register(
            "GET",
            "/api/v3/users/me",
            {"id": 34, "name": "Duc Tran", "_links": {"self": {"href": "/api/v3/users/34"}}},
        )
        transport.register(
            "GET",
            "/api/v3/work_packages/1702",
            {
                "id": 1702,
                "lockVersion": 4,
                "_links": {"author": {"href": "/api/v3/users/10", "title": "Khang Tran"}},
            },
        )
        client = openproject_cli.OpenProjectClient(
            "https://op.example.com", "secret-token", transport=transport
        )
        with self.assertRaises(openproject_cli.OpenProjectError):
            client.add_comment(1702, "Should fail")
        self.assertFalse(any(c["method"] == "POST" for c in transport.calls))

    def test_missing_env_raises_clear_error(self) -> None:
        """Verify client rejects blank URL or token."""
        with self.assertRaises(openproject_cli.OpenProjectError):
            openproject_cli.OpenProjectClient("", "tok")
        with self.assertRaises(openproject_cli.OpenProjectError):
            openproject_cli.OpenProjectClient("https://op.example.com", "  ")


if __name__ == "__main__":
    unittest.main()
