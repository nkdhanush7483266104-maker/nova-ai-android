"""Personal AI Assistant web server and REST/SSE API."""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from providers import PROVIDER_CATALOG, ProviderError, run_chat_turn
from storage import PERSONAS, Storage
from tools import TOOL_DEFINITIONS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")


class AssistantServer(ThreadingHTTPServer):
    """Threading HTTP server holding a shared Storage instance."""

    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], storage: Storage) -> None:
        self.storage = storage
        super().__init__(server_address, AssistantHandler)


class AssistantHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static frontend and JSON/SSE backend APIs."""

    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console clean unless debugging
        pass

    @property
    def storage(self) -> Storage:
        return self.server.storage  # type: ignore[attr-defined]

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > 2_000_000:
            raise ValueError("Request body too large (max 2MB).")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        parsed = json.loads(raw.decode("utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object.")
        return parsed

    def _serve_static(self, rel_path: str) -> None:
        clean = "index.html" if rel_path in ("", "/") else rel_path.lstrip("/")
        full_path = os.path.abspath(os.path.join(STATIC_DIR, clean))
        if not full_path.startswith(os.path.abspath(STATIC_DIR) + os.sep):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
            return
        if not os.path.isfile(full_path):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        mime, _ = mimetypes.guess_type(full_path)
        with open(full_path, "rb") as f:
            data = f.read()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    # --- HTTP Methods ---

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if path == "/api/meta":
            self._send_json(
                HTTPStatus.OK,
                {
                    "personas": PERSONAS,
                    "providers": PROVIDER_CATALOG,
                    "tools": TOOL_DEFINITIONS,
                },
            )
            return

        if path == "/api/settings":
            self._send_json(HTTPStatus.OK, self.storage.get_settings(mask_secrets=True))
            return

        if path == "/api/conversations":
            self._send_json(HTTPStatus.OK, {"conversations": self.storage.list_conversations()})
            return

        if path.startswith("/api/conversations/"):
            conv_id = path[len("/api/conversations/") :].strip("/")
            conv = self.storage.get_conversation(conv_id)
            if not conv:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conversation not found"})
                return
            self._send_json(HTTPStatus.OK, conv)
            return

        if path == "/api/tasks":
            status = query.get("status", ["all"])[0]
            self._send_json(HTTPStatus.OK, {"tasks": self.storage.list_tasks(status=status)})
            return

        if path == "/api/notes":
            q = query.get("q", [""])[0]
            self._send_json(HTTPStatus.OK, {"notes": self.storage.list_notes(query=q)})
            return

        if path == "/api/reminders":
            self._send_json(HTTPStatus.OK, {"reminders": self.storage.list_reminders(include_fired=False)})
            return

        if path == "/api/reminders/due":
            self._send_json(HTTPStatus.OK, {"due": self.storage.pop_due_reminders()})
            return

        if not path.startswith("/api/"):
            self._serve_static(path)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
        except (json.JSONDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path == "/api/conversations":
            conv = self.storage.create_conversation(
                title=str(body.get("title", "New Chat")),
                persona=str(body.get("persona", "assistant")),
            )
            self._send_json(HTTPStatus.CREATED, conv)
            return

        if path == "/api/tasks":
            title = str(body.get("title", "")).strip()
            if not title:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Task title is required"})
                return
            task = self.storage.create_task(
                title=title,
                notes=str(body.get("notes", "")),
                priority=str(body.get("priority", "medium")),
            )
            self._send_json(HTTPStatus.CREATED, task)
            return

        if path == "/api/notes":
            title = str(body.get("title", "")).strip()
            content = str(body.get("content", "")).strip()
            if not title or not content:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Title and content are required"})
                return
            note = self.storage.save_note(
                title=title, content=content, tags=str(body.get("tags", ""))
            )
            self._send_json(HTTPStatus.CREATED, note)
            return

        if path == "/api/chat":
            self._handle_chat(body)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def do_PUT(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/settings":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})
            return
        try:
            body = self._read_json_body()
        except (json.JSONDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return
        updated = self.storage.update_settings(body)
        self._send_json(HTTPStatus.OK, updated)

    def do_PATCH(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
        except (json.JSONDecodeError, ValueError) as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path.startswith("/api/conversations/"):
            conv_id = path[len("/api/conversations/") :].strip("/")
            updated = self.storage.update_conversation(
                conv_id, title=body.get("title"), persona=body.get("persona")
            )
            if not updated:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conversation not found"})
                return
            self._send_json(HTTPStatus.OK, updated)
            return

        if path.startswith("/api/tasks/"):
            task_id = path[len("/api/tasks/") :].strip("/")
            updated = self.storage.update_task(
                task_id,
                status=body.get("status"),
                title=body.get("title"),
                notes=body.get("notes"),
                priority=body.get("priority"),
            )
            if not updated:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Task not found"})
                return
            self._send_json(HTTPStatus.OK, updated)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/conversations/"):
            conv_id = path[len("/api/conversations/") :].strip("/")
            if not self.storage.delete_conversation(conv_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conversation not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True})
            return

        if path.startswith("/api/tasks/"):
            task_id = path[len("/api/tasks/") :].strip("/")
            if not self.storage.delete_task(task_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Task not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True})
            return

        if path.startswith("/api/notes/"):
            note_id = path[len("/api/notes/") :].strip("/")
            if not self.storage.delete_note(note_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Note not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True})
            return

        if path.startswith("/api/reminders/"):
            rem_id = path[len("/api/reminders/") :].strip("/")
            if not self.storage.delete_reminder(rem_id):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Reminder not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": True})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    # --- Chat & SSE Streaming ---

    def _handle_chat(self, body: dict[str, Any]) -> None:
        conv_id = str(body.get("conversation_id") or "").strip()
        message_text = str(body.get("message") or "").strip()
        persona = str(body.get("persona") or "assistant")
        attachments = body.get("attachments") or []
        stream = bool(body.get("stream", True))

        if not message_text and not attachments:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message or attachment is required"})
            return

        if conv_id:
            conv = self.storage.get_conversation(conv_id)
            if not conv:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Conversation not found"})
                return
        else:
            auto_title = _make_title(message_text or "Attachment")
            created = self.storage.create_conversation(title=auto_title, persona=persona)
            conv_id = created["id"]
            conv = self.storage.get_conversation(conv_id)

        assert conv is not None
        if not conv.get("messages") and conv.get("title") == "New Chat" and message_text:
            self.storage.update_conversation(conv_id, title=_make_title(message_text))

        user_msg = self.storage.add_message(
            conv_id,
            role="user",
            content=message_text,
            attachments=attachments if isinstance(attachments, list) else [],
        )
        conv = self.storage.get_conversation(conv_id)
        assert conv is not None
        settings = self.storage.get_settings(mask_secrets=False)

        if not stream:
            collected_events: list[dict[str, Any]] = []
            try:
                reply_text, tool_events = run_chat_turn(
                    self.storage, conv, settings, collected_events.append
                )
            except ProviderError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return
            assistant_msg = self.storage.add_message(
                conv_id, role="assistant", content=reply_text, tool_events=tool_events
            )
            self._send_json(
                HTTPStatus.OK,
                {
                    "conversation_id": conv_id,
                    "title": self.storage.get_conversation(conv_id)["title"],  # type: ignore[index]
                    "user_message": user_msg,
                    "assistant_message": assistant_msg,
                },
            )
            return

        # SSE stream response
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

        def send_sse(event: dict[str, Any]) -> None:
            chunk = f"data: {json.dumps(event)}\n\n".encode("utf-8")
            self.wfile.write(chunk)
            self.wfile.flush()

        send_sse(
            {
                "type": "meta",
                "conversation_id": conv_id,
                "title": conv["title"],
                "user_message": user_msg,
            }
        )
        try:
            reply_text, tool_events = run_chat_turn(self.storage, conv, settings, send_sse)
            assistant_msg = self.storage.add_message(
                conv_id, role="assistant", content=reply_text, tool_events=tool_events
            )
            updated_conv = self.storage.get_conversation(conv_id)
            send_sse(
                {
                    "type": "done",
                    "conversation_id": conv_id,
                    "title": updated_conv["title"] if updated_conv else conv["title"],
                    "assistant_message": assistant_msg,
                }
            )
        except ProviderError as exc:
            send_sse({"type": "error", "error": str(exc)})
        except Exception as exc:  # noqa: BLE001
            send_sse({"type": "error", "error": f"Unexpected server error: {exc}"})


def _make_title(text: str) -> str:
    clean = " ".join(text.strip().split())
    return clean[:48] + ("…" if len(clean) > 48 else "") if clean else "New Chat"


def create_server(host: str = "127.0.0.1", port: int = 8765, db_path: str | None = None) -> AssistantServer:
    storage = Storage(db_path=db_path) if db_path else Storage()
    return AssistantServer((host, port), storage)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Personal AI Assistant Web App")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    args = parser.parse_args()

    server = create_server(host=args.host, port=args.port)
    print(f"Personal AI Assistant running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
        server.server_close()


if __name__ == "__main__":
    main()
