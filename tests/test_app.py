"""Unit and integration tests for the Personal AI Assistant app."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from unittest import mock

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_ROOT not in sys.path:
    sys.path.insert(0, APP_ROOT)

from app import create_server
from storage import Storage
from tools import execute_tool, resolve_launch_target, safe_eval_math


class TestToolsAndStorage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.storage = Storage(db_path=self.tmp.name)

    def tearDown(self) -> None:
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    def test_safe_math_eval(self) -> None:
        self.assertEqual(safe_eval_math("(12 * 10) + 5"), 125)
        self.assertEqual(safe_eval_math("sqrt(144)"), 12.0)
        self.assertEqual(safe_eval_math("2^5"), 32)
        with self.assertRaises(ValueError):
            safe_eval_math("__import__('os').system('echo nope')")

    def test_tasks_and_notes_tools(self) -> None:
        added = execute_tool(
            "manage_tasks",
            {"action": "add", "title": "Study linear algebra", "priority": "high"},
            self.storage,
        )
        self.assertTrue(added["ok"])
        task_id = added["task"]["id"]

        listed = execute_tool("manage_tasks", {"action": "list"}, self.storage)
        self.assertEqual(len(listed["tasks"]), 1)

        completed = execute_tool(
            "manage_tasks", {"action": "complete", "task_id": task_id}, self.storage
        )
        self.assertEqual(completed["task"]["status"], "done")

        saved_note = execute_tool(
            "save_note",
            {"title": "Eigenvalues", "content": "Av = lambda * v", "tags": "math"},
            self.storage,
        )
        self.assertTrue(saved_note["ok"])

        found = execute_tool("search_notes", {"query": "lambda"}, self.storage)
        self.assertEqual(len(found["notes"]), 1)

    def test_settings_masking(self) -> None:
        self.storage.update_settings({"gemini_api_key": "AIzaSecretKey1234", "provider": "gemini"})
        masked = self.storage.get_settings(mask_secrets=True)
        self.assertEqual(masked["gemini_api_key"], "••••1234")
        self.assertTrue(masked["gemini_api_key_set"])

        # Saving back the masked placeholder must preserve the real key
        self.storage.update_settings({"gemini_api_key": "••••1234", "assistant_name": "Atlas"})
        raw = self.storage.get_settings(mask_secrets=False)
        self.assertEqual(raw["gemini_api_key"], "AIzaSecretKey1234")
        self.assertEqual(raw["assistant_name"], "Atlas")

    def test_launch_resolver_files_and_reminders(self) -> None:
        url, label = resolve_launch_target("instagram")
        self.assertEqual(url, "https://www.instagram.com")
        self.assertEqual(label, "Instagram")

        with tempfile.TemporaryDirectory() as ws_dir, mock.patch.dict(
            os.environ, {"ASSISTANT_FILES_DIR": ws_dir}
        ):
            w_res = execute_tool(
                "manage_files",
                {"action": "write", "filename": "study.txt", "content": "Chapter 1"},
                self.storage,
            )
            self.assertTrue(w_res["ok"])
            r_res = execute_tool(
                "manage_files", {"action": "read", "filename": "study.txt"}, self.storage
            )
            self.assertEqual(r_res["content"], "Chapter 1")
            bad = execute_tool(
                "manage_files", {"action": "read", "filename": "../../etc/passwd"}, self.storage
            )
            self.assertFalse(bad["ok"])

        rem_res = execute_tool(
            "manage_reminders",
            {"action": "add", "title": "Take a break", "minutes": 5},
            self.storage,
        )
        self.assertTrue(rem_res["ok"])
        listed = execute_tool("manage_reminders", {"action": "list"}, self.storage)
        self.assertEqual(len(listed["reminders"]), 1)


class TestHTTPServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.server = create_server(host="127.0.0.1", port=0, db_path=self.tmp.name)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        if os.path.exists(self.tmp.name):
            os.unlink(self.tmp.name)

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            method=method,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_health_meta_and_frontend(self) -> None:
        status, health = self._req("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])

        _, meta = self._req("/api/meta")
        self.assertIn("gemini", meta["providers"])
        self.assertIn("openai", meta["providers"])
        self.assertIn("anthropic", meta["providers"])
        self.assertIn("ollama", meta["providers"])
        self.assertIn("study", meta["personas"])

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as resp:
            html = resp.read().decode("utf-8")
            self.assertIn("Personal AI Assistant", html)

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/manifest.json", timeout=5) as resp:
            manifest = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(manifest["display"], "standalone")

        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/sw.js", timeout=5) as resp:
            self.assertIn("nova-ai-shell", resp.read().decode("utf-8"))

    def test_chat_tool_execution_and_sse(self) -> None:
        # Non-streaming chat with math calculation tool
        status, chat_res = self._req(
            "/api/chat",
            method="POST",
            body={"message": "calculate (25 * 4) + sqrt(81)", "persona": "study", "stream": False},
        )
        self.assertEqual(status, 200)
        conv_id = chat_res["conversation_id"]
        assistant_msg = chat_res["assistant_message"]
        self.assertIn("109", assistant_msg["content"])
        self.assertEqual(assistant_msg["tool_events"][0]["name"], "calculate")

        # Streaming SSE chat adding a personal task
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/chat",
            data=json.dumps(
                {
                    "conversation_id": conv_id,
                    "message": "add task: Read chapter 3",
                    "stream": True,
                }
            ).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            sse_raw = resp.read().decode("utf-8")
        self.assertIn('"type": "tool_result"', sse_raw)
        self.assertIn('"type": "done"', sse_raw)

        # Verify task persisted in SQLite and is listed via /api/tasks
        _, tasks_res = self._req("/api/tasks")
        self.assertEqual(len(tasks_res["tasks"]), 1)
        self.assertEqual(tasks_res["tasks"][0]["title"], "Read chapter 3")

        # Chat action: open instagram (mocking xdg-open so test doesn't spawn browser)
        with mock.patch("tools.shutil.which", return_value=None):
            _, open_res = self._req(
                "/api/chat",
                method="POST",
                body={"conversation_id": conv_id, "message": "open instagram", "stream": False},
            )
        tool_ev = open_res["assistant_message"]["tool_events"][0]
        self.assertEqual(tool_ev["name"], "open_app_or_site")
        self.assertEqual(tool_ev["result"]["url"], "https://www.instagram.com")

        # Background reminders API
        self.server.storage.create_reminder("Drink water", "2000-01-01T00:00:00+00:00")
        _, due_res = self._req("/api/reminders/due")
        self.assertEqual(len(due_res["due"]), 1)
        self.assertEqual(due_res["due"][0]["title"], "Drink water")


if __name__ == "__main__":
    unittest.main()
