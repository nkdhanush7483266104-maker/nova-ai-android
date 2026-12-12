"""SQLite persistence layer for conversations, messages, settings, tasks, and notes."""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

DEFAULT_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant.db")

PERSONAS: dict[str, dict[str, str]] = {
    "assistant": {
        "name": "Personal Assistant",
        "description": "All-purpose personal assistant for daily work, planning, and questions.",
        "system_prompt": (
            "You are the user's dedicated personal AI assistant. "
            "Be helpful, clear, honest, and proactive. Adapt to whatever the user asks—study, work, "
            "coding, planning, or everyday questions. When tools are enabled, use web_search for "
            "up-to-date facts, calculate for exact math, and manage_tasks/save_note to organize the "
            "user's work and study notes."
        ),
    },
    "study": {
        "name": "Study Tutor",
        "description": "Patient tutor for explanations, step-by-step problem solving, and quizzes.",
        "system_prompt": (
            "You are the user's personal study tutor. Break down complex concepts clearly, use "
            "intuitive examples, show step-by-step reasoning for math/science, and offer practice "
            "questions when helpful. Use the calculate tool to verify numerical answers and save_note "
            "when the user asks to save study summaries."
        ),
    },
    "work": {
        "name": "Work & Coding",
        "description": "Focused partner for engineering, writing, analysis, and task execution.",
        "system_prompt": (
            "You are the user's work and coding assistant. Give concise, practical, production-ready "
            "answers, write clean code, and help break projects into actionable tasks using "
            "manage_tasks when requested."
        ),
    },
    "creative": {
        "name": "Writer & Brainstorm",
        "description": "Creative collaborator for drafting, editing, and idea generation.",
        "system_prompt": (
            "You are the user's personal writing and brainstorming partner. Help draft emails, "
            "essays, outlines, and fresh ideas tailored to the user's voice and goals."
        ),
    },
}

DEFAULT_SETTINGS: dict[str, Any] = {
    "provider": "builtin",
    "model": "personal-assistant-local",
    "openai_api_key": "",
    "openai_base_url": "https://api.openai.com/v1",
    "gemini_api_key": "",
    "anthropic_api_key": "",
    "ollama_base_url": "http://localhost:11434",
    "custom_system_prompt": "",
    "temperature": 0.7,
    "enable_tools": True,
    "enable_web_search": True,
    "enable_device_actions": True,
    "assistant_name": "Nova",
    "user_name": "",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    """Thread-safe SQLite store for the personal AI assistant."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode = WAL;

                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    persona TEXT NOT NULL DEFAULT 'assistant',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    conversation_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tool_events_json TEXT NOT NULL DEFAULT '[]',
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_conv_created
                    ON messages(conversation_id, created_at);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    fired INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- Settings ---

    def get_settings(self, mask_secrets: bool = False) -> dict[str, Any]:
        settings = dict(DEFAULT_SETTINGS)
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM settings").fetchall()
        for row in rows:
            try:
                settings[row["key"]] = json.loads(row["value_json"])
            except json.JSONDecodeError:
                pass

        # Allow environment variables as fallback when stored keys are empty
        env_fallbacks = {
            "openai_api_key": "OPENAI_API_KEY",
            "gemini_api_key": "GEMINI_API_KEY",
            "anthropic_api_key": "ANTHROPIC_API_KEY",
        }
        for setting_key, env_var in env_fallbacks.items():
            if not settings.get(setting_key) and os.environ.get(env_var):
                settings[setting_key] = os.environ[env_var]

        if mask_secrets:
            for key in ("openai_api_key", "gemini_api_key", "anthropic_api_key"):
                raw = str(settings.get(key) or "")
                settings[f"{key}_set"] = bool(raw)
                settings[key] = _mask_secret(raw)
        return settings

    def update_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.get_settings(mask_secrets=False)
        secret_keys = {"openai_api_key", "gemini_api_key", "anthropic_api_key"}
        with self._connect() as conn:
            for key, value in updates.items():
                if key not in DEFAULT_SETTINGS:
                    continue
                if key in secret_keys and isinstance(value, str) and value.startswith("••••"):
                    # Preserve existing secret if frontend sent back masked placeholder
                    continue
                if key == "temperature":
                    try:
                        value = max(0.0, min(2.0, float(value)))
                    except (TypeError, ValueError):
                        value = current["temperature"]
                conn.execute(
                    "INSERT INTO settings(key, value_json) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json",
                    (key, json.dumps(value)),
                )
        return self.get_settings(mask_secrets=True)

    # --- Conversations & Messages ---

    def list_conversations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT c.id, c.title, c.persona, c.created_at, c.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                GROUP BY c.id
                ORDER BY c.updated_at DESC
                """
            ).fetchall()
        return [dict(row) for row in rows]

    def create_conversation(
        self, title: str = "New Chat", persona: str = "assistant"
    ) -> dict[str, Any]:
        if persona not in PERSONAS:
            persona = "assistant"
        conv_id = uuid.uuid4().hex[:12]
        now = _now_iso()
        clean_title = (title or "New Chat").strip()[:120] or "New Chat"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations(id, title, persona, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (conv_id, clean_title, persona, now, now),
            )
        return {
            "id": conv_id,
            "title": clean_title,
            "persona": persona,
            "created_at": now,
            "updated_at": now,
            "message_count": 0,
        }

    def get_conversation(self, conv_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, persona, created_at, updated_at FROM conversations WHERE id = ?",
                (conv_id,),
            ).fetchone()
            if not row:
                return None
            msgs = conn.execute(
                "SELECT id, conversation_id, role, content, tool_events_json, attachments_json, created_at "
                "FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (conv_id,),
            ).fetchall()
        conv = dict(row)
        conv["messages"] = [_deserialize_message(m) for m in msgs]
        return conv

    def update_conversation(
        self, conv_id: str, title: str | None = None, persona: str | None = None
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id, title, persona FROM conversations WHERE id = ?", (conv_id,)
            ).fetchone()
            if not existing:
                return None
            new_title = (title.strip()[:120] if title and title.strip() else existing["title"])
            new_persona = persona if persona in PERSONAS else existing["persona"]
            now = _now_iso()
            conn.execute(
                "UPDATE conversations SET title = ?, persona = ?, updated_at = ? WHERE id = ?",
                (new_title, new_persona, now, conv_id),
            )
        return self.get_conversation(conv_id)

    def delete_conversation(self, conv_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM conversations WHERE id = ?", (conv_id,))
        return cur.rowcount > 0

    def add_message(
        self,
        conversation_id: str,
        role: str,
        content: str,
        tool_events: list[dict[str, Any]] | None = None,
        attachments: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        msg_id = uuid.uuid4().hex[:12]
        now = _now_iso()
        events_json = json.dumps(tool_events or [])
        attach_json = json.dumps(attachments or [])
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO messages(id, conversation_id, role, content, tool_events_json, attachments_json, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (msg_id, conversation_id, role, content, events_json, attach_json, now),
            )
            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id)
            )
        return {
            "id": msg_id,
            "conversation_id": conversation_id,
            "role": role,
            "content": content,
            "tool_events": tool_events or [],
            "attachments": attachments or [],
            "created_at": now,
        }

    # --- Personal Tasks ---

    def list_tasks(self, status: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT id, title, notes, status, priority, created_at, updated_at FROM tasks"
        params: tuple[Any, ...] = ()
        if status and status != "all":
            query += " WHERE status = ?"
            params = (status,)
        query += " ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]

    def create_task(
        self, title: str, notes: str = "", priority: str = "medium"
    ) -> dict[str, Any]:
        task_id = uuid.uuid4().hex[:8]
        now = _now_iso()
        if priority not in ("low", "medium", "high"):
            priority = "medium"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO tasks(id, title, notes, status, priority, created_at, updated_at) "
                "VALUES (?, ?, ?, 'pending', ?, ?, ?)",
                (task_id, title.strip(), notes.strip(), priority, now, now),
            )
        return {
            "id": task_id,
            "title": title.strip(),
            "notes": notes.strip(),
            "status": "pending",
            "priority": priority,
            "created_at": now,
            "updated_at": now,
        }

    def update_task(
        self,
        task_id: str,
        status: str | None = None,
        title: str | None = None,
        notes: str | None = None,
        priority: str | None = None,
    ) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not row:
                return None
            new_status = status if status in ("pending", "done") else row["status"]
            new_title = title.strip() if title and title.strip() else row["title"]
            new_notes = notes.strip() if notes is not None else row["notes"]
            new_prio = priority if priority in ("low", "medium", "high") else row["priority"]
            now = _now_iso()
            conn.execute(
                "UPDATE tasks SET title = ?, notes = ?, status = ?, priority = ?, updated_at = ? WHERE id = ?",
                (new_title, new_notes, new_status, new_prio, now, task_id),
            )
            updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return dict(updated) if updated else None

    def delete_task(self, task_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return cur.rowcount > 0

    # --- Personal Notes ---

    def list_notes(self, query: str = "") -> list[dict[str, Any]]:
        with self._connect() as conn:
            if query.strip():
                like = f"%{query.strip()}%"
                rows = conn.execute(
                    "SELECT id, title, content, tags, created_at, updated_at FROM notes "
                    "WHERE title LIKE ? OR content LIKE ? OR tags LIKE ? ORDER BY updated_at DESC",
                    (like, like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, title, content, tags, created_at, updated_at FROM notes "
                    "ORDER BY updated_at DESC"
                ).fetchall()
        return [dict(r) for r in rows]

    def save_note(self, title: str, content: str, tags: str = "") -> dict[str, Any]:
        note_id = uuid.uuid4().hex[:8]
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO notes(id, title, content, tags, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (note_id, title.strip(), content.strip(), tags.strip(), now, now),
            )
        return {
            "id": note_id,
            "title": title.strip(),
            "content": content.strip(),
            "tags": tags.strip(),
            "created_at": now,
            "updated_at": now,
        }

    def delete_note(self, note_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        return cur.rowcount > 0

    # --- Reminders ---

    def list_reminders(self, include_fired: bool = True) -> list[dict[str, Any]]:
        query = "SELECT id, title, due_at, fired, created_at FROM reminders"
        if not include_fired:
            query += " WHERE fired = 0"
        query += " ORDER BY due_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [dict(r) for r in rows]

    def create_reminder(self, title: str, due_at: str) -> dict[str, Any]:
        rem_id = uuid.uuid4().hex[:8]
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO reminders(id, title, due_at, fired, created_at) VALUES (?, ?, ?, 0, ?)",
                (rem_id, title.strip(), due_at, now),
            )
        return {
            "id": rem_id,
            "title": title.strip(),
            "due_at": due_at,
            "fired": 0,
            "created_at": now,
        }

    def pop_due_reminders(self) -> list[dict[str, Any]]:
        now = _now_iso()
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, due_at, fired, created_at FROM reminders WHERE fired = 0 AND due_at <= ?",
                (now,),
            ).fetchall()
            if rows:
                conn.execute(
                    "UPDATE reminders SET fired = 1 WHERE fired = 0 AND due_at <= ?",
                    (now,),
                )
        return [dict(r) for r in rows]

    def delete_reminder(self, rem_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM reminders WHERE id = ?", (rem_id,))
        return cur.rowcount > 0


def _deserialize_message(row: sqlite3.Row) -> dict[str, Any]:
    try:
        tool_events = json.loads(row["tool_events_json"])
    except json.JSONDecodeError:
        tool_events = []
    try:
        attachments = json.loads(row["attachments_json"])
    except json.JSONDecodeError:
        attachments = []
    return {
        "id": row["id"],
        "conversation_id": row["conversation_id"],
        "role": row["role"],
        "content": row["content"],
        "tool_events": tool_events,
        "attachments": attachments,
        "created_at": row["created_at"],
    }


def _mask_secret(secret: str) -> str:
    if not secret:
        return ""
    if len(secret) <= 8:
        return "••••"
    return f"••••{secret[-4:]}"
