#!/usr/bin/env python3
"""Zero-dependency OpenProject API v3 CLI helper for creating and updating tasks."""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional


class OpenProjectError(RuntimeError):
    """Raised when configuration or an OpenProject API call fails."""


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from a .env file into os.environ when not already set."""
    target = env_path or (Path(__file__).resolve().parent / ".env")
    if not target.is_file():
        return {}

    loaded: dict[str, str] = {}
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


def _read_text_input(
    text: str | None,
    file_path: str | None,
    text_flag: str,
    file_flag: str,
) -> str | None:
    """Return text directly or read from file_path ('-' reads stdin)."""
    if text is not None and file_path is not None:
        raise OpenProjectError(f"Chỉ dùng một trong {text_flag} hoặc {file_flag}.")
    if file_path is not None:
        if file_path == "-":
            return sys.stdin.read()
        return Path(file_path).read_text(encoding="utf-8")
    return text


def _default_transport(
    url: str,
    method: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: int,
) -> tuple[int, dict[str, Any]]:
    """Execute an HTTP request using urllib and parse the JSON response."""
    req = urllib.request.Request(url=url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw_err)
            detail = err_json.get("message") or raw_err
        except json.JSONDecodeError:
            detail = raw_err or exc.reason
        raise OpenProjectError(f"OpenProject HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise OpenProjectError(f"Không kết nối được tới OpenProject: {exc.reason}") from exc


TransportFn = Callable[[str, str, dict[str, str], Optional[bytes], int], tuple[int, dict[str, Any]]]


class OpenProjectClient:
    """Lightweight OpenProject API v3 client authenticated with Basic apikey:<token>."""

    def __init__(
        self,
        base_url: str,
        api_token: str,
        timeout: int = 30,
        transport: TransportFn | None = None,
    ) -> None:
        cleaned_url = base_url.strip().rstrip("/")
        if not cleaned_url:
            raise OpenProjectError("Thiếu OPENPROJECT_URL trong file .env.")
        if not api_token.strip():
            raise OpenProjectError("Thiếu OPENPROJECT_API_TOKEN trong file .env.")

        self.base_url = cleaned_url
        token_pair = f"apikey:{api_token.strip()}".encode("utf-8")
        encoded = base64.b64encode(token_pair).decode("ascii")
        self._auth_header = f"Basic {encoded}"
        self.timeout = timeout
        self._transport = transport or _default_transport

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "OpenProjectClient":
        """Instantiate client from .env and process environment variables."""
        load_dotenv(env_path)
        return cls(
            base_url=os.environ.get("OPENPROJECT_URL", ""),
            api_token=os.environ.get("OPENPROJECT_API_TOKEN", ""),
        )

    def request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        query: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send an authenticated JSON request to OpenProject API v3."""
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"

        headers = {
            "Authorization": self._auth_header,
            "Accept": "application/json",
        }
        body: bytes | None = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        _, data = self._transport(url, method.upper(), headers, body, self.timeout)
        return data

    def whoami(self) -> dict[str, Any]:
        """Return the authenticated OpenProject user profile."""
        return self.request("GET", "/api/v3/users/me")

    def list_collection(self, path: str, page_size: int = 100) -> list[dict[str, Any]]:
        """Fetch embedded elements from a collection endpoint."""
        data = self.request("GET", path, query={"pageSize": str(page_size)})
        return list(data.get("_embedded", {}).get("elements", []))

    def resolve_resource(
        self,
        path: str,
        value: str,
        kind: str,
        match_fields: tuple[str, ...] = ("identifier", "name"),
    ) -> dict[str, Any]:
        """Resolve a resource by numeric ID or case-insensitive field match."""
        needle = value.strip()
        if not needle:
            raise OpenProjectError(f"Giá trị {kind} không được để trống.")

        elements = self.list_collection(path)
        for item in elements:
            if str(item.get("id", "")) == needle:
                return item

        lowered = needle.casefold()
        for field in match_fields:
            for item in elements:
                candidate = str(item.get(field, "")).strip().casefold()
                if candidate == lowered:
                    return item

        available = ", ".join(
            f"{item.get('id')}:{item.get('name') or item.get('identifier')}"
            for item in elements[:15]
        )
        raise OpenProjectError(
            f"Không tìm thấy {kind} '{value}'. Các giá trị hiện có: [{available}]"
        )

    def resolve_project(self, project_ref: str) -> dict[str, Any]:
        """Resolve a project by numeric ID, identifier, or name."""
        return self.resolve_resource("/api/v3/projects", project_ref, "project")

    def list_work_packages(
        self,
        project_ref: str | None = None,
        search: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """List recent work packages globally or within a specific project."""
        if project_ref:
            project = self.resolve_project(project_ref)
            path = f"/api/v3/projects/{project['id']}/work_packages"
        else:
            path = "/api/v3/work_packages"

        query: dict[str, str] = {
            "pageSize": str(limit),
            "sortBy": json.dumps([["updatedAt", "desc"]]),
        }
        if search:
            filters = [{"subject": {"operator": "~", "values": [search]}}]
            query["filters"] = json.dumps(filters, ensure_ascii=False)

        data = self.request("GET", path, query=query)
        return list(data.get("_embedded", {}).get("elements", []))

    def get_work_package(self, wp_id: int, include_comments: bool = False) -> dict[str, Any]:
        """Fetch a work package and optionally attach its comment activities."""
        wp = self.request("GET", f"/api/v3/work_packages/{wp_id}")
        if include_comments:
            activities = self.list_collection(f"/api/v3/work_packages/{wp_id}/activities")
            wp["_comments"] = [
                act for act in activities if (act.get("comment") or {}).get("raw")
            ]
        return wp

    def create_work_package(
        self,
        subject: str,
        project_ref: str,
        description: str | None = None,
        type_ref: str | None = None,
        status_ref: str | None = None,
        priority_ref: str | None = None,
    ) -> dict[str, Any]:
        """Create a work package in the target project."""
        project = self.resolve_project(project_ref)
        links: dict[str, dict[str, str]] = {
            "project": {"href": f"/api/v3/projects/{project['id']}"}
        }

        if type_ref:
            wp_type = self.resolve_resource(
                f"/api/v3/projects/{project['id']}/types",
                type_ref,
                "type",
                match_fields=("name",),
            )
            links["type"] = {"href": f"/api/v3/types/{wp_type['id']}"}

        if status_ref:
            status = self.resolve_resource(
                "/api/v3/statuses", status_ref, "status", match_fields=("name",)
            )
            links["status"] = {"href": f"/api/v3/statuses/{status['id']}"}

        if priority_ref:
            priority = self.resolve_resource(
                "/api/v3/priorities", priority_ref, "priority", match_fields=("name",)
            )
            links["priority"] = {"href": f"/api/v3/priorities/{priority['id']}"}

        payload: dict[str, Any] = {"subject": subject, "_links": links}
        if description is not None:
            payload["description"] = {"format": "markdown", "raw": description}

        return self.request("POST", "/api/v3/work_packages", payload=payload)

    def _ensure_own_task(self, wp: dict[str, Any], allow_other_author: bool = False) -> None:
        """Block modifying or commenting on tasks authored by another user unless explicitly allowed."""
        if allow_other_author:
            return
        author_link = (wp.get("_links") or {}).get("author") or {}
        author_href = str(author_link.get("href") or "").strip()
        if not author_href:
            return

        me = self.whoami()
        me_href = str(((me.get("_links") or {}).get("self") or {}).get("href") or "").strip()
        if not me_href and me.get("id") is not None:
            me_href = f"/api/v3/users/{me['id']}"

        if me_href and author_href != me_href:
            author_name = author_link.get("title") or author_href
            me_name = me.get("name") or me_href
            raise OpenProjectError(
                f"Bị chặn: Task #{wp.get('id')} thuộc về '{author_name}' (không phải '{me_name}'). "
                "Tuyệt đối không sửa, xóa hay thêm nội dung vào task của người khác."
            )

    def update_work_package(
        self,
        wp_id: int,
        subject: str | None = None,
        description: str | None = None,
        append_description: str | None = None,
        status_ref: str | None = None,
        percentage_done: int | None = None,
        allow_other_author: bool = False,
    ) -> dict[str, Any]:
        """Update an existing work package while automatically handling lockVersion."""
        if description is not None and append_description is not None:
            raise OpenProjectError("Không dùng đồng thời --description và --append-description.")

        current = self.get_work_package(wp_id)
        self._ensure_own_task(current, allow_other_author=allow_other_author)
        payload: dict[str, Any] = {"lockVersion": current["lockVersion"]}

        if subject is not None:
            payload["subject"] = subject
        if description is not None:
            payload["description"] = {"format": "markdown", "raw": description}
        elif append_description is not None:
            existing_raw = (current.get("description") or {}).get("raw") or ""
            separator = "\n\n" if existing_raw.strip() else ""
            payload["description"] = {
                "format": "markdown",
                "raw": f"{existing_raw.rstrip()}{separator}{append_description}",
            }

        if percentage_done is not None:
            payload["percentageDone"] = percentage_done

        if status_ref is not None:
            status = self.resolve_resource(
                "/api/v3/statuses", status_ref, "status", match_fields=("name",)
            )
            payload["_links"] = {"status": {"href": f"/api/v3/statuses/{status['id']}"}}

        if len(payload) == 1:
            raise OpenProjectError("Không có trường nào để cập nhật.")

        return self.request("PATCH", f"/api/v3/work_packages/{wp_id}", payload=payload)

    def add_comment(
        self,
        wp_id: int,
        comment_text: str,
        allow_other_author: bool = False,
    ) -> dict[str, Any]:
        """Add a Markdown comment to a work package via its activities endpoint."""
        if not comment_text.strip():
            raise OpenProjectError("Nội dung comment không được để trống.")
        current = self.get_work_package(wp_id)
        self._ensure_own_task(current, allow_other_author=allow_other_author)
        payload = {"comment": {"raw": comment_text}}
        return self.request("POST", f"/api/v3/work_packages/{wp_id}/activities", payload=payload)


def _format_work_package_summary(wp: dict[str, Any]) -> dict[str, Any]:
    """Extract concise human-readable fields from a work package JSON object."""
    links = wp.get("_links", {})
    return {
        "id": wp.get("id"),
        "subject": wp.get("subject"),
        "type": (links.get("type") or {}).get("title"),
        "status": (links.get("status") or {}).get("title"),
        "priority": (links.get("priority") or {}).get("title"),
        "project": (links.get("project") or {}).get("title"),
        "author": (links.get("author") or {}).get("title"),
        "assignee": (links.get("assignee") or {}).get("title"),
        "percentageDone": wp.get("percentageDone"),
        "lockVersion": wp.get("lockVersion"),
        "updatedAt": wp.get("updatedAt"),
        "description": (wp.get("description") or {}).get("raw"),
    }


def build_parser() -> argparse.ArgumentParser:
    """Construct the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="CLI kết nối OpenProject API v3 để đọc, tạo, cập nhật task và comment."
    )
    parser.add_argument("--env-file", help="Đường dẫn tới file .env tuỳ chỉnh")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("whoami", help="Kiểm tra kết nối và tài khoản OpenProject")
    sub.add_parser("projects", help="Liệt kê các project bạn có quyền truy cập")

    types_p = sub.add_parser("types", help="Liệt kê các loại work package (Task, Bug, ...)")
    types_p.add_argument("--project", help="ID hoặc identifier của project")

    sub.add_parser("statuses", help="Liệt kê các trạng thái work package")
    sub.add_parser("priorities", help="Liệt kê các mức độ ưu tiên")

    list_p = sub.add_parser("list", help="Liệt kê các task/work package gần nhất")
    list_p.add_argument("--project", help="ID, identifier hoặc tên project")
    list_p.add_argument("--search", help="Từ khoá tìm theo tiêu đề")
    list_p.add_argument("--limit", type=int, default=20, help="Số lượng tối đa (mặc định 20)")

    get_p = sub.add_parser("get", help="Xem chi tiết một work package theo ID")
    get_p.add_argument("id", type=int, help="ID của work package")
    get_p.add_argument("--comments", action="store_true", help="Kèm danh sách comment")

    create_p = sub.add_parser("create", help="Tạo mới một work package/task")
    create_p.add_argument("--subject", required=True, help="Tiêu đề task")
    create_p.add_argument("--project", help="Project ID/identifier (mặc định lấy OPENPROJECT_DEFAULT_PROJECT)")
    create_p.add_argument("--description", help="Nội dung mô tả (Markdown)")
    create_p.add_argument("--description-file", help="Đọc nội dung mô tả từ file ('-' = stdin)")
    create_p.add_argument("--type", help="Loại task (mặc định lấy OPENPROJECT_DEFAULT_TYPE)")
    create_p.add_argument("--status", help="Trạng thái ban đầu (tên hoặc ID)")
    create_p.add_argument("--priority", help="Độ ưu tiên (tên hoặc ID)")

    update_p = sub.add_parser("update", help="Cập nhật một work package đã có")
    update_p.add_argument("id", type=int, help="ID của work package")
    update_p.add_argument("--subject", help="Tiêu đề mới")
    update_p.add_argument("--description", help="Ghi đè mô tả mới (Markdown)")
    update_p.add_argument("--description-file", help="Đọc mô tả mới từ file ('-' = stdin)")
    update_p.add_argument("--append-description", help="Nối thêm nội dung vào cuối mô tả hiện có")
    update_p.add_argument("--status", help="Đổi trạng thái (tên hoặc ID)")
    update_p.add_argument("--percentage", type=int, help="Phần trăm hoàn thành (0-100)")

    comment_p = sub.add_parser("comment", help="Thêm comment vào work package")
    comment_p.add_argument("id", type=int, help="ID của work package")
    comment_p.add_argument("--text", help="Nội dung comment (Markdown)")
    comment_p.add_argument("--file", dest="text_file", help="Đọc nội dung comment từ file ('-' = stdin)")

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    env_path = Path(args.env_file) if args.env_file else None

    try:
        client = OpenProjectClient.from_env(env_path)

        if args.command == "whoami":
            user = client.whoami()
            out: Any = {
                "id": user.get("id"),
                "name": user.get("name"),
                "login": user.get("login"),
                "email": user.get("email"),
                "status": user.get("status"),
            }
        elif args.command == "projects":
            out = [
                {"id": p.get("id"), "identifier": p.get("identifier"), "name": p.get("name")}
                for p in client.list_collection("/api/v3/projects")
            ]
        elif args.command == "types":
            project_ref = args.project or os.environ.get("OPENPROJECT_DEFAULT_PROJECT")
            if project_ref:
                proj = client.resolve_project(project_ref)
                path = f"/api/v3/projects/{proj['id']}/types"
            else:
                path = "/api/v3/types"
            out = [{"id": t.get("id"), "name": t.get("name")} for t in client.list_collection(path)]
        elif args.command == "statuses":
            out = [
                {"id": s.get("id"), "name": s.get("name"), "isClosed": s.get("isClosed")}
                for s in client.list_collection("/api/v3/statuses")
            ]
        elif args.command == "priorities":
            out = [
                {"id": p.get("id"), "name": p.get("name")}
                for p in client.list_collection("/api/v3/priorities")
            ]
        elif args.command == "list":
            project_ref = args.project or os.environ.get("OPENPROJECT_DEFAULT_PROJECT") or None
            items = client.list_work_packages(
                project_ref=project_ref, search=args.search, limit=args.limit
            )
            out = [_format_work_package_summary(wp) for wp in items]
        elif args.command == "get":
            wp = client.get_work_package(args.id, include_comments=args.comments)
            out = _format_work_package_summary(wp)
            if args.comments:
                out["comments"] = [
                    {
                        "id": c.get("id"),
                        "createdAt": c.get("createdAt"),
                        "author": (c.get("_links", {}).get("user") or {}).get("title"),
                        "comment": (c.get("comment") or {}).get("raw"),
                    }
                    for c in wp.get("_comments", [])
                ]
        elif args.command == "create":
            project_ref = args.project or os.environ.get("OPENPROJECT_DEFAULT_PROJECT", "")
            if not project_ref.strip():
                raise OpenProjectError(
                    "Cần truyền --project hoặc điền OPENPROJECT_DEFAULT_PROJECT trong .env."
                )
            description = _read_text_input(
                args.description, args.description_file, "--description", "--description-file"
            )
            type_ref = args.type or os.environ.get("OPENPROJECT_DEFAULT_TYPE") or None
            wp = client.create_work_package(
                subject=args.subject,
                project_ref=project_ref,
                description=description,
                type_ref=type_ref,
                status_ref=args.status,
                priority_ref=args.priority,
            )
            out = _format_work_package_summary(wp)
        elif args.command == "update":
            description = _read_text_input(
                args.description, args.description_file, "--description", "--description-file"
            )
            wp = client.update_work_package(
                wp_id=args.id,
                subject=args.subject,
                description=description,
                append_description=args.append_description,
                status_ref=args.status,
                percentage_done=args.percentage,
            )
            out = _format_work_package_summary(wp)
        elif args.command == "comment":
            text = _read_text_input(args.text, args.text_file, "--text", "--file")
            if text is None:
                raise OpenProjectError("Cần truyền --text hoặc --file.")
            act = client.add_comment(args.id, text)
            out = {
                "id": act.get("id"),
                "workPackageId": args.id,
                "createdAt": act.get("createdAt"),
                "comment": (act.get("comment") or {}).get("raw"),
            }
        else:
            parser.error(f"Lệnh không hợp lệ: {args.command}")
            return 2

        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    except OpenProjectError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
