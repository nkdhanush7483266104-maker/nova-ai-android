"""Built-in tools for web search, math calculation, personal tasks, and notes."""

from __future__ import annotations

import ast
import html
import ipaddress
import json
import math
import operator
import os
import re
import shutil
import socket
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from storage import Storage

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "web_search",
        "description": (
            "Search the web for current information, facts, study topics, or documentation. "
            "Returns concise summaries and URLs."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query.",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum number of results to return (1-8).",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "fetch_webpage",
        "description": "Fetch readable text content from a public HTTP/HTTPS webpage URL.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "The public http:// or https:// URL to read.",
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "calculate",
        "description": (
            "Safely evaluate a mathematical expression (supports +, -, *, /, //, %, **, "
            "parentheses, and functions like sqrt, sin, cos, tan, log, log10, exp, abs, round, pi, e)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression, e.g. '(12 * 45) + sqrt(144)'.",
                },
            },
            "required": ["expression"],
        },
    },
    {
        "name": "manage_tasks",
        "description": (
            "Manage the user's personal work and study to-do list. "
            "Actions: 'list', 'add', 'complete', 'reopen', 'delete'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "add", "complete", "reopen", "delete"],
                    "description": "Action to perform on tasks.",
                },
                "title": {
                    "type": "string",
                    "description": "Task title (required for 'add').",
                },
                "task_id": {
                    "type": "string",
                    "description": "Task ID (required for 'complete', 'reopen', 'delete').",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "description": "Task priority for 'add'.",
                },
                "notes": {
                    "type": "string",
                    "description": "Optional notes for the task.",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "save_note",
        "description": "Save a personal study note, summary, or reference snippet for later recall.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Short descriptive title for the note.",
                },
                "content": {
                    "type": "string",
                    "description": "Note body content.",
                },
                "tags": {
                    "type": "string",
                    "description": "Optional comma-separated tags, e.g. 'physics,exam'.",
                },
            },
            "required": ["title", "content"],
        },
    },
    {
        "name": "search_notes",
        "description": "Search or list the user's saved personal study and work notes.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search keyword (leave empty to list recent notes).",
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_current_datetime",
        "description": "Get the current local and UTC date, time, and weekday.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "open_app_or_site",
        "description": (
            "Open a website, web app, or shortcut (e.g. 'instagram', 'youtube', 'gmail', "
            "'whatsapp', 'github', 'spotify', 'google', or any URL like 'https://example.com')."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "App/site name or URL to open, e.g. 'instagram' or 'https://www.instagram.com'.",
                },
            },
            "required": ["target"],
        },
    },
    {
        "name": "manage_files",
        "description": (
            "Manage personal work and study files inside the assistant's workspace folder. "
            "Actions: 'list', 'read', 'write', 'append', 'delete'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "read", "write", "append", "delete"],
                    "description": "File operation to run.",
                },
                "filename": {
                    "type": "string",
                    "description": "Relative file name inside workspace (e.g. 'study_plan.md').",
                },
                "content": {
                    "type": "string",
                    "description": "Text content for 'write' or 'append'.",
                },
            },
            "required": ["action"],
        },
    },
    {
        "name": "manage_reminders",
        "description": (
            "Set, list, or delete timed background reminders/alarms. "
            "Actions: 'add', 'list', 'delete'."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["add", "list", "delete"],
                    "description": "Reminder action.",
                },
                "title": {
                    "type": "string",
                    "description": "What to remind the user about (for 'add').",
                },
                "minutes": {
                    "type": "number",
                    "description": "Minutes from now when the reminder should fire (for 'add').",
                },
                "reminder_id": {
                    "type": "string",
                    "description": "Reminder ID (for 'delete').",
                },
            },
            "required": ["action"],
        },
    },
]


def get_active_tools(
    enable_tools: bool = True,
    enable_web_search: bool = True,
    enable_device_actions: bool = True,
) -> list[dict[str, Any]]:
    """Return enabled tool schemas based on user settings."""
    if not enable_tools:
        return []
    result = []
    for t in TOOL_DEFINITIONS:
        if not enable_web_search and t["name"] in ("web_search", "fetch_webpage"):
            continue
        if not enable_device_actions and t["name"] == "open_app_or_site":
            continue
        result.append(t)
    return result


def execute_tool(
    name: str,
    arguments: dict[str, Any] | str,
    storage: Storage,
    enable_web_search: bool = True,
    enable_device_actions: bool = True,
) -> dict[str, Any]:
    """Execute a tool by name and return a JSON-serializable result dictionary."""
    if isinstance(arguments, str):
        try:
            args = json.loads(arguments) if arguments.strip() else {}
        except json.JSONDecodeError:
            args = {}
    elif isinstance(arguments, dict):
        args = arguments
    else:
        args = {}

    if name in ("web_search", "fetch_webpage") and not enable_web_search:
        return {"ok": False, "error": "Web search is currently disabled in settings."}
    if name == "open_app_or_site" and not enable_device_actions:
        return {"ok": False, "error": "App & website launching is currently disabled in settings."}

    handlers = {
        "web_search": lambda: _tool_web_search(args),
        "fetch_webpage": lambda: _tool_fetch_webpage(args),
        "calculate": lambda: _tool_calculate(args),
        "manage_tasks": lambda: _tool_manage_tasks(args, storage),
        "save_note": lambda: _tool_save_note(args, storage),
        "search_notes": lambda: _tool_search_notes(args, storage),
        "get_current_datetime": lambda: _tool_datetime(),
        "open_app_or_site": lambda: _tool_open_app_or_site(args),
        "manage_files": lambda: _tool_manage_files(args),
        "manage_reminders": lambda: _tool_manage_reminders(args, storage),
    }
    handler = handlers.get(name)
    if not handler:
        return {"ok": False, "error": f"Unknown tool: {name}"}

    try:
        return handler()
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


# --- Safe Math Evaluator ---

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_MATH_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "asin": math.asin,
    "acos": math.acos,
    "atan": math.atan,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "ceil": math.ceil,
    "floor": math.floor,
    "factorial": math.factorial,
    "pow": pow,
    "degrees": math.degrees,
    "radians": math.radians,
}

_SAFE_MATH_CONSTS = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
}


def safe_eval_math(expression: str) -> float | int:
    """Safely evaluate a math expression using Python's AST without eval()."""
    cleaned = expression.strip().replace("^", "**")
    if not cleaned or len(cleaned) > 300:
        raise ValueError("Expression must be between 1 and 300 characters.")
    tree = ast.parse(cleaned, mode="eval")
    return _eval_ast_node(tree.body)


def _eval_ast_node(node: ast.AST) -> Any:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _SAFE_MATH_CONSTS:
            return _SAFE_MATH_CONSTS[node.id]
        raise ValueError(f"Unsupported identifier: {node.id}")
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow) and isinstance(right, (int, float)) and abs(right) > 1000:
            raise ValueError("Exponent too large.")
        return _BINARY_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_ast_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        func_name = node.func.id
        if func_name not in _SAFE_MATH_FUNCS or node.keywords:
            raise ValueError(f"Unsupported function: {func_name}")
        args = [_eval_ast_node(a) for a in node.args]
        if func_name == "factorial" and args and isinstance(args[0], int) and args[0] > 1000:
            raise ValueError("Factorial input too large.")
        return _SAFE_MATH_FUNCS[func_name](*args)
    raise ValueError("Unsupported mathematical expression.")


def _tool_calculate(args: dict[str, Any]) -> dict[str, Any]:
    expr = str(args.get("expression", "")).strip()
    if not expr:
        return {"ok": False, "error": "Missing 'expression'."}
    result = safe_eval_math(expr)
    return {"ok": True, "expression": expr, "result": result}


# --- Tasks & Notes ---

def _tool_manage_tasks(args: dict[str, Any], storage: Storage) -> dict[str, Any]:
    action = str(args.get("action", "list")).lower()
    if action == "list":
        tasks = storage.list_tasks()
        return {"ok": True, "action": "list", "tasks": tasks}
    if action == "add":
        title = str(args.get("title", "")).strip()
        if not title:
            return {"ok": False, "error": "Missing task 'title'."}
        task = storage.create_task(
            title=title,
            notes=str(args.get("notes", "")),
            priority=str(args.get("priority", "medium")),
        )
        return {"ok": True, "action": "add", "task": task}
    if action in ("complete", "reopen"):
        task_id = str(args.get("task_id", "")).strip()
        if not task_id:
            return {"ok": False, "error": "Missing 'task_id'."}
        status = "done" if action == "complete" else "pending"
        task = storage.update_task(task_id, status=status)
        if not task:
            return {"ok": False, "error": f"Task '{task_id}' not found."}
        return {"ok": True, "action": action, "task": task}
    if action == "delete":
        task_id = str(args.get("task_id", "")).strip()
        if not task_id:
            return {"ok": False, "error": "Missing 'task_id'."}
        deleted = storage.delete_task(task_id)
        if not deleted:
            return {"ok": False, "error": f"Task '{task_id}' not found."}
        return {"ok": True, "action": "delete", "task_id": task_id}
    return {"ok": False, "error": f"Unsupported action: {action}"}


def _tool_save_note(args: dict[str, Any], storage: Storage) -> dict[str, Any]:
    title = str(args.get("title", "")).strip()
    content = str(args.get("content", "")).strip()
    tags = str(args.get("tags", "")).strip()
    if not title or not content:
        return {"ok": False, "error": "Both 'title' and 'content' are required."}
    note = storage.save_note(title=title, content=content, tags=tags)
    return {"ok": True, "note": note}


def _tool_search_notes(args: dict[str, Any], storage: Storage) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    notes = storage.list_notes(query=query)
    return {"ok": True, "query": query, "notes": notes[:15]}


def _tool_datetime() -> dict[str, Any]:
    now_local = datetime.now().astimezone()
    now_utc = datetime.now(timezone.utc)
    return {
        "ok": True,
        "local_iso": now_local.isoformat(),
        "local_readable": now_local.strftime("%A, %B %d, %Y at %I:%M %p %Z"),
        "utc_iso": now_utc.isoformat(),
    }


# --- Web Search & Webpage Fetching ---

_USER_AGENT = "PersonalAIAssistant/1.0 (+https://localhost)"


def _http_get_json(url: str, timeout: float = 8.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_get_text(url: str, timeout: float = 8.0, max_bytes: int = 250_000) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(max_bytes)
        return raw.decode("utf-8", errors="replace")


def _tool_web_search(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        return {"ok": False, "error": "Missing 'query'."}
    try:
        max_results = max(1, min(8, int(args.get("max_results", 5))))
    except (TypeError, ValueError):
        max_results = 5

    results: list[dict[str, str]] = []
    errors: list[str] = []

    # 1. DuckDuckGo Instant Answer API
    try:
        ddg_url = (
            "https://api.duckduckgo.com/?q="
            + urllib.parse.quote(query)
            + "&format=json&no_html=1&skip_disambig=1"
        )
        data = _http_get_json(ddg_url)
        abstract = (data.get("AbstractText") or "").strip()
        abstract_url = (data.get("AbstractURL") or "").strip()
        heading = (data.get("Heading") or query).strip()
        if abstract:
            results.append(
                {
                    "title": heading,
                    "snippet": abstract,
                    "url": abstract_url or "https://duckduckgo.com",
                    "source": "DuckDuckGo Instant Answer",
                }
            )
        answer = (data.get("Answer") or "").strip()
        if answer:
            results.append(
                {
                    "title": f"Direct Answer: {query}",
                    "snippet": answer,
                    "url": "https://duckduckgo.com",
                    "source": "DuckDuckGo",
                }
            )
        for topic in data.get("RelatedTopics", []):
            if len(results) >= max_results:
                break
            if isinstance(topic, dict) and topic.get("Text"):
                results.append(
                    {
                        "title": topic.get("Text", "")[:80],
                        "snippet": topic.get("Text", ""),
                        "url": topic.get("FirstURL", ""),
                        "source": "DuckDuckGo",
                    }
                )
    except Exception as exc:  # noqa: BLE001
        errors.append(f"DuckDuckGo API: {exc}")

    # 2. Wikipedia Search API (great for study & general knowledge)
    if len(results) < max_results:
        try:
            wiki_url = (
                "https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch="
                + urllib.parse.quote(query)
                + f"&srlimit={max_results}&format=json&utf8=1"
            )
            wiki_data = _http_get_json(wiki_url)
            for item in wiki_data.get("query", {}).get("search", []):
                if len(results) >= max_results:
                    break
                title = item.get("title", "")
                snippet = _strip_html(item.get("snippet", ""))
                page_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(
                    title.replace(" ", "_")
                )
                results.append(
                    {
                        "title": title,
                        "snippet": snippet,
                        "url": page_url,
                        "source": "Wikipedia",
                    }
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"Wikipedia API: {exc}")

    if not results and errors:
        return {
            "ok": False,
            "query": query,
            "error": (
                "Could not reach web search services (you may be offline or behind a restricted network). "
                + "; ".join(errors)
            ),
        }

    return {"ok": True, "query": query, "results": results[:max_results]}


def _is_public_url(url: str) -> tuple[bool, str]:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False, "Only public http:// or https:// URLs are allowed."
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        return False, "Localhost and internal addresses are blocked."
    try:
        infos = socket.getaddrinfo(host, None)
        for info in infos:
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False, "Private or internal IP addresses are blocked."
    except socket.gaierror:
        # Let urlopen report DNS errors naturally if network is offline
        pass
    return True, ""

def _tool_free_search(args: dict[str, Any]) -> dict[str, Any]:
    query = str(args.get("query", "")).strip()
    if not query:
        return {"ok": False, "error": "Query is required."}
    
    encoded_query = urllib.parse.quote(query)
    url = f"https://wikipedia.org{encoded_query}&limit=5&format=json"
    
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "NovaAI/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            titles = data[1]
            links = data[3]
            results = [{"title": t, "url": l} for t, l in zip(titles, links)]
            return {"ok": True, "query": query, "results": results}
    except Exception as e:
        return {"ok": False, "error": str(e)}

def _tool_fetch_webpage(args: dict[str, Any]) -> dict[str, Any]:
    url = str(args.get("url", "")).strip()
    allowed, reason = _is_public_url(url)
    if not allowed:
        return {"ok": False, "error": reason}
    raw_html = _http_get_text(url)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.DOTALL)
    title = _strip_html(title_match.group(1)) if title_match else url
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.I | re.S)
    text = _strip_html(cleaned)
    text = re.sub(r"\s+", " ", text).strip()[:4000]
    return {"ok": True, "url": url, "title": title, "content": text}


def _strip_html(raw: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(no_tags)).strip()


# --- App & Website Launcher ---

SITE_SHORTCUTS: dict[str, str] = {
    "instagram": "https://www.instagram.com",
    "insta": "https://www.instagram.com",
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "whatsapp": "https://web.whatsapp.com",
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
    "linkedin": "https://www.linkedin.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "maps": "https://maps.google.com",
    "google maps": "https://maps.google.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "docs": "https://docs.google.com",
    "google docs": "https://docs.google.com",
    "sheets": "https://sheets.google.com",
    "calendar": "https://calendar.google.com",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://en.wikipedia.org",
    "amazon": "https://www.amazon.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "gemini": "https://gemini.google.com",
}


def resolve_launch_target(raw_target: str) -> tuple[str, str]:
    """Normalize an app/site name or URL into (url, label)."""
    cleaned = raw_target.strip()
    key = cleaned.lower().strip(" .!?'\"")
    if key in SITE_SHORTCUTS:
        return SITE_SHORTCUTS[key], key.title()

    if re.match(r"^https?://", cleaned, re.IGNORECASE):
        parsed = urllib.parse.urlparse(cleaned)
        return cleaned, parsed.hostname or cleaned

    # Domain-like string e.g. 'instagram.com' or 'notion.so'
    if re.fullmatch(r"[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(/.*)?", cleaned):
        url = f"https://{cleaned}"
        return url, cleaned.split("/")[0]

    # Fall back to searching or opening as .com if single word
    if re.fullmatch(r"[a-zA-Z0-9_-]{2,40}", key):
        return f"https://www.{key}.com", key.title()

    query_url = "https://www.google.com/search?q=" + urllib.parse.quote(cleaned)
    return query_url, f"Search: {cleaned}"


def _tool_open_app_or_site(args: dict[str, Any]) -> dict[str, Any]:
    target = str(args.get("target", "")).strip()
    if not target:
        return {"ok": False, "error": "Missing 'target' to open."}

    url, label = resolve_launch_target(target)
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return {"ok": False, "error": "Only http:// or https:// targets are allowed."}

    launched_locally = False
    xdg_bin = shutil.which("xdg-open")
    if xdg_bin:
        try:
            subprocess.Popen(
                [xdg_bin, url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            launched_locally = True
        except OSError:
            launched_locally = False

    return {
        "ok": True,
        "label": label,
        "url": url,
        "launched_locally": launched_locally,
        "client_action": {"type": "open_url", "url": url, "label": label},
    }


# --- Workspace File Manager ---

DEFAULT_WORKSPACE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant_files")


def _safe_workspace_path(filename: str, workspace_dir: str = DEFAULT_WORKSPACE_DIR) -> str:
    os.makedirs(workspace_dir, exist_ok=True)
    rel = filename.strip().lstrip("/\\")
    if not rel:
        raise ValueError("Filename cannot be empty.")
    base_real = os.path.realpath(workspace_dir)
    target_real = os.path.realpath(os.path.join(base_real, rel))
    if target_real != base_real and not target_real.startswith(base_real + os.sep):
        raise ValueError("Path escapes the assistant workspace.")
    return target_real


def _tool_manage_files(args: dict[str, Any]) -> dict[str, Any]:
    action = str(args.get("action", "list")).lower()
    workspace_dir = os.environ.get("ASSISTANT_FILES_DIR") or DEFAULT_WORKSPACE_DIR
    os.makedirs(workspace_dir, exist_ok=True)

    if action == "list":
        files: list[dict[str, Any]] = []
        for root, _, filenames in os.walk(workspace_dir):
            for fn in sorted(filenames):
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, workspace_dir)
                files.append({"name": rel, "size": os.path.getsize(full)})
        return {"ok": True, "action": "list", "workspace": workspace_dir, "files": files[:100]}

    filename = str(args.get("filename", "")).strip()
    if not filename:
        return {"ok": False, "error": "Missing 'filename'."}
    target = _safe_workspace_path(filename, workspace_dir)

    if action == "read":
        if not os.path.isfile(target):
            return {"ok": False, "error": f"File '{filename}' not found."}
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(50_000)
        return {"ok": True, "action": "read", "filename": filename, "content": content}

    if action == "write":
        os.makedirs(os.path.dirname(target), exist_ok=True)
        content = str(args.get("content", ""))
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return {"ok": True, "action": "write", "filename": filename, "bytes": len(content.encode("utf-8"))}

    if action == "append":
        os.makedirs(os.path.dirname(target), exist_ok=True)
        content = str(args.get("content", ""))
        with open(target, "a", encoding="utf-8") as f:
            f.write(content)
        return {"ok": True, "action": "append", "filename": filename, "bytes": len(content.encode("utf-8"))}

    if action == "delete":
        if not os.path.isfile(target):
            return {"ok": False, "error": f"File '{filename}' not found."}
        os.remove(target)
        return {"ok": True, "action": "delete", "filename": filename}

    return {"ok": False, "error": f"Unsupported file action: {action}"}


# --- Reminders ---

def _tool_manage_reminders(args: dict[str, Any], storage: Storage) -> dict[str, Any]:
    action = str(args.get("action", "list")).lower()
    if action == "list":
        return {"ok": True, "action": "list", "reminders": storage.list_reminders(include_fired=False)}
    if action == "add":
        title = str(args.get("title", "")).strip()
        if not title:
            return {"ok": False, "error": "Missing reminder 'title'."}
        try:
            minutes = max(0.05, min(43200.0, float(args.get("minutes", 5))))
        except (TypeError, ValueError):
            minutes = 5.0
        due = datetime.now(timezone.utc) + timedelta(minutes=minutes)
        rem = storage.create_reminder(title=title, due_at=due.isoformat())
        return {"ok": True, "action": "add", "minutes": minutes, "reminder": rem}
    if action == "delete":
        rem_id = str(args.get("reminder_id", "")).strip()
        if not rem_id:
            return {"ok": False, "error": "Missing 'reminder_id'."}
        if not storage.delete_reminder(rem_id):
            return {"ok": False, "error": f"Reminder '{rem_id}' not found."}
        return {"ok": True, "action": "delete", "reminder_id": rem_id}
    return {"ok": False, "error": f"Unsupported reminder action: {action}"}
